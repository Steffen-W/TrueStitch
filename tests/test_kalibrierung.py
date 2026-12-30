"""Testplatten, Ablesungen und die Werte daraus."""

import json
from collections.abc import Iterable
from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from statistics import median
from typing import Any

import pytest
from fastapi.testclient import TestClient

from truestitch import calibration, guide, plate, server
from truestitch.calibration import Readings
from truestitch.digitize import Result, digitize
from truestitch.plan import bounds
from truestitch.profiles import PROFILE_DIR, Profiles, machine

SHIRT = "tshirt_jersey"
client = TestClient(server.app, base_url="http://localhost")


def _stitch(tmp_path: Path, number: int) -> Result:
    built = plate.build(number, calibration.load(SHIRT))
    source = tmp_path / "platte.svg"
    source.write_bytes(built.svg())
    result = digitize(source, built.profiles, variants=built.variants)
    result.write(tmp_path / "platte.pes")
    return result


def _save(readings: Readings) -> None:
    calibration.save(SHIRT, readings, calibration.describe(SHIRT)["revision"])


def _marks(deviation_mm: float) -> list[float | None]:
    return [round(10 + deviation_mm / 0.1, 6)] * 12


@pytest.mark.parametrize("number", [1, 2, 3])
def test_plate_fits_the_small_hoop(tmp_path: Path, number: int) -> None:
    result = _stitch(tmp_path, number)
    hoops = {hoop["id"]: hoop["field_mm"] for hoop in machine()["hoops"] if hoop["available"]}
    assert all(size < side for size, side in zip(result.plan.size_mm(), hoops["100x100"], strict=True))
    assert len(result.plan.blocks) == 1  # ein Garn genügt


def test_wedge_bars_have_exactly_the_stated_distance(tmp_path: Path) -> None:
    """Aus den fertigen Stichen: Beim Strich ist der Mittenabstand Nadelbreite plus Abweichung."""
    plan = _stitch(tmp_path, 2).plan
    for wedge in plate.wedges(plate.WEDGE_WIDTHS_MM):
        axis = "x_mm" if wedge.column_to_grain_deg == 0 else "y_mm"
        along = "y_mm" if axis == "x_mm" else "x_mm"
        start = wedge.origin[1 if axis == "x_mm" else 0]
        for mark in (2, 6, 13):
            centers = []
            for part in ("gerade", "schraeg"):
                near = [
                    getattr(stitch, axis)
                    for stitch in plan.needle_points(f"keil{wedge.number}-{part}", "cover")
                    if abs(getattr(stitch, along) - start - mark * 2.2) < 0.6
                ]
                assert max(near) - min(near) == pytest.approx(wedge.width_mm, abs=0.06)
                centers.append((max(near) + min(near)) / 2)
            assert centers[1] - centers[0] == pytest.approx(wedge.width_mm + plate.deviation_mm(mark), abs=0.04)


def test_steps_of_the_first_plate_reach_the_stitches(tmp_path: Path) -> None:
    plan = _stitch(tmp_path, 1).plan
    for name in ("satin", "flaeche"):
        counts = [len(plan.needle_points(f"{name}{i}", "cover")) for i in range(1, 6)]
        assert all(more > fewer for more, fewer in pairwise(counts)), name
    widths = [bounds(plan.needle_points(f"linie{i}", "cover")).size[0] for i in range(1, 6)]
    assert all(b - a == pytest.approx(0.2, abs=0.02) for a, b in pairwise(widths))
    assert {obj.type for obj in plan.objects if obj.id.startswith("linie")} == {"satin"}


@pytest.mark.parametrize("deviation", [-0.4, -0.1, 0.2])
def test_compensation_cancels_the_measured_deviation(deviation: float) -> None:
    _save(Readings(wedges=[_marks(deviation)], fill_wedge=_marks(deviation)[0]))
    profiles = calibration.load(SHIRT)
    for target in (1.0, 1.5, 2.5, 4.0, 6.0):
        for angle in (0, 30, 90):
            comp = profiles.satin_compensation(target, angle)
            assert comp.source == "calibration"
            assert comp.mm_per_side == pytest.approx(-deviation / 2)
            assert comp.deviation_mm == pytest.approx(deviation)
    assert profiles.fill_compensation().mm_per_side == pytest.approx(max(0, -deviation / 2))


