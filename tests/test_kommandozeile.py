"""Die Kommandozeile, allein und zusammen mit einer laufenden Oberfläche."""

import io
import json
import os
import sys
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import filelock
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from truestitch import calibration, command, guide, server
from truestitch.__main__ import main
from truestitch.live import Live

client = TestClient(server.app, base_url="http://localhost")
SVG = str(server.EXAMPLE)
Calibrate = Callable[..., dict[str, Any]]


@pytest.fixture(autouse=True)
def in_empty_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def page(monkeypatch: pytest.MonkeyPatch) -> None:
    """Eine laufende Oberfläche."""

    def ask(method: str, path: str, body: bytes | None = None, timeout: float | None = None) -> tuple[int, bytes]:
        answer = client.request(method, path, content=body)
        return answer.status_code, answer.content

    monkeypatch.setattr(server, "ask", ask)
    monkeypatch.setattr(server, "live", Live())


def run(monkeypatch: pytest.MonkeyPatch, *args: str) -> int:
    monkeypatch.setattr(sys, "argv", ["truestitch", *args])
    try:
        return main()
    except SystemExit as end:  # so endet argparse
        assert isinstance(end.code, int)
        return end.code


def test_redirected_output_under_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    Path("text.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="40mm" height="40mm" viewBox="0 0 40 40">'
        '<rect width="20" height="20"/><text y="30">A</text></svg>',
        encoding="utf-8",
    )
    written = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(written, encoding="cp1252", write_through=True))
    assert run(monkeypatch, "text.svg") == 0
    assert "→" in written.getvalue().decode()


def test_report_and_pictures(monkeypatch: pytest.MonkeyPatch, capfdbinary: pytest.CaptureFixture[bytes]) -> None:
    narrow = ["--breite", "30", "--einstellung", "satin_spacing_mm=0.8"]
    assert run(monkeypatch, SVG, "--json", *narrow, "--ausschnitt=-9,-9,-5,-7") == 0
    report = json.loads(capfdbinary.readouterr().out)
    assert report["page_mm"][0] == 30
    assert report["settings"]["satin_spacing_mm"] == 0.8
    assert report["findings"][0]["number"] == 1
    shaft = next(shape for shape in report["shapes"] if shape["id"] == "nadel_schaft")
    assert shaft["type"] == "running"
    assert shaft["box_mm"][0] == pytest.approx(28, abs=0.2)
    assert Path(report["files"]["pes"]).read_bytes()[:4] == b"#PES"
    whole, nothing = (Image.open(report["files"][name]).convert("RGB") for name in ("png", "section_png"))
    assert (255, 106, 0) in {color for _, color in whole.getcolors(1 << 24) or []}  # Rahmen des Hinweises
    assert nothing.size[0] > nothing.size[1]


@pytest.mark.parametrize(
    ("args", "code", "text"),
    [
        ([SVG, "--breite", "600"], 1, "auf 375 mm"),
        (["fehlt.svg"], 2, "nicht lesen"),
        ([SVG, "--einstellung", "dichte=1"], 2, "satin_spacing_mm"),
        ([SVG, "--einstellung", "satin_spacing_mm=5"], 2, "0.2 bis 1"),
        ([SVG, "--ausschnitt=5,5,1,1"], 2, "--ausschnitt=10,5,25,15"),
        ([SVG, "--ausschnitt=0,0,1e9,1e9"], 2, "kein Ausschnitt"),
        ([SVG, "--weiter"], 2, "entweder"),
        (["--weiter"], 2, "laufende Oberfläche"),
        (["--json"], 2, "entweder"),
        (["--stand"], 2, "tshirt_jersey"),
        (["--platte", "4", "--stoff", "pique"], 2, "4"),
        (["--platte", "1", "--stand", "--stoff", "pique"], 2, "nur eines"),
        (["--platte", "1", "--stoff", "pique", "--breite", "50"], 2, "--ausgabe"),
        ([SVG, "--ablesung", "note=blau", "--stoff", "pique"], 2, "--ausgabe"),
        (["--stoff", "pique", "--ablesung", "wedge13=7"], 2, "wedge1 bis wedge12"),
        (["--stoff", "pique", "--ablesung", "wedge1=7,2"], 2, "0 bis 14"),
        (["--stoff", "pique", "--ablesung", "satin_field"], 2, "satin_field=WERT"),
        (["--stoff", "pique", "--ablesung", "wedge1=8", "--ablesung", "wedge1=9"], 2, "nur einmal angeben: wedge1"),
        (["--stoff", "pique", "--ablesung", "satin_field=6"], 2, "1 bis 5"),
        (["--stoff", "pique", "--ablesung", "satin_field=nan"], 2, "1 bis 5"),
    ],
)
def test_problems_are_explained(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], args: list[str], code: int, text: str
) -> None:
    assert run(monkeypatch, *args) == code
    output = capsys.readouterr()
    assert text in output.err
    assert output.out == ""


