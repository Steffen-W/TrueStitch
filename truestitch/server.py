"""Lokaler Webserver für die Oberfläche. Gerechnet wird in einem eigenen Prozess, siehe ``worker``."""

import asyncio
import base64
import hashlib
import http.client
import json
import pickle
import socket
import sys
import tempfile
import time
import webbrowser
from collections.abc import Callable
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Any, Literal

import uvicorn
from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from truestitch import calibration, data_path, plate, rules, sheet
from truestitch.digitize import Report, digitize
from truestitch.download import engine_dir
from truestitch.live import Live
from truestitch.plan import TooLargeError, blocks_to_json
from truestitch.profiles import DEFAULT_MATERIAL, Profiles, materials
from truestitch.reader import read
from truestitch.settings import Settings
from truestitch.worker import Abandoned, Worker

HOST, PORT = "127.0.0.1", 8880
WEB_DIR = Path(__file__).parent / "web"
EXAMPLE = data_path("beispiele") / "truestitch.svg"
FOREIGN_SUFFIXES = {".pes", ".dst", ".exp", ".jef", ".vp3"}
# Sonst zeigt der Browser nach einer Aktualisierung die alte Seite.
ALWAYS_FRESH = {"Cache-Control": "no-cache"}

MAX_UPLOAD_BYTES = 20_000_000  # genug für jede Zeichnung, die sich sticken lässt
LIVE_WAIT_S = 25  # so lange wartet eine Anfrage auf Neues, bevor die Seite wieder fragt

Upload = Annotated[bytes, Body(media_type="application/octet-stream")]


def _build() -> str:
    """Version und Stand des Quellcodes. Nur ein gleicher Stand rechnet sicher gleich."""
    code = b"".join(file.read_bytes() for file in sorted(Path(__file__).parent.glob("*.py")))
    return f"{version('truestitch')}-{hashlib.sha256(code).hexdigest()[:8]}"


BUILD = _build()  # gleich beim Start, denn später könnte der Quellcode ein anderer sein


async def refuse_foreign_pages(request: Request) -> None:
    """Sonst könnte jede Webseite, die gerade offen ist, hier Aufträge abgeben und Messwerte ändern."""
    origin = request.headers.get("origin")  # schickt jeder Browser mit, die Kommandozeile nicht
    if request.method != "GET" and origin not in (None, f"http://{request.headers['host']}"):
        raise HTTPException(403, "Das darf nur die Seite von TrueStitch selbst.")


app = FastAPI(
    title="TrueStitch",
    docs_url=None,
    redoc_url=None,
    max_body_size=MAX_UPLOAD_BYTES,
    dependencies=[Depends(refuse_foreign_pages)],
)
# Fremde Webseiten sollen den lokalen Server nicht über einen eigenen Namen ansprechen können.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.state.is_stopping = lambda: False
worker = Worker()
live = Live()

KEPT_ANSWERS = 8
answers: dict[bytes, bytes] = {}  # die zuletzt benutzten Ergebnisse, das neueste am Ende


@app.exception_handler(ValueError)
async def explain(_request: Request, error: Exception) -> Response:
    return Response(_explained(error), status_code=422, media_type="application/json")


def _explained(error: Exception) -> bytes:
    answer: dict[str, Any] = {"detail": str(error)}
    if isinstance(error, TooLargeError):
        answer["fitting_width_mm"] = error.fitting_width_mm
    return json.dumps(answer).encode()


@app.exception_handler(calibration.Conflict)
async def refuse(_request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=409)


@app.exception_handler(Abandoned)
async def forget(_request: Request, _error: Exception) -> Response:
    return Response(status_code=499)  # sieht niemand mehr


@app.get("/api/materials")
async def get_materials() -> dict[str, Any]:
    return {"labels": materials(), "default": DEFAULT_MATERIAL}


@app.get("/api/example")
async def get_example() -> FileResponse:
    return FileResponse(EXAMPLE, media_type="image/svg+xml", headers=ALWAYS_FRESH)


@app.get("/api/calibration")
async def get_calibration(material: str) -> dict[str, Any]:
    return calibration.describe(material)


@app.post("/api/calibration")
async def set_calibration(material: str, revision: str, readings: calibration.Readings) -> dict[str, Any]:
    dropped = calibration.save(material, readings, revision)
    return calibration.describe(material) | {"dropped": dropped}


@app.get("/api/plate")
async def get_plate(material: str, number: int) -> dict[str, Any]:
    """Testplatte als Zeichnung für die Vorschau und wo die Ablesungen darauf liegen."""
    built = plate.build(number, calibration.load(material))
    return {"svg": built.svg().decode(), "readings": {name: asdict(place) for name, place in built.readings.items()}}


class PlanRequest(Settings):
    job: str
    material: str
    width_mm: float | None = None
    plate: int | None = None  # statt der hochgeladenen Zeichnung eine Testplatte in Originalgröße
    name: str = "motiv.svg"
    origin: Literal["page", "cli"] = "page"  # von der Kommandozeile zeigen es alle offenen Seiten

    def options(self) -> dict[str, Any]:
        """Stoff, Breite und Feineinstellungen, soweit gewählt."""
        return self.model_dump(exclude_defaults=True, exclude={"job", "plate", "name", "origin"})