@pytest.mark.parametrize("spacing", [0.2, 0.3, 0.4])
@pytest.mark.parametrize("deviation", [0, -0.3, -0.8])
def test_filled_area_gets_exactly_its_compensation(tmp_path: Path, spacing: float, deviation: float) -> None:
    """Gemessen an den Stichen, denn Ink/Stitch allein legt um Flächen einen zusätzlichen Rand."""
    source = tmp_path / "flaeche.svg"
    source.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="40mm" height="40mm" viewBox="0 0 40 40">'
        '<rect id="a" x="10" y="10" width="20" height="20" fill="red"/></svg>'
    )
    profiles = replace(Profiles.load(SHIRT).changed({"fill_spacing_mm": spacing}), fill_deviation_mm=deviation)
    plan = digitize(source, profiles).plan
    assert plan.objects[0].pull_comp_mm_per_side == pytest.approx(-deviation / 2, abs=0.011)
    ends = [abs(s.x_mm - 20) for s in plan.needle_points("a", "cover") if 11 < s.y_mm < 29 and abs(s.x_mm - 20) > 9.7]
    assert median(ends) == pytest.approx(10 - deviation / 2, abs=0.04)


def test_compensation_depends_on_width_and_direction() -> None:
    marks = _marks(-0.1)
    marks[3] = _marks(-0.3)[0]  # Keil 4: Kontur, 3,9 mm, senkrecht
    _save(Readings(wedges=[marks]))
    profiles = calibration.load(SHIRT)

    def visible(target: float) -> float:
        needle = target + 2 * profiles.satin_compensation(target, 0).mm_per_side
        share = min(max((needle - 2.1) / 1.8, 0), 1)
        return needle - 0.1 - 0.2 * share

    for target in (2.0, 2.7, 3.3, 3.9):
        assert visible(target) == pytest.approx(target, abs=1e-3)
    assert profiles.satin_compensation(3.5, 90).mm_per_side == pytest.approx(0.05)
    middle = profiles.satin_compensation(3.5, 45).mm_per_side
    assert 0.05 < middle < profiles.satin_compensation(3.5, 0).mm_per_side


def test_two_plates_are_averaged() -> None:
    _save(Readings(wedges=[_marks(-0.1), _marks(-0.3)]))
    assert calibration.load(SHIRT).satin_compensation(1.5, 0).mm_per_side == pytest.approx(0.1)


@pytest.mark.parametrize("missing", [range(6, 12), [0], [7]])
def test_missing_wedge_keeps_the_estimate(missing: Iterable[int]) -> None:
    marks = _marks(-0.1)
    for index in missing:
        marks[index] = None
    _save(Readings(wedges=[marks]))
    comp = calibration.load(SHIRT).satin_compensation(1.5, 0)
    assert (comp.mm_per_side, comp.source) == (0.2, "fallback")


def test_no_usable_field_takes_the_safest() -> None:
    _save(Readings(satin_field=0, line_field=0, fill_field=0))
    profiles = calibration.load(SHIRT)
    assert profiles.digitizing["satin"]["zigzag_spacing_mm"] == 0.3
    assert profiles.material["fill_spacing_mm"] == 0.2
    assert profiles.stitch_type(1.3) == "running"


def test_control_plate_is_compensated_and_others_are_not(tmp_path: Path) -> None:
    _save(Readings(wedges=[_marks(-0.4)], fill_wedge=1))
    for number, expected in ((1, {0.0}), (2, {0.0}), (3, {0.2})):
        objects = [obj for obj in _stitch(tmp_path, number).plan.objects if "gerade" in obj.id or "schraeg" in obj.id]
        assert objects
        assert {obj.pull_comp_mm_per_side for obj in objects} == expected


def test_readings_lie_on_their_wedges(tmp_path: Path) -> None:
    built = plate.build(2, Profiles.load(SHIRT))
    scale = _stitch(tmp_path, 2).plan.needle_points("keil1-skala")
    place = built.readings["keil1"]
    assert place.marks is not None
    assert place.marks[0][0][1] == pytest.approx(scale[0].y_mm, abs=0.05)
    assert place.marks[1][0][1] == pytest.approx(max(s.y_mm for s in scale), abs=0.05)
    assert [len(p.boxes) for p in plate.build(1, Profiles.load(SHIRT)).readings.values()] == [1, 5, 5, 5]


