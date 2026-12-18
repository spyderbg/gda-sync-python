"""Making a movie from an image sequence at the chosen frame rate and declaring it under a new RSS key."""

import json
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from egt_gda_sync.app.errors import AppError
from egt_gda_sync.app.server import create_app
from egt_gda_sync.assets import movie_maker
from egt_gda_sync.assets.movie_maker import default_mask_width, encode_movie, encoder_of, movie_frame, movie_path
from egt_gda_sync.assets.movies import describe_movie, frame_layout, native_format, packed_alpha_layout, packed_planes
from egt_gda_sync.workspace import library as library_module
from egt_gda_sync.workspace.library import Library
from tests.conftest import session_headers

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="making a movie needs FFmpeg")


def frame(index: int, size=(6, 4)) -> bytes:
    """A BGRA PNG: a red square that moves, opaque, on a transparent background."""
    image = np.zeros((size[1], size[0], 4), np.uint8)
    image[:, index % size[0], :] = (0, 0, 255, 255)
    return cv2.imencode(".png", image)[1].tobytes()


def write_game(root: Path) -> Path:
    game = root / "resources" / "example"
    folder = game / "art" / "1920x1080" / "fx" / "Spark"
    folder.mkdir(parents=True)
    for index in range(6):
        (folder / f"Spark_{index}.png").write_bytes(frame(index))
    (game / "art" / "odd").mkdir()
    (game / "art" / "odd" / "odd_0.png").write_bytes(frame(0))
    (game / "art" / "odd" / "odd_1.png").write_bytes(frame(1, (8, 8)))
    (game / "RssImagesSeqData.json").write_text(json.dumps({"imagesSeq": [
        {"id": "ANIM_SPARK", "frameTime": 40, "loopCount": 0, "loopTo": 2, "frames": [{"path": "art/1920x1080/fx/Spark/Spark_{0-5}.png"}]},
        {"id": "ANIM_ODD", "frameTime": 40, "loopCount": 1, "frames": [{"path": "art/odd/odd_{0-1}.png"}]},
    ]}, indent=4))
    (game / "RssMoviesData.json").write_text('{\n    "movies": [\n    ]\n}\n')
    return game


@pytest.fixture
def client(tmp_path):
    game = write_game(tmp_path)
    gda = tmp_path / "gda"
    gda.mkdir()
    entry = {"id": "example", "game_name": "Example", "game_path": str(game), "gda_path": str(gda), "extensions": [".png", ".mov", ".json"]}
    config = tmp_path / "workspace.json"
    config.write_text(json.dumps({"config": {"port": 3457}, "defaultWorkspace": "example", "workspaces": [entry]}))
    library = Library(str(tmp_path / "app"), config_path=str(config))
    library.init()
    with TestClient(create_app(library, dev=True), base_url="http://127.0.0.1") as client:
        client.game = game
        client.headers.update(session_headers(client))
        client.post("/api/asset-report")
        yield client


def sequence(client, sequence_id: str) -> dict:
    return next(row for row in client.get("/api/asset-report").json()["assets"] if (row.get("sequence") or {}).get("id") == sequence_id)


def test_a_movie_goes_to_the_m_folder_named_like_its_sequence():
    game = Path("/r/game")
    frames = game / "art" / "1920x1080" / "coin_animations" / "Big_Win" / "Big_Win_01.dds"
    assert movie_path(frames, game, "Big_Win", "valpha") == "m/coin_animations/Big_Win-rgba.mov"
    assert movie_path(game / "anim" / "a_0.dds", game, "a", "opaque") == "m/anim/a.mov"
    assert movie_path(Path("/r/common/x/x_0.dds"), game, "x", "valpha") == "m/x-rgba.mov"


@pytest.mark.parametrize(("movie_format", "shape", "picture", "mask"), [
    ("valpha", (4, 4, 3), (slice(0, 2), slice(None)), (slice(2, 4), slice(None))),
    ("valpha-top", (4, 4, 3), (slice(2, 4), slice(None)), (slice(0, 2), slice(None))),
    ("halpha", (2, 8, 3), (slice(None), slice(0, 4)), (slice(None), slice(4, 8))),
    ("halpha-left", (2, 8, 3), (slice(None), slice(4, 8)), (slice(None), slice(0, 4))),
])
def test_packed_frames_store_the_premultiplied_picture_and_alpha_at_the_expected_positions(movie_format, shape, picture, mask):
    image = np.array([[[200, 100, 50, 128], [10, 20, 30, 255], [1, 2, 3, 0]]], np.uint8)
    pixels = np.frombuffer(movie_frame(image, movie_format, 4, 2), np.uint8).reshape(shape)
    assert pixels[picture].tolist() == [[[100, 50, 25], [10, 20, 30], [0, 0, 0], [0, 0, 0]], [[0, 0, 0]] * 4]
    assert pixels[mask].tolist() == [[[128] * 3, [255] * 3, [0] * 3, [0] * 3], [[0, 0, 0]] * 4]


def test_the_options_suggest_an_id_a_path_and_valpha_for_frames_with_alpha(client):
    options = client.get("/api/asset-report/movie", params={"asset": sequence(client, "ANIM_SPARK")["id"]}).json()
    assert options["id"] == "ANIM_SPARK_MOVIE" and options["path"] == "m/fx/Spark-rgba.mov"
    assert options["descriptors"] == ["RssMoviesData.json"] and options["movieFormat"] == "valpha"
    # A rotated mask keeps its aspect ratio at the picture's height: 4 × 4 / 6, rounded to an even width.
    assert options["formats"] == ["valpha", "valpha-top", "halpha", "halpha-left", "halpha-rotated-2", "opaque"]
    assert (options["frameTime"], options["fps"], options["loopCount"], options["frames"]) == (40, 25.0, 0, 6)
    assert options["loopTo"] == 2
    assert options["encoder"] == "h264" and options["maxGopSize"] == 2_147_483_647
    assert [(item["id"], item["extensions"], item["quality"], item["minQuality"], item["maxQuality"], item["defaultQuality"],
             item["gopSize"]) for item in options["encoders"]] == [
        ("h264", [".mov", ".mp4"], "crf", 0, 51, 23, 250), ("hevc", [".mov", ".mp4"], "crf", 0, 51, 28, 250),
        ("mpeg2", [".mpg"], "q:v", 1, 31, 2, 25), ("mpeg4", [".mp4", ".mov", ".avi"], "q:v", 1, 31, 2, 250)]
    assert options["ffmpeg"]["sizes"] == {
        "valpha": "6x8", "valpha-top": "6x8", "halpha": "12x4", "halpha-left": "12x4", "halpha-rotated-2": "8x4", "opaque": "6x4",
    }
    mpeg2 = [argument for group in options["ffmpeg"]["arguments"]["mpeg2"][".mpg"] for argument in group]
    assert " ".join(mpeg2[mpeg2.index("-c:v"):]) == ("-c:v mpeg2video -bf 0 -maxrate 16M -bufsize 8M -force_fps -q:v {quality} "
                                                      "-pix_fmt yuv420p -g {gopSize} -f mpeg {output}")
    avi = [argument for group in options["ffmpeg"]["arguments"]["mpeg4"][".avi"] for argument in group]
    assert "-movflags" not in avi and avi[-3:] == ["-f", "avi", "{output}"]


def test_the_command_preview_uses_padded_crop_dimensions(client):
    descriptor = client.game / "RssImagesSeqData.json"
    data = json.loads(descriptor.read_text())
    data["imagesSeq"][0]["frames"][0]["source"] = {"x": 0, "y": 1, "w": 3, "h": 3}
    descriptor.write_text(json.dumps(data))
    assert client.post("/api/asset-report").status_code == 200

    response = client.get("/api/asset-report/movie", params={"asset": sequence(client, "ANIM_SPARK")["id"]})
    assert response.status_code == 200, response.text
    sizes = response.json()["ffmpeg"]["sizes"]
    assert (sizes["opaque"], sizes["valpha"], sizes["halpha-left"]) == ("4x4", "4x8", "8x4")


