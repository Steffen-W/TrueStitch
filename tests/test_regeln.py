"""Die Prüfregeln melden, was sich schlecht sticken lässt, und schweigen sonst."""

import math
from dataclasses import replace
from pathlib import Path

import pytest
from shapely import Point
from shapely.errors import GEOSException

from truestitch import plate, rules
from truestitch.digitize import digitize
from truestitch.plan import Bounds, ColorBlock, Command, Plan, Stitch
from truestitch.profiles import Profiles
from truestitch.profiles import rules as all_rules
from truestitch.rules import Finding, check
from truestitch.settings import Settings

ROOT = Path(__file__).parent.parent
RED, BLUE, WHITE = "#d02020", "#2040c0", "#ffffff"


@pytest.fixture(scope="module")
def profiles() -> Profiles:
    return Profiles.load("tshirt_jersey")


def line(d: str, width_mm: float = 1.6, color: str = RED) -> str:
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width_mm}"/>'


def area(x: float, y: float, width: float, height: float, color: str = RED) -> str:
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="{color}"/>'


def plan_of(folder: Path, profiles: Profiles, *shapes: str) -> Plan:
    svg = folder / "motiv.svg"
    head = '<svg xmlns="http://www.w3.org/2000/svg" width="80mm" height="60mm" viewBox="0 0 80 60">'
    svg.write_text(head + "".join(shapes) + "</svg>")
    return digitize(svg, profiles).plan


def names(findings: list[Finding]) -> list[str]:
    return [finding.rule for finding in findings]


def is_inside(place: Bounds, left: float, top: float, right: float, bottom: float) -> bool:
    return left <= place.left and top <= place.top and place.right <= right and place.bottom <= bottom


def test_example_is_fine(profiles: Profiles) -> None:
    assert check(digitize(ROOT / "beispiele" / "truestitch.svg", profiles).plan, profiles) == []


@pytest.mark.parametrize("number", [1, 2])
def test_plates_are_fine(number: int, profiles: Profiles, tmp_path: Path) -> None:
    """Auf den Platten berühren sich Balken mit Absicht."""
    test_plate = plate.build(number, profiles)
    svg = tmp_path / "platte.svg"
    svg.write_bytes(test_plate.svg())
    assert check(digitize(svg, profiles, variants=test_plate.variants).plan, profiles) == []


@pytest.mark.parametrize(
    "shapes",
    [
        [line("M10 10V30"), line("M12.4 10V30")],
        [area(10, 10, 10, 10), area(20.7, 10, 10, 10, BLUE)],
        [line("M10 10H30", 3), line("M20 12V30", 3)],
    ],
    ids=["satin", "fill", "corner"],
)
def test_closing_gap_is_found(shapes: list[str], profiles: Profiles, tmp_path: Path) -> None:
    (finding,) = check(plan_of(tmp_path, profiles, *shapes), profiles)
    assert finding.rule == "needle_gap_min_mm"
    assert len(finding.places) == 1


@pytest.mark.parametrize(
    "shapes",
    [
        [line("M10 10V30"), line("M11.6 10V30")],
        [line("M10 10V30"), line("M13 10V30")],
        [line("M10 10H30", 3), line("M20 11.5V30", 3)],
        [line("M10 50L15 40"), line("M10 50L20 45")],
        [area(10, 10, 10, 10), area(20, 10, 10, 10, BLUE)],
        [area(10, 10, 10, 9.87), area(10, 19.87, 10, 10, BLUE)],
        [area(10, 10, 10, 10), area(20.7, 10, 10, 10, BLUE), line("M20.35 8V22", 3)],
    ],
    ids=["touching", "far", "t-joint", "corner", "beside", "stacked", "covered"],
)
def test_intended_joints_are_no_gap(shapes: list[str], profiles: Profiles, tmp_path: Path) -> None:
    assert check(plan_of(tmp_path, profiles, *shapes), profiles) == []


@pytest.mark.parametrize(
    "shapes",
    [
        ['<path d="M5 5H20V7H5Z" fill="red"/>', '<path d="M20 1H22V15H20Z" fill="blue"/>'],
        [
            '<path d="M10 20A10 10 0 0 1 30 20H27A7 7 0 0 0 13 20Z" fill="red"/>',
            '<path d="M10 20A10 10 0 0 0 30 20H27A7 7 0 0 1 13 20Z" fill="blue"/>',
        ],
    ],
)
def test_narrow_areas_may_touch(shapes: list[str], profiles: Profiles, tmp_path: Path) -> None:
    """Ihre Stiche enden einen halben Faden vor dem Rand, das ist keine gezeichnete Lücke."""
    assert "needle_gap_min_mm" not in names(check(plan_of(tmp_path, profiles, *shapes), profiles))


