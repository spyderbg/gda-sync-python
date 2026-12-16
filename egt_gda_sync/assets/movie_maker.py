"""Make a movie from an image sequence, as the games' movies were made from their sequences by hand (Burning Crown's
m/coin_animations/Big_Win23-rgba.mov from art/1920x1080/coin_animations/Big_Win/Big_Win_{01-75}.dds).

FFmpeg encodes the frames, piped to it as raw pixels, in yuv420p with the selected encoder (ENCODERS): H.264 or H.265
in a QuickTime or MP4 file at a CRF, MPEG-2 in an MPEG program stream (.mpg) or MPEG-4 Part 2 in a QuickTime, MP4 or AVI
file at a q:v quantizer. The frame rate defaults to 1000 / frameTime; MPEG-2 stores only some rates, so it is encoded at
the nearest of them (mpeg2_rate), its frames kept. The packed formats put grayscale alpha below (valpha), above
(valpha-top), to the right (halpha), or to the left (halpha-left) of the premultiplied picture, or turned a quarter
clockwise and scaled to a width and the picture's height to its right (halpha-rotated-<width>). Opaque shows the picture
over black. A size other than the frames' scales the picture and its mask, each with Lanczos, the picture premultiplied
so its edges do not darken.
yuv420p needs an even width and height: an odd one gets a transparent column or row on its right or bottom.

Browsers play only some codecs: a movie of another plays in the app from an H.264 copy (browser_copy).
"""

from __future__ import annotations

import hashlib
import math
import os
import re
import shutil
import subprocess
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from fractions import Fraction
from itertools import chain
from pathlib import Path
from typing import cast

import numpy as np
from PIL import Image

from egt_gda_sync.assets.movies import (PACKED_ALPHA_LAYOUTS, PACKED_ALPHA_PATTERN, ROTATED_ALPHA_PREFIX, PackedAlphaFormat,
                                        describe_movie, is_packed_alpha, movie_images, packed_planes, plays_in_browser,
                                        rotated_mask_width)
from egt_gda_sync.images.image_compare import decode_image

# A movie's format: a packed alpha layout or opaque.
MovieFormat = str
MOVIE_FORMAT_PATTERN = PACKED_ALPHA_PATTERN.replace(")$", "|opaque)$")
# The layouts whose mask is as large as the picture, then the rotated one and opaque, as the dialog lists them.
HALF_FORMATS = tuple(PACKED_ALPHA_LAYOUTS)
MAX_GOP_SIZE = 2_147_483_647


@dataclass(frozen=True)
class Encoder:
    """An FFmpeg encoder that the movie maker offers: its name, the file extensions it writes with their FFmpeg muxers
    (the first the default), its quality option with its range and default (lower is better), its default keyframe
    interval, its other options, and the OpenCV codec names of the movies it makes."""
    name: str
    codec: str
    containers: dict[str, str]
    quality: str
    min_quality: int
    max_quality: int
    default_quality: int
    gop_size: int
    options: tuple[str, ...]
    codecs: frozenset[str]

    @property
    def extension(self) -> str:
        return next(iter(self.containers))


# The encoders, the first the default. MPEG-2 has no B-frames and is capped at 16 Mbit/s, as the games' MPEG movies are;
# -force_fps keeps FFmpeg from moving its frame rate to a standard one, repeating or dropping frames, so the frames are
# given at a rate it stores (mpeg2_rate).
ENCODERS = {
    "h264": Encoder("H.264", "libx264", {".mov": "mov", ".mp4": "mp4"}, "-crf", 0, 51, 23, 250, ("-preset", "medium"),
                    frozenset({"h264", "avc1", "avc3", "x264"})),
    "hevc": Encoder("H.265 / HEVC", "libx265", {".mov": "mov", ".mp4": "mp4"}, "-crf", 0, 51, 28, 250,
                    ("-preset", "medium", "-tag:v", "hvc1", "-x265-params", "log-level=error"),
                    frozenset({"hevc", "hvc1", "hev1", "h265", "x265"})),
    "mpeg2": Encoder("MPEG-2", "mpeg2video", {".mpg": "mpeg"}, "-q:v", 1, 31, 2, 25,
                     ("-bf", "0", "-maxrate", "16M", "-bufsize", "8M", "-force_fps"), frozenset({"mpg2", "mpg1", "mpeg", "mp2v"})),
    "mpeg4": Encoder("MPEG-4 Part 2", "mpeg4", {".mp4": "mp4", ".mov": "mov", ".avi": "avi"}, "-q:v", 1, 31, 2, 250, (),
                     frozenset({"fmp4", "mp4v", "xvid", "divx", "dx50"})),
}
DEFAULT_ENCODER = "h264"
ENCODER_PATTERN = "^(" + "|".join(ENCODERS) + ")$"
# Every extension that an encoder writes.
MOVIE_CONTAINERS = tuple(dict.fromkeys(extension for encoder in ENCODERS.values() for extension in encoder.containers))
# The muxers that can put the index first, so a browser plays a movie before it has loaded.
FASTSTART = frozenset({"mov", "mp4"})
# The frame rates that MPEG-2 stores: one of eight, times (n + 1) / (d + 1) for n up to 3 and d up to 31.
MPEG2_BASE_RATES = (Fraction(24000, 1001), Fraction(24), Fraction(25), Fraction(30000, 1001), Fraction(30), Fraction(50),
                    Fraction(60000, 1001), Fraction(60))