def test_making_a_movie_encodes_the_frames_and_declares_it_under_a_new_id(client):
    row = sequence(client, "ANIM_SPARK")
    sequences = (client.game / "RssImagesSeqData.json").read_text()
    result = client.post("/api/asset-report/movie", json={
        "asset": row["id"], "id": "ANIM_SPARK_MOVIE", "path": "m/fx/Spark-rgba.mov", "descriptor": "RssMoviesData.json", "movieFormat": "valpha"})
    assert result.status_code == 200, result.text
    result = result.json()
    movie = client.game / "m" / "fx" / "Spark-rgba.mov"
    capture = cv2.VideoCapture(str(movie))
    assert (capture.get(cv2.CAP_PROP_FRAME_WIDTH), capture.get(cv2.CAP_PROP_FRAME_HEIGHT)) == (6, 8)
    assert capture.get(cv2.CAP_PROP_FRAME_COUNT) == 6 and round(capture.get(cv2.CAP_PROP_FPS)) == 25
    capture.release()
    assert json.loads((client.game / "RssMoviesData.json").read_text())["movies"] == [
        {"id": "ANIM_SPARK_MOVIE", "path": "m/fx/Spark-rgba.mov", "movieFormat": "valpha"}]
    # The sequence stays, for the views that still name it.
    assert (client.game / "RssImagesSeqData.json").read_text() == sequences
    declared = next(item for item in client.get("/api/asset-report").json()["assets"] if item["id"] == result["asset"])
    assert declared["type"] == "movie" and declared["category"] == "available" and declared["requiredBy"][0]["id"] == "ANIM_SPARK_MOVIE"
    assert result["movie"] == {"width": 6, "height": 4, "frames": 6, "fps": 25.0, "movieFormat": "valpha", "encoder": "h264", "padded": False}
    legacy_preview = client.get("/api/rss-sync/movie-frame", params={"file": str(movie), "stacked": "true"})
    assert legacy_preview.status_code == 200 and legacy_preview.headers["content-type"] == "image/png"
    assert result["library"]["activity"][0]["message"] == "Made movie ANIM_SPARK_MOVIE (m/fx/Spark-rgba.mov) from ANIM_SPARK, declared in RssMoviesData.json"
    manifest = json.loads(next(Path(result["library"]["backupPath"]).glob("*.json")).read_text())
    assert {item["path"]: item["change"] for item in manifest["files"]} == {
        "example/RssMoviesData.json": "replaced", "example/m/fx/Spark-rgba.mov": "created"}

    again = {"asset": row["id"], "id": "ANIM_SPARK_MOVIE", "path": "m/fx/other.mov", "descriptor": "RssMoviesData.json", "movieFormat": "valpha"}
    assert client.post("/api/asset-report/movie", json=again).status_code == 409
    taken = {**again, "id": "ANIM_SPARK", "path": "m/fx/other.mov"}
    assert client.post("/api/asset-report/movie", json=taken).json()["error"] == "ANIM_SPARK is the id of another resource of the game with the same resolution and language"
    existing = {**again, "id": "ANIM_SPARK_2", "path": "m/fx/Spark-rgba.mov"}
    assert client.post("/api/asset-report/movie", json=existing).json()["error"] == "m/fx/Spark-rgba.mov exists already"
    outside = {**again, "id": "ANIM_SPARK_2", "path": "../elsewhere.mov"}
    assert client.post("/api/asset-report/movie", json=outside).status_code == 400



def test_overwriting_replaces_an_existing_file_and_undoing_restores_it(client):
    row = sequence(client, "ANIM_SPARK")
    movie = client.game / "m" / "fx" / "Spark-rgba.mov"
    movie.parent.mkdir(parents=True)
    movie.write_bytes(b"old movie")
    descriptor = client.game / "RssMoviesData.json"
    originals = {movie: movie.read_bytes(), descriptor: descriptor.read_bytes()}
    body = {"asset": row["id"], "id": "ANIM_SPARK_MOVIE", "path": "m/fx/Spark-rgba.mov", "descriptor": "RssMoviesData.json", "movieFormat": "valpha"}
    refused = client.post("/api/asset-report/movie", json=body)
    assert refused.status_code == 409 and refused.json()["error"] == "m/fx/Spark-rgba.mov exists already"
    assert movie.read_bytes() == b"old movie"

    result = client.post("/api/asset-report/movie", json={**body, "overwrite": True})
    assert result.status_code == 200, result.text
    capture = cv2.VideoCapture(str(movie))
    assert capture.get(cv2.CAP_PROP_FRAME_COUNT) == 6
    capture.release()
    assert not list(movie.parent.glob(".egt-gda-sync-*"))
    assert json.loads(descriptor.read_text())["movies"] == [{"id": "ANIM_SPARK_MOVIE", "path": "m/fx/Spark-rgba.mov", "movieFormat": "valpha"}]
    assert result.json()["library"]["activity"][0]["message"] == (
        "Made movie ANIM_SPARK_MOVIE (m/fx/Spark-rgba.mov, replacing the existing file) from ANIM_SPARK, declared in RssMoviesData.json")
    operation = next(Path(result.json()["library"]["backupPath"]).glob("*.json"))
    assert {item["path"]: item["change"] for item in json.loads(operation.read_text())["files"]} == {
        "example/RssMoviesData.json": "replaced", "example/m/fx/Spark-rgba.mov": "replaced"}
    restore = client.post("/api/backups/restore", json={"id": operation.stem})
    assert restore.status_code == 200, restore.text
    assert all(path.read_bytes() == data for path, data in originals.items())


def test_a_movie_can_be_made_without_an_rss_key(client):
    row = sequence(client, "ANIM_SPARK")
    descriptor = client.game / "RssMoviesData.json"
    original = descriptor.read_bytes()
    # The id and descriptor are not used, so neither is checked.
    body = {"asset": row["id"], "id": "", "path": "m/fx/Spark-rgba.mov", "descriptor": "", "movieFormat": "valpha", "declare": False}
    result = client.post("/api/asset-report/movie", json=body)
    assert result.status_code == 200, result.text
    result = result.json()
    movie = client.game / "m" / "fx" / "Spark-rgba.mov"
    assert movie.is_file() and descriptor.read_bytes() == original
    assert result["descriptor"] is None and result["entries"] == [] and result["asset"]
    assert result["library"]["activity"][0]["message"] == "Made movie m/fx/Spark-rgba.mov from ANIM_SPARK"
    operation = next(Path(result["library"]["backupPath"]).glob("*.json"))
    assert {item["path"]: item["change"] for item in json.loads(operation.read_text())["files"]} == {"example/m/fx/Spark-rgba.mov": "created"}
    restore = client.post("/api/backups/restore", json={"id": operation.stem})
    assert restore.status_code == 200, restore.text
    assert not movie.exists() and descriptor.read_bytes() == original