def test_gap_at_the_end_of_a_narrow_area_is_found(profiles: Profiles, tmp_path: Path) -> None:
    shapes = ['<path d="M5 5H20V7H5Z" fill="red"/>', '<path d="M20.4 1H22.4V15H20.4Z" fill="blue"/>']
    assert "needle_gap_min_mm" in names(check(plan_of(tmp_path, profiles, *shapes), profiles))


def test_tight_curve_is_found(profiles: Profiles, tmp_path: Path) -> None:
    """Beim üblichen Abstand verteilt das gestaffelte Kürzen die Einstiche, sehr dicht gestickt reicht es nicht."""
    dense = Settings(satin_spacing_mm=0.25).apply(profiles)
    wide, tight = line("M40 10H50C54.7 10 54.7 17 50 17H40", 3), line("M40 10H50C52.7 10 52.7 14 50 14H40", 3)
    assert check(plan_of(tmp_path, profiles, tight), profiles) == []
    assert check(plan_of(tmp_path, dense, wide), dense) == []
    (finding,) = check(plan_of(tmp_path, dense, tight), dense)
    assert finding.rule == "penetrations"
    assert all(is_inside(place, 48, 10, 53, 14) for place in finding.places)


def test_third_layer_is_found(profiles: Profiles, tmp_path: Path) -> None:
    two = [area(5, 5, 40, 40), area(10, 10, 30, 30, WHITE)]
    assert check(plan_of(tmp_path, profiles, *two), profiles) == []
    (finding,) = check(plan_of(tmp_path, profiles, *two, area(20, 20, 8, 8, BLUE)), profiles)
    assert finding.rule == "cover_layers_max"
    (place,) = finding.places
    assert is_inside(place, 18.5, 18.5, 29.5, 29.5)


@pytest.mark.parametrize("spacing", [0.15, 0.3, 0.6, 0.8, 1.5])
def test_area_is_known_at_every_row_spacing(spacing: float, tmp_path: Path) -> None:
    profiles = Settings(fill_spacing_mm=spacing).apply(Profiles.load("tshirt_jersey"))
    frame = '<path fill-rule="evenodd" fill="#108030" d="M30 5H60V25H30ZM43.5 10H46.5V20H43.5Z"/>'
    plan = plan_of(tmp_path, profiles, *(area(5, 5, 15, 10, color) for color in (RED, BLUE, WHITE)), frame)
    stacked = [finding for finding in check(plan, profiles) if finding.rule == "cover_layers_max"]
    assert len(stacked) == 1
    assert is_inside(stacked[0].places[0], 3, 3, 22, 17)
    *_, last = rules._shapes(plan, profiles)[0]
    assert last.needle.area == pytest.approx(30 * 20 - 3 * 10, rel=0.1)
    assert last.needle.distance(Point(45, 15)) > 0.5  # die Öffnung bleibt offen


@pytest.mark.parametrize("spacing", [0.2, 0.4, 0.7, 1.0])
def test_curved_satin_is_known_at_every_spacing(spacing: float, tmp_path: Path) -> None:
    profiles = Settings(satin_spacing_mm=spacing).apply(Profiles.load("tshirt_jersey"))
    plan = plan_of(tmp_path, profiles, line("M10 30A10 10 0 0 1 30 30", 4))
    ((shape,), _) = rules._shapes(plan, profiles)
    width = 4 + 2 * plan.objects[0].pull_comp_mm_per_side
    assert shape.needle.area == pytest.approx(math.pi * 10 * width, rel=0.1)


def test_crossing_letters_on_an_area_are_fine(profiles: Profiles, tmp_path: Path) -> None:
    shapes = [area(5, 5, 30, 30), line("M10 12H25", 1.8, WHITE), line("M17.5 12V28", 1.8, WHITE)]
    assert check(plan_of(tmp_path, profiles, *shapes), profiles) == []


def test_avoidable_color_change_is_found(profiles: Profiles, tmp_path: Path) -> None:
    apart = [line("M5 5H25"), line("M5 15H25", color=BLUE), line("M5 25H25")]
    (finding,) = check(plan_of(tmp_path, profiles, *apart), profiles)
    assert finding.rule == "avoidable_color_changes"
    crossing = [line("M5 5H25"), line("M10 2V30", color=BLUE), line("M5 25H25")]
    assert check(plan_of(tmp_path, profiles, *crossing), profiles) == []


