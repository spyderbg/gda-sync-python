"""Movies: the video files that RssMoviesData.json declares, such as m/coin_animations/Big_Win23-rgba.mov.

OpenCV, with its FFmpeg backend, reads them: their facts (frame size, frame rate, frames, duration and codec), one frame
as a thumbnail, and a fingerprint that the GDA sync matches with the GDA's movies (MovieMatcher). A movie of a
packed alpha format stores a premultiplied picture and a grayscale mask, which a thumbnail composes into a
transparent image. The mask is as large as the picture below it (valpha), above it (valpha-top), to its right (halpha)
or to its left (halpha-left); or, in halpha-rotated-<width>, turned a quarter clockwise and scaled to that width and the
picture's height, to its right.

The matching follows the image matching (egt_gda_sync.images.image_compare), on up to FRAMES frames taken at equal steps
across each movie, each as a small gray thumbnail with its pHash and dHash (its fingerprint):

1. A same-named GDA file with the same SHA-256 is an exact match (exact_file).
2. Every other GDA movie of the trees the movie is searched in is a candidate: a game has few movies.
3. Each candidate is verified: the decoded pixels of the frames (equal ones are exact_pixels, the same frames in another
   file); then the two movies are aligned in time, at the offset where their thumbnails differ least, so a clip that
   starts or ends a little earlier or later still matches; at that offset the frames that overlap are compared by their
   mean pixel difference, SSIM, and pHash and dHash distances, and the durations by how much they differ.
4. Each value becomes the probability that it alone means a match, and their weighted log-odds are pooled into the
   pair's probability, as for images. The pixel difference and SSIM tell apart clips that share most of their picture,
   such as the same coin shower under "BIG WIN" and "MEGA WIN", which the hashes alone find alike.

A fingerprint is made once per file content and kept in the compare cache, so a rescan decodes only changed movies.
"""

from __future__ import annotations

import base64
import hashlib
import math
import re
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from egt_gda_sync.images.image_cache import CompareCache, FileHashes
from egt_gda_sync.images.image_compare import (EVALUATION_KEYS, Query, Target, difference_hash, hamming, perceptual_hash, percent,
                                               pooled, resized, ssim)

# The movies the library lists, with the type the browser plays each as: a QuickTime file is an ISO media file like an
# MP4 one, and browsers play its H.264 video as MP4. Browsers play only some codecs (BROWSER_CODECS): a movie of another,
# such as an MPEG-2 .mpg, plays from an H.264 copy (egt_gda_sync.assets.movie_maker.browser_copy).
MOVIE_EXTENSIONS = {"mov": "video/mp4", "mp4": "video/mp4", "m4v": "video/mp4", "webm": "video/webm",
                    "mpg": "video/mpeg", "mpeg": "video/mpeg", "avi": "video/x-msvideo"}