@app.post("/api/plan")
async def make_plan(request: Request, query: Annotated[PlanRequest, Query()], svg: Upload = b"") -> Response:
    """Stichplan und PES zusammen: So lädt man genau das herunter, was man sieht."""
    motif = {
        "name": query.name,
        "origin": query.origin,
        "options": query.options(),
        "svg": base64.b64encode(svg).decode(),
    }
    if query.origin == "page":
        if query.plate is None:
            live.motif = motif
        return Response(await _compute(request, query.job, _plan, *_order(query, svg)), media_type="application/json")
    with live.work(query.name):
        try:
            status, answer = 200, await _compute(request, query.job, _plan, *_order(query, svg))
        except ValueError as error:
            status, answer = 422, _explained(error)
        live.show(motif, status, answer)
    return Response(answer, status_code=status, media_type="application/json")


def plan_here(query: PlanRequest, svg: bytes) -> tuple[int, bytes]:
    """Dieselbe Antwort wie ``/api/plan``, aber ohne Server."""
    try:
        return 200, _plan(lambda *_: None, *_order(query, svg))
    except ValueError as error:
        return 422, _explained(error)


def _order(query: PlanRequest, svg: bytes) -> tuple[bytes, Profiles, dict[str, Any], float | None, dict[str, Profiles]]:
    """Alles, was ``_plan`` braucht."""
    profiles, state = calibration.load_with_state(query.material)
    calibrated = {name: state[name] for name in ("status", "date")}
    if query.plate is None:
        return svg, query.apply(profiles), calibrated, query.width_mm, {}
    built = plate.build(query.plate, profiles)
    return built.svg(), profiles, calibrated, None, built.variants


@app.get("/api/live")
async def get_live(request: Request, since: int | None = None) -> dict[str, Any]:
    """Was die Kommandozeile seit Nummer ``since`` getan hat, wartet auf Neues. Ohne ``since``: der Stand jetzt."""
    end = time.monotonic() + LIVE_WAIT_S
    while since is not None and live.number <= since and time.monotonic() < end:
        if app.state.is_stopping() or await request.is_disconnected():
            break
        await asyncio.sleep(0.1)
    return {"build": BUILD, **live.news(since)}


@app.get("/api/progress")
async def get_progress(job: str) -> tuple[str, int, int] | None:
    """Nur für den eigenen Auftrag, denn es können mehrere Fenster offen sein."""
    return worker.progress if worker.job_id == job else None


@app.post("/api/read")
async def read_foreign(request: Request, name: str, data: Upload = b"") -> Response:
    suffix = Path(name).suffix.lower()
    if suffix not in FOREIGN_SUFFIXES:
        raise ValueError("Bitte eine SVG wählen. Zum Vergleichen gehen auch PES, DST, EXP, JEF und VP3.")
    return Response(await _compute(request, "", _read, data, suffix), media_type="application/json")


async def _compute[*Args](request: Request, job_id: str, job: Callable[[Report, *Args], bytes], *args: *Args) -> bytes:
    """Rechnet, solange der Browser wartet und TrueStitch nicht beendet wird.

    Der Rechenprozess liefert fertiges JSON, damit große Stichpläne den Server nicht aufhalten.
    Was schon einmal herauskam, etwa bei einer früheren Breite, ist sofort da.
    """

    async def is_abandoned() -> bool:
        return app.state.is_stopping() or await request.is_disconnected()

    key = hashlib.sha256(pickle.dumps((job.__name__, args))).digest()
    answer = answers.pop(key, None) or await worker.run(job_id, is_abandoned, job, *args)
    answers[key] = answer
    if len(answers) > KEPT_ANSWERS:
        del answers[next(iter(answers))]
    return answer


def _plan(
    report: Report,
    svg: bytes,
    profiles: Profiles,
    calibrated: dict[str, Any],
    width_mm: float | None,
    variants: dict[str, Profiles],
) -> bytes:
    with tempfile.TemporaryDirectory(prefix="truestitch-") as folder:
        source, pes = Path(folder) / "motiv.svg", Path(folder) / "motiv.pes"
        source.write_bytes(svg)
        result = digitize(source, profiles, width_mm, report, variants)
        report("pes", 0, 0)
        result.write(pes)
        # Auf den Testplatten ist Absicht, was sonst auffiele.
        findings = [] if variants else rules.check(result.plan, profiles)
        extra = {
            "findings": [asdict(finding) for finding in findings],
            "size_mm": result.plan.size_mm(),
            "pes": base64.b64encode(pes.read_bytes()).decode(),
            "sheet": sheet.describe(result.plan, profiles),
            "settings": Settings.of(profiles).model_dump(exclude={"coverage"}),  # steckt in fill_spacing_mm
            "calibration": calibrated,
        }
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
        if not is_truestitch():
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


def ask(method: str, path: str, body: bytes | None = None, timeout: float | None = None) -> tuple[int, bytes]:
    """Fragt das TrueStitch, das auf diesem Rechner schon läuft. Ohne urllib, denn das ginge über einen Proxy."""
    connection = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
    try:
        connection.request(method, path, body, {"Content-Type": "application/octet-stream"})
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def is_truestitch() -> bool:
    """Ob den Anschluss ein TrueStitch belegt, egal in welcher Version."""
    try:
        return b"<title>TrueStitch</title>" in ask("GET", "/", timeout=5)[1]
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