def test_overwriting_gives_the_entries_naming_the_file_its_format(client):
    row = sequence(client, "ANIM_SPARK")
    movie = client.game / "m" / "fx" / "Spark-rgba.mov"
    movie.parent.mkdir(parents=True)
    movie.write_bytes(b"old opaque movie")
    primary = client.game / "RssMoviesData.json"
    primary.write_text('{\n    "movies": [\n        {\n            "id": "SPARK",\n            "path": "m/fx/Spark-rgba.mov",\n'
                       '            "language": "en-GB"\n        },\n        {\n            "id": "OTHER",\n            "path": "other.mov"\n        }\n    ]\n}\n')
    secondary = client.game / "RssData.json"
    secondary.write_bytes(b"\xef\xbb\xbf" + b'{\r\n "movies": [\r\n  {"id": "SPARK_IT", "path": "m/fx/Spark-rgba.mov", "movieFormat": "halpha"}\r\n ]\r\n}\r\n')
    originals = {path: path.read_bytes() for path in (movie, primary, secondary)}
    body = {"asset": row["id"], "id": "", "path": "m/fx/Spark-rgba.mov", "descriptor": "", "movieFormat": "valpha",
            "declare": False, "overwrite": True}
    result = client.post("/api/asset-report/movie", json=body)
    assert result.status_code == 200, result.text
    result = result.json()
    assert result["updated"] == 2
    assert primary.read_text() == ('{\n    "movies": [\n        {\n            "id": "SPARK",\n            "path": "m/fx/Spark-rgba.mov",\n'
                                   '            "movieFormat": "valpha",\n            "language": "en-GB"\n        },\n'
                                   '        {\n            "id": "OTHER",\n            "path": "other.mov"\n        }\n    ]\n}\n')
    assert secondary.read_bytes() == originals[secondary].replace(b'"halpha"', b'"valpha"')
    assert result["library"]["activity"][0]["message"] == (
        "Made movie m/fx/Spark-rgba.mov from ANIM_SPARK, replacing the existing file, and set 2 entries naming it to valpha")
    operation = next(Path(result["library"]["backupPath"]).glob("*.json"))
    assert {item["path"]: item["change"] for item in json.loads(operation.read_text())["files"]} == {
        "example/RssMoviesData.json": "replaced", "example/RssData.json": "replaced", "example/m/fx/Spark-rgba.mov": "replaced"}
    restore = client.post("/api/backups/restore", json={"id": operation.stem})
    assert restore.status_code == 200, restore.text
    assert all(path.read_bytes() == data for path, data in originals.items())


def test_overwriting_with_an_opaque_movie_removes_the_format_and_declares_the_new_key_once(client):
    row = sequence(client, "ANIM_SPARK")
    movie = client.game / "m" / "fx" / "Spark.mov"
    movie.parent.mkdir(parents=True)
    movie.write_bytes(b"old packed movie")
    primary = client.game / "RssMoviesData.json"
    primary.write_text('{"movies": [{"id": "SPARK", "movieFormat": "valpha", "path": "m/fx/Spark.mov"}]}\n')
    body = {"asset": row["id"], "id": "SPARK_NEW", "path": "m/fx/Spark.mov", "descriptor": "RssMoviesData.json",
            "movieFormat": "opaque", "overwrite": True}
    result = client.post("/api/asset-report/movie", json=body)
    assert result.status_code == 200, result.text
    assert result.json()["updated"] == 1
    assert json.loads(primary.read_text())["movies"] == [{"id": "SPARK", "path": "m/fx/Spark.mov"},
                                                          {"id": "SPARK_NEW", "path": "m/fx/Spark.mov"}]


def test_overwriting_does_not_replace_a_folder(client):
    row = sequence(client, "ANIM_SPARK")
    (client.game / "m" / "fx" / "Spark-rgba.mov").mkdir(parents=True)
    body = {"asset": row["id"], "id": "ANIM_SPARK_MOVIE", "path": "m/fx/Spark-rgba.mov", "descriptor": "RssMoviesData.json",
            "movieFormat": "valpha", "overwrite": True}
    assert client.post("/api/asset-report/movie", json=body).status_code == 409


@pytest.mark.parametrize(("movie_format", "encoded_size"), [
    ("valpha-top", (6, 8)),
    ("halpha", (12, 4)),
    ("halpha-left", (12, 4)),
])
def test_a_custom_fractional_rate_and_packed_layout_reach_the_file_and_preview(client, movie_format, encoded_size):
    relative = f"m/fx/Spark-{movie_format}.mov"
    response = client.post("/api/asset-report/movie", json={
        "asset": sequence(client, "ANIM_SPARK")["id"], "id": "ANIM_SPARK_MOVIE", "path": relative,
        "descriptor": "RssMoviesData.json", "movieFormat": movie_format, "fps": 29.97,
    })
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["entry"]["movieFormat"] == movie_format
    assert result["movie"]["fps"] == 29.97 and result["movie"]["frames"] == 6
    movie = client.game / relative
    capture = cv2.VideoCapture(str(movie))
    try:
        assert (capture.get(cv2.CAP_PROP_FRAME_WIDTH), capture.get(cv2.CAP_PROP_FRAME_HEIGHT)) == encoded_size
        assert capture.get(cv2.CAP_PROP_FPS) == pytest.approx(29.97)
        assert capture.get(cv2.CAP_PROP_FRAME_COUNT) == 6
    finally:
        capture.release()
    preview = client.get("/api/rss-sync/movie-frame", params={"file": str(movie), "alphaFormat": movie_format})
    assert preview.status_code == 200 and preview.headers["content-type"] == "image/png"
    pixels = cv2.imdecode(np.frombuffer(preview.content, np.uint8), cv2.IMREAD_UNCHANGED)
    assert pixels.shape == (4, 6, 4)
    assert pixels[:, 3, 3].min() > 200 and pixels[:, 0, 3].max() < 50


@pytest.mark.parametrize(("encoder", "path", "quality", "gop_size", "expected"), [
    (None, "m/spark.mov", None, None, ("-crf", "23", "250")), ("h264", "m/spark.mp4", 0, 0, ("-crf", "0", "0")),
    # libx265 refuses a picture smaller than 8 pixels: the HEVC movie is scaled up.
    ("h264", "m/spark.mov", 51, 2_147_483_647, ("-crf", "51", "2147483647")), ("hevc", "m/spark.mov", 18, 3, ("-crf", "18", "3")),
    ("mpeg2", "m/spark.mpg", None, None, ("-q:v", "2", "25")), ("mpeg4", "m/spark.avi", 31, 1, ("-q:v", "31", "1")),
])
def test_the_selected_encoder_quality_and_gop_size_reach_ffmpeg(client, monkeypatch, encoder, path, quality, gop_size, expected):
    actual = movie_maker.ffmpeg_arguments
    command = []

    def record(*args, **kwargs):
        groups = actual(*args, **kwargs)
        command.extend(argument for group in groups for argument in group)
        return groups

    monkeypatch.setattr(movie_maker, "ffmpeg_arguments", record)
    request = {
        "asset": sequence(client, "ANIM_SPARK")["id"], "id": "ANIM_SPARK_MOVIE", "path": path,
        "descriptor": "RssMoviesData.json", "movieFormat": "opaque",
    }
    for field, value in (("encoder", encoder), ("quality", quality), ("gopSize", gop_size)):
        if value is not None:
            request[field] = value
    if encoder == "hevc":
        request.update(width=24, height=16)
    response = client.post("/api/asset-report/movie", json=request)
    assert response.status_code == 200, response.text
    option, value, gop = expected
    assert command[command.index(option) + 1] == value and command[command.index("-g") + 1] == gop
    assert response.json()["movie"]["encoder"] == (encoder or "h264")
    assert (client.game / path).is_file()


@pytest.mark.parametrize(("field", "value"), [
    ("quality", -1), ("quality", 64), ("quality", 18.5), ("quality", "18"), ("quality", True),
    ("encoder", "vp9"), ("encoder", 2), ("movieFormat", "halpha-rotated-0"), ("movieFormat", "halpha-rotated"),
    ("gopSize", -1), ("gopSize", 2_147_483_648), ("gopSize", 18.5), ("gopSize", "18"), ("gopSize", True),
])
def test_invalid_encoder_parameters_are_rejected_before_creating_a_movie(client, field, value):
    response = client.post("/api/asset-report/movie", json={
        "asset": sequence(client, "ANIM_SPARK")["id"], "id": "ANIM_SPARK_MOVIE", "path": "m/spark.mov",
        "descriptor": "RssMoviesData.json", "movieFormat": "valpha", field: value,
    })
    assert response.status_code == 400 and response.json()["error"].startswith(f"body/{field}:"), response.text
    assert not (client.game / "m").exists()


