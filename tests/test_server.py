"""Die Schnittstelle zwischen Seite und Programm."""

import asyncio
import base64
import os
import tempfile
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from truestitch.digitize import Report
from truestitch.server import EXAMPLE, MAX_UPLOAD_BYTES, app
from truestitch.worker import Abandoned, Worker

client = TestClient(app, base_url="http://localhost")
SVG = EXAMPLE.read_bytes()
SHIRT = {"job": "1", "material": "tshirt_jersey"}


def test_page_and_materials() -> None:
    page = client.get("/")
    assert "TrueStitch" in page.text
    assert page.headers["cache-control"] == "no-cache"
    assert client.get("/api/materials").json()["labels"]["tshirt_jersey"] == "T-Shirt"
    assert client.get("/api/example").content == SVG


def test_plan_uses_width() -> None:
    plan = client.post("/api/plan", params=SHIRT | {"width_mm": "50"}, content=SVG).json()
    assert round(plan["page_mm"][0], 6) == 50
    assert len(plan["blocks"]) == 2


def test_known_result_is_not_computed_again(monkeypatch: pytest.MonkeyPatch) -> None:
    def ask(width: int) -> dict[str, Any]:
        answer: dict[str, Any] = client.post("/api/plan", params=SHIRT | {"width_mm": width}, content=SVG).json()
        return answer

    first, _ = ask(51), ask(52)
    monkeypatch.setattr(Worker, "run", None)
    assert ask(51) == first


def test_findings_reach_the_page() -> None:
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="60mm" height="60mm" viewBox="0 0 60 60">'
    for x in (20, 22.3):
        svg += f'<path d="M{x} 10V40" stroke="#d02020" stroke-width="1.6"/>'
    (finding,) = client.post("/api/plan", params=SHIRT, content=f"{svg}</svg>".encode()).json()["findings"]
    assert finding["rule"] == "needle_gap_min_mm"
    assert set(finding["places"][0]) == {"left", "top", "right", "bottom"}
    assert client.post("/api/plan", params=SHIRT, content=SVG).json()["findings"] == []


def test_progress_belongs_to_one_job() -> None:
    client.post("/api/plan", params=SHIRT, content=SVG)
    assert client.get("/api/progress", params={"job": "1"}).json()[0] == "pes"
    assert client.get("/api/progress", params={"job": "2"}).json() is None


def test_downloaded_pes_can_be_read_again() -> None:
    pes = base64.b64decode(client.post("/api/plan", params=SHIRT, content=SVG).json()["pes"])
    blocks = client.post("/api/read", params={"name": "a.PES"}, content=pes).json()["blocks"]
    assert len(blocks) == 2


def test_errors_are_explained() -> None:
    for path, params in [("/api/plan", SHIRT), ("/api/read", {"name": "a.pes"}), ("/api/read", {"name": "a.txt"})]:
        for content in (b"Unsinn", b""):
            answer = client.post(path, params=params, content=content)
            assert answer.status_code == 422
            assert isinstance(answer.json()["detail"], str)


def test_too_large_motif_comes_with_a_width_that_fits() -> None:
    answer = client.post("/api/plan", params=SHIRT | {"width_mm": "600"}, content=SVG)
    assert answer.status_code == 422
    width = answer.json()["fitting_width_mm"]
    assert f"auf {width} mm" in answer.json()["detail"]
    assert client.post("/api/plan", params=SHIRT | {"width_mm": width}, content=SVG).status_code == 200


def test_huge_upload_is_refused() -> None:
    assert client.post("/api/plan", params=SHIRT, content=b" " * (MAX_UPLOAD_BYTES + 1)).status_code == 413


def test_material_is_no_path() -> None:
    answer = client.post("/api/plan", params=SHIRT | {"material": "../maschine/brother_nv880e"}, content=SVG)
    assert "Unbekannter Stoff" in answer.json()["detail"]


def test_other_host_names_are_refused() -> None:
    assert client.get("/", headers={"host": "example.com"}).status_code == 400


def test_other_pages_are_refused() -> None:
    for origin, status in [("http://example.com", 403), ("null", 403), ("http://localhost", 200)]:
        assert client.post("/api/plan", params=SHIRT, content=SVG, headers={"origin": origin}).status_code == status


async def _waiting() -> bool:
    return False


def _gone_after(checks: int) -> Callable[[], Awaitable[bool]]:
    answers = iter([False] * checks)

    async def is_gone() -> bool:
        return next(answers, True)

    return is_gone


def _crash(_report: Report) -> None:
    os._exit(1)


def _sleep(_report: Report) -> None:
    time.sleep(60)


def _temporary_folder(_report: Report) -> str:
    return tempfile.mkdtemp()


def _double(report: Report, number: int) -> int:
    report("stitches", 0, 1)
    return 2 * number


def test_worker_survives_a_crash_and_can_be_stopped() -> None:
    async def scenario() -> None:
        worker = Worker()
        with pytest.raises(ValueError, match="abgebrochen"):
            await worker.run("1", _waiting, _crash)
        assert await worker.run("1", _waiting, _double, 1) == 2
        assert worker.progress == ("stitches", 0, 1)
        folder = Path(await worker.run("1", _waiting, _temporary_folder))
        assert folder.is_dir()
        with pytest.raises(Abandoned):  # noch vor dem Start: Der Prozess läuft weiter
            await worker.run("1", _gone_after(0), _sleep)
        assert folder.is_dir()
        with pytest.raises(Abandoned):
            await worker.run("1", _gone_after(3), _sleep)
        assert not folder.parent.exists()
        assert await worker.run("1", _waiting, _double, 2) == 4
        worker.stop()

    start = time.monotonic()
    asyncio.run(scenario())
    assert time.monotonic() - start < 50