def test_chosen_fields_become_profile_values() -> None:
    _save(Readings(satin_field=2, line_field=4, fill_field=1))
    profiles = calibration.load(SHIRT)
    assert profiles.digitizing["satin"]["zigzag_spacing_mm"] == 0.35
    assert profiles.material["fill_spacing_mm"] == 0.2
    assert profiles.stitch_type(1.1) == "running"
    assert profiles.stitch_type(1.2) == "satin"


def test_measured_values_reach_the_stitches_and_other_materials_stay(tmp_path: Path) -> None:
    source = tmp_path / "linie.svg"
    source.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="40mm" height="40mm" viewBox="0 0 40 40">'
        '<path id="a" d="M10 5V35" stroke="red" stroke-width="3"/><path id="b" d="M15 30H35" stroke="red" '
        'stroke-width="3"/></svg>'
    )
    marks = [*_marks(-0.2)[:6], *_marks(-0.4)[6:]]
    _save(Readings(wedges=[marks]))
    plan = digitize(source, calibration.load(SHIRT)).plan
    assert [obj.pull_comp_mm_per_side for obj in plan.objects] == pytest.approx([0.1, 0.2])
    assert {obj.pull_comp_source for obj in plan.objects} == {"calibration"}
    assert calibration.load("webstoff") == Profiles.load("webstoff")


def test_contradicting_wedges_are_refused(calibration_folder: Path) -> None:
    marks = _marks(0)
    marks[0], marks[1] = 14, 2  # 1,4 mm und 1,1 mm sichtbar
    with pytest.raises(ValueError, match="Keil 1 und 2"):
        _save(Readings(wedges=[marks]))
    assert not list(calibration_folder.glob("*.json"))


def test_changed_plate_drops_everything_built_on_it() -> None:
    """Sonst gälten Messwerte für Stiche, die so nie gestickt wurden."""
    first = Readings(wedges=[_marks(-0.2)], control=[10] * 6)
    _save(Readings(wedges=first.wedges))
    _save(first)
    assert calibration.describe(SHIRT)["errors_mm"] == [0] * 6
    _save(first.model_copy(update={"fill_field": 1}))
    assert calibration.describe(SHIRT)["readings"]["control"]
    _save(first.model_copy(update={"wedges": [_marks(-0.1)]}))
    assert calibration.describe(SHIRT)["readings"]["control"] == []
    _save(Readings(wedges=[_marks(-0.1)], satin_field=1))
    assert calibration.describe(SHIRT)["readings"]["wedges"] == []
    assert calibration.describe(SHIRT)["missing_wedges"] == list(range(1, 13))


def test_state_tells_which_plates_must_be_stitched_again() -> None:
    """Danach entscheidet die Seite, ob Eingaben zu Werten aus einem anderen Fenster passen."""

    def basis(readings: Readings) -> dict[str, Any]:
        _save(readings)
        profiles, state = calibration.load_with_state(SHIRT)
        assert profiles == calibration.load(SHIRT)
        return dict(state["basis"])

    first = basis(Readings(wedges=[_marks(-0.2)]))
    assert basis(Readings(wedges=[_marks(-0.2)], control=[10] * 6, fill_wedge=7, line_field=3, note="blau")) == first
    other_width = basis(Readings(wedges=[_marks(-0.1)]))
    assert (other_width["wedges"], other_width["control"]) == (first["wedges"], [first["wedges"], [_marks(-0.1)]])
    other_spacing = basis(Readings(satin_field=1))
    assert other_spacing["wedges"] != first["wedges"]
    assert other_spacing["control"] != other_width["control"]


def test_changed_profile_ends_the_calibration(calibration_folder: Path) -> None:
    _save(Readings(fill_field=1))
    path = calibration_folder / f"{SHIRT}.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["conditions"]["material"]["needle"]["size"] = "90/14"
    path.write_text(json.dumps(record), encoding="utf-8")
    state = calibration.describe(SHIRT)
    assert state["status"] == "outdated"
    assert Readings(**state["readings"]).is_empty()  # sonst würde einmal Speichern sie wieder gültig machen
    assert calibration.load(SHIRT) == Profiles.load(SHIRT)


@pytest.mark.parametrize(
    ("content", "status"),
    [("", "damaged"), ("[]", "damaged"), ("{}", "damaged"), ('{"schema_version": 3}', "damaged")]
    + [('{"schema_version": 2}', "outdated")],
)
def test_unusable_file_falls_back_to_the_estimate(calibration_folder: Path, content: str, status: str) -> None:
    calibration_folder.mkdir()
    path = calibration_folder / f"{SHIRT}.json"
    path.write_text(content)
    assert calibration.load(SHIRT) == Profiles.load(SHIRT)
    assert calibration.describe(SHIRT)["status"] == status
    _save(Readings(fill_field=1))
    assert calibration.describe(SHIRT)["status"] == "current"
    assert [file.read_text() for file in calibration_folder.glob("*.defekt")] == [content] * (status == "damaged")