@pytest.mark.parametrize(("change", "message"), [
    ({"quality": 52}, "H.264's crf must be an integer from 0 to 51"),
    ({"encoder": "mpeg2", "path": "m/spark.mpg", "quality": 0}, "MPEG-2's q:v must be an integer from 1 to 31"),
    ({"encoder": "mpeg2"}, "The movie's path is a .mpg file in the game folder, which MPEG-2 makes"),
    ({"path": "m/spark.mpg"}, "The movie's path is a .mov or .mp4 file in the game folder, which H.264 makes"),
    ({"movieFormat": "halpha-rotated-3"}, "A rotated mask's width must be an even number from 2 to 8192"),
])
def test_a_quality_path_or_mask_the_encoder_cannot_use_makes_no_movie(client, change, message):
    before = (client.game / "RssMoviesData.json").read_text()
    response = client.post("/api/asset-report/movie", json={
        "asset": sequence(client, "ANIM_SPARK")["id"], "id": "ANIM_SPARK_MOVIE", "path": "m/spark.mov",
        "descriptor": "RssMoviesData.json", "movieFormat": "valpha", **change,
    })
    assert response.status_code == 400 and message in response.json()["error"], response.text
    assert not (client.game / "m").exists() and (client.game / "RssMoviesData.json").read_text() == before


@pytest.mark.parametrize("fps", [0, -12, "29.97", True])
def test_an_invalid_frame_rate_is_rejected_before_creating_a_movie(client, fps):
    response = client.post("/api/asset-report/movie", json={
        "asset": sequence(client, "ANIM_SPARK")["id"], "id": "ANIM_SPARK_MOVIE", "path": "m/spark.mov",
        "descriptor": "RssMoviesData.json", "movieFormat": "valpha", "fps": fps,
    })
    assert response.status_code == 400 and response.json()["error"].startswith("body/fps:"), response.text
    assert not (client.game / "m").exists()


def test_frames_of_different_sizes_make_no_movie_and_leave_no_folder(client):
    before = (client.game / "RssMoviesData.json").read_text()
    response = client.post("/api/asset-report/movie", json={
        "asset": sequence(client, "ANIM_ODD")["id"], "id": "ANIM_ODD_MOVIE", "path": "m/odd/odd.mov", "descriptor": "RssMoviesData.json",
        "movieFormat": "opaque"})
    assert response.status_code == 400 and "a movie's frames have one size" in response.json()["error"]
    assert not (client.game / "m").exists() and (client.game / "RssMoviesData.json").read_text() == before


def test_an_odd_size_is_padded_with_transparent_pixels(tmp_path):
    path = tmp_path / "f.png"
    path.write_bytes(cv2.imencode(".png", np.full((3, 5, 4), 255, np.uint8))[1].tobytes())
    facts = encode_movie([(path, None), (path, None)], 100, "opaque", tmp_path / "out.mp4")
    assert facts == {"width": 6, "height": 4, "frames": 2, "fps": 10.0, "movieFormat": "opaque", "encoder": "h264", "padded": True}
    # The partial file was moved into place.
    assert {item.name for item in tmp_path.iterdir()} == {"f.png", "out.mp4"}



def movie_size(path: Path) -> tuple[int, int]:
    capture = cv2.VideoCapture(str(path))
    try:
        return int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    finally:
        capture.release()


@pytest.mark.parametrize(("movie_format", "encoded"), [("valpha", (12, 16)), ("halpha-left", (24, 8)), ("opaque", (12, 8))])
def test_a_movie_can_be_scaled_to_another_size(client, movie_format, encoded):
    spark = sequence(client, "ANIM_SPARK")["id"]
    options = client.get("/api/asset-report/movie", params={"asset": spark}).json()
    assert (options["width"], options["height"], options["maxSize"]) == (6, 4, 8192)
    response = client.post("/api/asset-report/movie", json={
        "asset": spark, "id": "ANIM_SPARK_MOVIE", "path": "m/spark.mov", "descriptor": "RssMoviesData.json",
        "movieFormat": movie_format, "width": 12, "height": 8})
    assert response.status_code == 200, response.text
    assert response.json()["movie"]["width"] == 12 and response.json()["movie"]["height"] == 8
    assert movie_size(client.game / "m/spark.mov") == encoded


def test_an_odd_scaled_size_is_padded(tmp_path):
    path = tmp_path / "f.png"
    path.write_bytes(cv2.imencode(".png", np.full((4, 6, 4), 255, np.uint8))[1].tobytes())
    facts = encode_movie([(path, None)], 100, "valpha", tmp_path / "out.mov", size=(3, 5))
    assert (facts["width"], facts["height"], facts["padded"]) == (4, 6, True)
    assert movie_size(tmp_path / "out.mov") == (4, 12)


def test_scaling_keeps_the_mask_and_premultiplied_picture_apart():
    image = np.zeros((4, 4, 4), np.uint8)
    image[:, :2] = (255, 0, 0, 255)
    pixels = np.frombuffer(movie_frame(image, "valpha", 8, 8, (8, 8)), np.uint8).reshape(16, 8, 3)
    picture, mask = pixels[:8], pixels[8:]
    # The picture stays premultiplied, no brighter than its mask, and takes no color from the transparent pixels.
    assert picture[:, 1:3, 0].min() >= 250 and mask[:, 1:3].min() >= 250 and picture[..., 1:].max() == 0
    assert (picture[..., 0].astype(int) - mask[..., 0]).max() <= 1 and mask[:, 5:7].max() == 0


@pytest.mark.parametrize("size", [{"width": 12}, {"height": 8}, {"width": 0, "height": 8}, {"width": 12, "height": 8193},
                                  {"width": 12.5, "height": 8}])
def test_an_invalid_size_is_rejected_before_creating_a_movie(client, size):
    response = client.post("/api/asset-report/movie", json={
        "asset": sequence(client, "ANIM_SPARK")["id"], "id": "ANIM_SPARK_MOVIE", "path": "m/spark.mov",
        "descriptor": "RssMoviesData.json", "movieFormat": "valpha", **size})
    assert response.status_code == 400, response.text
    assert not (client.game / "m").exists()

def made_movie(client, movie_format="valpha") -> tuple[str, Path]:
    response = client.post("/api/asset-report/movie", json={
        "asset": sequence(client, "ANIM_SPARK")["id"], "id": "ANIM_SPARK_MOVIE", "path": "m/fx/Spark-rgba.mov",
        "descriptor": "RssMoviesData.json", "movieFormat": movie_format})
    assert response.status_code == 200, response.text
    return response.json()["asset"], client.game / "m" / "fx" / "Spark-rgba.mov"


