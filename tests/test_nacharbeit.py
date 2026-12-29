"""Nacharbeit steht in der SVG und wirkt in jeder Breite gleich."""

import json
from itertools import groupby
from pathlib import Path
from typing import Any

import pytest
from shapely import LineString

from truestitch import rules
from truestitch.digitize import Result, digitize
from truestitch.plan import TooLargeError
from truestitch.profiles import Profiles

L_SHAPE = '<path d="M20 20h{w}v20h20v{w}H20Z" fill="red"/>'
BLOCK = '<rect id="block" x="80" y="20" width="40" height="30" fill="blue"/>'


@pytest.fixture(scope="module")
def profiles() -> Profiles:
    return Profiles.load("tshirt_jersey")


def sew(folder: Path, profiles: Profiles, content: str, edits: Any, width_mm: float | None = None) -> Result:
    svg = folder / "a.svg"
    note = edits if isinstance(edits, str) else json.dumps(edits)
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="60mm" height="40mm" viewBox="10 10 120 80">'
        f'{content}<metadata><nacharbeit xmlns="urn:truestitch">{note}</nacharbeit></metadata></svg>'
    )
    result = digitize(svg, profiles, width_mm)
    result.write(folder / "a.pes")
    return result


@pytest.mark.parametrize("width", [None, 100])
def test_cut_and_angle_apply_at_every_size(tmp_path: Path, profiles: Profiles, width: float | None) -> None:
    edits = [
        {"form": "block", "cut": [[100, 20], [100, 50]]},
        {"form": "block", "at": [110, 30], "angle_deg": 90},
    ]
    plan = sew(tmp_path, profiles, BLOCK, edits, width).plan
    assert [part.angle_deg for part in plan.parts] == [None, 90]
    left, right = (
        LineString([(s.x_mm, s.y_mm) for s in plan.needle_points(obj.id, "cover")]).bounds for obj in plan.objects
    )
    assert left[2] > right[0] + 0.3  # sonst klafft am Schnitt eine Lücke
    assert not plan.misfits


def test_stitch_type_before_a_cut_applies_to_both_parts(tmp_path: Path, profiles: Profiles) -> None:
    chosen = {"form": "form1", "at": [23, 30], "stitch": "fill"}
    cut = {"form": "form1", "cut": [[20, 32], [26, 32]]}

    def kinds(*edits: Any) -> list[str]:
        return [part.kind for part in sew(tmp_path, profiles, L_SHAPE.format(w=6), edits).plan.parts]

    assert kinds(chosen, cut) == ["fill", "fill"]
    assert sorted(kinds(cut, chosen)) == ["fill", "satin"]
    assert sorted(kinds(chosen, cut, {"form": "form1", "at": [40, 43]})) == ["fill", "satin"]


@pytest.mark.parametrize("cut", [[[20, 20], [25, 25]], [[20, 23], [25, 25]], [[20, 38], [25, 33]]])
def test_cut_through_a_ring_opens_it(tmp_path: Path, profiles: Profiles, cut: Any) -> None:
    """Auch schräg oder genau durch die Ecke, wo der Umriss beginnt."""
    ring = '<path d="M20 20h30v30h-30Z M25 25v20h20v-20Z"/>'
    plan = sew(tmp_path, profiles, ring, [{"form": "form1", "cut": cut}]).plan
    [part] = plan.parts
    assert sorted(mode for _, mode in part.corners).count("split") == 1
    assert (len(part.columns), plan.misfits) == (1, ())
    second = {"form": "form1", "cut": [[50, 50], [45, 45]]}
    assert len(sew(tmp_path, profiles, ring, [{"form": "form1", "cut": cut}, second]).plan.parts) == 2


def test_corner_can_be_split_and_joined(tmp_path: Path, profiles: Profiles) -> None:
    def columns_and_mode(edits: Any) -> tuple[int, str]:
        [part] = sew(tmp_path, profiles, L_SHAPE.format(w=6), edits).plan.parts
        [(_, mode)] = part.corners
        return len(part.columns), mode

    assert columns_and_mode([]) == (1, "joined")
    assert columns_and_mode([{"form": "form1", "at": [23, 43], "corner": "split"}]) == (2, "split")


def test_narrow_corner_runs_through_and_wide_one_is_split(tmp_path: Path, profiles: Profiles) -> None:
    shape = '<path d="M20 20h{0}v{1}h{1}v{0}H20Z" fill="red"/>'
    for width, count in ((4, 1), (10, 2)):  # 2 und 5 mm
        [part] = sew(tmp_path, profiles, shape.format(width, 3 * width), []).plan.parts
        assert len(part.columns) == count


@pytest.mark.parametrize(
    ("kind", "types"), [("fill", ["fill"]), ("satin", ["satin"]), ("running", ["running"]), ("skip", [])]
)
def test_stitch_type_by_hand(tmp_path: Path, profiles: Profiles, kind: str, types: list[str]) -> None:
    edits = [{"form": "form1", "stitch": kind}]
    plan = sew(tmp_path, profiles, L_SHAPE.format(w=6) + BLOCK, edits).plan
    assert [obj.type for obj in plan.objects] == [*types, "fill"]