def test_stored_contradiction_is_not_used(calibration_folder: Path) -> None:
    """Zum Beispiel von Hand geändert. Die Umrechnung braucht Breiten, die der Reihe nach wachsen."""
    _save(Readings(wedges=[_marks(0)]))
    path = calibration_folder / f"{SHIRT}.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["readings"]["wedges"][0][:2] = [14, 2]
    path.write_text(json.dumps(record), encoding="utf-8")
    assert calibration.describe(SHIRT)["status"] == "damaged"
    assert calibration.load(SHIRT) == Profiles.load(SHIRT)


def test_only_a_complete_calibration_can_pass() -> None:
    one_wedge: list[float | None] = [10, *[None] * 11]
    _save(Readings(wedges=[one_wedge], control=[10, *[None] * 5]))
    state = calibration.describe(SHIRT)
    assert (state["missing_wedges"], state["missing_controls"]) == (list(range(2, 13)), list(range(2, 7)))
    assert not state["is_passed"]
    _save(Readings(wedges=[one_wedge], control=[10] * 6))  # geprüft wäre nur die Schätzung
    assert not calibration.describe(SHIRT)["is_passed"]
    halves: list[list[float | None]] = [
        [*_marks(0)[:6], *[None] * 6],
        [*[None] * 6, *_marks(0)[6:]],
    ]  # zusammen vollständig
    _save(Readings(wedges=halves))
    last: float | None
    for last, is_passed in ((None, False), (12.5, False), (12, True)):
        _save(Readings(wedges=halves, control=[10, 10, 10, 10, 10, last]))
        assert calibration.describe(SHIRT)["is_passed"] is is_passed


def test_older_window_cannot_overwrite_newer_readings() -> None:
    params = {"material": SHIRT}
    both = client.get("/api/calibration", params=params).json()["revision"]
    first = client.post("/api/calibration", params=params | {"revision": both}, json={"fill_wedge": 7})
    second = client.post("/api/calibration", params=params | {"revision": both}, json={"note": "blau"})
    assert (first.status_code, second.status_code) == (200, 409)
    assert "anderen Fenster" in second.json()["detail"]
    assert client.get("/api/calibration", params=params).json() | {"dropped": ""} == first.json()
    again = params | {"revision": first.json()["revision"]}
    assert client.post("/api/calibration", params=again, json={"note": "blau"}).status_code == 200


def test_full_disk_is_explained(calibration_folder: Path) -> None:
    calibration_folder.write_text("hier sollte ein Ordner sein")
    with pytest.raises(ValueError, match="nicht in .* speichern"):
        _save(Readings(fill_field=1))


def test_example_shows_the_current_format(calibration_folder: Path) -> None:
    calibration_folder.mkdir()
    example = (PROFILE_DIR / "kalibrierung" / "beispiel.json").read_text(encoding="utf-8")
    (calibration_folder / f"{SHIRT}.json").write_text(example, encoding="utf-8")
    assert calibration.describe(SHIRT)["date"]


def test_page_saves_and_deletes_readings() -> None:
    params = {"material": SHIRT}
    body: dict[str, Any] = {"fill_wedge": 4.5, "wedges": [_marks(-0.1)]}
    params["revision"] = client.get("/api/calibration", params=params).json()["revision"]
    answer = client.post("/api/calibration", params=params, json=body).json()
    assert answer["date"]
    assert client.get("/api/calibration", params={"material": SHIRT}).json() | {"dropped": ""} == answer
    params["revision"] = answer["revision"]
    assert client.post("/api/calibration", params=params, json={}).json()["date"] is None


@pytest.mark.parametrize(
    "body", [{"fill_wedge": 15}, {"satin_field": 6}, {"wedges": [[1, 2]]}, {"control": [10]}, {"unbekannt": 1}]
)
def test_impossible_readings_are_refused(body: dict[str, Any]) -> None:
    params = {"material": SHIRT, "revision": calibration.describe(SHIRT)["revision"]}
    assert client.post("/api/calibration", params=params, json=body).status_code == 422