@pytest.mark.parametrize("own_frames", [False, True])
def test_recreating_a_movie_replaces_only_its_file(client, own_frames):
    asset, movie = made_movie(client)
    before, descriptor = movie.read_bytes(), (client.game / "RssMoviesData.json").read_bytes()
    spark = sequence(client, "ANIM_SPARK")["id"]
    options = client.get("/api/asset-report/movie-file", params={"asset": asset}).json()
    assert options["source"] == spark and options["sources"][0]["asset"] == spark
    assert options["formats"] == ["valpha", "valpha-top", "halpha", "halpha-left", "halpha-rotated-2", "opaque"]
    assert options["fps"] == 25 and options["ffmpeg"]["sizes"]["valpha"] == "6x8" and options["path"] == "m/fx/Spark-rgba.mov"
    assert options["declared"] is True and options["encoder"] == "h264" and len(options["encoders"]) == 4
    source = asset if own_frames else spark
    options = client.get("/api/asset-report/movie-file", params={"asset": asset, "source": source}).json()
    assert options["ffmpeg"]["sizes"]["valpha"] == "6x8"

    body = {"asset": asset, "source": source, "movieFormat": "valpha", "fps": 12.5, "quality": 5}
    response = client.post("/api/asset-report/movie-file", json=body)
    assert response.status_code == 200, response.text
    result = response.json()
    assert movie.read_bytes() != before and (client.game / "RssMoviesData.json").read_bytes() == descriptor
    capture = cv2.VideoCapture(str(movie))
    assert (capture.get(cv2.CAP_PROP_FRAME_WIDTH), capture.get(cv2.CAP_PROP_FRAME_HEIGHT)) == (6, 8)
    assert capture.get(cv2.CAP_PROP_FRAME_COUNT) == 6 and capture.get(cv2.CAP_PROP_FPS) == 12.5
    capture.release()
    assert {item.name for item in movie.parent.iterdir()} == {movie.name}
    assert result["movie"]["frames"] == 6 and result["movie"]["movieFormat"] == "valpha"
    row = next(item for item in client.get("/api/asset-report").json()["assets"] if item["id"] == asset)
    assert row["movie"]["fps"] == 12.5 and row["requiredBy"][0]["id"] == "ANIM_SPARK_MOVIE"
    backup = Path(result["library"]["backupPath"])
    saved = [path for path in backup.rglob("Spark-rgba.mov") if path.read_bytes() == before]
    assert len(saved) == 1
    manifests = [json.loads(path.read_text()) for path in backup.glob("*.json")]
    assert [{"path": "example/m/fx/Spark-rgba.mov", "change": "replaced"}] in [item["files"] for item in manifests]



@pytest.mark.parametrize(("own_frames", "movie_format", "encoded"), [
    # A 3 × 3 picture is padded to 4 × 4, with its mask below it for valpha.
    (False, "valpha", (4, 8)), (True, "valpha", (4, 8)), (True, "opaque", (4, 4)),
])
def test_recreating_can_scale_the_picture(client, own_frames, movie_format, encoded):
    asset, movie = made_movie(client)
    source = asset if own_frames else sequence(client, "ANIM_SPARK")["id"]
    options = client.get("/api/asset-report/movie-file", params={"asset": asset, "source": source}).json()
    assert (options["width"], options["height"]) == (6, 4)
    response = client.post("/api/asset-report/movie-file", json={
        "asset": asset, "source": source, "movieFormat": movie_format, "fps": 25, "width": 3, "height": 3})
    assert response.status_code == 200, response.text
    assert movie_size(movie) == encoded

def test_an_opaque_movie_cannot_pack_its_own_frames_nor_use_frames_that_do_not_fit(client):
    asset, movie = made_movie(client, "opaque")
    before = movie.read_bytes()
    spark = sequence(client, "ANIM_SPARK")["id"]
    options = client.get("/api/asset-report/movie-file", params={"asset": asset, "source": asset}).json()
    assert options["formats"] == ["opaque"]
    body = {"asset": asset, "source": asset, "movieFormat": "halpha", "fps": 25}
    assert "has no alpha to pack" in client.post("/api/asset-report/movie-file", json=body).json()["error"]
    odd = {**body, "source": sequence(client, "ANIM_ODD")["id"], "movieFormat": "valpha"}
    assert "one size" in client.post("/api/asset-report/movie-file", json=odd).json()["error"]
    assert client.post("/api/asset-report/movie-file", json={**body, "asset": spark}).status_code == 400
    assert movie.read_bytes() == before and {item.name for item in movie.parent.iterdir()} == {movie.name}


@pytest.mark.parametrize(("movie_format", "own_frames"), [
    ("valpha", False), ("valpha", True), ("valpha-top", True), ("halpha", True), ("halpha-left", True),
])
def test_recreating_can_remove_alpha_and_restore_the_original_movie_and_descriptors(client, movie_format, own_frames):
    asset, movie = made_movie(client, movie_format)
    relative = movie.relative_to(client.game).as_posix()
    primary = client.game / "RssMoviesData.json"
    secondary = client.game / "RssData.json"
    secondary_text = ('{\r\n "movies": [\r\n'
                      '  {"movieFormat": "' + movie_format + '", "id": "SPARK_EN", "path": "' + relative + '", "language": "en"},\r\n'
                      '  {"id": "SPARK_IT", "path": "' + relative + '", "resolution": "1920x1200", "movieFormat": "' + movie_format + '"},\r\n'
                      '  {"id": "OTHER", "path": "other.mov", "movieFormat": "valpha"}\r\n ]\r\n}\r\n')
    secondary.write_bytes(b"\xef\xbb\xbf" + secondary_text.encode())
    originals = {path: path.read_bytes() for path in (movie, primary, secondary)}
    source = asset if own_frames else sequence(client, "ANIM_SPARK")["id"]
    options = client.get("/api/asset-report/movie-file", params={"asset": asset, "source": source}).json()
    assert options["currentFormat"] == movie_format and movie_format in options["formats"] and options["formats"][-1] == "opaque"
    assert options["ffmpeg"]["sizes"]["opaque"] == "6x4"
    response = client.post("/api/asset-report/movie-file", json={"asset": asset, "source": source, "movieFormat": "opaque", "fps": 25, "quality": 0})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["asset"] == asset and result["movie"]["movieFormat"] == "opaque"
    capture = cv2.VideoCapture(str(movie))
    ok, picture = capture.read()
    capture.release()
    assert ok and picture.shape == (4, 6, 3)
    assert picture[:, 0, 2].mean() > 80 and picture[:, -1, :].max() < 20
    assert json.loads(primary.read_bytes())["movies"] == [{"id": "ANIM_SPARK_MOVIE", "path": relative}]
    assert secondary.read_bytes() == b"\xef\xbb\xbf" + secondary_text.replace(f'"movieFormat": "{movie_format}", ', '', 1).replace(
        f', "movieFormat": "{movie_format}"' + '},\r\n', '},\r\n', 1).encode()
    row = next(item for item in client.get("/api/asset-report").json()["assets"] if item["id"] == asset)
    assert all("movieFormat" not in use for use in row["requiredBy"])
    backup = Path(result["library"]["backupPath"])
    operation = next(path for path in backup.glob("*.json") if "without alpha" in json.loads(path.read_text())["message"])
    restore = client.post("/api/backups/restore", json={"id": operation.stem})
    assert restore.status_code == 200, restore.text
    assert all(path.read_bytes() == data for path, data in originals.items())


def test_removing_alpha_rolls_back_if_a_descriptor_cannot_be_updated(client, monkeypatch):
    asset, movie = made_movie(client)
    first = client.game / "RssData.json"
    second = client.game / "RssMoviesData.json"
    first.write_text(json.dumps({"movies": [
        {"id": "SPARK_ALT", "path": movie.relative_to(client.game).as_posix(), "movieFormat": "valpha"}]}))
    originals = {path: path.read_bytes() for path in (movie, first, second)}
    write = library_module._write_file

    def fail_second(path, data):
        if Path(path) == second:
            assert first.read_bytes() != originals[first]
            raise AppError("Descriptor cannot be updated", 409)
        write(path, data)

    monkeypatch.setattr(library_module, "_write_file", fail_second)
    response = client.post("/api/asset-report/movie-file", json={"asset": asset, "source": asset, "movieFormat": "opaque", "fps": 25})
    assert response.status_code == 409, response.text
    assert all(path.read_bytes() == data for path, data in originals.items())
    assert list(movie.parent.iterdir()) == [movie]



