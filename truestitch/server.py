"""Lokaler Webserver für die Oberfläche. Gerechnet wird in einem eigenen Prozess, siehe ``worker``."""

import base64
import http.client
import json
import socket
import sys
import tempfile
import urllib.request
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

import uvicorn
from fastapi import Body, FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from truestitch import data_path
from truestitch.digitize import Report, digitize
from truestitch.download import engine_dir
from truestitch.plan import blocks_to_json
from truestitch.profiles import DEFAULT_MATERIAL, Profiles, materials
from truestitch.reader import read
from truestitch.worker import Abandoned, Worker

HOST, PORT = "127.0.0.1", 8880
WEB_DIR = Path(__file__).parent / "web"
EXAMPLE = data_path("beispiele") / "truestitch.svg"
FOREIGN_SUFFIXES = {".pes", ".dst", ".exp", ".jef", ".vp3"}
# Sonst zeigt der Browser nach einer Aktualisierung die alte Seite.
ALWAYS_FRESH = {"Cache-Control": "no-cache"}

MAX_UPLOAD_BYTES = 20_000_000  # genug für jede Zeichnung, die sich sticken lässt

Upload = Annotated[bytes, Body(media_type="application/octet-stream")]

app = FastAPI(title="TrueStitch", docs_url=None, redoc_url=None, max_body_size=MAX_UPLOAD_BYTES)
# Fremde Webseiten sollen den lokalen Server nicht über einen eigenen Namen ansprechen können.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.state.is_stopping = lambda: False
worker = Worker()


@app.exception_handler(ValueError)
async def explain(_request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=422)


@app.exception_handler(Abandoned)
async def forget(_request: Request, _error: Exception) -> Response:
    return Response(status_code=499)  # sieht niemand mehr


@app.get("/api/materials")
async def get_materials() -> dict[str, Any]:
    return {"labels": materials(), "default": DEFAULT_MATERIAL}


@app.get("/api/example")
async def get_example() -> FileResponse:
    return FileResponse(EXAMPLE, media_type="image/svg+xml", headers=ALWAYS_FRESH)


@app.post("/api/plan")
async def make_plan(
    request: Request, job: str, material: str, width_mm: float | None = None, svg: Upload = b""
) -> Response:
    """Stichplan und PES zusammen: So lädt man genau das herunter, was man sieht."""
    return await _compute(request, job, _plan, svg, material, width_mm)


@app.get("/api/progress")
async def get_progress(job: str) -> tuple[str, int, int] | None:
    """Nur für den eigenen Auftrag, denn es können mehrere Fenster offen sein."""
    return worker.progress if worker.job_id == job else None


@app.post("/api/read")
async def read_foreign(request: Request, name: str, data: Upload = b"") -> Response:
    suffix = Path(name).suffix.lower()
    if suffix not in FOREIGN_SUFFIXES:
        raise ValueError("Bitte eine SVG wählen. Zum Vergleichen gehen auch PES, DST, EXP, JEF und VP3.")
    return await _compute(request, "", _read, data, suffix)


async def _compute[*Args](
    request: Request, job_id: str, job: Callable[[Report, *Args], bytes], *args: *Args
) -> Response:
    """Rechnet, solange der Browser wartet und TrueStitch nicht beendet wird.

    Der Rechenprozess liefert fertiges JSON, damit große Stichpläne den Server nicht aufhalten.
    """

    async def is_abandoned() -> bool:
        return app.state.is_stopping() or await request.is_disconnected()

    return Response(await worker.run(job_id, is_abandoned, job, *args), media_type="application/json")


def _plan(report: Report, svg: bytes, material: str, width_mm: float | None) -> bytes:
    with tempfile.TemporaryDirectory(prefix="truestitch-") as folder:
        source, pes = Path(folder) / "motiv.svg", Path(folder) / "motiv.pes"
        source.write_bytes(svg)
        result = digitize(source, Profiles.load(material), width_mm, report)
        report("pes", 0, 0)
        result.write(pes)
        extra = {"size_mm": result.plan.size_mm(), "pes": base64.b64encode(pes.read_bytes()).decode()}
        return json.dumps(result.plan.to_json() | extra).encode()


def _read(_report: Report, data: bytes, suffix: str) -> bytes:
    with tempfile.TemporaryDirectory(prefix="truestitch-") as folder:
        path = Path(folder) / f"datei{suffix}"
        path.write_bytes(data)
        return json.dumps({"blocks": blocks_to_json(read(path))}).encode()


class _Page(StaticFiles):
    def file_response(self, *args: Any, **kwargs: Any) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers.update(ALWAYS_FRESH)
        return response


app.mount("/", _Page(directory=WEB_DIR, html=True))


def run() -> None:
    url = f"http://{HOST}:{PORT}"
    listener = _listen()
    if listener is None:
        if not _is_truestitch(url):
            raise RuntimeError(f"Ein anderes Programm belegt den Anschluss {PORT}. Bitte beenden und neu starten.")
        print(f"TrueStitch läuft schon: {url}")
        webbrowser.open(url)
        return
    with listener:
        engine_dir()  # vor dem Öffnen der Seite, denn der erste Start lädt noch Dateien
        worker.start()
        print(f"TrueStitch läuft: {url}\nZum Beenden dieses Fenster schließen oder Strg+C drücken.", flush=True)
        webbrowser.open(url)
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        app.state.is_stopping = lambda: server.should_exit
        server.run(sockets=[listener])


def _is_truestitch(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=5) as page:
            return b"<title>TrueStitch</title>" in page.read()
    except (OSError, http.client.HTTPException):  # HTTPException: das andere Programm spricht kein HTTP
        return False


def _listen() -> socket.socket | None:
    """Belegt den Anschluss sofort, damit die Seite nie schneller ist als der Server. None: schon belegt."""
    listener = socket.socket()
    if sys.platform != "win32":  # unter Windows dürften sich sonst zwei Programme den Anschluss teilen
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        listener.bind((HOST, PORT))
        listener.listen()
    except OSError:
        listener.close()
        return None
    return listener