def test_result_stays_beside_the_drawing(
    monkeypatch: pytest.MonkeyPatch, capfdbinary: pytest.CaptureFixture[bytes]
) -> None:
    """Neben der SVG liegt oft das Original als PNG, das darf nicht verschwinden."""
    for name, content in {"logo.svg": server.EXAMPLE.read_bytes(), "logo.png": b"a", "logo.pes": b"b"}.items():
        Path(name).write_bytes(content)
    assert run(monkeypatch, "logo.svg", "--ausgabe", ".") == 0
    assert (Path("logo.png").read_bytes(), Path("logo.pes").read_bytes()) == (b"a", b"b")

    capfdbinary.readouterr()
    assert run(monkeypatch, "logo.svg", "--json", "--ausgabe", "logo.png") == 1  # das ist kein Ordner
    report = json.loads(capfdbinary.readouterr().out)
    assert not report["ok"]
    assert "logo.png" in report["error"]


def _news(since: int | None = None) -> dict[str, Any]:
    answer: dict[str, Any] = client.get("/api/live", params={} if since is None else {"since": since}).json()
    return answer


def test_open_page_shows_the_result(monkeypatch: pytest.MonkeyPatch, page: None) -> None:
    monkeypatch.setattr(server, "LIVE_WAIT_S", 0)
    alone = server.plan_here(server.PlanRequest(job="1", material="pique", width_mm=50), server.EXAMPLE.read_bytes())
    assert run(monkeypatch, SVG, "--stoff", "pique", "--breite", "50") == 0
    news = _news(0)
    assert news["result"]["options"] == {"material": "pique", "width_mm": 50}
    assert json.loads(news["result"]["answer"]) == json.loads(alone[1])
    assert _news(news["number"])["result"] is None  # nicht zweimal

    assert run(monkeypatch, SVG, "--breite", "600") == 1
    news = _news(news["number"])
    assert (news["result"]["status"], news["running"]) == (422, None)


def test_continue_with_what_the_page_shows(
    monkeypatch: pytest.MonkeyPatch, page: None, capfdbinary: pytest.CaptureFixture[bytes]
) -> None:
    shown = {"job": "1", "name": "blume.svg", "material": "webstoff", "width_mm": "40", "underlay": "false"}
    client.post("/api/plan", params=shown, content=server.EXAMPLE.read_bytes())
    client.post("/api/plan", params={"job": "1", "material": "pique", "plate": 1})  # eine Testplatte ist kein Motiv
    assert (
        run(monkeypatch, "--weiter", "--json", "--einstellung", "underlay=", "--einstellung", "satin_from_mm=1.5") == 0
    )
    report = json.loads(capfdbinary.readouterr().out)
    assert (report["svg"], report["material"]["id"], report["page_mm"][0]) == ("blume.svg", "webstoff", 40)
    assert (report["settings"]["underlay"], report["settings"]["satin_from_mm"]) == (True, 1.5)
    assert report["in_browser"]