def test_a_movie_gets_an_entry_for_each_resolution_and_language_of_its_sequence_frames(client):
    game = client.game
    for language in ("en", "it"):
        folder = game / "art" / "1920x1080" / "Completed" / language
        folder.mkdir(parents=True)
        for index in range(3):
            (folder / f"Done_{language}_{index}.png").write_bytes(frame(index))
    data = json.loads((game / "RssImagesSeqData.json").read_text())
    data["imagesSeq"] += [{"id": "ANIM_DONE", "language": language, "resolution": resolution, "frameTime": 40, "loopCount": 1,
                           "frames": [{"path": f"art/1920x1080/Completed/{language[:2]}/Done_{language[:2]}_{{0-2}}.png"}]}
                          for language, resolution in (("en-GB", "1920x1080"), ("en-GB", "1920x1200"), ("it-IT", "1920x1080"))]
    (game / "RssImagesSeqData.json").write_text(json.dumps(data, indent=4))
    assert client.post("/api/asset-report").status_code == 200
    english = next(row for row in client.get("/api/asset-report").json()["assets"]
                   if (row.get("sequence") or {}).get("id") == "ANIM_DONE" and "/en/" in row["resource"])

    options = client.get("/api/asset-report/movie", params={"asset": english["id"]}).json()
    assert options["path"] == "m/Completed/en/Done_en-rgba.mov"
    assert options["variants"] == [{"resolution": "1920x1080", "language": "en-GB"}, {"resolution": "1920x1200", "language": "en-GB"}]
    response = client.post("/api/asset-report/movie", json={
        "asset": english["id"], "id": "ANIM_DONE_MOVIE", "path": options["path"], "descriptor": "RssMoviesData.json", "movieFormat": "valpha"})
    assert response.status_code == 200, response.text
    # Only the English frames are made into a movie, declared for the English entries' resolutions.
    assert json.loads((game / "RssMoviesData.json").read_text())["movies"] == [
        {"id": "ANIM_DONE_MOVIE", "path": "m/Completed/en/Done_en-rgba.mov", "movieFormat": "valpha", "resolution": "1920x1080", "language": "en-GB"},
        {"id": "ANIM_DONE_MOVIE", "path": "m/Completed/en/Done_en-rgba.mov", "movieFormat": "valpha", "resolution": "1920x1200", "language": "en-GB"},
    ]
    assert [path.relative_to(game).as_posix() for path in (game / "m").rglob("*.mov")] == ["m/Completed/en/Done_en-rgba.mov"]

    # The Italian frames' movie can have the same key: its entries differ from the English ones by language.
    italian = next(row for row in client.get("/api/asset-report").json()["assets"]
                   if (row.get("sequence") or {}).get("id") == "ANIM_DONE" and "/it/" in row["resource"])
    options = client.get("/api/asset-report/movie", params={"asset": italian["id"]}).json()
    assert options["id"] == "ANIM_DONE_MOVIE" and ["ANIM_DONE_MOVIE", "1920x1080", "en-GB"] in options["keys"]
    response = client.post("/api/asset-report/movie", json={
        "asset": italian["id"], "id": "ANIM_DONE_MOVIE", "path": options["path"], "descriptor": "RssMoviesData.json", "movieFormat": "valpha"})
    assert response.status_code == 200, response.text
    assert [(item["language"], item["resolution"]) for item in json.loads((game / "RssMoviesData.json").read_text())["movies"]] == [
        ("en-GB", "1920x1080"), ("en-GB", "1920x1200"), ("it-IT", "1920x1080")]
    # Now one with its id, resolution and language exists, so a second one is refused.
    english = next(row for row in client.get("/api/asset-report").json()["assets"]
                   if (row.get("sequence") or {}).get("id") == "ANIM_DONE" and "/en/" in row["resource"])
    assert client.get("/api/asset-report/movie", params={"asset": english["id"]}).json()["id"] == "ANIM_DONE_MOVIE_2"
    again = client.post("/api/asset-report/movie", json={
        "asset": english["id"], "id": "ANIM_DONE_MOVIE", "path": "m/Completed/en/Other.mov", "descriptor": "RssMoviesData.json", "movieFormat": "valpha"})
    assert again.status_code == 409


def gradient_frames(folder: Path, count: int, size=(32, 16)) -> list[tuple[Path, None]]:
    """Opaque RGBA PNGs whose colors change from frame to frame."""
    frames = []
    for index in range(count):
        image = np.zeros((size[1], size[0], 4), np.uint8)
        image[..., 0] = np.linspace(0, 255, size[0], dtype=np.uint8)[None, :]
        image[..., 1] = index * 40
        image[..., 3] = 255
        path = folder / f"f{index}.png"
        path.write_bytes(cv2.imencode(".png", image)[1].tobytes())
        frames.append((path, None))
    return frames


@pytest.mark.parametrize(("encoder", "name"), [("h264", "out.mp4"), ("hevc", "out.mov"), ("mpeg2", "out.mpg"),
                                               ("mpeg4", "out.avi"), ("mpeg4", "out.mov")])
def test_each_encoder_makes_a_movie_of_its_codec_that_keeps_every_frame(tmp_path, encoder, name):
    facts = encode_movie(gradient_frames(tmp_path, 5), 40, "opaque", tmp_path / name, encoder=encoder)
    assert (facts["encoder"], facts["frames"], facts["fps"]) == (encoder, 5, 25.0)
    described = describe_movie(str(tmp_path / name))["movie"]
    assert (described["width"], described["height"], described["frames"]) == (32, 16, 5)
    assert encoder_of(described["codec"], Path(name).suffix) == encoder


@pytest.mark.parametrize(("frame_time", "fps"), [(70, 14.286), (42, 23.976), (40, 25.0), (1000, 1.0)])
def test_mpeg2_is_encoded_at_the_nearest_rate_it_stores_and_keeps_every_frame(tmp_path, frame_time, fps):
    # 1000 / 70 is 25 × 4 / 7, which MPEG-2 stores; 1000 / 42 is not, and 24000 / 1001 is the nearest that is.
    facts = encode_movie(gradient_frames(tmp_path, 7), frame_time, "opaque", tmp_path / "out.mpg", encoder="mpeg2")
    assert (facts["fps"], facts["frames"]) == (fps, 7)
    described = describe_movie(str(tmp_path / "out.mpg"))["movie"]
    assert described["frames"] == 7 and described["fps"] == pytest.approx(fps, rel=0.01)


def rotated_test_image(width=32, height=20) -> np.ndarray:
    """An opaque picture with a mask that differs along each side, so a mask turned the wrong way does not match."""
    y, x = np.mgrid[0:height, 0:width]
    image = np.zeros((height, width, 4), np.uint8)
    image[..., 0], image[..., 1], image[..., 2] = 200, 120, 40
    image[..., 3] = np.clip(x * 7 + y * 2, 0, 255)
    return image


def test_a_rotated_mask_is_packed_as_ffmpeg_turns_and_scales_it():
    width, height = 32, 20
    mask_width = default_mask_width(width, height)
    assert mask_width == 12 and default_mask_width(1280, 800) == 500
    image = rotated_test_image(width, height)
    ours = np.frombuffer(movie_frame(image, f"halpha-rotated-{mask_width}", width, height), np.uint8).reshape(height, width + mask_width, 3)
    # The games' MPEG movies were made from a valpha one with this filter.
    script = (f"[0:v]split=2[rgb][a];[rgb]crop=iw:ih/2:0:0[color];[a]crop=iw:ih/2:0:ih/2,format=gray,transpose=clock,"
              f"scale={mask_width}:{height}:flags=lanczos,format=rgb24[alpha];[color][alpha]hstack=inputs=2")
    result = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{width}x{height * 2}", "-i", "pipe:0", "-filter_complex", script, "-f", "rawvideo",
                             "-pix_fmt", "rgb24", "pipe:1"],
                            input=movie_frame(image, "valpha", width, height), capture_output=True, check=True)
    theirs = np.frombuffer(result.stdout, np.uint8).reshape(height, width + mask_width, 3)
    assert np.array_equal(ours[:, :width], theirs[:, :width])
    assert np.abs(ours[:, width:].astype(int) - theirs[:, width:]).mean() < 4