MPEG2_RATES = sorted({base * (n + 1) / (d + 1) for base in MPEG2_BASE_RATES for n in range(4) for d in range(32)})
# Where the H.264 copies that browsers play are made, one at a time for each movie.
BROWSER_COPY_CRF = 12
_copy_locks: dict[str, threading.Lock] = {}
_copy_locks_guard = threading.Lock()
# The largest width or height of a movie's picture, without its packed alpha mask.
MAX_SIZE = 8192
# The frames whose alpha suggests the format, at equal steps across the sequence: decoding all of them takes a while.
ALPHA_SAMPLES = 5
# A frame with any pixel more transparent than this has alpha.
OPAQUE = 250
ENCODE_TIMEOUT = 1800
RESOLUTION = re.compile(r"\d{3,5}x\d{3,5}")

Progress = Callable[[int, int], None]
# A picture's width and height.
Size = tuple[int, int]


def ffmpeg() -> str:
    """The FFmpeg program, or ValueError when it is not installed."""
    program = shutil.which("ffmpeg")
    if not program:
        raise ValueError("FFmpeg is not installed: making a movie needs the ffmpeg program on the PATH")
    return program


def frame_image(path: Path, source: dict | None = None) -> np.ndarray:
    """A frame's RGBA pixels: its file's, or the part its source rectangle takes of an atlas."""
    image = decode_image(path)
    if source:
        x, y, w, h = (int(source[key]) for key in ("x", "y", "w", "h"))
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > image.shape[1] or y + h > image.shape[0]:
            raise ValueError(f"The source rectangle of {path.name} is outside its image")
        image = image[y:y + h, x:x + w]
    return image


def encoder_for(name: str) -> Encoder:
    if name not in ENCODERS:
        raise ValueError(f"A movie is encoded as {', '.join(ENCODERS)}, not {name}")
    return ENCODERS[name]


def encoder_of(codec: str | None, extension: str) -> str:
    """The encoder that makes movies of a codec, as OpenCV names it, and can write the extension: the first that can
    write it when none makes the codec."""
    able = [name for name, encoder in ENCODERS.items() if extension.lower() in encoder.containers]
    return next((name for name in able if (codec or "").lower() in ENCODERS[name].codecs), able[0] if able else DEFAULT_ENCODER)


def is_movie_format(value: str) -> bool:
    return value == "opaque" or is_packed_alpha(value)


def default_mask_width(width: int, height: int) -> int:
    """The width of a rotated mask for a picture of this (even) size: the mask turned a quarter keeps its aspect ratio at
    the picture's height, rounded to an even width (a 1280 × 800 picture has a 500 × 800 mask)."""
    return min(MAX_SIZE, max(2, round(height * height / width / 2) * 2))


def movie_formats(width: int, height: int) -> list[str]:
    """The formats a picture of this (even) size can be made in, the rotated one with its default mask width."""
    return [*HALF_FORMATS, f"{ROTATED_ALPHA_PREFIX}{default_mask_width(width, height)}", "opaque"]


def mpeg2_rate(rate: Fraction) -> Fraction:
    """The frame rate nearest to rate that MPEG-2 stores, at which the frames are given, each frame kept: the movie
    plays a little faster or slower than rate."""
    return min(MPEG2_RATES, key=lambda candidate: (abs(candidate - rate), candidate))