@pytest.mark.parametrize(("kind", "types"), [("satin", ["satin"]), ("running", ["running"]), ("skip", [])])
def test_line_by_hand(tmp_path: Path, profiles: Profiles, kind: str, types: list[str]) -> None:
    line = '<path id="line" d="M20 60H60" stroke="red" stroke-width="3"/>'
    plan = sew(tmp_path, profiles, line + BLOCK, [{"form": "line", "stitch": kind}]).plan
    assert [obj.type for obj in plan.objects] == [*types, "fill"]


def test_edit_that_no_longer_fits_is_reported(tmp_path: Path, profiles: Profiles) -> None:
    edits = [{"form": "block", "cut": [[100, 60], [100, 80]]}, {"form": "weg", "stitch": "fill"}]
    plan = sew(tmp_path, profiles, BLOCK, edits).plan
    assert len(plan.objects) == 1
    assert len(plan.misfits) == 2
    assert [finding.rule for finding in rules.check(plan, profiles)] == ["edit"]


@pytest.mark.parametrize(
    "bad", ["kaputt", '[{"form": "a", "stitch": "x"}]', '[{"form": "a", "cut": [[1e308, 0], [0, 1]]}]']
)
def test_unreadable_edits_are_refused(tmp_path: Path, profiles: Profiles, bad: str) -> None:
    with pytest.raises(ValueError, match="nicht lesbar"):
        sew(tmp_path, profiles, BLOCK, bad)


def test_far_away_cut_is_reported(tmp_path: Path, profiles: Profiles) -> None:
    """Große Zeichenflächen gibt es, deshalb sind auch große Zahlen erlaubt."""
    plan = sew(tmp_path, profiles, BLOCK, [{"form": "block", "cut": [[1e12, 0], [0, -1e12]]}]).plan
    assert (len(plan.objects), len(plan.misfits)) == (1, 1)


def test_empty_note_means_no_edits(tmp_path: Path, profiles: Profiles) -> None:
    assert sew(tmp_path, profiles, BLOCK, " \n").plan.edits == ()


SQUARES = [("a", 20, "red"), ("b", 50, "blue"), ("c", 80, "red")]


def test_parts_follow_the_drawing_not_the_stitching_order(tmp_path: Path, profiles: Profiles) -> None:
    shapes = [f'<rect id="{name}" x="{x}" y="20" width="16" height="16" fill="{color}"/>' for name, x, color in SQUARES]
    edits = [{"form": "a", "cut": [[28, 20], [28, 36]]}, {"form": "a", "at": [32, 28], "angle_deg": 90}]
    plan = sew(tmp_path, profiles, "".join(shapes), edits).plan
    assert [part.form for part in plan.parts] == ["a", "a", "b", "c"]
    assert [obj.color for obj in plan.objects] == ["#ff0000"] * 3 + ["#0000ff"]
    assert [part.angle_deg for part in plan.parts if part.at and 28 < part.at[0] < 36] == [90]


def test_stop_after_a_skipped_shape_stays(tmp_path: Path, profiles: Profiles) -> None:
    stop = 'xmlns:i="http://inkstitch.org/namespace" i:stop_after="true"'
    shapes = [
        f'<rect id="{name}" x="{x}" y="20" width="16" height="16" fill="red" {stop if name == "b" else ""}/>'
        for name, x, _ in SQUARES
    ]
    plan = sew(tmp_path, profiles, "".join(shapes), [{"form": "b", "stitch": "skip"}]).plan
    assert [obj.id for obj in plan.objects] == ["a", "c"]
    steps = [s.object_id or s.command for s in plan.stitches() if s.object_id or s.command == "stop"]
    assert [name for name, _ in groupby(steps)] == ["a", "stop", "c"]


def test_wide_line_chosen_as_satin_counts_for_the_suggested_width(tmp_path: Path, profiles: Profiles) -> None:
    line = '<path id="dick" d="M-300 50H500" stroke="red" stroke-width="40"/>'
    edits = [{"form": "dick", "stitch": "satin"}]
    with pytest.raises(TooLargeError) as refusal:
        sew(tmp_path, profiles, line, edits)
    width = refusal.value.fitting_width_mm
    assert width is not None
    assert sew(tmp_path, profiles, line, edits, width).plan.size_mm()[0] > 200


def test_direction_alone_does_not_make_a_wide_line_stitchable(tmp_path: Path, profiles: Profiles) -> None:
    line = '<path id="dick" d="M-300 50H500" stroke="red" stroke-width="40"/>'
    with pytest.raises(TooLargeError) as refusal:
        sew(tmp_path, profiles, line + '<path d="M-300 80H500" stroke="red"/>', [{"form": "dick", "angle_deg": 30}])
    with pytest.raises(TooLargeError) as without:
        sew(tmp_path, profiles, line + '<path d="M-300 80H500" stroke="red"/>', [])
    assert refusal.value.fitting_width_mm == without.value.fitting_width_mm