def test_a_rotated_mask_is_turned_back_to_the_pictures_size():
    width, height = 32, 20
    image = rotated_test_image(width, height)
    frame = np.frombuffer(movie_frame(image, "halpha-rotated-12", width, height), np.uint8).reshape(height, width + 12, 3)
    picture, mask = packed_planes(frame, "halpha-rotated-12")
    assert picture.shape == (height, width, 3) and mask.shape == (height, width, 3)
    assert np.abs(mask[..., 0].astype(int) - image[..., 3]).mean() < 6
    assert packed_planes(frame, "halpha-rotated-44")[0].size == 0


def test_a_rotated_alpha_movie_reaches_the_file_and_preview(client):
    response = client.post("/api/asset-report/movie", json={
        "asset": sequence(client, "ANIM_SPARK")["id"], "id": "ANIM_SPARK_MOVIE", "path": "m/fx/Spark-rgba.mpg",
        "descriptor": "RssMoviesData.json", "movieFormat": "halpha-rotated-10", "encoder": "mpeg2", "width": 24, "height": 16})
    assert response.status_code == 200, response.text
    # The game engine splits a 34 pixel frame at 24, so the entry declares the movie in its name.
    assert response.json()["entry"]["movieFormat"] == "halpha_rotated_16_10"
    movie = client.game / "m/fx/Spark-rgba.mpg"
    assert movie_size(movie) == (34, 16)
    preview = client.get("/api/rss-sync/movie-frame", params={"file": str(movie), "alphaFormat": "halpha-rotated-10"})
    assert preview.status_code == 200 and preview.headers["content-type"] == "image/png"
    pixels = cv2.imdecode(np.frombuffer(preview.content, np.uint8), cv2.IMREAD_UNCHANGED)
    # The middle frame's red column is the fourth of six: x 12 to 15 of 24.
    assert pixels.shape == (16, 24, 4) and pixels[:, 14, 3].min() > 150 and pixels[:, 2, 3].max() < 50
    assert client.get("/api/rss-sync/movie-frame", params={"file": str(movie), "alphaFormat": "halpha-rotated-0"}).status_code == 400


def test_an_mpeg_movie_is_listed_with_its_frames_and_recreated_in_its_file_only_as_mpeg2(client):
    response = client.post("/api/asset-report/movie", json={
        "asset": sequence(client, "ANIM_SPARK")["id"], "id": "ANIM_SPARK_MOVIE", "path": "m/spark.mpg",
        "descriptor": "RssMoviesData.json", "movieFormat": "valpha", "encoder": "mpeg2"})
    assert response.status_code == 200, response.text
    asset = response.json()["asset"]
    row = next(item for item in client.get("/api/asset-report").json()["assets"] if item["id"] == asset)
    assert row["type"] == "movie" and row["movie"]["frames"] == 6 and row["movie"]["codec"] == "mpg2"
    options = client.get("/api/asset-report/movie-file", params={"asset": asset, "source": asset}).json()
    assert options["encoder"] == "mpeg2" and options["path"] == "m/spark.mpg"
    body = {"asset": asset, "source": asset, "movieFormat": "valpha", "fps": 25}
    refused = client.post("/api/asset-report/movie-file", json={**body, "encoder": "h264"})
    assert refused.status_code == 400 and "a .mov or .mp4 file in the game folder, which H.264 makes" in refused.json()["error"]
    recreated = client.post("/api/asset-report/movie-file", json={**body, "encoder": "mpeg2", "quality": 4})
    assert recreated.status_code == 200, recreated.text
    assert describe_movie(str(client.game / "m/spark.mpg"))["movie"]["frames"] == 6


def test_a_movie_browsers_do_not_play_is_served_from_an_h264_copy(client, tmp_path):
    for path, encoder in (("m/spark.mpg", "mpeg2"), ("m/spark.mov", "h264")):
        response = client.post("/api/asset-report/movie", json={
            "asset": sequence(client, "ANIM_SPARK")["id"], "id": f"ANIM_SPARK_{encoder.upper()}", "path": path,
            "descriptor": "RssMoviesData.json", "movieFormat": "valpha", "encoder": encoder})
        assert response.status_code == 200, response.text
    served = client.get("/api/rss-sync/preview", params={"file": str(client.game / "m/spark.mpg")})
    assert served.status_code == 200 and served.headers["content-type"] == "video/mp4"
    copy = tmp_path / "served.mp4"
    copy.write_bytes(served.content)
    facts = describe_movie(str(copy))["movie"]
    assert (facts["codec"], facts["width"], facts["height"], facts["frames"]) == ("h264", 6, 8, 6)
    assert len(list((client.game.parent.parent / "app" / "movie-copies").glob("*.mp4"))) == 1
    # A second request is served from the same copy; a movie that browsers play is served as it is.
    assert client.get("/api/rss-sync/preview", params={"file": str(client.game / "m/spark.mpg")}).content == served.content
    plain = client.get("/api/rss-sync/preview", params={"file": str(client.game / "m/spark.mov")})
    assert plain.content == (client.game / "m/spark.mov").read_bytes()



def test_recreating_can_rearrange_the_packed_alpha_and_declare_the_new_layout(client):
    asset, movie = made_movie(client)
    response = client.post("/api/asset-report/movie-file", json={"asset": asset, "source": asset, "movieFormat": "halpha", "fps": 25})
    assert response.status_code == 200, response.text
    assert movie_size(movie) == (12, 4)
    assert json.loads((client.game / "RssMoviesData.json").read_text())["movies"] == [
        {"id": "ANIM_SPARK_MOVIE", "path": "m/fx/Spark-rgba.mov", "movieFormat": "halpha"}]
    preview = client.get("/api/rss-sync/movie-frame", params={"file": str(movie), "alphaFormat": "halpha"})
    pixels = cv2.imdecode(np.frombuffer(preview.content, np.uint8), cv2.IMREAD_UNCHANGED)
    assert pixels[:, 3, 3].min() > 200 and pixels[:, 0, 3].max() < 50


def test_recreating_into_a_new_file_moves_the_rss_keys_and_restoring_removes_it(client):
    asset, movie = made_movie(client)
    before, descriptor = movie.read_bytes(), (client.game / "RssMoviesData.json").read_bytes()
    response = client.post("/api/asset-report/movie-file", json={
        "asset": asset, "source": asset, "movieFormat": "halpha-rotated-2", "fps": 25, "encoder": "mpeg2",
        "path": "m/fx/Spark-rgba.mpg"})
    assert response.status_code == 200, response.text
    result = response.json()
    made = client.game / "m/fx/Spark-rgba.mpg"
    # The new file is made beside the movie, which stays, and the movie's RSS keys name it.
    assert movie.read_bytes() == before and movie_size(made) == (8, 4) and result["path"] == "m/fx/Spark-rgba.mpg"
    assert json.loads((client.game / "RssMoviesData.json").read_text())["movies"] == [
        {"id": "ANIM_SPARK_MOVIE", "path": "m/fx/Spark-rgba.mpg", "movieFormat": "halpha-rotated-2"}]
    row = next(item for item in client.get("/api/asset-report").json()["assets"] if item["id"] == result["asset"])
    assert row["resource"].endswith("Spark-rgba.mpg") and row["requiredBy"][0]["id"] == "ANIM_SPARK_MOVIE"
    preview = client.get("/api/rss-sync/movie-frame", params={"file": str(made), "alphaFormat": "halpha-rotated-2"})
    assert preview.status_code == 200
    # Making it again at a path that exists is refused.
    again = client.post("/api/asset-report/movie-file", json={
        "asset": asset, "source": asset, "movieFormat": "valpha", "fps": 25, "path": "m/fx/Spark-rgba.mpg", "encoder": "mpeg2"})
    assert again.status_code == 409 and "exists already" in again.json()["error"]
    backup = Path(result["library"]["backupPath"])
    operation = next(path for path in backup.glob("*.json") if "Made movie m/fx/Spark-rgba.mpg" in json.loads(path.read_text())["message"])
    assert client.post("/api/backups/restore", json={"id": operation.stem}).status_code == 200
    assert not made.exists() and movie.read_bytes() == before and (client.game / "RssMoviesData.json").read_bytes() == descriptor