def encoded_rate(encoder: str, frame_time: int, fps: float | None) -> Fraction:
    """The frame rate a movie is encoded at: fps, else 1000 / frame_time, as MPEG-2 stores it."""
    rate = Fraction(1000, frame_time) if fps is None else Fraction(fps).limit_denominator(1_000_000)
    return mpeg2_rate(rate) if encoder == "mpeg2" else rate


def rate_argument(rate: Fraction) -> str:
    return str(rate.numerator) if rate.denominator == 1 else f"{rate.numerator}/{rate.denominator}"


def movie_path(first_frame: Path, game: Path, name: str, movie_format: str, extension: str = ".mov") -> str:
    """Where a sequence's movie goes, relative to the game folder: in the m folder, in the frames' folder without art/,
    the resolution, and a last folder named like the sequence, named like the sequence, with -rgba for packed alpha, with
    the extension. art/1920x1080/coin_animations/Big_Win/Big_Win_{01-75}.dds makes m/coin_animations/Big_Win-rgba.mov."""
    try:
        parts = list(first_frame.parent.resolve().relative_to(game.resolve()).parts)
    except ValueError:
        parts = []
    if parts and parts[0].lower() == "art":
        parts.pop(0)
    if parts and RESOLUTION.fullmatch(parts[0]):
        parts.pop(0)
    if parts and parts[-1].lower() == name.lower():
        parts.pop()
    return "/".join(["m", *parts, f"{name}{'-rgba' if is_packed_alpha(movie_format) else ''}{extension}"])


def movie_match(movie: Path, frames: int, ids: set[str], row: dict, game: Path, name: str) -> tuple[int, bool]:
    """How well an image sequence of the asset report fits a movie that may have been made from it, the best highest:
    by the movie's RSS key, the path its movie is made at, or its name (Big_Win for Big_Win23-rgba.mov), 0 for none of
    them; and whether it has as many frames."""
    sequence = row["sequence"]
    key = f"{sequence['id']}_MOVIE".upper()
    paths = {(game / movie_path(Path(sequence["frames"][0]["resourcePath"]), game, name, item)).with_suffix("") for item in ("valpha", "opaque")}

    def plain(value: str) -> str:
        return re.sub(r"[^0-9a-z]+", "", value.lower()).rstrip("0123456789")

    if sequence["id"] and any(item.upper() in (key, f"ANIM_{key}") for item in ids):
        score = 3
    elif movie.with_suffix("") in paths:
        score = 2
    else:
        score = int(bool(plain(name)) and plain(name) == plain(re.sub(r"-rgba$", "", movie.stem, flags=re.IGNORECASE)))
    return score, len(sequence["frames"]) == frames


def sampled(count: int, samples: int = ALPHA_SAMPLES) -> list[int]:
    return sorted({round(index * (count - 1) / max(1, samples - 1)) for index in range(samples)}) if count else []


def inspect_frames(frames: list[tuple[Path, dict | None]]) -> tuple[str, int, int]:
    """Suggest a format from sampled frames and return the first cropped frame's width and height."""
    if not frames:
        raise ValueError("The sequence has no frames")
    first = frame_image(*frames[0])
    height, width = first.shape[:2]
    for index in sampled(len(frames)):
        image = first if index == 0 else frame_image(*frames[index])
        if (image[..., 3] < OPAQUE).any():
            return "valpha", width, height
    return "opaque", width, height


def padded_size(width: int, height: int) -> tuple[int, int]:
    return width + width % 2, height + height % 2


def encoded_frame_size(width: int, height: int, movie_format: str) -> str:
    """FFmpeg's input size after padding and packing the alpha mask."""
    if (mask_width := rotated_mask_width(movie_format)) is not None:
        return f"{width + mask_width}x{height}"
    layout = PACKED_ALPHA_LAYOUTS.get(movie_format)
    axis = layout[0] if layout is not None else None
    columns = width * 2 if axis == 1 else width
    rows = height * 2 if axis == 0 else height
    return f"{columns}x{rows}"


