"""Feineinstellungen und Stickzettel."""

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from truestitch import calibration, sheet
from truestitch.digitize import digitize
from truestitch.plan import ColorBlock, Plan, Stitch
from truestitch.profiles import Profiles, machine, materials, rules
from truestitch.server import EXAMPLE, app
from truestitch.settings import Settings

client = TestClient(app, base_url="http://localhost")
SHIRT = {"job": "1", "material": "tshirt_jersey"}


def _plan(tmp_path: Path, **settings: Any) -> Plan:
    source = tmp_path / "motiv.svg"
    source.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="60mm" height="40mm" viewBox="0 0 60 40">'
        '<rect id="flaeche" x="2" y="2" width="15" height="10" fill="red"/>'
        '<path id="satin" d="M25 5V35" stroke="red" stroke-width="3"/>'
        '<path id="lauf" d="M35 5V35" stroke="red" stroke-width="0.4"/></svg>'
    )
    return digitize(source, Settings(**settings).apply(Profiles.load("tshirt_jersey"))).plan


def test_without_input_nothing_changes() -> None:
    for name in materials():
        profiles = Profiles.load(name)
        assert Settings().apply(profiles) == profiles
        assert Settings.of(profiles).apply(profiles) == profiles


@pytest.mark.parametrize(
    ("shape", "settings", "ratio"),
    [
        ("satin", {"satin_spacing_mm": 0.8}, 0.5),
        ("flaeche", {"fill_spacing_mm": 0.6}, 0.5),
        ("flaeche", {"fill_stitch_mm": 2}, 1.8),
        ("lauf", {"running_stitch_mm": 4}, 0.5),
    ],
)
def test_setting_reaches_the_stitches(tmp_path: Path, shape: str, settings: dict[str, float], ratio: float) -> None:
    before, after = (len(_plan(tmp_path, **chosen).needle_points(shape, "cover")) for chosen in ({}, settings))
    assert after / before == pytest.approx(ratio, rel=0.2)


def test_coverage_follows_the_material() -> None:
    profiles = Profiles.load("tshirt_jersey").changed({"fill_spacing_mm": 0.3})
    for chosen, spacing in (
        ({"coverage": "light"}, 0.36),
        ({}, 0.3),
        ({"coverage": "dense"}, 0.24),
        ({"coverage": "dense", "fill_spacing_mm": 0.5}, 0.5),
    ):
        changed = Settings.model_validate(chosen).apply(profiles)
        assert changed.material["fill_spacing_mm"] == spacing
        assert changed.digitizing["satin"] == profiles.digitizing["satin"]


def test_angle_turns_the_rows(tmp_path: Path) -> None:
    def spread(plan: Plan, axis: str) -> int:
        return len({round(getattr(stitch, axis), 1) for stitch in plan.needle_points("flaeche", "cover")})

    flat, upright = _plan(tmp_path), _plan(tmp_path, fill_angle_deg=90)
    assert spread(upright, "x_mm") > 1.5 * spread(flat, "x_mm")
    assert spread(flat, "y_mm") > 1.2 * spread(upright, "y_mm")


def test_extra_compensation_and_underlay(tmp_path: Path) -> None:
    before, wider = (_plan(tmp_path, extra_comp_mm=extra).objects for extra in (0, 0.1))
    for old, new in zip(before[:2], wider[:2], strict=True):
        assert new.pull_comp_mm_per_side == pytest.approx(old.pull_comp_mm_per_side + 0.1)
    with_underlay, without = (_plan(tmp_path, underlay=chosen) for chosen in (True, False))
    assert with_underlay.needle_points("flaeche", "underlay")
    assert not without.needle_points("flaeche", "underlay")
    # Bei Satin bleibt nur der Weg zum Anfang der Spalte
    assert len(without.needle_points("satin", "underlay")) < len(with_underlay.needle_points("satin", "underlay")) / 2