def test_a_new_file_can_leave_the_rss_keys_with_the_movie(client):
    asset, movie = made_movie(client)
    descriptor = (client.game / "RssMoviesData.json").read_bytes()
    spark = sequence(client, "ANIM_SPARK")["id"]
    response = client.post("/api/asset-report/movie-file", json={
        "asset": asset, "source": spark, "movieFormat": "opaque", "fps": 25, "path": "m/copy/spark.avi", "encoder": "mpeg4",
        "moveKeys": False})
    assert response.status_code == 200, response.text
    assert (client.game / "m/copy/spark.avi").is_file() and (client.game / "RssMoviesData.json").read_bytes() == descriptor
    refused = client.post("/api/asset-report/movie-file", json={
        "asset": asset, "source": spark, "movieFormat": "opaque", "fps": 25, "path": "../outside.avi", "encoder": "mpeg4"})
    assert refused.status_code == 400 and not (client.game.parent / "outside.avi").exists()


def packed_movie(folder: Path, movie_format: str, name: str = "packed.mov") -> Path:
    """A movie of 64 × 40 frames, a red bar that moves on a transparent background, packed in movie_format."""
    frames = folder / f"frames-{movie_format}"
    frames.mkdir(parents=True)
    paths = []
    for index in range(6):
        image = np.zeros((40, 64, 4), np.uint8)
        image[8:32, 10 + index * 6:22 + index * 6] = (0, 0, 255, 255)
        paths.append((frames / f"f_{index}.png", None))
        paths[-1][0].write_bytes(cv2.imencode(".png", image)[1].tobytes())
    movie = folder / name
    encode_movie(paths, 40, movie_format, movie)
    shutil.rmtree(frames)
    return movie


@pytest.mark.parametrize("movie_format", ["valpha", "valpha-top", "halpha", "halpha-left", "halpha-rotated-24"])
def test_a_packed_alpha_layout_is_found_in_the_frames(tmp_path, movie_format):
    assert packed_alpha_layout(packed_movie(tmp_path, movie_format)) == movie_format


def test_an_opaque_movie_shows_no_packed_alpha_layout(tmp_path):
    assert packed_alpha_layout(packed_movie(tmp_path, "opaque")) is None


def test_a_movie_that_no_rss_key_declares_is_recreated_with_the_alpha_of_its_frames(client):
    movie = packed_movie(client.game / "m", "valpha", "Undeclared-rgba.mov")
    client.post("/api/asset-report")
    asset = next(row["id"] for row in client.get("/api/asset-report").json()["assets"] if row["resource"].endswith("Undeclared-rgba.mov"))
    options = client.get("/api/asset-report/movie-file", params={"asset": asset, "source": asset}).json()
    assert options["declared"] is False and options["currentFormat"] == "opaque" and options["frameFormat"] == "valpha"
    assert options["movieFormat"] == "valpha" and (options["width"], options["height"]) == (64, 40)
    assert options["formats"] == ["valpha", "valpha-top", "halpha", "halpha-left", "halpha-rotated-24", "opaque"]
    response = client.post("/api/asset-report/movie-file", json={"asset": asset, "source": asset, "movieFormat": "halpha", "fps": 25})
    assert response.status_code == 200, response.text
    assert movie_size(movie) == (128, 40) and packed_alpha_layout(movie) == "halpha"
    # Nothing declares it, so no descriptor changes.
    assert json.loads((client.game / "RssMoviesData.json").read_text())["movies"] == []


def test_the_game_engines_rotated_format_is_read_by_the_frame_width_and_declared_when_it_fits():
    # The game engine finds a 1279 pixel picture in a 1780 pixel frame, the Tetra coin wins' 1280 + 500.
    assert frame_layout("halpha_rotated_16_10", 1780) == "halpha-rotated-501"
    assert native_format("halpha-rotated-500", 1280) == "halpha_rotated_16_10"
    # A mask of another width, or a small picture that it splits elsewhere, keeps its own name.
    assert native_format("halpha-rotated-400", 1280) == "halpha-rotated-400"
    assert native_format("halpha-rotated-2", 6) == "halpha-rotated-2"
    assert native_format("valpha", 1280) == "valpha"


def engine_rotated_movie(client) -> tuple[str, Path]:
    response = client.post("/api/asset-report/movie", json={
        "asset": sequence(client, "ANIM_SPARK")["id"], "id": "ANIM_SPARK_MOVIE", "path": "m/fx/Spark-rgba.mpg",
        "descriptor": "RssMoviesData.json", "movieFormat": "halpha-rotated-10", "encoder": "mpeg2", "width": 24, "height": 16})
    assert response.status_code == 200, response.text
    return response.json()["asset"], client.game / "m/fx/Spark-rgba.mpg"


def declared_formats(client) -> list:
    return [item.get("movieFormat") for item in json.loads((client.game / "RssMoviesData.json").read_text())["movies"]]


def test_a_movie_in_the_game_engines_rotated_format_is_recreated_and_its_rss_keys_follow(client):
    asset, movie = engine_rotated_movie(client)
    assert declared_formats(client) == ["halpha_rotated_16_10"]
    options = client.get("/api/asset-report/movie-file", params={"asset": asset, "source": asset}).json()
    assert options["currentFormat"] == "halpha_rotated_16_10" and options["frameFormat"] == "halpha-rotated-10"
    assert options["movieFormat"] == "halpha-rotated-10" and "halpha-rotated-10" in options["formats"]
    assert (options["width"], options["height"]) == (24, 16)
    body = {"asset": asset, "source": asset, "fps": 25, "encoder": "mpeg2"}
    # The same layout keeps the game engine's name.
    response = client.post("/api/asset-report/movie-file", json={**body, "movieFormat": "halpha-rotated-10"})
    assert response.status_code == 200, response.text
    assert declared_formats(client) == ["halpha_rotated_16_10"] and movie_size(movie) == (34, 16)
    # Another layout is declared in its own name.
    response = client.post("/api/asset-report/movie-file", json={**body, "movieFormat": "valpha"})
    assert response.status_code == 200, response.text
    assert declared_formats(client) == ["valpha"] and movie_size(movie) == (24, 32)
    assert packed_alpha_layout(movie) == "valpha"


def test_recreating_without_alpha_removes_the_game_engines_rotated_format(client):
    asset, movie = engine_rotated_movie(client)
    spark = sequence(client, "ANIM_SPARK")["id"]
    response = client.post("/api/asset-report/movie-file", json={
        "asset": asset, "source": spark, "movieFormat": "opaque", "fps": 25, "encoder": "mpeg2"})
    assert response.status_code == 200, response.text
    assert declared_formats(client) == [None] and movie_size(movie) == (6, 4)