def ffmpeg_arguments(size: str, rate: str, encoder: str, container: str, output: str, *, quality: int | str,
                     gop_size: int | str) -> list[list[str]]:
    """Group the arguments into lines for the command preview. The encoder passes them as flat argv. container is an
    FFmpeg muxer."""
    chosen = encoder_for(encoder)
    return [
        ["-hide_banner", "-loglevel", "error", "-nostdin", "-y"],
        ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", size],
        ["-framerate", rate, "-i", "pipe:0"],
        ["-an", "-c:v", chosen.codec, *chosen.options],
        [chosen.quality, str(quality), "-pix_fmt", "yuv420p", "-g", str(gop_size)],
        [*(["-movflags", "+faststart"] if container in FASTSTART else []), "-f", container],
        [output],
    ]


def ffmpeg_templates() -> dict[str, dict[str, list[list[str]]]]:
    """The command preview of each encoder and extension, with {size}, {rate}, {quality}, {gopSize} and {output} for the
    dialog to fill in."""
    return {name: {extension: ffmpeg_arguments("{size}", "{rate}", name, muxer, "{output}", quality="{quality}", gop_size="{gopSize}")
                   for extension, muxer in encoder.containers.items()} for name, encoder in ENCODERS.items()}


def encoder_options() -> list[dict]:
    """The encoders as the movie dialog offers them."""
    return [{"id": name, "name": encoder.name, "extensions": list(encoder.containers), "quality": encoder.quality.lstrip("-"),
             "minQuality": encoder.min_quality, "maxQuality": encoder.max_quality, "defaultQuality": encoder.default_quality,
             "gopSize": encoder.gop_size} for name, encoder in ENCODERS.items()]


def scaled(plane: np.ndarray, size: Size | None) -> np.ndarray:
    """An RGB or grayscale plane at size, resampled with Lanczos, or the plane itself when it has that size already."""
    if size is None or (plane.shape[1], plane.shape[0]) == size:
        return plane
    return np.asarray(Image.fromarray(plane).resize(size, Image.Resampling.LANCZOS))


def padded(plane: np.ndarray, width: int, height: int) -> np.ndarray:
    """A plane with black columns on its right and rows at its bottom up to width and height."""
    if plane.shape[:2] == (height, width):
        return plane
    result = np.zeros((height, width, *plane.shape[2:]), np.uint8)
    result[:plane.shape[0], :plane.shape[1]] = plane
    return result


def packed(picture: np.ndarray, mask: np.ndarray, layout: PackedAlphaFormat) -> np.ndarray:
    """An RGB picture and its grayscale mask, of one size, packed in a layout: a rotated mask is turned a quarter
    clockwise and scaled to its width and the picture's height."""
    if (mask_width := rotated_mask_width(layout)) is not None:
        mask = scaled(np.ascontiguousarray(np.rot90(mask, k=-1)), (mask_width, picture.shape[0]))
        tiles, axis = (picture, np.repeat(mask[..., None], 3, axis=2)), 1
    else:
        axis, alpha_first = PACKED_ALPHA_LAYOUTS[layout]
        mask = np.repeat(mask[..., None], 3, axis=2)
        tiles = (mask, picture) if alpha_first else (picture, mask)
    return np.concatenate(tiles, axis=axis)