# The codecs that browsers play, as OpenCV names them, in lower case.
BROWSER_CODECS = frozenset({"h264", "avc1", "avc3", "x264", "vp08", "vp80", "vp09", "vp90", "av01"})
# The containers whose frame count OpenCV estimates from their duration: their frames are counted by decoding them.
COUNTED_EXTENSIONS = frozenset({"mpg", "mpeg"})
# A packed alpha layout, such as valpha or halpha-rotated-500 (ROTATED_ALPHA).
PackedAlphaFormat = str
# The layouts whose mask is as large as the picture: NumPy concatenation axis and whether the mask comes first.
PACKED_ALPHA_LAYOUTS = {
    "valpha": (0, False),
    "valpha-top": (0, True),
    "halpha": (1, False),
    "halpha-left": (1, True),
}
# The mask turned a quarter clockwise, scaled to the width the name ends with and the picture's height, to its right.
ROTATED_ALPHA_PREFIX = "halpha-rotated-"
ROTATED_ALPHA = re.compile(r"halpha-rotated-([1-9][0-9]{0,4})")
# The game engine's name for a rotated mask: its picture is width * 1600 // 2226 of the frame's width (a 16:10 picture
# beside its mask turned a quarter), the mask the rest. A movie is read in it, and declared in it when its rotated mask
# fits (native_format), but made as halpha-rotated-<width>.
NATIVE_ROTATED_ALPHA = "halpha_rotated_16_10"
NATIVE_PICTURE_SHARE = (1600, 2226)
PACKED_ALPHA_PATTERN = r"^(valpha|valpha-top|halpha|halpha-left|halpha-rotated-[1-9][0-9]{0,4}|halpha_rotated_16_10)$"
# The version of the fingerprint: cached fingerprints of another are made again.
VERSION = 1
# The frames of a fingerprint, at most, and the size of their gray thumbnails. A movie of up to FRAMES frames keeps every
# frame, so two clips align to the frame; a longer one keeps every so many, and aligns to within half a step.
FRAMES = 256
SIGNATURE_SIZE = 32
# The square each frame is shrunk to before its hashes and thumbnail are made.
HASH_INPUT = 128
# Up to this many frames, a movie is read from start to end and the fingerprint's frames kept, which is faster than
# seeking to each.
SEQUENTIAL_FRAMES = 1500
# Two movies are aligned only at offsets where they overlap for at least this part of the shorter one.
MIN_OVERLAP = 0.5
THUMBNAIL_WIDTH = 480
# Each value's evidence, as CALIBRATION in image_compare: the probability that it alone means a match, a logistic curve
# that is 50 % at the midpoint and changes the odds by a factor e every scale. The pixel difference is the mean absolute
# difference of the aligned thumbnails' gray levels (0 to 255), SSIM their mean SSIM, the hashes mean Hamming distances
# of 64 bits, and the duration the difference relative to the longer movie. Re-encoded and resized copies of a clip
# differ by less than 1 gray level and have an SSIM above 0.999; clips with the same animation under another title,
# by 8 to 12 gray levels and an SSIM of 0.88 to 0.92.
CALIBRATION = {"mad": (4.0, -1.0), "ssim": (0.95, 0.015), "phash": (16.0, -2.0), "dhash": (8.0, -2.0), "duration": (0.2, -0.05)}
VALUES = {"mad": "value", "ssim": "value", "phash": "hamming", "dhash": "hamming", "duration": "difference"}
WEIGHTS = {"mad": 2.0, "ssim": 2.0, "phash": 1.0, "dhash": 1.0, "duration": 0.5}
NEAR_DUPLICATE = 80.0
MATCH = 50.0
UNCERTAIN = 20.0
TOP_PROBABILITY = 99.9

Progress = Callable[[str, int, int], None]


def is_movie(path: Path | str) -> bool:
    return Path(path).suffix[1:].lower() in MOVIE_EXTENSIONS


def rotated_mask_width(movie_format: str | None) -> int | None:
    """The width of a halpha-rotated-<width> movie's mask, or None for another format."""
    match = ROTATED_ALPHA.fullmatch(movie_format or "")
    return int(match.group(1)) if match else None


def is_packed_alpha(movie_format: str | None) -> bool:
    """Whether a movie can be made in this packed alpha layout."""
    return movie_format in PACKED_ALPHA_LAYOUTS or rotated_mask_width(movie_format) is not None


def is_declared_alpha(movie_format: str | None) -> bool:
    """Whether a declared format packs alpha: a layout a movie can be made in, or the game engine's rotated one."""
    return is_packed_alpha(movie_format) or movie_format == NATIVE_ROTATED_ALPHA


def native_mask_width(frame_width: int) -> int:
    """The width of the mask that the game engine finds in a NATIVE_ROTATED_ALPHA frame this wide."""
    share, whole = NATIVE_PICTURE_SHARE
    return frame_width - frame_width * share // whole


def frame_layout(movie_format: str | None, frame_width: int) -> PackedAlphaFormat | None:
    """The packed layout of a movie's frames, this wide, that a format declares: the game engine's rotated one as
    halpha-rotated-<width>, or None for an opaque movie."""
    if movie_format == NATIVE_ROTATED_ALPHA:
        return f"{ROTATED_ALPHA_PREFIX}{native_mask_width(frame_width)}"
    return movie_format if is_packed_alpha(movie_format) else None


