"""The local HTTP API and the embedded frontend."""

import asyncio
import base64
import binascii
import hmac
import os
import secrets
import sys
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

import anyio.to_thread
from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from egt_gda_sync import APP_ID, __version__
from egt_gda_sync.app.desktop import choose_folder, open_in_code, open_on_desktop, platform_label
from egt_gda_sync.app.errors import AppError
from egt_gda_sync.assets.fonts import FONT_EXTENSIONS, facts_header
from egt_gda_sync.assets.movie_maker import (DEFAULT_ENCODER, ENCODER_PATTERN, MAX_GOP_SIZE, MAX_SIZE as MAX_MOVIE_SIZE,
                                            MOVIE_FORMAT_PATTERN)
from egt_gda_sync.assets.movies import PACKED_ALPHA_PATTERN, is_movie
from egt_gda_sync.game.project import (MAX_EXPORT_BYTES, MAX_LAYOUT_IMAGE_BYTES, MAX_SCREENSHOT_BYTES, GameProject,
                                       agent_status, game_source_path)
from egt_gda_sync.game.rng_server import MAX_QUEUE, MAX_RANDOMS, MAX_SEQUENCE, UINT32, GameServer
from egt_gda_sync.workspace.library import MAX_TEXT_BYTES, Library
from egt_gda_sync.images.metadata.service import MAX_METADATA
from egt_gda_sync.app.lifetime import PAGE_CLOSE_GRACE_SECONDS, PageLifetime
from egt_gda_sync.app.ports import dev_ui_url

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
BODY_LIMIT = 128 * 1024
# A text file that the asset details save comes whole: up to MAX_TEXT_BYTES of UTF-8, each byte of which JSON escapes
# as at most six bytes (\u001f); the rest of the body fits in BODY_LIMIT.
TEXT_BODY_LIMIT = 6 * MAX_TEXT_BYTES + BODY_LIMIT
# A game export's files come whole, each byte of which JSON escapes as at most six bytes; a
# screenshot's PNG comes in base64, four characters for each three bytes.
SCREENSHOT_BASE64 = (MAX_SCREENSHOT_BYTES + 2) // 3 * 4
LAYOUT_IMAGE_BASE64 = (MAX_LAYOUT_IMAGE_BYTES + 2) // 3 * 4
BODY_LIMITS = {"/api/asset-report/text": TEXT_BODY_LIMIT, "/api/game/export": 6 * MAX_EXPORT_BYTES + BODY_LIMIT,
               "/api/game/screenshot": SCREENSHOT_BASE64 + BODY_LIMIT,
               "/api/game/view-layout": LAYOUT_IMAGE_BASE64 + BODY_LIMIT,
               '/api/image-studio/metadata': 6 * MAX_METADATA + BODY_LIMIT,
               '/api/image-studio/settings': 6 * MAX_METADATA + BODY_LIMIT}
LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]"}
APP_CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; "
    "frame-ancestors 'none'; base-uri 'self'"
)
PREVIEW_CSP = "default-src 'none'; sandbox"
INVALID_SESSION = "Invalid session. Reload the application."
REJECTED_BODY_TIMEOUT = 5.0
SERVER_ERROR = "The operation could not be completed. Check folder permissions and try again."
SECURITY_HEADERS = (
    (b"cache-control", b"no-store"),
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
)
MIME_TYPES = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".woff2": "font/woff2", ".woff": "font/woff",
    ".json": "application/json",
}