def test_page_gets_the_plate_as_drawing_and_as_pes() -> None:
    drawing = client.get("/api/plate", params={"material": SHIRT, "number": 2})
    assert drawing.json()["svg"].startswith("<svg")
    params = {"job": "1", "material": SHIRT, "plate": 2, "width_mm": 20}
    plan = client.post("/api/plan", params=params, content=b"").json()
    assert plan["page_mm"] == pytest.approx([100, 100])
    assert plan["pes"]
    assert "Platte 1" in client.get("/api/plate", params={"material": SHIRT, "number": 4}).json()["detail"]


def test_note_alone_is_kept_but_is_no_calibration(calibration_folder: Path) -> None:
    _save(Readings(note="weißes T-Shirt"))
    state = calibration.describe(SHIRT)
    assert (state["readings"]["note"], state["date"]) == ("weißes T-Shirt", None)
    _save(Readings())
    assert not list(calibration_folder.glob("*.json"))


@pytest.mark.parametrize("line_field", [0, 4, 5])
def test_wedges_are_satin_whatever_the_first_plate_says(tmp_path: Path, line_field: int) -> None:
    _save(Readings(line_field=line_field))
    for number in (2, 3):
        plan = _stitch(tmp_path, number).plan
        bars = [obj for obj in plan.objects if (obj.id or "").endswith(("-gerade", "-schraeg"))]
        assert len(bars) in (12, 24)
        assert {obj.type for obj in bars} == {"satin"}


def test_state_tells_whether_an_update_changed_the_conditions(monkeypatch: pytest.MonkeyPatch) -> None:
    """Danach verwirft die Seite Eingaben, die noch von alten Platten abgelesen wurden."""

    def conditions() -> str:
        return str(calibration.describe(SHIRT)["basis"]["conditions"])

    before = conditions()
    _save(Readings(satin_field=1, fill_field=1, wedges=[_marks(-0.1)], note="blau"))
    assert conditions() == before
    monkeypatch.setattr("truestitch.plate.VERSION", 99)
    assert conditions() != before


def test_page_from_before_an_update_cannot_revive_old_readings(monkeypatch: pytest.MonkeyPatch) -> None:
    empty = calibration.describe(SHIRT)["revision"]
    calibration.save(SHIRT, Readings(fill_wedge=7), empty)
    seen = calibration.describe(SHIRT)["revision"]
    monkeypatch.setattr("truestitch.plate.VERSION", 99)
    for revision in (seen, empty):
        with pytest.raises(calibration.Conflict):
            calibration.save(SHIRT, Readings(fill_wedge=7), revision)
    assert calibration.describe(SHIRT)["status"] == "outdated"


def test_note_survives_an_update(monkeypatch: pytest.MonkeyPatch) -> None:
    _save(Readings(fill_wedge=7, note="weißes T-Shirt"))
    monkeypatch.setattr("truestitch.plate.VERSION", 99)
    assert calibration.describe(SHIRT)["readings"] == Readings(note="weißes T-Shirt").model_dump()