def native_format(movie_format: str, picture_width: int) -> str:
    """The format to declare a movie made in movie_format with a picture this wide in: NATIVE_ROTATED_ALPHA for a rotated
    mask where the game engine finds the picture, to within 0.2 % of its width (a 1280 × 800 picture with its 500
    pixel mask is split at 1279), or else movie_format."""
    if (mask_width := rotated_mask_width(movie_format)) is not None and picture_width > 0:
        share, whole = NATIVE_PICTURE_SHARE
        if abs((picture_width + mask_width) * share // whole - picture_width) * 500 <= picture_width:
            return NATIVE_ROTATED_ALPHA
    return movie_format


def plays_in_browser(codec: str | None) -> bool:
    """Whether browsers play a movie of the codec that OpenCV names; an unknown codec is tried as it is."""
    return not codec or codec.lower() in BROWSER_CODECS


class _Capture:
    """An opened movie, released on exit."""

    def __init__(self, path: Path | str):
        self.capture = cv2.VideoCapture(str(path))
        if not self.capture.isOpened():
            self.capture.release()
            raise ValueError("OpenCV cannot read the movie")

    def __enter__(self) -> cv2.VideoCapture:
        return self.capture

    def __exit__(self, *_exc) -> None:
        self.capture.release()


def _frame_count(path: Path | str) -> int:
    """The frames of a movie, counted by decoding them."""
    with _Capture(path) as capture:
        count = 0
        while capture.grab():
            count += 1
    return count


def _facts(capture: cv2.VideoCapture, path: Path | str) -> dict:
    """A movie's frame size, frame rate, frames, duration in seconds and codec, as its container declares them; the frames
    of a container that only estimates them (COUNTED_EXTENSIONS) are counted."""
    fps = capture.get(cv2.CAP_PROP_FPS) or 0.0
    frames = max(0, int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0))
    if Path(path).suffix[1:].lower() in COUNTED_EXTENSIONS:
        frames = _frame_count(path)
    fourcc = int(capture.get(cv2.CAP_PROP_FOURCC) or 0)
    codec = "".join(chr((fourcc >> shift) & 0xFF) for shift in (0, 8, 16, 24)).strip("\0 ") if fourcc else ""
    return {"width": int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), "height": int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            "fps": round(fps, 3), "frames": frames, "duration": round(frames / fps, 3) if fps > 0 else 0.0,
            **({"codec": codec} if codec.isprintable() and codec else {})}


def describe_movie(path: str) -> dict:
    """The facts of a movie, with its frame size as its dimensions, or the reason it cannot be read."""
    try:
        with _Capture(path) as capture:
            facts = _facts(capture, path)
    except (ValueError, cv2.error) as error:
        return {"movieError": str(error)}
    return {"movie": facts, "dimensions": {"width": facts["width"], "height": facts["height"], "format": facts.get("codec", "video")}}


def movie_images(path: Path | str, picture_layout: PackedAlphaFormat | None = None) -> Iterator[np.ndarray]:
    """Read the encoded frames in opaque RGBA, taking only the premultiplied picture when given its packed layout."""
    with _Capture(path) as capture:
        declared = max(0, int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0))
        decoded = 0
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            decoded += 1
            if picture_layout is not None:
                frame, _mask = packed_planes(frame, picture_layout)
                if not frame.size:
                    raise ValueError("The movie frame is too small for its packed alpha layout")
            yield cv2.cvtColor(frame, cv2.COLOR_BGR2RGBA)
        if not decoded or decoded < declared:
            raise ValueError(f"OpenCV can decode only {decoded} of the movie's {declared} frames")


def _frame_at(capture: cv2.VideoCapture, index: int) -> np.ndarray | None:
    capture.set(cv2.CAP_PROP_POS_FRAMES, index)
    ok, frame = capture.read()
    return frame if ok else None


def packed_planes(frame: np.ndarray, movie_format: PackedAlphaFormat) -> tuple[np.ndarray, np.ndarray]:
    """A packed frame's picture and its mask, each with the frame's channels and the picture's size: empty when the frame
    is too small for the layout. A rotated mask is turned back and scaled to the picture's size."""
    if movie_format == NATIVE_ROTATED_ALPHA:
        movie_format = f"{ROTATED_ALPHA_PREFIX}{native_mask_width(frame.shape[1])}"
    if (mask_width := rotated_mask_width(movie_format)) is not None:
        height, width = frame.shape[0], frame.shape[1] - mask_width
        if width <= 0 or not height:
            return frame[:, :0], frame[:, :0]
        mask = cv2.resize(np.ascontiguousarray(frame[:, width:]), (height, width), interpolation=cv2.INTER_CUBIC)
        return frame[:, :width], cv2.rotate(mask, cv2.ROTATE_90_COUNTERCLOCKWISE)
    axis, alpha_first = PACKED_ALPHA_LAYOUTS[movie_format]
    half = frame.shape[axis] // 2
    first, second, _ = np.split(frame, (half, half * 2), axis=axis)
    return (second, first) if alpha_first else (first, second)