Text4K = Annotated[str, StringConstraints(max_length=4096)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SyncBody(_Body):
    ids: Annotated[list[Text4K], Field(min_length=1, max_length=10_000)]
    # The GDA image to copy over each image, by row id: one of the image's candidates in the report.
    gdaFiles: Annotated[dict[Text4K, Text4K], Field(max_length=10_000)] = {}


class ResourceAction(_Body):
    id: Text4K
    category: Literal["different", "invalid", "supplementary"]
    gdaFile: Text4K | None = None


class ResourceActionsBody(_Body):
    resources: Annotated[list[ResourceAction], Field(min_length=1, max_length=10_000)]


class SettingsBody(_Body):
    name: Annotated[str, StringConstraints(max_length=80)]
    source: Text4K = ''
    destination: Text4K


class AppSettingsBody(_Body):
    workingPath: Text4K = ''


class WorkspaceBody(_Body):
    id: Text4K


class OpenFolderBody(_Body):
    folder: Literal["source", "destination"]


class ResourceFileBody(_Body):
    file: Text4K


class MetadataBody(ResourceFileBody):
    metadata: dict
    revision: Annotated[str, StringConstraints(max_length=64)] = ''


class ImageJobsBody(_Body):
    kind: Literal['metadata', 'image']
    assets: Annotated[list[Text4K], Field(max_length=10000)] = []
    files: Annotated[list[Text4K], Field(max_length=10000)] = []
    overwrite: bool = False


class ImageSettingsBody(_Body):
    settings: dict


class ImageJobBody(_Body):
    id: Annotated[str, StringConstraints(pattern=r'^[a-f0-9]{32}$')]


class ImageJobRetryBody(ImageJobBody):
    force: bool = False


class ViewPosition(_Body):
    index: Annotated[int, Field(ge=0, le=100000)]
    x: Annotated[float, Field(allow_inf_nan=False, ge=-1e6, le=1e6)]
    y: Annotated[float, Field(allow_inf_nan=False, ge=-1e6, le=1e6)]


class ViewPositionsBody(_Body):
    file: Text4K
    # The view's revision in the layout its elements were moved in.
    revision: Annotated[str, Field(min_length=1, max_length=64)]
    positions: Annotated[list[ViewPosition], Field(min_length=1, max_length=10000)]


BackupId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")]


class RestoreBody(_Body):
    id: BackupId
    # The files to restore, by their paths in the backup; all of them when left out.
    files: Annotated[list[Text4K], Field(max_length=100000)] | None = None


class ReportFileBody(_Body):
    # A report's file name, as the history lists it.
    file: Annotated[str, Field(min_length=6, max_length=512, pattern=r"^[^/\\]+\.json$")]


class ResourceFolderBody(_Body):
    file: Text4K
    # The folder that file names, rather than the one it is in.
    isFolder: bool = False


class MovePreviewBody(_Body):
    assets: Annotated[list[Text4K], Field(min_length=1, max_length=10000)] | None = None
    folder: Text4K | None = None
    target: Annotated[str, Field(max_length=4096)] = ''
    name: Annotated[str, Field(min_length=1, max_length=255)] | None = None


class MoveBody(MovePreviewBody):
    fingerprint: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class RenameKeyPreviewBody(_Body):
    kind: Annotated[str, Field(min_length=1, max_length=200)]
    key: Annotated[str, Field(min_length=1, max_length=200)]
    newKey: Annotated[str, Field(max_length=200)]
    excluded: Annotated[list[Text4K], Field(max_length=10000)] = []


class RenameKeyBody(RenameKeyPreviewBody):
    fingerprint: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class OpenDeclarationBody(_Body):
    descriptor: Text4K
    line: Annotated[int, Field(strict=True, ge=1, le=2_147_483_647)]


class OpenViewElementBody(ResourceFileBody):
    index: Annotated[int, Field(strict=True, ge=0, le=2_147_483_647)]


Value = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class Area(_Body):
    x: Annotated[int, Field(strict=True, ge=0, le=65535)]
    y: Annotated[int, Field(strict=True, ge=0, le=65535)]
    w: Annotated[int, Field(strict=True, ge=1, le=65535)]
    h: Annotated[int, Field(strict=True, ge=1, le=65535)]


class TextFileBody(_Body):
    """The new text of a text file of the game's resources, and the revision of the file it was edited from."""
    file: Text4K
    text: Annotated[str, Field(max_length=MAX_TEXT_BYTES)]
    revision: Annotated[str, Field(min_length=1, max_length=64)]


class GameExportBody(_Body):
    """The files that the browser game generates, by their paths relative to the export's folder."""
    name: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
    files: Annotated[dict[Text4K, str], Field(min_length=1, max_length=500)]
    # C++ sources copied as they are: an export path to its path in the C++ game sources.
    copies: Annotated[dict[Text4K, Text4K], Field(max_length=500)] = {}


class GameScreenshotBody(_Body):
    """A screenshot of the browser game's screen: a PNG image, in base64."""
    image: Annotated[str, StringConstraints(min_length=1, max_length=SCREENSHOT_BASE64)]


class ViewLayoutBody(_Body):
    workspace: Text4K
    image: Annotated[str, StringConstraints(min_length=1, max_length=LAYOUT_IMAGE_BASE64)]
    instructions: Annotated[str, StringConstraints(max_length=8000)] = ""
    model: Literal["opus", "sonnet", "haiku"] = "haiku"


class GameSourceBody(_Body):
    """A line of a TypeScript or Vue file of the browser game, by its path in frontend/src/game."""
    file: Text4K
    line: Annotated[int, Field(strict=True, ge=1, le=2_147_483_647)]


class GameExportFileBody(_Body):
    """An export of the browser game, by its id (its folder name), and a file of it, by its path in the export."""
    id: Annotated[str, StringConstraints(max_length=100)]
    file: Text4K | None = None


class GameImportBody(_Body):
    """Ported TypeScript files of the browser game whose C++ changes to port (none: all of them)."""
    files: Annotated[list[Text4K], Field(max_length=200)] = []


class GameImportGameBody(_Body):
    """A C++ game of the family to import (its plugin folder), and the TypeScript files of it to port (none: all)."""
    plugin: Annotated[str, Field(max_length=64)]
    files: Annotated[list[Text4K], Field(max_length=200)] = []
    copiesOnly: bool = False


class GameTranslateBody(_Body):
    """TypeScript files of the browser game, by their paths in frontend/src/game."""
    files: Annotated[list[Text4K], Field(min_length=1, max_length=200)]


RoundTypeNumber = Annotated[int, Field(strict=True, ge=0, le=1000)]


class RngNumberBody(_Body):
    """A number of an RNG sequence (GameCore::RngNumber): the operation that asks for it, its range and its value."""
    op: Annotated[int, Field(strict=True, ge=0, le=65535)]
    range: Annotated[int, Field(strict=True, ge=0, le=UINT32)]
    value: Annotated[int, Field(strict=True, ge=0, lt=UINT32)]


class RngSequenceBody(_Body):
    """An RNG sequence to queue: its round type, its name (a scenario's is tagged) and its numbers."""
    roundType: RoundTypeNumber
    name: Annotated[str, Field(max_length=400)] = ""
    sequence: Annotated[list[RngNumberBody], Field(max_length=MAX_SEQUENCE)]


class RngSequencesBody(_Body):
    sequences: Annotated[list[RngSequenceBody], Field(min_length=1, max_length=MAX_QUEUE)]


class RngEntryBody(_Body):
    """A queued RNG sequence, by its id."""
    id: Annotated[int, Field(strict=True, ge=1)]


class RngMoveBody(RngEntryBody):
    """Where a queued sequence goes: before the sequence of this id, or to the end."""
    before: Annotated[int, Field(strict=True, ge=1)] | None = None


class RngRoundBody(_Body):
    roundType: RoundTypeNumber


class RngRandomsBody(_Body):
    count: Annotated[int, Field(strict=True, ge=1, le=MAX_RANDOMS)]
    # the kernel's maxValue: the numbers' highest value, 0 for the full 32 bits
    maxValue: Annotated[int, Field(strict=True, ge=0, le=UINT32 - 1)] = 0


class GameEventBody(_Body):
    """What the game did that its debug tools follow, and what they read of the game then."""
    event: Literal["roundStarting", "roundEnded", "takeCoinsPressed", "cashoutPressed", "gamblePressed"]
    roundType: RoundTypeNumber = 0
    idle: bool
    nextRoundType: RoundTypeNumber = 0
    # the match's currencies available, as (currency, amount) pairs
    currencies: Annotated[list[tuple[Annotated[int, Field(ge=0, le=1000)], Annotated[int, Field(ge=-(1 << 62), le=1 << 62)]]],
                          Field(max_length=64)] = []


class RemoveAssetBody(_Body):
    """An asset of the asset report to remove from the game: its declarations and its files. One whose RssKeys views use
    is removed only with confirmUsed."""
    asset: Text4K
    confirmUsed: bool = False


MovieDimension = Annotated[int, Field(strict=True, ge=1, le=MAX_MOVIE_SIZE)]
# A movie's format, such as valpha or halpha-rotated-500, and its encoder, such as h264 or mpeg2.
MovieFormat = Annotated[str, Field(strict=True, pattern=MOVIE_FORMAT_PATTERN)]
MovieEncoder = Annotated[str, Field(strict=True, pattern=ENCODER_PATTERN)]
# The encoder's quality: a CRF or a q:v quantizer, which encode_movie checks against the encoder's range.
MovieQuality = Annotated[int, Field(strict=True, ge=0, le=63)]


def _movie_size(body):
    if (body.width is None) != (body.height is None):
        raise ValueError("A movie's width and height are given together")
    return body


class MovieBody(_Body):
    """A movie made from an image sequence of the asset report: its new id, its path relative to the game folder, the
    descriptor that declares it, relative to the game folder, its format, its encoder, optional FPS, quality (the
    encoder's CRF or q:v) and GOP size overrides, whether it replaces a file already at its path, whether it is declared under the id (else only the file is made),
    and an optional width and height that its picture is scaled to, given together."""
    asset: Text4K
    id: Text4K
    path: Text4K
    descriptor: Text4K
    movieFormat: MovieFormat
    encoder: MovieEncoder = DEFAULT_ENCODER
    fps: Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)] | None = None
    quality: MovieQuality | None = None
    gopSize: Annotated[int, Field(strict=True, ge=0, le=MAX_GOP_SIZE)] | None = None
    overwrite: bool = False
    declare: bool = True
    width: MovieDimension | None = None
    height: MovieDimension | None = None

    @model_validator(mode="after")
    def _size(self):
        return _movie_size(self)