def test_limits_choose_the_stitch_type(tmp_path: Path) -> None:
    assert _plan(tmp_path, satin_from_mm=3).objects[1].type == "satin"
    profiles = Settings(satin_from_mm=0.5, satin_up_to_mm=3).apply(Profiles.load("tshirt_jersey"))
    assert [profiles.stitch_type(width) for width in (0.4, 0.5, 3, 3.1)] == ["running", "satin", "satin", "fill"]


def test_without_underlay_no_measurement_applies() -> None:
    """Gemessen wurde mit Unterlage, für Flächen wie für Satin."""
    marks: list[float | None] = [8] * 12
    revision = calibration.describe("tshirt_jersey")["revision"]
    calibration.save("tshirt_jersey", calibration.Readings(fill_wedge=8, wedges=[marks]), revision)
    measured = calibration.load("tshirt_jersey")
    for underlay, source in ((True, "calibration"), (False, "fallback")):
        profiles = Settings(underlay=underlay).apply(measured)
        assert profiles.fill_compensation().source == source
        assert profiles.satin_compensation(3, 0).source == source


@pytest.mark.parametrize(
    "wrong", [{"satin_spacing_mm": 0}, {"coverage": "viel"}, {"fill_spacing_mm": "nan"}, {"unbekannt": 1}]
)
def test_wrong_settings_are_refused(wrong: dict[str, Any]) -> None:
    assert client.post("/api/plan", params=SHIRT | wrong, content=EXAMPLE.read_bytes()).status_code == 422


def test_plan_names_the_values_in_use() -> None:
    plan = client.post("/api/plan", params=SHIRT | {"satin_spacing_mm": 0.5}, content=EXAMPLE.read_bytes()).json()
    assert plan["settings"]["satin_spacing_mm"] == 0.5
    assert plan["settings"]["fill_spacing_mm"] == 0.25
    assert plan["sheet"]["hoop"]["name"] == "100 × 100 mm"


@pytest.mark.parametrize("material", materials())
def test_sheet_knows_every_material(material: str) -> None:
    profiles = Profiles.load(material)
    plan = digitize(EXAMPLE, profiles).plan
    described = sheet.describe(plan, profiles)
    assert len(described["settings"]) == 7
    assert sum(color["stitches"] for color in described["colors"]) == len(plan.needle_points())


@pytest.mark.parametrize(
    ("size", "name", "field", "is_tight"),
    [
        ((94, 94), "100 × 100 mm", (100, 100), False),
        ((95, 20), "150 × 150 mm", (150, 150), False),
        ((250, 100), "260 × 160 mm", (260, 160), False),
        ((100, 250), "260 × 160 mm", (160, 260), False),
        ((258, 158), "260 × 160 mm", (260, 160), True),
    ],
)
def test_smallest_hoop_with_margin(
    size: tuple[float, float], name: str, field: tuple[float, float], is_tight: bool
) -> None:
    hoop = _hoop_for(size)
    assert (hoop["name"], tuple(hoop["field_mm"]), hoop["is_tight"]) == (name, field, is_tight)


def _hoop_for(size: tuple[float, float]) -> dict[str, Any]:
    corners = tuple(Stitch(x, y, "stitch", "cover", "a") for x, y in ((0, 0), size))
    return sheet.choose_hoop(replace(Plan((), (), (0, 0)), blocks=(ColorBlock("#000000", corners),)))


def test_hoop_margin_can_be_off(monkeypatch: pytest.MonkeyPatch) -> None:
    limits = rules()
    limits["warning"]["hoop_margin_min_mm"] = None
    monkeypatch.setattr(sheet, "rules", lambda: limits)
    for size, name, is_tight in (((99, 99), "100 × 100 mm", False), ((300, 99), "260 × 160 mm", True)):
        hoop = _hoop_for(size)
        assert (hoop["name"], hoop["is_tight"]) == (name, is_tight)


def test_missing_hoops_are_explained(monkeypatch: pytest.MonkeyPatch) -> None:
    without = machine()
    without["hoops"] = [hoop | {"available": False} for hoop in without["hoops"]]
    monkeypatch.setattr(sheet, "machine", lambda: without)
    with pytest.raises(ValueError, match="kein Rahmen"):
        _hoop_for((50, 50))