# Finding a packed alpha layout in a movie's frames (packed_alpha_layout): the frames sampled, the pixels next to a split
# that chroma subsampling blurs, the mean channel spread of a grayscale mask, in levels, the mask levels that count as
# transparent, the part of a mask that must be transparent in some frame, the mean level a premultiplied picture stays
# under where its mask is transparent, and how well, at least, the picture's visible pixels and its mask's must overlap
# (intersection over union), or its brightness follow its mask (correlation).
LAYOUT_SAMPLES = 6
LAYOUT_MARGIN = 4
GRAY_SPREAD = 3.0
CLEAR_LEVEL = 16
CLEAR_PART = 0.01
DARK_LEVEL = 12.0
MIN_OVERLAP_SCORE = 0.8
# The height of the frames a rotated mask's width is first searched in.
SEARCH_HEIGHT = 200


def _sampled_frames(path: Path | str, count: int = LAYOUT_SAMPLES) -> list[np.ndarray]:
    """Up to count frames taken at equal steps across a movie."""
    with _Capture(path) as capture:
        total = max(1, int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 1))
        frames = [frame for index in dict.fromkeys(int(value) for value in np.linspace(0, total - 1, count))
                  if (frame := _frame_at(capture, index)) is not None]
        if not frames and (frame := _frame_at(capture, 0)) is not None:
            frames.append(frame)
    return frames


def _channel_spread(frame: np.ndarray) -> np.ndarray:
    """Each pixel's largest channel difference: 0 for gray."""
    pixels = frame.astype(np.int16)
    return pixels.max(axis=2) - pixels.min(axis=2)


def _overlap(frames: list[np.ndarray], movie_format: PackedAlphaFormat) -> float:
    """How well the frames hold a premultiplied picture and its mask in this layout, from 0 to 1: 0 unless the mask is
    transparent somewhere and wherever it is the picture is dark; or else how well the picture's visible pixels and the
    mask's overlap, which they do in the frames' layout and not in another that splits them elsewhere."""
    transparent, scores = False, []
    for frame in frames:
        picture, mask = packed_planes(frame, movie_format)
        if not picture.size or picture.shape[:2] != mask.shape[:2]:
            return 0.0
        alpha = mask.max(axis=2)
        clear = alpha < CLEAR_LEVEL
        if clear.mean() < CLEAR_PART:
            continue
        transparent = True
        if float(picture[clear].mean()) > DARK_LEVEL:
            return 0.0
        visible, covered = picture.max(axis=2) >= CLEAR_LEVEL, ~clear
        union = np.count_nonzero(visible | covered)
        scores.append(np.count_nonzero(visible & covered) / union if union else 1.0)
    return float(np.mean(scores)) if transparent else 0.0


def _correlation(frames: list[np.ndarray], movie_format: PackedAlphaFormat) -> float:
    """How closely the picture's brightness follows its mask in this layout, from -1 to 1: a premultiplied picture is no
    brighter than its mask, and as bright where its color is saturated, so the correlation peaks where the layout splits
    them."""
    values = []
    for frame in frames:
        picture, mask = packed_planes(frame, movie_format)
        if not picture.size or picture.shape[:2] != mask.shape[:2]:
            return 0.0
        brightness, alpha = picture.max(axis=2).ravel().astype(np.float32), mask.max(axis=2).ravel().astype(np.float32)
        if brightness.std() and alpha.std():
            values.append(float(np.corrcoef(brightness, alpha)[0, 1]))
    return float(np.mean(values)) if values else 0.0


def _best_rotated(frames: list[np.ndarray], widths: range) -> tuple[float, float, int]:
    """Of these mask widths, the one where the picture and mask fit best: its fit, (correlation + overlap) / 2, the
    higher of the two, and the width."""
    best = (-1.0, 0.0, 0)
    for width in widths:
        layout = f"{ROTATED_ALPHA_PREFIX}{width}"
        correlation, overlap = _correlation(frames, layout), _overlap(frames, layout)
        best = max(best, ((correlation + overlap) / 2, max(correlation, overlap), width))
    return best