def movie_frame(image: np.ndarray, movie_format: str, width: int, height: int, size: Size | None = None) -> bytes:
    """Even-sized RGB pixels with the premultiplied picture, scaled to size, and the mask in the requested layout."""
    alpha = image[..., 3:4].astype(np.uint16)
    picture = padded(scaled(((image[..., :3].astype(np.uint16) * alpha + 127) // 255).astype(np.uint8), size), width, height)
    if is_packed_alpha(movie_format):
        picture = packed(picture, padded(scaled(np.ascontiguousarray(image[..., 3]), size), width, height), movie_format)
    return np.ascontiguousarray(picture).tobytes()


def repacked(image: np.ndarray, source: PackedAlphaFormat, target: PackedAlphaFormat, size: Size | None = None) -> np.ndarray:
    """A decoded frame of a packed alpha movie, opaque RGBA, with its picture and mask each scaled to size (by default
    the picture's own) and padded to an even size, packed in the target layout."""
    picture, mask = packed_planes(image, source)
    if not picture.size:
        raise ValueError("The movie frame is too small for its packed alpha layout")
    size = size or (picture.shape[1], picture.shape[0])
    width, height = padded_size(*size)
    picture, mask = (padded(scaled(np.ascontiguousarray(plane[..., :3]), size), width, height) for plane in (picture, mask))
    result = packed(picture, np.ascontiguousarray(mask[..., 0]), target)
    return np.concatenate((result, np.full((*result.shape[:2], 1), 255, np.uint8)), axis=2)


def encode_movie(frames: list[tuple[Path, dict | None]], frame_time: int, movie_format: str, target: Path,
                 progress: Progress | None = None, *, fps: float | None = None, encoder: str = DEFAULT_ENCODER,
                 quality: int | None = None, gop_size: int | None = None, size: Size | None = None) -> dict:
    """Encode a sequence's frames, (file, source rectangle) pairs, into target, which must not exist, and return the
    movie's width, height, frames, frame rate, format and encoder. The picture is scaled to size, (width, height), when
    given. quality and gop_size default to the encoder's. The movie is written next to target first and moved there once
    complete. ValueError for frames of different sizes, a format it does not make, or a failed encoding."""
    if not is_movie_format(movie_format):
        raise ValueError(f"A movie is made as {', '.join(HALF_FORMATS)}, {ROTATED_ALPHA_PREFIX}<width> or opaque, not {movie_format}")
    if not frames:
        raise ValueError("The sequence has no frames")
    if fps is None and frame_time <= 0:
        raise ValueError("The sequence's frameTime must be positive")
    if fps is not None and (not math.isfinite(fps) or fps <= 0):
        raise ValueError("The frame rate must be a positive number")
    encoder_for(encoder)
    rate = encoded_rate(encoder, frame_time, fps)
    facts = _encode((frame_image(*frame) for frame in frames), [frame[0].name for frame in frames], movie_format, target,
                    progress, rate=rate, encoder=encoder, quality=quality, gop_size=gop_size, size=size)
    return {**facts, "fps": round(float(rate), 3), "movieFormat": movie_format, "encoder": encoder}


def reencode_movie(source: Path, movie_format: str, target: Path, progress: Progress | None = None, *,
                   fps: float | None = None, encoder: str = DEFAULT_ENCODER, quality: int | None = None,
                   gop_size: int | None = None, source_layout: PackedAlphaFormat | None = None,
                   size: Size | None = None) -> dict:
    """Encode a movie's own frames, packed in source_layout, or opaque when it is None, in movie_format: only the
    picture when it is opaque, or else the picture and mask, each scaled to size, packed in it. An opaque movie has no
    alpha to pack. size scales the picture, without its packed alpha mask."""
    encoder_for(encoder)
    if not is_movie_format(movie_format):
        raise ValueError(f"A movie is made as {', '.join(HALF_FORMATS)}, {ROTATED_ALPHA_PREFIX}<width> or opaque, not {movie_format}")
    if source_layout is None and movie_format != "opaque":
        raise ValueError("An opaque movie has no alpha to pack: make it from an image sequence with alpha instead")
    described = describe_movie(str(source))
    if "movie" not in described:
        raise ValueError(described["movieError"])
    movie = described["movie"]
    fps = movie["fps"] if fps is None else fps
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("The frame rate must be a positive number")
    rate = encoded_rate(encoder, 0, fps)
    names = [source.name] * movie["frames"]
    # A movie that keeps its layout and size is encoded as it is decoded.
    packing = source_layout is not None and movie_format != "opaque" and (movie_format != source_layout or size is not None)
    if source_layout is not None and not packing and movie_format != "opaque":
        source_layout = None
    images = movie_images(source, None if packing else source_layout)
    if packing:
        if size is not None:
            _check_size(size)
        layout, packed_size = cast(PackedAlphaFormat, source_layout), size
        images, size = (repacked(image, layout, movie_format, packed_size) for image in images), None
    facts = _encode(images, names, "opaque", target, progress, rate=rate, encoder=encoder, quality=quality,
                    gop_size=gop_size, size=size)
    return {**facts, "fps": round(float(rate), 3), "movieFormat": movie_format, "encoder": encoder}


def _check_size(size: Size) -> None:
    if len(size) != 2 or any(type(value) is not int or not 1 <= value <= MAX_SIZE for value in size):
        raise ValueError(f"The movie's width and height must be integers from 1 to {MAX_SIZE}")


def _encode(images: Iterable[np.ndarray], names: list[str], movie_format: str, target: Path, progress: Progress | None, *,
            rate: Fraction, encoder: str, quality: int | None, gop_size: int | None, size: Size | None = None) -> dict:
    """Pipe RGBA images, which are named for the errors, through FFmpeg into target, their picture scaled to size."""
    chosen = encoder_for(encoder)
    quality = chosen.default_quality if quality is None else quality
    gop_size = chosen.gop_size if gop_size is None else gop_size
    if type(quality) is not int or not chosen.min_quality <= quality <= chosen.max_quality:
        raise ValueError(f"{chosen.name}'s {chosen.quality.lstrip('-')} must be an integer from {chosen.min_quality} to {chosen.max_quality}")
    if type(gop_size) is not int or not 0 <= gop_size <= MAX_GOP_SIZE:
        raise ValueError(f"GOP size must be an integer from 0 to {MAX_GOP_SIZE}")
    if rate <= 0:
        raise ValueError("The frame rate must be a positive number")
    if size is not None:
        _check_size(size)
    if (mask_width := rotated_mask_width(movie_format)) is not None and (mask_width % 2 or mask_width > MAX_SIZE):
        raise ValueError(f"A rotated mask's width must be an even number from 2 to {MAX_SIZE}")
    container = chosen.containers.get(target.suffix.lower())
    if container is None:
        raise ValueError(f"{chosen.name} makes a {' or '.join(chosen.containers)} file")
    program = ffmpeg()
    remaining = iter(images)
    first = next(remaining)
    source = first.shape[:2]
    picture = size or (source[1], source[0])
    width, height = padded_size(*picture)
    count = 0
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.{os.getpid()}.part")
    arguments = ffmpeg_arguments(encoded_frame_size(width, height, movie_format), rate_argument(rate), encoder, container,
                                str(temporary), quality=quality, gop_size=gop_size)
    command = [program, *(argument for group in arguments for argument in group)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        try:
            for index, image in enumerate(chain([first], remaining)):
                if image.shape[:2] != source:
                    raise ValueError(f"Frame {index + 1} ({names[index]}) is {image.shape[1]}×{image.shape[0]}, "
                                     f"the first {source[1]}×{source[0]}: a movie's frames have one size")
                process.stdin.write(movie_frame(image, movie_format, width, height, size))
                count = index + 1
                if progress:
                    progress(count, len(names))
        except BrokenPipeError:
            pass
        finally:
            process.stdin.close()
        errors = process.stderr.read().decode("utf-8", "replace").strip()
        if process.wait(ENCODE_TIMEOUT) != 0:
            raise ValueError(f"FFmpeg could not encode the movie: {errors or f'exit {process.returncode}'}")
        if target.exists():
            raise ValueError(f"{target.name} exists already")
        os.replace(temporary, target)
    except BaseException:
        if process.poll() is None:
            process.kill()
            process.wait()
        temporary.unlink(missing_ok=True)
        raise
    finally:
        process.stderr.close()
    return {"width": width, "height": height, "frames": count, "padded": (width, height) != picture}


def browser_copy(source: Path, codec: str | None, folder: Path) -> Path:
    """The movie itself when browsers play its codec, as OpenCV names it, or else an H.264 copy of it in folder, made
    once for each version of the file. The copy keeps its frames, their timing and their pixels' layout, padded to an
    even size; older copies of the same movie are removed. ValueError when FFmpeg cannot make it."""
    if plays_in_browser(codec):
        return source
    info = source.stat()
    stem = hashlib.sha1(str(source.resolve()).encode("utf-8")).hexdigest()[:16]
    target = folder / f"{stem}-{info.st_mtime_ns}-{info.st_size}.mp4"
    with _copy_locks_guard:
        lock = _copy_locks.setdefault(stem, threading.Lock())
    with lock:
        if target.is_file():
            return target
        folder.mkdir(parents=True, exist_ok=True)
        for older in folder.glob(f"{stem}-*.mp4"):
            older.unlink(missing_ok=True)
        temporary = target.with_name(f".{target.name}.{os.getpid()}.part")
        command = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(source), "-map", "0:v:0",
                   "-an", "-fps_mode", "passthrough", "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264",
                   "-preset", "veryfast", "-crf", str(BROWSER_COPY_CRF), "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                   "-f", "mp4", str(temporary)]
        try:
            result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=ENCODE_TIMEOUT)
            if result.returncode != 0:
                errors = result.stderr.decode("utf-8", "replace").strip()
                raise ValueError(f"FFmpeg could not make a copy that browsers play: {errors or f'exit {result.returncode}'}")
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
    return target