def test_unreadable_file_does_not_hide_an_update(calibration_folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (calibration_folder / f"{SHIRT}.json").mkdir(parents=True)  # lässt sich nicht als Datei lesen
    before = calibration.describe(SHIRT)
    assert before["status"] == "damaged"
    monkeypatch.setattr("truestitch.plate.VERSION", 99)
    with pytest.raises(calibration.Conflict):
        calibration.save(SHIRT, Readings(fill_wedge=7), before["revision"])


def test_dropped_values_are_reported() -> None:
    def save(**values: Any) -> str:
        readings = Readings.model_validate(values)
        return calibration.save(SHIRT, readings, calibration.describe(SHIRT)["revision"])

    wedges = {"wedges": [_marks(-0.1)]}
    both = wedges | {"control": [10] * 6}
    assert save(**wedges) == save(**both) == save(**both, fill_field=1) == ""
    assert save(wedges=[_marks(-0.2)], control=[10] * 6) == guide.WIDTH_CHANGED
    assert save(**both, satin_field=1) == guide.SATIN_CHANGED
    assert save(satin_field=2) == ""  # es gab nichts mehr, was wegfallen konnte


def test_names_of_readings() -> None:
    second = [None, *_marks(-0.2)[1:]]
    readings = Readings(satin_field=0, wedges=[_marks(-0.1), second], control=[10, *[None] * 5], note="blau")
    names = readings.by_name()
    assert set(names) == set(guide.QUESTIONS)
    assert (names["wedge1"], names["second_wedge1"], names["second_wedge12"], names["control1"]) == (9, None, 8, 10)
    assert Readings.from_names(names) == readings
    assert Readings.from_names({}) == Readings()


def test_questions_lie_on_the_plate() -> None:
    for number, prefix in ((1, ""), (2, "wedge"), (3, "control")):
        places = plate.build(number, Profiles.load(SHIRT)).readings
        assert {name.replace("keil", prefix) for name in places} <= set(guide.QUESTIONS)
        captions = guide.CAPTIONS[number]
        assert set(captions) <= {"", *places}
        assert all(text.isascii() for text in captions.values())  # die Schrift im Bild kennt keine Umlaute


def test_page_and_guide_use_the_same_words() -> None:
    page = (server.WEB_DIR / "index.html").read_text(encoding="utf-8")
    for name in ("fill_wedge", "satin_field", "line_field", "fill_field"):
        label = guide.QUESTIONS[name]["question"].split(":")[0]
        assert f"<label>{label}: {guide.CAPTIONS[1][name]} " in page


def _advice(plate_number: int, **readings: Any) -> str:
    _save(Readings())
    _save(Readings.model_validate(readings))
    return str(calibration.describe(SHIRT)["advice"][plate_number - 1])


def test_advice_after_the_control() -> None:
    low, high = _marks(-0.3), _marks(-0.1)
    too_wide = [13.0] * 6
    assert "„2. Mal“" in _advice(3, wedges=[low], control=too_wide)
    assert "das 1. Mal ersetzen" in _advice(3, wedges=[low, high], control=too_wide)
    assert "das 2. Mal ersetzen" in _advice(3, wedges=[high, low], control=too_wide)
    assert "das 1. Mal ersetzen" in _advice(3, wedges=[high, low], control=[7] * 6)
    assert "Bestanden: höchstens 0,10 mm" in _advice(3, wedges=[low], control=[11] * 6)
    assert "fehlt noch Keil 6" in _advice(3, wedges=[low], control=[10] * 5 + [None])
    apart = _marks(0)
    apart[2] = 7
    assert _advice(2, wedges=[_marks(0), apart]).startswith("Keil 3: Die beiden Male")


@pytest.mark.parametrize("material", ["tshirt_jersey", "pique"])
def test_edge_of_an_area_is_straight(tmp_path: Path, material: str) -> None:
    """Die Reihen enden genau auf einer Linie, und die Unterlage bleibt darunter."""
    source = tmp_path / "flaeche.svg"
    source.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="40mm" height="40mm" viewBox="0 0 40 40">'
        '<rect id="a" x="10" y="10" width="20" height="20" fill="red"/></svg>'
    )
    plan = digitize(source, Profiles.load(material)).plan
    comp = plan.objects[0].pull_comp_mm_per_side
    right = [point.x_mm for point in plan.needle_points("a", "cover") if point.x_mm > 30]
    assert max(right) - min(right) < 0.02
    assert max(right) == pytest.approx(30 + comp, abs=0.01)
    under = bounds(plan.needle_points("a", "underlay"))
    assert min(under.left, under.top) > 10.2
    assert max(under.right, under.bottom) < 29.8


@pytest.mark.parametrize("angle", [0, 37])
@pytest.mark.parametrize(
    "path",
    [
        "M20 0A20 20 0 1 1 19.9 0Z",
        "M5 5H35V35H5ZM15 15V25H25V15Z",
        "M5 5H12V28H35V35H5Z",
        "M20 8L23 16H31L25 21L27 30L20 25L13 30L15 21L9 16H17Z",
    ],
)
def test_no_jump_between_the_layers_of_an_area(tmp_path: Path, path: str, angle: int) -> None:
    """Die Unterlage endet weiter innen als die Decklage beginnt. Ein Sprung dazwischen gäbe einen Schnitt."""
    source = tmp_path / "flaeche.svg"
    source.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="40mm" height="40mm" viewBox="0 0 40 40">'
        f'<path id="a" d="{path}" fill="red" fill-rule="evenodd"/></svg>'
    )
    profiles = Profiles.load(SHIRT)
    profiles.digitizing["fill"]["angle_deg"] = angle
    blocks = digitize(source, profiles).plan.blocks
    assert [stitch.command for block in blocks for stitch in block.stitches].count("jump") == 1