def test_edits_travel_between_page_and_command_line(
    monkeypatch: pytest.MonkeyPatch, page: None, capfdbinary: pytest.CaptureFixture[bytes]
) -> None:
    edits = [{"form": "a", "cut": [[20.0, 5.0], [20.0, 8.0]]}, {"form": "a", "at": [30.0, 6.0], "stitch": "fill"}]
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="60mm" height="40mm" viewBox="0 0 60 40">
        <path id="a" d="M5 5H35V8H5Z"/>
        <metadata><nacharbeit xmlns="urn:truestitch">{json.dumps(edits)}</nacharbeit></metadata></svg>""".encode()
    client.post("/api/plan", params={"job": "1", "name": "logo.svg", "material": "pique"}, content=svg)
    assert run(monkeypatch, "--weiter", "--json") == 0
    report = json.loads(capfdbinary.readouterr().out)
    assert Path(report["files"]["svg"]).read_bytes() == svg
    assert report["edits"] == edits
    assert [(part["type"], part.get("stitch")) for part in report["parts"]] == [("satin", None), ("fill", "fill")]
    assert run(monkeypatch, report["files"]["svg"]) == 0
    assert json.loads(_news(0)["result"]["answer"])["edits"] == edits


def test_other_version_is_not_used(
    monkeypatch: pytest.MonkeyPatch, page: None, capsys: pytest.CaptureFixture[str]
) -> None:
    news = _news() | {"build": "alt"}
    monkeypatch.setattr(server, "ask", lambda _method, path, **_: (200, json.dumps(news).encode()))
    monkeypatch.setattr(server, "is_truestitch", lambda: True)
    assert run(monkeypatch, SVG) == 0
    assert "neu starten" in capsys.readouterr().err


def test_abandoned_work_is_cleared() -> None:
    live = Live()
    with pytest.raises(KeyboardInterrupt), live.work("logo.svg"):
        assert live.news(0)["running"] == "logo.svg"
        raise KeyboardInterrupt
    assert live.news(0)["running"] is None


def test_shapes_keep_their_names() -> None:
    svg = b"""<svg xmlns="http://www.w3.org/2000/svg" width="60mm" height="40mm" viewBox="0 0 60 40">
        <path d="M5 5H35V8H21V30H18V8H5Z"/><path id="a" d="M40 5V35M45 5V35" stroke="blue" stroke-width="2"/></svg>"""

    def names(**chosen: Any) -> list[str]:
        query = server.PlanRequest.model_validate({"job": "1", "material": "pique"} | chosen)
        return [shape["id"] for shape in command._shapes(json.loads(server.plan_here(query, svg)[1]))]

    assert names() == names(width_mm=70) == names(material="webstoff", fill_spacing_mm=0.5)
    assert names() == ["form1-1", "form1-2", "a-1", "a-2"]
    assert names(narrow_as_satin=False) == ["form1", "a-1", "a-2"]


@pytest.fixture
def calibrate(monkeypatch: pytest.MonkeyPatch, capfdbinary: pytest.CaptureFixture[bytes]) -> Calibrate:
    """Ein Aufruf für Piqué, zurück kommt das JSON."""

    def call(*args: str, code: int = 0) -> dict[str, Any]:
        capfdbinary.readouterr()
        assert run(monkeypatch, "--stoff", "pique", "--json", *args) == code
        answer: dict[str, Any] = json.loads(capfdbinary.readouterr().out)
        return answer

    return call


def _entries(names: Iterable[str], value: str) -> list[str]:
    return [f"--ablesung={name}={value}" for name in names]


def _open(answer: dict[str, Any]) -> list[str]:
    return [question["name"] for question in answer["questions"]]


def _next(answer: dict[str, Any]) -> tuple[str, int | None]:
    return answer["next"]["action"], answer["next"]["plate"]


def test_whole_calibration(calibrate: Calibrate) -> None:
    """Allein mit dem, was in der Antwort steht: Platte schreiben, Fragen beantworten, bis es fertig ist."""
    answer = calibrate("--stand")
    assert (_next(answer), answer["readings"], answer["material"]["calibration"]) == (("stitch", 1), {}, "none")
    assert answer["supplies"]["Vlies"] == "Schneidvlies, 1 Lage"
    done, texts = [], []
    for value in ("3", "7,5", "13", "8.5", "10"):  # Kontrolle erst nicht bestanden, dann nach dem zweiten Mal
        step = _next(answer)
        done.append(step)
        texts.append(answer["next"]["text"])
        written = calibrate("--platte", str(step[1]))
        assert written["files"]["pes"] == f"ausgabe/platte{step[1]}-pique.pes".replace("/", os.sep)
        assert Path(written["files"]["pes"]).read_bytes()[:4] == b"#PES"
        assert Image.open(written["files"]["png"]).size[0] > 1000
        assert (written["notes"], _open(written)) == ([], _open(answer))
        answer = calibrate(*_entries(_open(written), value))
    assert done == [("stitch", 1), ("stitch", 2), ("stitch", 3), ("repeat", 2), ("stitch", 3)]
    assert texts[3].startswith("Bis zu 0,30 mm daneben, im Mittel zu breit.")
    assert (_next(answer), answer["questions"]) == (("done", None), [])
    assert answer["next"]["text"].startswith("Bestanden")
    assert answer["summary"].startswith("Mit Messwerten vom")
    assert (answer["readings"]["wedge1"], answer["readings"]["second_wedge12"]) == (7.5, 8.5)
    assert calibration.describe("pique")["is_passed"]


def test_single_readings_change_and_disappear(calibrate: Calibrate) -> None:
    answer = calibrate(
        "--ablesung", "satin_field=3", "--ablesung", "fill_wedge=7,5", "--ablesung", "note=Garn a=b, rot"
    )
    assert answer["readings"] == {"satin_field": 3, "fill_wedge": 7.5, "note": "Garn a=b, rot"}
    assert (_next(answer), _open(answer)) == (("read", 1), ["line_field", "fill_field"])
    answer = calibrate("--ablesung", "fill_wedge=", "--ablesung", "line_field=0")
    assert answer["readings"] == {"satin_field": 3, "line_field": 0, "note": "Garn a=b, rot"}
    assert calibrate("--stand") == answer


def test_problems_while_calibrating(calibrate: Calibrate) -> None:
    calibrate("--ablesung", "satin_field=3")
    answer = calibrate("--ablesung", "wedge1=14", "--ablesung", "wedge2=2", code=1)
    assert not answer["ok"]
    assert "Keil 1 und 2 passen nicht zusammen" in answer["error"]
    assert calibrate("--stand")["readings"] == {"satin_field": 3}

    calibrate(*_entries([f"wedge{number}" for number in range(1, 13)], "8"))
    calibrate("--ablesung", "control1=10")
    answer = calibrate("--ablesung", "satin_field=2")
    assert (answer["readings"], answer["notes"]) == ({"satin_field": 2}, [guide.SATIN_CHANGED])
    assert calibrate("--stand")["notes"] == []

    calibrate("--ablesung", "satin_field=")
    assert "zuerst Platte 1" in calibrate("--platte", "2")["notes"][0]


def test_two_attempts_that_do_not_match(calibrate: Calibrate) -> None:
    calibrate(*_entries(["fill_wedge", "satin_field", "line_field", "fill_field"], "3"))
    calibrate(*_entries([f"wedge{number}" for number in range(1, 13)], "8"))
    answer = calibrate(
        "--ablesung=second_wedge1=13", *_entries([f"second_wedge{number}" for number in range(3, 13)], "8")
    )
    assert [note[:22] for note in answer["notes"]] == ["Keil 1: Die beiden Mal", "Vom 2. Mal fehlt noch "]
    assert calibrate("--ablesung=second_wedge1=8", "--ablesung=second_wedge2=8")["notes"] == []
    answer = calibrate("--ablesung=wedge5=", "--ablesung=second_wedge5=", "--ablesung=second_wedge2=")
    assert (_next(answer), _open(answer)) == (("read", 2), ["wedge5"])
    assert answer["next"]["text"].startswith("Gespeichert, es fehlt noch Keil 5.")


def test_simultaneous_calls_lose_nothing() -> None:
    def enter(number: int) -> None:
        calibration.change("pique", {f"wedge{number}": "8"})

    with ThreadPoolExecutor(12) as pool:
        list(pool.map(enter, range(1, 13)))
    assert calibration.describe("pique")["readings"]["wedges"] == [[8] * 12]


def test_someone_else_is_saving(monkeypatch: pytest.MonkeyPatch, calibrate: Calibrate) -> None:
    def wait(*_args: Any, **_kwargs: Any) -> None:
        raise filelock.Timeout("pique.lock")

    monkeypatch.setattr(filelock.FileLock, "acquire", wait)
    assert calibrate("--ablesung", "line_field=2", code=1)["error"].startswith("Gerade speichert ein anderes")


def test_calibrating_beside_an_open_page(monkeypatch: pytest.MonkeyPatch, calibrate: Calibrate) -> None:
    params = {"material": "pique", "revision": client.get("/api/calibration?material=pique").json()["revision"]}
    calibrate("--ablesung", "satin_field=2")
    assert client.post("/api/calibration", params=params, json={"fill_wedge": 7}).status_code == 409  # nichts verloren
    params["revision"] = client.get("/api/calibration?material=pique").json()["revision"]
    client.post("/api/calibration", params=params, json={"satin_field": 2, "fill_wedge": 7})
    assert calibrate("--ablesung", "line_field=1")["readings"] == {"satin_field": 2, "fill_wedge": 7, "line_field": 1}

    def busy(*_args: Any) -> None:
        raise calibration.Conflict

    monkeypatch.setattr(calibration, "_save", busy)
    assert "anderen Fenster" in calibrate("--ablesung", "line_field=2", code=1)["error"]


def test_calibrating_without_json(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(monkeypatch, "--stoff", "pique", "--platte", "1") == 0
    text = capsys.readouterr().out
    assert "platte1-pique.pes" in text
    assert "satin_field" in text
    assert "wasserlöslich" in text