class RecreateMovieBody(_Body):
    """A movie of the asset report whose file is encoded again, keeping its path and RSS keys: the source, an image
    sequence's asset id or the movie's own for its own frames, its format, its encoder, the frame rate, quality, and GOP
    size, a path, relative to the game folder, for a new file in its place, whose RSS keys move to it unless moveKeys is
    false, and an
    optional width and height that its picture, without a packed alpha mask, is scaled to, given together."""
    asset: Text4K
    source: Text4K
    movieFormat: MovieFormat
    encoder: MovieEncoder = DEFAULT_ENCODER
    fps: Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]
    quality: MovieQuality | None = None
    gopSize: Annotated[int, Field(strict=True, ge=0, le=MAX_GOP_SIZE)] | None = None
    path: Text4K | None = None
    moveKeys: bool = True
    width: MovieDimension | None = None
    height: MovieDimension | None = None

    @model_validator(mode="after")
    def _size(self):
        return _movie_size(self)


class DeclarationBody(_Body):
    """A new descriptor entry for an asset of the asset report that no descriptor declares: its kind, the descriptor
    that holds it, relative to the game folder, and the values of its fields; those its kind does not have are refused."""
    asset: Text4K
    kind: Literal["Image", "ImageSequence", "AudioEvent", "Font", "Rtf", "Element", "Movie", "IData", "RawFile"]
    descriptor: Text4K
    id: Value | None = None
    resolution: Value | None = None
    language: Value | None = None
    integration: Value | None = None
    source: Area | None = None
    frameTime: Annotated[int, Field(strict=True, ge=1, le=600_000)] | None = None
    loopCount: Annotated[int, Field(strict=True, ge=0, le=1_000_000)] | None = None
    loopTo: Annotated[int, Field(strict=True, ge=0, le=1_000_000)] | None = None
    polyphonyGroup: Value | None = None
    loop: bool | None = None
    fadeIn: Annotated[float, Field(allow_inf_nan=False, ge=0, le=3600)] | None = None
    fadeOut: Annotated[float, Field(allow_inf_nan=False, ge=0, le=3600)] | None = None
    chars: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4096)] | None = None
    size: Annotated[int, Field(strict=True, ge=1, le=4096)] | None = None
    movieFormat: Value | None = None
    dataType: Value | None = None


class ResourceFilesBody(_Body):
    files: Annotated[list[Text4K], Field(min_length=1, max_length=1000)]
    # The character lists of the Font entries that declare a font, to check each font file against.
    chars: Annotated[list[Text4K], Field(max_length=20)] = []