def _rotated_layout(frames: list[np.ndarray]) -> PackedAlphaFormat | None:
    """The rotated mask layout of the frames: the gray strip at their right edge holds the mask, under half the frame,
    and a transparent edge of the picture may look gray too, so the mask's width is the one where the picture and mask
    fit best: found in frames scaled to SEARCH_HEIGHT, then to the pixel near it."""
    gray = np.mean([_channel_spread(frame).mean(axis=0) for frame in frames], axis=0) <= GRAY_SPREAD
    strip = int(np.argmin(gray[::-1])) if not gray.all() else len(gray)
    strip = min(strip + strip % 2, (len(gray) - 1) // 2)
    if strip < 2:
        return None
    height, width = frames[0].shape[:2]
    scale = max(1, height // SEARCH_HEIGHT)
    low, high = 2, strip
    if scale > 1:
        small = [cv2.resize(frame, (width // scale, height // scale), interpolation=cv2.INTER_AREA) for frame in frames]
        near = _best_rotated(small, range(strip // scale, 0, -1))[2] * scale
        low, high = max(2, near - 2 * scale), min(strip, near + 2 * scale)
    _fit, score, mask_width = _best_rotated(frames, range(high - high % 2, low - 1, -2))
    return f"{ROTATED_ALPHA_PREFIX}{mask_width}" if mask_width and score >= MIN_OVERLAP_SCORE else None


def packed_alpha_layout(path: Path | str) -> PackedAlphaFormat | None:
    """The packed alpha layout a movie's frames show, for a movie that no entry declares one for, or None for an opaque
    movie: a layout whose mask part is gray in every sampled frame, and transparent in some, with the picture dark
    wherever it is and visible where the mask is not. A rotated mask is in the gray strip at the right edge."""
    try:
        frames = _sampled_frames(path)
    except (ValueError, cv2.error):
        return None
    if not frames:
        return None
    height, width = frames[0].shape[:2]
    margin = LAYOUT_MARGIN
    masks = {"valpha": lambda frame: frame[height // 2 + margin:],
             "valpha-top": lambda frame: frame[:height // 2 - margin],
             "halpha": lambda frame: frame[:, width // 2 + margin:],
             "halpha-left": lambda frame: frame[:, :width // 2 - margin]}
    for layout, mask in masks.items():
        if all(mask(frame).size and _channel_spread(mask(frame)).mean() <= GRAY_SPREAD for frame in frames) \
                and _overlap(frames, layout) >= MIN_OVERLAP_SCORE:
            return layout
    return _rotated_layout(frames)


def unstacked(frame: np.ndarray, movie_format: PackedAlphaFormat = "valpha") -> np.ndarray:
    """Recover the straight BGRA picture from a premultiplied picture and its grayscale mask."""
    color, mask = packed_planes(frame, movie_format)
    if not color.size:
        return frame
    alpha = cv2.cvtColor(mask, cv2.COLOR_BGR2GRAY)
    picture = color.astype(np.uint16) * 255 // np.maximum(alpha, 1)[..., None]
    return np.dstack((np.minimum(picture, 255).astype(np.uint8), alpha))


def movie_thumbnail(path: str, alpha_format: PackedAlphaFormat | None = None, width: int = THUMBNAIL_WIDTH) -> tuple[bytes, str]:
    """The frame in the middle of a movie, as wide as width at most: a PNG for a packed alpha format, otherwise a
    JPEG. ValueError when it cannot be read."""
    try:
        with _Capture(path) as capture:
            frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            frame = _frame_at(capture, frames // 2) if frames > 1 else None
            if frame is None:
                frame = _frame_at(capture, 0)
    except cv2.error as error:
        raise ValueError(str(error)) from error
    if frame is None:
        raise ValueError("the movie has no frame that OpenCV can decode")
    if alpha_format:
        frame = unstacked(frame, alpha_format)
    height, current = frame.shape[:2]
    if current > width:
        frame = resized(frame, width, max(1, round(height * width / current)))
    alpha = frame.shape[2] == 4
    ok, data = cv2.imencode(".png", frame) if alpha else cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise ValueError("the frame cannot be encoded")
    return data.tobytes(), "image/png" if alpha else "image/jpeg"


def movie_fingerprint(path: Path) -> dict:
    """A movie's facts, the step in seconds between the frames of its fingerprint, the SHA-256 of those frames' decoded
    pixels, the pHash and dHash of each, and their gray thumbnails, SIGNATURE_SIZE square, one after the other as base64.
    A movie that cannot be read has only an error."""
    try:
        with _Capture(path) as capture:
            facts = _facts(capture, path)
            stride = max(1, -(-facts["frames"] // FRAMES))
            frames: list[np.ndarray] = []
            if facts["frames"] <= SEQUENTIAL_FRAMES:
                # Grabbing decodes without converting; only the fingerprint's frames are retrieved.
                index = 0
                while len(frames) < FRAMES and capture.grab():
                    if index % stride == 0:
                        ok, frame = capture.retrieve()
                        if not ok:
                            break
                        frames.append(frame)
                    index += 1
            else:
                for index in range(0, facts["frames"], stride):
                    if (frame := _frame_at(capture, index)) is None:
                        break
                    frames.append(frame)
    except (ValueError, cv2.error) as error:
        return {"error": str(error)}
    if not frames:
        return {"error": "the movie has no frame that OpenCV can decode"}
    pixels = hashlib.sha256(f"{facts['width']}x{facts['height']}:{facts['frames']}".encode())
    hashes, thumbnails = [], []
    for frame in frames:
        pixels.update(np.ascontiguousarray(frame).data)
        # The hashes and the thumbnail are all square and small: the frame is shrunk once for them.
        gray = cv2.cvtColor(resized(frame, HASH_INPUT, HASH_INPUT), cv2.COLOR_BGR2GRAY)
        hashes.append({"phash": f"{perceptual_hash(gray):016x}", "dhash": f"{difference_hash(gray):016x}"})
        thumbnails.append(resized(gray, SIGNATURE_SIZE, SIGNATURE_SIZE))
    step = stride / facts["fps"] if facts["fps"] > 0 else 0.0
    return {**facts, "step": round(step, 6), "pixels": pixels.hexdigest(), "hashes": hashes,
            "thumbnails": base64.b64encode(np.stack(thumbnails).tobytes()).decode("ascii")}


def thumbnails_of(fingerprint: dict) -> np.ndarray:
    """A fingerprint's thumbnails, as a (frames, SIGNATURE_SIZE, SIGNATURE_SIZE) array."""
    return np.frombuffer(base64.b64decode(fingerprint["thumbnails"]), np.uint8).reshape(-1, SIGNATURE_SIZE, SIGNATURE_SIZE)


def evidence(name: str, value: float) -> float:
    midpoint, scale = CALIBRATION[name]
    return 1 / (1 + math.exp(-max(-50.0, min(50.0, (value - midpoint) / scale))))


def measured(name: str, result: dict) -> dict:
    return {**result, "probability": percent(evidence(name, result[VALUES[name]]))}


def align(first: dict, second: dict, mine: np.ndarray, theirs: np.ndarray) -> tuple[float, list[tuple[int, int]], np.ndarray]:
    """The offset in seconds to add to the first movie's times for the second's frame at the same moment, at which their
    overlapping thumbnails differ least; the pairs of frames that overlap there, and the mean absolute difference of
    every pair of thumbnails. An offset where they overlap for less than MIN_OVERLAP of the shorter movie is taken only
    when there is no other."""
    differences = np.stack([np.abs(theirs.astype(np.int16) - frame.astype(np.int16)).mean(axis=(1, 2)) for frame in mine])
    step_first, step_second = first["step"] or 1.0, second["step"] or 1.0
    times = np.arange(len(mine)) * step_first
    shortest = min(len(mine) * step_first, len(theirs) * step_second)
    best: tuple[float, np.ndarray, np.ndarray] | None = None
    best_rank = (False, -math.inf)
    for offset in np.arange(-times[-1], len(theirs) * step_second, step_second):
        indexes = np.round((times + offset) / step_second).astype(int)
        inside = (indexes >= 0) & (indexes < len(theirs))
        if not inside.any():
            continue
        rows = np.nonzero(inside)[0]
        enough = len(rows) * step_first >= MIN_OVERLAP * shortest
        score = float(differences[rows, indexes[rows]].mean())
        rank = (enough, -score)
        if best is None or rank > best_rank:
            best_rank = rank
            best = (float(offset), rows, indexes[rows])
    assert best is not None  # The offset 0 overlaps the first frames.
    return best[0], list(zip(best[1].tolist(), best[2].tolist())), differences


def compare_fingerprints(first: dict, second: dict) -> dict:
    """The evaluation of two movies that differ in their files, by their fingerprints."""
    algorithms: dict[str, dict] = {"sha256": {"equal": False}}
    if "error" in first or "error" in second:
        return {"probability": None, "matchType": "uncertain", "algorithms": algorithms,
                "error": f"{'the game movie' if 'error' in first else 'the GDA movie'}: {first.get('error') or second.get('error')}"}
    equal = first["pixels"] == second["pixels"]
    algorithms["pixels"] = {"equal": equal, "size": [first["width"], first["height"]], "gdaSize": [second["width"], second["height"]]}
    if equal:
        return {"probability": 100.0, "matchType": "exact_pixels", "algorithms": algorithms, "stoppedBy": "pixels"}
    mine, theirs = thumbnails_of(first), thumbnails_of(second)
    offset, pairs, differences = align(first, second, mine, theirs)
    algorithms["alignment"] = {"offset": round(offset, 3), "frames": len(pairs), "gdaFrames": len(theirs)}
    algorithms["mad"] = measured("mad", {"value": round(float(np.mean([differences[i, j] for i, j in pairs])), 2)})
    algorithms["ssim"] = measured("ssim", {"value": round(float(np.mean([ssim(mine[i], theirs[j]) for i, j in pairs])), 4)})
    for name in ("phash", "dhash"):
        distance = np.mean([hamming(first["hashes"][i][name], second["hashes"][j][name]) for i, j in pairs])
        algorithms[name] = measured(name, {"hamming": round(float(distance), 2)})
    longer = max(first["duration"], second["duration"])
    difference = abs(first["duration"] - second["duration"]) / longer if longer > 0 else 0.0
    algorithms["duration"] = measured("duration", {"difference": round(difference, 4), "seconds": first["duration"], "gdaSeconds": second["duration"]})
    probability = min(TOP_PROBABILITY, percent(pooled((evidence(name, algorithms[name][VALUES[name]]), weight) for name, weight in WEIGHTS.items())))
    match_type = ("near_duplicate" if probability >= NEAR_DUPLICATE else "visually_similar" if probability >= MATCH
                  else "uncertain" if probability >= UNCERTAIN else "different")
    return {"probability": probability, "matchType": match_type, "algorithms": algorithms}


class MovieMatcher:
    """Matches game movies with GDA movies, as the module describes; its results have the shape of the image matching's,
    as movieMatch."""

    def __init__(self, threshold: float, cache: CompareCache, hashes: FileHashes, map_function: Callable = map,
                 progress: Progress | None = None):
        self.threshold = threshold
        self.cache = cache
        self.hashes = hashes
        self.map = map_function
        self.progress = progress or (lambda _phase, _done, _total: None)
        self.seconds: Counter[str] = Counter()
        self.counts: Counter[str] = Counter()
        self.fingerprints: dict[str, dict] = {}
        self._lock = threading.Lock()

    def run(self, queries: list[Query], targets: list[Target]) -> dict[Path, dict]:
        """Each query's movieMatch, and the evaluation of each of its same-named GDA files ("named")."""
        by_path = {target.path: target for target in targets}
        results: dict[Path, dict] = {}
        searching = []
        for query in queries:
            if query.identical is not None:
                evaluation = {"probability": 100.0, "matchType": "exact_file", "algorithms": {"sha256": {"equal": True}}, "stoppedBy": "sha256"}
                results[query.path] = {"movieMatch": {"probability": 100.0, "matchType": "exact_file", "candidates": 1,
                                                      "matches": [self._entry(by_path[query.identical], ["name"], True, evaluation)]},
                                       "named": {query.identical: evaluation}}
            else:
                searching.append(query)
        self.counts.update(movies=len(queries), exact=len(results), searched=len(searching))
        if not searching:
            return results
        trees = {tree for query in searching for tree in query.trees}
        targets = [target for target in targets if target.tree in trees]
        self.counts["gdaMovies"] = len(targets)
        digest = {path: self.hashes(path) for path in dict.fromkeys([query.path for query in searching] + [target.path for target in targets])}
        self._prepare(digest)
        for done, query in enumerate(searching, 1):
            results[query.path] = self._verify(query, targets, digest)
            self.progress("movieMatches", done, len(searching))
        self.counts["possibleMatches"] = sum(len(results[query.path]["movieMatch"]["matches"]) for query in searching)
        return results

    def report(self) -> dict:
        """The settings, algorithms, counts and times of the run, as the report's movieCompare."""
        return {
            "version": VERSION, "settings": {"matchThreshold": self.threshold, "frames": FRAMES, "size": SIGNATURE_SIZE, "minOverlap": MIN_OVERLAP},
            "algorithms": {"sha256": {}, "pixels": {}, "alignment": {},
                           **{name: {"calibration": {"midpoint": midpoint, "scale": scale}, "weight": WEIGHTS[name]}
                              for name, (midpoint, scale) in CALIBRATION.items()}},
            "counts": dict(self.counts),
            "seconds": {name: round(value, 3) for name, value in sorted(self.seconds.items())},
        }

    @staticmethod
    def _entry(target: Target, found_by: list[str], same_name: bool, evaluation: dict) -> dict:
        return {"tree": target.tree, "path": target.path.relative_to(target.root).as_posix(), "absolutePath": str(target.path),
                "sameName": same_name, "foundBy": found_by, **evaluation}

    def _prepare(self, digest: dict[Path, str]) -> None:
        """The fingerprint of every movie, from the cache or decoded on the threads of the map function."""
        files: dict[str, Path] = {}
        for path, value in digest.items():
            files.setdefault(value, path)
        self.fingerprints = self.cache.movies(list(files), VERSION)
        missing = [value for value in files if value not in self.fingerprints]
        started = time.perf_counter()
        self.progress("movies", 0, len(missing))
        made: dict[str, dict] = {}
        for done, (value, fingerprint) in enumerate(zip(missing, self.map(lambda item: movie_fingerprint(files[item]), missing)), 1):
            made[value] = fingerprint
            self.progress("movies", done, len(missing))
        self.seconds["decoding"] += time.perf_counter() - started
        self.fingerprints.update(made)
        # A movie that cannot be read now may be readable later, with another OpenCV.
        self.cache.store_movies({value: fingerprint for value, fingerprint in made.items() if "error" not in fingerprint}, VERSION)

    def _verify(self, query: Query, targets: list[Target], digest: dict[Path, str]) -> dict:
        mine = digest[query.path]
        named = set(query.named)
        evaluated = []
        started = time.perf_counter()
        for target in targets:
            theirs = digest[target.path]
            if theirs == mine:
                evaluation = {"probability": 100.0, "matchType": "exact_file", "algorithms": {"sha256": {"equal": True}}, "stoppedBy": "sha256"}
            else:
                evaluation = compare_fingerprints(self.fingerprints[mine], self.fingerprints[theirs])
            same_name = target.path in named
            evaluated.append(self._entry(target, ["name"] if same_name else ["sha256"] if theirs == mine else ["frames"], same_name, evaluation))
        self.seconds["verification"] += time.perf_counter() - started
        known = [entry for entry in evaluated if entry["probability"] is not None]
        best = max(known, key=lambda entry: entry["probability"], default=None)
        matches = sorted((entry for entry in known if entry["probability"] >= self.threshold),
                         key=lambda entry: (-entry["probability"], not entry["sameName"], entry["absolutePath"]))
        movie_match: dict[str, Any] = {
            "probability": best["probability"] if best else None if evaluated else 0.0,
            "matchType": best["matchType"] if best else "uncertain" if evaluated else "different",
            "candidates": len(evaluated), "matches": matches,
        }
        if error := self.fingerprints[mine].get("error"):
            movie_match["error"] = error
        return {"movieMatch": movie_match,
                "named": {Path(entry["absolutePath"]): {key: entry[key] for key in EVALUATION_KEYS if key in entry}
                          for entry in evaluated if entry["sameName"]}}