def with_thread(plan: Plan, *points: tuple[float, float]) -> Plan:
    """Hängt an den letzten Einstich weitere an, ohne Sprung dazwischen."""
    *others, last = plan.blocks
    end = max(i for i, stitch in enumerate(last.stitches) if stitch.command == "stitch") + 1
    more = tuple(Stitch(x, y, "stitch", "travel", plan.objects[-1].id) for x, y in points)
    block = ColorBlock(last.color, last.stitches[:end] + more + last.stitches[end:])
    return replace(plan, blocks=(*others, block))


def test_open_thread_and_long_stitch_are_found(profiles: Profiles, tmp_path: Path) -> None:
    plan = plan_of(tmp_path, profiles, line("M10 10H30", 3))
    (finding,) = check(with_thread(plan, (30, 20)), profiles)
    assert finding.rule == "visible_travel_max_mm"
    assert names(check(with_thread(plan, (30, 40)), profiles)) == ["stitch_length_max_mm", "visible_travel_max_mm"]


@pytest.mark.parametrize("interruption", ["jump", "trim", "stop"])
def test_interrupted_thread_is_not_joined(interruption: Command) -> None:
    """Zwei kurze Verbindungen, dazwischen liegt kein Faden."""
    ends = [(0.0, "stitch"), (0.2, "stitch"), (12.0, interruption), (12.0, "stitch"), (12.2, "stitch")]
    stitches = tuple(Stitch(x, 0, command, "travel", "a") for x, command in ends)  # type: ignore[arg-type]
    plan = Plan((), (ColorBlock(RED, stitches),), (20, 20))
    assert [line.length for line in rules._travels(plan)] == pytest.approx([0.2, 0.2])


def test_wide_satin_is_found(profiles: Profiles, tmp_path: Path) -> None:
    plan = plan_of(tmp_path, profiles, line("M10 10H30", 6))
    assert check(plan, profiles) == []
    wide = replace(plan, objects=(replace(plan.objects[0], pull_comp_mm_per_side=0.6),))
    assert names(check(wide, profiles)) == ["satin_unsplit_needle_width_max_mm"]


def test_limits_come_from_the_file(profiles: Profiles, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    plan = plan_of(tmp_path, profiles, line("M10 10V30"), line("M12.4 10V30"))
    limits = all_rules()
    limits["warning"]["needle_gap_min_mm"] = None
    limits["hint"]["stitch_count"] = 100
    monkeypatch.setattr(rules, "rules", lambda: limits)
    (finding,) = check(plan, profiles)
    assert (finding.rule, finding.places) == ("stitch_count", ())


@pytest.mark.parametrize(
    "penetrations", [None, {"max_count": None, "radius_mm": 0.2}, {"max_count": 3, "radius_mm": None}]
)
def test_all_rules_can_be_off(
    penetrations: dict[str, float | None] | None, profiles: Profiles, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    limits = all_rules()
    off = {kind: dict.fromkeys(limits[kind]) for kind in ("warning", "hint")}
    off["warning"]["penetrations"] = penetrations
    monkeypatch.setattr(rules, "rules", lambda: off)
    assert check(with_thread(plan_of(tmp_path, profiles, line("M10 10H30", 3)), (30, 40)), profiles) == []


def test_running_stitches_alone_are_fine(profiles: Profiles, tmp_path: Path) -> None:
    assert check(plan_of(tmp_path, profiles, line("M10 10H40", 0.4), line("M10 10.4H40", 0.4)), profiles) == []


def fail(*_: object) -> None:
    raise GEOSException("TopologyException")


def test_broken_rule_costs_only_its_hint(profiles: Profiles, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Hinweise dürfen eine Stickdatei nie verhindern."""
    plan = plan_of(tmp_path, profiles, line("M10 10V30"), line("M12.4 10V30"))
    monkeypatch.setattr(rules, "_stacked_layers", fail)
    assert names(check(plan, profiles)) == ["needle_gap_min_mm", "incomplete"]


def test_broken_shape_is_left_out(profiles: Profiles, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Der Faden unter der fehlenden Form gilt nicht als offen, die übrigen Formen werden geprüft."""
    layers = [area(5, 5, 20, 20, color) for color in (RED, BLUE, WHITE)]
    plan = plan_of(tmp_path, profiles, *layers, line("M40 10H60", 3))
    plan = with_thread(plan, (60, 11), (40, 11))
    reconstruct = rules._shape
    broken = plan.objects[-1]
    monkeypatch.setattr(rules, "_shape", lambda obj, *rest: fail() if obj == broken else reconstruct(obj, *rest))
    assert names(check(plan, profiles)) == ["stitch_length_max_mm", "cover_layers_max", "incomplete"]