def _etag_matches(if_none_match: str | None, tag: str) -> bool:
    """Whether an If-None-Match header names an entity tag, compared weakly as RFC 9110 does for GET, or is *."""
    return bool(if_none_match) and any(candidate.strip() in ("*", tag, f"W/{tag}") for candidate in if_none_match.split(","))


def _hostname(host: str) -> str:
    if host.startswith("["):
        return host[:host.find("]") + 1].lower()
    return host.rsplit(":", 1)[0].lower()


class LocalGuard:
    """Accepts only local, same-site requests and authenticated writes, and adds security headers."""

    def __init__(self, app: ASGIApp, token: str):
        self.app = app
        self.token = token.encode()

    def _rejection(self, scope: Scope) -> tuple[int, str] | None:
        headers = Headers(scope=scope)
        if _hostname(headers.get("host", "")) not in LOCAL_HOSTS:
            return 403, "Invalid local host"
        if scope["path"].startswith("/api/"):
            if headers.get("sec-fetch-site") == "cross-site":
                return 403, "Cross-site requests are not allowed"
            token = headers.get("x-gda-token", "").encode()
            if scope["method"] not in ("GET", "HEAD") and not hmac.compare_digest(token, self.token):
                return 403, INVALID_SESSION
        length = headers.get("content-length", "")
        if length.isdigit() and int(length) > BODY_LIMITS.get(scope["path"], BODY_LIMIT):
            return 413, "Request body is too large"
        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_secured(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                headers += [(name, value) for name, value in SECURITY_HEADERS if name not in present]
                message = {**message, "headers": headers}
            await send(message)

        rejection = self._rejection(scope)
        if rejection:
            status, text = rejection
            if text == INVALID_SESSION:
                # Finish a bounded local upload before replying. Otherwise uvicorn can close the connection while
                # the browser/proxy is still sending a PNG, losing the 403 that lets the frontend renew its session.
                limit = BODY_LIMITS.get(scope["path"], BODY_LIMIT)
                length = Headers(scope=scope).get("content-length", "")
                if not length.isdigit() or int(length) <= limit:
                    async def discard_body() -> None:
                        remaining = limit
                        while remaining >= 0:
                            message = await receive()
                            if message["type"] == "http.disconnect":
                                return
                            remaining -= len(message.get("body", b""))
                            if not message.get("more_body", False):
                                return

                    try:
                        await asyncio.wait_for(discard_body(), REJECTED_BODY_TIMEOUT)
                    except asyncio.TimeoutError:
                        pass
            await JSONResponse({"error": text}, status)(scope, receive, send_secured)
        else:
            await self.app(scope, receive, send_secured)


def load_frontend(directory: Path = STATIC_DIR) -> dict[str, tuple[bytes, str]]:
    """Read the built frontend into memory, keyed by URL path."""
    if not directory.is_dir():
        return {}
    return {
        "/" + file.relative_to(directory).as_posix(): (file.read_bytes(), MIME_TYPES.get(file.suffix, "application/octet-stream"))
        for file in directory.rglob("*") if file.is_file()
    }


def create_app(
    library: Library,
    *,
    dev: bool = False,
    opener: Callable[[str], None] = open_on_desktop,
    code_opener: Callable[[str, int], None] = open_in_code,
    folder_chooser: Callable[[str], str | None] = choose_folder,
    on_shutdown: Callable[[], None] | None = None,
    page_close_grace: float = PAGE_CLOSE_GRACE_SECONDS,
    frontend: dict[str, tuple[bytes, str]] | None = None,
) -> FastAPI:
    ui_url = dev_ui_url(library.config) if dev else None
    token = secrets.token_hex(32)
    files = load_frontend() if frontend is None else frontend
    platform = platform_label()
    lifetime = PageLifetime(lambda: on_shutdown and on_shutdown(), page_close_grace)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        library.image_metadata.start()
        yield
        lifetime.dispose()
        # An HTTP request can disconnect while its file operation is still running.
        await anyio.to_thread.run_sync(library.wait_for_idle)
        await anyio.to_thread.run_sync(library.close)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.lifetime = lifetime
    app.add_middleware(LocalGuard, token=token)

    @app.exception_handler(AppError)
    async def app_error(_request: Request, error: AppError) -> JSONResponse:
        return JSONResponse({"error": error.message}, error.status_code)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, error: RequestValidationError) -> JSONResponse:
        first = error.errors()[0] if error.errors() else {"loc": (), "msg": "Invalid request"}
        location = "/".join(str(part) for part in first["loc"])
        return JSONResponse({"error": f"{location}: {first['msg']}" if location else first["msg"]}, 400)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException) -> JSONResponse:
        if request.url.path.startswith("/api/") and error.status_code in (404, 405):
            return JSONResponse({"error": "Endpoint not found"}, 404)
        return JSONResponse({"error": str(error.detail)}, error.status_code, headers=error.headers)

    @app.exception_handler(OSError)
    async def filesystem_error(_request: Request, error: OSError) -> JSONResponse:
        print(f"EGT GDA Sync: {error}", file=sys.stderr, flush=True)
        return JSONResponse({"error": SERVER_ERROR}, 500)

    @app.exception_handler(Exception)
    async def unexpected_error(_request: Request, _error: Exception) -> JSONResponse:
        return JSONResponse({"error": SERVER_ERROR}, 500)

    @app.get("/api/session")
    async def session() -> JSONResponse:
        cookie = f"gda-session={token}; HttpOnly; SameSite=Strict; Path=/api/lifecycle"
        body = {"token": token, "version": __version__, "autoShutdownOnClose": on_shutdown is not None, "platform": platform}
        return JSONResponse(body, headers={"Set-Cookie": cookie})

    @app.get("/api/lifecycle")
    async def lifecycle(request: Request) -> Response:
        if on_shutdown is None:
            raise AppError("Automatic shutdown is unavailable in this session", 503)
        expected = f"gda-session={token}".encode()
        cookies = request.headers.get("cookie", "").split(";")
        if not any(hmac.compare_digest(cookie.strip().encode(), expected) for cookie in cookies):
            raise AppError("Invalid lifecycle session", 403)
        return lifetime.stream()

    @app.post("/api/shutdown")
    async def shutdown() -> dict:
        if on_shutdown is None:
            raise AppError("Shutdown is unavailable in this session", 503)
        asyncio.get_running_loop().call_later(0.15, on_shutdown)
        return {"stopping": True}

    @app.get("/api/health")
    async def health() -> dict:
        return {"app": APP_ID, "ready": True, "version": __version__, "openPages": lifetime.count}

    # File operations block, so these handlers run in the worker thread pool.
    @app.get("/api/library")
    def library_view() -> dict:
        return library.scan()

    @app.get("/api/dashboard")
    def dashboard_view() -> dict:
        return library.dashboard()

    @app.post("/api/scan")
    def rescan() -> dict:
        return library.rescan()

    @app.get("/api/rss-sync")
    def rss_sync_status() -> dict:
        return library.rss_status()

    @app.get("/api/rss-sync/history")
    def rss_sync_history() -> dict:
        return library.rss_history()

    @app.get("/api/rss-sync/report")
    def rss_sync_report() -> Response:
        return Response(library.rss_report(), media_type="application/json")

    @app.get("/api/backups")
    def list_backups() -> dict:
        return library.list_backups()

    @app.get("/api/backups/{backup_id}")
    def backup_files(backup_id: BackupId) -> dict:
        return library.backup_files(backup_id)

    @app.post("/api/backups/restore")
    def restore_backup(body: RestoreBody) -> dict:
        return library.restore_backup(body.id, body.files)

    @app.post("/api/rss-sync/delete-report")
    def delete_rss_report(body: ReportFileBody) -> dict:
        return library.delete_rss_report(body.file)

    @app.post("/api/sync")
    def sync(body: SyncBody) -> dict:
        return library.sync(body.ids)

    @app.get("/api/rss-sync/preview")
    def rss_sync_preview(request: Request, file: Annotated[str, Query(max_length=4096)], width: Annotated[int | None, Query(ge=16, le=8192)] = None,
                         hidden: bool = False, crop: bool = False, segment: Annotated[int | None, Query(ge=0, le=100000)] = None,
                         cuts: Annotated[str | None, Query(max_length=8192, pattern=r"^(\d{1,6}(,\d{1,6})*)?$")] = None,
                         text: Annotated[str | None, Query(max_length=200)] = None) -> Response:
        # A view is composed as an image as wide as width, with its hidden elements, cropped to what it draws, or only the
        # segment of its elements between two that the page draws itself (cuts, by index; by default the Anims that play),
        # on request; its Text elements draw the sample text, a default one unless it is given (none when it is empty).
        if width is not None or hidden or crop or segment is not None or text is not None:
            split = tuple(int(index) for index in cuts.split(",") if index) if cuts is not None else None
            return Response(library.view_preview(file, width, hidden, crop, segment, split, text), media_type="image/png",
                            headers={"Content-Security-Policy": PREVIEW_CSP})
        # A movie streams as it is, in the ranges the browser asks for as it plays and seeks.
        if is_movie(file):
            path, mime = library.movie_file(file)
            return FileResponse(path, media_type=mime, headers={"Content-Security-Policy": PREVIEW_CSP})
        # A preview that depends on its file alone has an entity tag: the browser keeps it, and asks again only whether
        # the file changed, which needs no decoding (the browser game loads every texture this way).
        headers = {"Content-Security-Policy": PREVIEW_CSP}
        if tag := library.preview_tag(file):
            headers.update({"Cache-Control": "private, no-cache", "ETag": tag})
            if _etag_matches(request.headers.get("if-none-match"), tag):
                return Response(status_code=304, headers=headers)
        data, mime = library.resource_preview(file)
        # A font comes with its names and the samples it can draw, for the page that draws text with it.
        if mime in FONT_EXTENSIONS.values() and (facts := facts_header(data)):
            headers["X-Font-Facts"] = facts
        return Response(data, media_type=mime, headers=headers)

    @app.get("/api/rss-sync/movie-frame")
    def rss_sync_movie_frame(file: Annotated[str, Query(max_length=4096)], stacked: bool = False,
                             alphaFormat: Annotated[str | None, Query(max_length=40, pattern=PACKED_ALPHA_PATTERN)] = None) -> Response:
        data, mime = library.movie_thumbnail(file, alphaFormat or ("valpha" if stacked else None))
        return Response(data, media_type=mime, headers={"Content-Security-Policy": PREVIEW_CSP})

    @app.get("/api/rss-sync/view")
    def rss_sync_view(file: Annotated[str, Query(max_length=4096)], text: Annotated[str | None, Query(max_length=200)] = None) -> dict:
        return library.view_details(file, text)

    @app.get("/api/rss-sync/view-text")
    def rss_sync_view_text(file: Annotated[str, Query(max_length=4096)], index: Annotated[int, Query(ge=0, le=100000)],
                           text: Annotated[str | None, Query(max_length=200)] = None) -> Response:
        # A Text element's sample text alone, at its own size, for the page to draw a moved one.
        return Response(library.view_text(file, index, text), media_type="image/png", headers={"Content-Security-Policy": PREVIEW_CSP})

    @app.post("/api/rss-sync/copy")
    def rss_sync_copy(body: SyncBody) -> dict:
        return library.sync_resources(body.ids, body.gdaFiles)

    @app.post("/api/rss-sync/apply")
    def rss_sync_apply(body: ResourceActionsBody) -> dict:
        return library.apply_resources({resource.id: resource.category for resource in body.resources},
                                       {resource.id: resource.gdaFile for resource in body.resources if resource.gdaFile})

    @app.post("/api/rss-sync/details")
    def rss_sync_details(body: ResourceFilesBody) -> dict:
        return library.resource_details(body.files, body.chars)

    @app.post("/api/rss-sync/open-folder")
    def open_resource_folder(body: ResourceFolderBody) -> dict:
        opener(library.resource_folder(body.file, body.isFolder))
        return {"opened": True}

    @app.post("/api/rss-sync/open-file")
    def open_resource_file(body: ResourceFileBody) -> dict:
        code_opener(library.resource_file(body.file), 1)
        return {"opened": True}

    @app.get("/api/rss-sync/declaration-path")
    def declaration_path(descriptor: Annotated[str, Query(max_length=4096)]) -> dict:
        return {"file": library.descriptor_path(descriptor)}

    @app.post("/api/rss-sync/open-declaration")
    def open_declaration(body: OpenDeclarationBody) -> dict:
        code_opener(library.descriptor_path(body.descriptor), body.line)
        return {"opened": True}

    @app.post("/api/rss-sync/view-positions")
    def save_view_positions(body: ViewPositionsBody) -> dict:
        return library.save_view_positions(body.file, body.revision, {item.index: (item.x, item.y) for item in body.positions})

    @app.post("/api/rss-sync/open-view-element")
    def open_view_element(body: OpenViewElementBody) -> dict:
        code_opener(*library.view_element_location(body.file, body.index))
        return {"opened": True}

    @app.put("/api/settings")
    def settings(body: SettingsBody) -> dict:
        return library.update_config(body.name, body.source, body.destination)

    @app.get("/api/app-settings")
    def app_settings() -> dict:
        return library.app_settings()

    @app.put("/api/app-settings")
    def update_app_settings(body: AppSettingsBody) -> dict:
        return library.update_app_settings(body.workingPath)

    @app.put("/api/workspace")
    def select_workspace(body: WorkspaceBody) -> dict:
        return library.select_workspace(body.id)

    @app.post("/api/open-folder")
    def open_folder(body: OpenFolderBody) -> dict:
        library.require_folders(body.folder)
        opener(library.config["source"] if body.folder == "source" else library.config["destination"])
        return {"opened": True}

    @app.get("/api/asset-report")
    def asset_report() -> Response:
        return Response(library.asset_report(), media_type="application/json")

    @app.post("/api/asset-report")
    def generate_asset_report() -> dict:
        return library.generate_asset_report()

    @app.get("/api/asset-report/move/folders")
    def move_folders(path: Annotated[str, Query(max_length=4096)] = '') -> dict:
        return library.move_folders(path)

    @app.get('/api/image-studio/catalog')
    def metadata_catalog(asset: Annotated[str | None, Query(max_length=4096)] = None) -> dict:
        return library.metadata_catalog(asset)

    @app.get('/api/image-studio/metadata')
    def metadata_document(file: Annotated[str, Query(max_length=4096)]) -> dict:
        return library.metadata_document(file)

    @app.post('/api/image-studio/metadata')
    def save_metadata(body: MetadataBody) -> dict:
        return library.save_metadata(body.file, body.metadata, body.revision)

    @app.post('/api/image-studio/open-folder')
    def open_metadata_folder(body: ResourceFileBody) -> dict:
        """Open the folder of an image or animation's saved metadata file, in the app-data folder's metadata store."""
        opener(os.path.dirname(library.metadata_file(body.file)))
        return {'opened': True}

    @app.post('/api/image-studio/open-metadata')
    def open_metadata_file(body: ResourceFileBody) -> dict:
        """Open an image or animation's saved metadata file, in the app-data folder's metadata store, in VS Code."""
        code_opener(library.metadata_file(body.file), 1)
        return {'opened': True}

    @app.get('/api/image-studio/jobs')
    def image_jobs() -> dict:
        return library.image_metadata.status(library._active_workspace()[0])

    @app.post('/api/image-studio/jobs')
    def queue_image_jobs(body: ImageJobsBody) -> dict:
        return library.queue_image_jobs(body.kind, body.assets, body.files, body.overwrite)

    @app.post('/api/image-studio/jobs/retry')
    def retry_image_job(body: ImageJobRetryBody) -> dict:
        return library.image_metadata.retry(library._active_workspace()[0], body.id, force=body.force)

    @app.post('/api/image-studio/jobs/cancel')
    def cancel_image_job(body: ImageJobBody) -> dict:
        return library.image_metadata.cancel(library._active_workspace()[0], body.id)

    @app.post('/api/image-studio/jobs/cancel-all')
    def cancel_all_image_jobs() -> dict:
        return library.image_metadata.cancel_all(library._active_workspace()[0])

    @app.post('/api/image-studio/jobs/clean')
    def clean_image_jobs() -> dict:
        return library.image_metadata.clean(library._active_workspace()[0])

    @app.get('/api/image-studio/settings')
    def image_settings() -> dict:
        return library.image_metadata.settings()

    @app.post('/api/image-studio/settings')
    def save_image_settings(body: ImageSettingsBody) -> dict:
        return library.image_metadata.save_settings(body.settings)

    @app.get('/api/image-studio/generated')
    def generated_image(file: Annotated[str, Query(max_length=4096)]) -> Response:
        return FileResponse(library.generated_image(file), media_type='image/png', headers={'Cache-Control': 'no-store'})

    @app.get('/api/image-studio/jobs/{job_id}/image')
    def generated_job_image(job_id: Annotated[str, StringConstraints(pattern=r'^[a-f0-9]{32}$')]) -> Response:
        return FileResponse(library.image_metadata.generated_result(library._active_workspace()[0], job_id),
                            media_type='image/png', headers={'Cache-Control': 'no-store'})

    @app.get('/api/image-studio/sequence-preview')
    def metadata_sequence_preview(file: Annotated[str, Query(max_length=4096)]) -> Response:
        return Response(library.metadata_sequence_preview(file), media_type='image/png', headers={'Cache-Control': 'no-store'})

    @app.post("/api/asset-report/move/browse")
    def browse_move_folder() -> dict:
        return library.browse_move_folder(folder_chooser)

    @app.post("/api/asset-report/move/preview")
    def move_preview(body: MovePreviewBody) -> dict:
        return library.move_preview(body.assets, body.folder, body.target, body.name)

    @app.post("/api/asset-report/move")
    def move_assets(body: MoveBody) -> dict:
        return library.move_assets(assets=body.assets, folder=body.folder, target=body.target, name=body.name,
                                   fingerprint=body.fingerprint)

    @app.post("/api/asset-report/rename-key/preview")
    def rename_key_preview(body: RenameKeyPreviewBody) -> dict:
        return library.rename_key_preview(body.kind, body.key, body.newKey, body.excluded)

    @app.post("/api/asset-report/rename-key")
    def rename_key(body: RenameKeyBody) -> dict:
        return library.rename_key(body.kind, body.key, body.newKey, body.fingerprint, body.excluded)

    @app.get("/api/asset-report/declaration")
    def declaration_options(asset: Annotated[str, Query(max_length=4096)]) -> dict:
        return library.declaration_options(asset)

    @app.post("/api/asset-report/declaration")
    def declare_asset(body: DeclarationBody) -> dict:
        values = body.model_dump(exclude_none=True, exclude={"asset", "kind", "descriptor"})
        return library.declare_asset(body.asset, body.kind, body.descriptor, values)

    @app.get("/api/asset-report/movie")
    def movie_options(asset: Annotated[str, Query(max_length=4096)]) -> dict:
        return library.movie_options(asset)

    @app.post("/api/asset-report/movie")
    def create_movie(body: MovieBody) -> dict:
        return library.create_movie(body.asset, body.id, body.path, body.descriptor, body.movieFormat,
                                    fps=body.fps, encoder=body.encoder, quality=body.quality, gop_size=body.gopSize,
                                    overwrite=body.overwrite,
                                    size=None if body.width is None else (body.width, body.height),
                                    declare=body.declare)

    @app.get("/api/asset-report/movie-file")
    def recreate_movie_options(asset: Annotated[str, Query(max_length=4096)],
                               source: Annotated[str | None, Query(max_length=4096)] = None) -> dict:
        return library.recreate_movie_options(asset, source)

    @app.post("/api/asset-report/movie-file")
    def recreate_movie(body: RecreateMovieBody) -> dict:
        return library.recreate_movie(body.asset, body.source, body.movieFormat, body.fps, body.encoder, body.quality,
                                      body.gopSize, None if body.width is None else (body.width, body.height),
                                      path=body.path, move_keys=body.moveKeys)

    @app.get("/api/asset-report/uses")
    def asset_uses(asset: Annotated[str, Query(max_length=4096)]) -> dict:
        return library.asset_uses(asset)

    @app.post("/api/asset-report/remove")
    def remove_asset(body: RemoveAssetBody) -> dict:
        return library.remove_asset(body.asset, body.confirmUsed)

    @app.get("/api/asset-report/text")
    def text_file(file: Annotated[str, Query(max_length=4096)]) -> dict:
        return library.text_file(file)

    @app.post("/api/asset-report/text")
    def save_text_file(body: TextFileBody) -> dict:
        return library.save_text_file(body.file, body.text, body.revision)

    # The browser game (frontend/src/game) plays the active workspace's game from these.
    @app.get("/api/game/project")
    def game_project() -> dict:
        return GameProject(library).project()

    @app.get("/api/game/data")
    def game_data(file: Annotated[str, Query(max_length=4096)]) -> Response:
        return Response(GameProject(library).data(file), media_type="application/json")

    @app.get("/api/game/file-stamps")
    def game_file_stamps(file: Annotated[list[str], Query()]) -> dict:
        return GameProject(library).stamps(file)

    @app.get("/api/game/cpp")
    def game_cpp(folder: Annotated[str, Query(max_length=4096)]) -> dict:
        return GameProject(library).cpp_files(folder)

    @app.post("/api/game/translate")
    def game_translate(body: GameTranslateBody) -> dict:
        return GameProject(library).translate(body.files)

    @app.get("/api/game/import")
    def game_import_report() -> dict:
        return GameProject(library).import_report()

    @app.post("/api/game/import")
    def game_import(body: GameImportBody) -> dict:
        return GameProject(library).start_import(body.files)

    @app.post("/api/game/sync")
    def game_sync() -> dict:
        return GameProject(library).start_game_sync()

    @app.post("/api/game/view-layout")
    def view_layout(body: ViewLayoutBody) -> dict:
        try:
            image = base64.b64decode(body.image, validate=True)
        except (ValueError, binascii.Error) as error:
            raise AppError("The layout preview must be an image in base64") from error
        return GameProject(library).start_view_layout(body.workspace, image, body.instructions, model=body.model)

    @app.post("/api/game/view-layout/open-preview")
    def open_view_layout_preview(body: ResourceFileBody) -> dict:
        opener(GameProject(library).view_layout_preview_path(body.file))
        return {"opened": True}

    @app.get("/api/game/import-game")
    def game_import_game_report(plugin: Annotated[str | None, Query(max_length=64)] = None) -> dict:
        project = GameProject(library)
        return project.game_import_plan(plugin) if plugin else project.game_imports()

    @app.post("/api/game/import-game")
    def game_import_game(body: GameImportGameBody) -> dict:
        return GameProject(library).start_game_import(body.plugin, body.files, body.copiesOnly)

    @app.post("/api/game/export-agent")
    def game_export_agent(body: GameExportFileBody) -> dict:
        return GameProject(library).start_export_agent(body.id)

    @app.get("/api/game/agent/status")
    def game_agent_status(summary: bool = False) -> dict:
        return agent_status(summary=summary)

    @app.post("/api/game/open-source")
    def game_open_source(body: GameSourceBody) -> dict:
        code_opener(game_source_path(body.file), body.line)
        return {"opened": True}

    @app.post("/api/game/open-export")
    def game_open_export(body: GameExportFileBody) -> dict:
        path = GameProject(library).export_path(body.id, body.file)
        if body.file is None:
            opener(path)
        else:
            code_opener(path, 1)
        return {"opened": True}

    @app.post("/api/game/export")
    def game_export(body: GameExportBody) -> dict:
        return GameProject(library).export(body.name, body.files, body.copies)

    # The game server (egt_gda_sync/game/rng_server.py): the random numbers a workspace's game plays its rounds with,
    # its RNG Queue, which every window of the game's tools shares, and the game's events the tools follow.
    game_server = GameServer()

    def played_game(workspace: Annotated[str | None, Query(max_length=200)] = None) -> str:
        """The workspace whose game a request is about: the page's, which plays the game of the workspace active when it
        loaded; else the active one."""
        if workspace is None:
            return GameProject(library).workspace_id()
        if workspace not in dict(library.workspace_entries()):
            raise AppError(f"Workspace not found: {workspace}", 404)
        return workspace

    PlayedGame = Annotated[str, Depends(played_game)]

    @app.post("/api/game/screenshot")
    def game_screenshot(body: GameScreenshotBody, game: PlayedGame) -> dict:
        try:
            image = base64.b64decode(body.image, validate=True)
        except binascii.Error as error:
            raise AppError("A screenshot comes as a PNG image in base64") from error
        return GameProject(library).save_screenshot(game, image)

    @app.get("/api/game/rng")
    def game_rng_state(game: PlayedGame, revision: Annotated[int | None, Query(ge=0)] = None,
                       after: Annotated[int | None, Query(ge=0)] = None) -> dict:
        # the active workspace too: a page of another's game follows it
        return {**game_server.state(game, revision, after), "active": GameProject(library).workspace_id()}

    @app.post("/api/game/rng/queue")
    def game_rng_add(body: RngSequencesBody, game: PlayedGame) -> dict:
        return game_server.add(game, [sequence.model_dump() for sequence in body.sequences])

    @app.post("/api/game/rng/queue/delete")
    def game_rng_delete(body: RngEntryBody, game: PlayedGame) -> dict:
        return game_server.delete(game, body.id)

    @app.post("/api/game/rng/queue/move")
    def game_rng_move(body: RngMoveBody, game: PlayedGame) -> dict:
        return game_server.move(game, body.id, body.before)

    @app.post("/api/game/rng/queue/clear")
    def game_rng_clear(game: PlayedGame) -> dict:
        return game_server.clear(game)

    @app.post("/api/game/rng/round")
    def game_rng_round(body: RngRoundBody, game: PlayedGame) -> dict:
        return game_server.start_round(game, body.roundType)

    @app.post("/api/game/rng/randoms")
    def game_rng_randoms(body: RngRandomsBody) -> dict:
        return game_server.randoms(body.count, body.maxValue)

    @app.post("/api/game/rng/events")
    def game_rng_event(body: GameEventBody, game: PlayedGame) -> dict:
        return game_server.post_event(game, body.model_dump())

    @app.get("/{path:path}", include_in_schema=False)
    async def frontend_file(path: str) -> Response:
        if path.startswith("api/"):
            return JSONResponse({"error": "Endpoint not found"}, 404)
        if dev:
            if not path:
                return RedirectResponse(ui_url)
            return HTMLResponse(f'<p>Development UI: <a href="{ui_url}">Open EGT GDA Sync</a></p>')
        file = files.get("/" + path) if path else None
        if file is None and not os.path.splitext(path)[1]:
            file = files.get("/index.html")
        if file is None:
            if not path:
                raise AppError("Frontend is not built. Run python scripts/build.py.", 503)
            return JSONResponse({"error": "File not found"}, 404)
        content, mime = file
        return Response(content, media_type=mime, headers={"Content-Security-Policy": APP_CSP})

    return app
