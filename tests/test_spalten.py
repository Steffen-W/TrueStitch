"""Schmale Flächen wie Buchstaben werden Satin, wenn er die Form trifft, sonst bleiben sie Fläche."""

import math
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from shapely import LineString, Point, Polygon, box, unary_union
from shapely.affinity import affine_transform, rotate, translate

from truestitch import columns, plate
from truestitch.digitize import digitize
from truestitch.drawing import load
from truestitch.plan import Plan, TooLargeError
from truestitch.profiles import Profiles
from truestitch.settings import Settings

LIMITS = (0.5, 4.0, 0.05)

ARC = LineString([(10 + 5 * math.cos(a), 10 + 5 * math.sin(a)) for a in np.linspace(0.7, 2 * math.pi - 0.7, 60)])
LETTERS: dict[str, Any] = {
    "I": box(0, 0, 2, 12),
    "C": ARC.buffer(0.9, cap_style="flat"),
    "O": Point(10, 10).buffer(6).difference(Point(10, 10).buffer(4)),
    "L": unary_union([box(0, 0, 2, 12), box(0, 10, 8, 12)]),
    "T": unary_union([box(0, 0, 10, 2), box(4, 0, 6, 12)]),
    "H": unary_union([box(0, 0, 2, 12), box(8, 0, 10, 12), box(0, 5, 10, 7)]),
    "X": unary_union([LineString([(0, 0), (8, 12)]).buffer(1), LineString([(8, 0), (0, 12)]).buffer(1)]),
}


@pytest.fixture(scope="module")
def profiles() -> Profiles:
    return Profiles.load("tshirt_jersey")


def path(*shapes: Any, extra: str = "") -> str:
    rings = [ring for shape in shapes for ring in (shape.exterior, *shape.interiors)]
    d = "".join("M" + " L".join(f"{x} {y}" for x, y in ring.coords[:-1]) + "Z" for ring in rings)
    return f'<path id="wort" d="{d}" fill="#c02020" {extra}/>'


def plan_of(folder: Path, profiles: Profiles, content: str) -> Plan:
    svg = folder / "a.svg"
    head = '<svg xmlns="http://www.w3.org/2000/svg" width="80mm" height="60mm" viewBox="0 0 80 60">'
    svg.write_text(head + content + "</svg>")
    return digitize(svg, profiles).plan


def pieces(shape: Any) -> list[Any]:
    layout = columns.find(shape, *LIMITS)
    return [*layout.pieces] if layout else []


def satin(shape: Any) -> list[columns.Column]:
    """Die Spalten einer Form, die Satin werden muss."""
    found = [column for column in pieces(shape) if isinstance(column, columns.Column)]
    return found or pytest.fail("keine Spalten")


def types(plan: Plan) -> list[str]:
    return [obj.type for obj in plan.objects]


@pytest.mark.parametrize("angle", [0, 37, 90])
@pytest.mark.parametrize("letter", LETTERS)
def test_letters_become_columns(letter: str, angle: float) -> None:
    shape = rotate(LETTERS[letter], angle)
    found = satin(shape)
    assert columns.error(shape, columns.cover(found)) <= 0.08  # die Enden sind um einen halben Faden kürzer
    assert all(column.left.shape == column.right.shape for column in found)
    assert all(1.7 <= column.width_mm <= 2.3 for column in found)


@pytest.mark.parametrize(("letter", "count"), [("I", 1), ("C", 1), ("O", 1), ("T", 2), ("H", 3), ("X", 2)])
def test_one_column_for_each_stroke(letter: str, count: int) -> None:
    assert len(pieces(LETTERS[letter])) == count


@pytest.mark.parametrize(
    "shape",
    [
        box(0, 0, 20, 15),  # breite Fläche
        box(0, 0, 0.4, 0.8),  # Punkt auf einem kleinen i
        box(0, 0, 0.6, 0.6).buffer(0.1),  # dasselbe mit runden Ecken, wurde früher ein winziges X
        box(0, 0, 50, 0.004),  # Haarlinie, brauchte früher fast eine Minute
        Point(0, 0).buffer(1.5),  # Punkt, hat keinen Strich
        Point(0, 0).buffer(4).difference(Point(0, 0).buffer(0.5)),  # alle Stiche träfen sich im Loch
        Point(0, 0).buffer(2).difference(Point(0, 0).buffer(0.1)),
        Polygon([(0, 0), (4, 0), (2, 3.5)]),  # Dreieck
        unary_union([box(0, 0, 100, 3), Polygon([(100, 0), (100, 3), (125, 0.2), (125, 0)])]),  # Spitze würde fehlen
        Polygon([(5, 0), (6, 4), (10, 5), (6, 6), (5, 10), (4, 6), (0, 5), (4, 4)]),  # Stern
    ],
)
def test_other_shapes_stay_areas(shape: Polygon) -> None:
    assert columns.find(shape, *LIMITS) is None


def test_only_fine_shapes_become_a_line_instead() -> None:
    """Wo Satin nicht passt, wirkte eine Linie neben kräftigeren Buchstaben zu dünn."""

    def uneven(size: float) -> Polygon:  # der dünne Teil ist zu schmal für Satin
        corners = [(0, 0), (40, 0), (40, 0.9), (60, 0.9), (60, 1.1), (40, 1.1), (40, 2), (0, 2)]
        return Polygon([(size * x, size * y) for x, y in corners])

    fine = columns.find(uneven(0.4), 0.5, 6, 0.08)
    assert fine is not None
    assert [type(piece) for piece in fine.pieces] == [columns.Run]
    assert columns.find(uneven(1), 1.2, 6, 0.08) is None


def test_narrow_gap_stays_open() -> None:
    """Ein C mit engem Spalt: Hinter dem Ende liegt gleich das andere Ende."""
    shape = Point(0, 0).buffer(6) - Point(0, 0).buffer(4) - box(0, -0.25, 9, 0.25)
    assert isinstance(shape, Polygon)
    [column] = satin(shape)
    ends = [LineString([column.left[end], column.right[end]]) for end in (0, -1)]
    assert ends[0].distance(ends[1]) > 0.7


def test_error_counts_what_is_missing_and_what_is_too_much() -> None:
    covered = columns.cover([columns.Column(np.array([[0.0, 0], [0, 10]]), np.array([[2.0, 0], [2, 10]]), 2)])
    assert columns.error(box(0, 0, 2, 10), covered) == pytest.approx(0, abs=0.001)
    assert columns.error(box(0, 0, 2, 20), covered) == pytest.approx(0.5, abs=0.01)
    assert columns.error(box(0, 0, 2, 5), covered) == pytest.approx(1, abs=0.02)


SLANTED = Polygon([(0, 0), (2, 1.5), (2, 12), (0, 10.5)])
TABLE = unary_union(
    [box(0, 0, 2.4, 6), box(9, 0, 11.2, 6), Polygon([(-0.3, 4), (11.2, 4.4), (11.2, 6.4), (-0.4, 6.9)])]
)


@pytest.mark.parametrize("shape", [LETTERS["I"], LETTERS["T"], LETTERS["H"], LETTERS["L"], SLANTED, TABLE])
def test_the_last_thread_stays_inside(shape: Any) -> None:
    """Der Faden ist 0,4 mm dick und soll am Ende einer Spalte nicht über die Form hinausragen."""
    for column in satin(shape):
        for end in (0, -1):
            seam = LineString([column.left[end], column.right[end]])
            middle = LineString([seam.interpolate(share, normalized=True) for share in (0.15, 0.85)])
            assert shape.buffer(0.1).contains(middle.buffer(0.2, cap_style="flat"))


def cut_bar(angle: float) -> Polygon:
    """Balken, 2 mm breit, rechts schräg abgeschnitten."""
    shift = math.tan(math.radians(angle))
    return Polygon([(0, 0), (12 - shift, 0), (12 + shift, 2), (0, 2)])


# Wie rechts am e: ein leicht schräger Bogen endet auf einem Querstrich, die Unterkante ist waagerecht.
CORNER = unary_union([box(-10, 10, 2, 12), Polygon([(0, 0), (2, 0), (2.9, 12), (0.9, 12)])])


@pytest.mark.parametrize(
    ("shape", "corners"),
    [(cut_bar(angle), cut_bar(angle).exterior.coords[1:3]) for angle in (0, 10, 30, -30)] + [(CORNER, [(2.9, 12)])],
)
def test_last_stitch_follows_the_end_of_the_shape(
    shape: Polygon, corners: list[tuple[float, float]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(columns, "END_MARGIN_MM", 0.0)
    found = satin(shape)
    sewn = [Point(point) for column in found for rail in (column.left, column.right) for point in rail]
    for corner in corners:
        assert min(Point(corner).distance(point) for point in sewn) < 0.05


def test_each_letter_of_a_word_is_judged_alone(profiles: Profiles, tmp_path: Path) -> None:
    """Auch wenn alle in einem Pfad liegen. Was keinen Strich hat, bleibt eine Fläche."""
    word = path(translate(LETTERS["O"], 2, 2), translate(box(0, 0, 15, 12), 25, 5), translate(LETTERS["T"], 50, 5))
    plan = plan_of(tmp_path, profiles, word)
    assert types(plan) == ["satin", "fill", "satin", "satin"]
    assert len({obj.id for obj in plan.objects}) == 4
    assert {obj.color for obj in plan.objects} == {"#c02020"}
    assert [obj.target_width_mm for obj in plan.objects] == [
        pytest.approx(2, abs=0.1),
        None,
        *[pytest.approx(2, abs=0.1)] * 2,
    ]


@pytest.mark.parametrize(
    "matrix", [(1, 0, 0, 1, 0, 0), (0.8, 0.6, -0.6, 0.8, 20, 5), (1.5, 0, 0, 1.5, 0, 0), (1.6, 0, 0, 0.8, 0, 0)]
)
def test_stitches_hit_the_letter(profiles: Profiles, tmp_path: Path, matrix: tuple[float, ...]) -> None:
    """Auch gedreht, vergrößert und verzerrt."""
    a, b, c, d, x, y = matrix
    plan = plan_of(tmp_path, profiles, path(LETTERS["C"], extra=f'transform="matrix({a} {b} {c} {d} {x} {y})"'))
    assert types(plan) == ["satin"]
    seam = LineString([(s.x_mm, s.y_mm) for s in plan.needle_points(layer="cover")])
    stitched = seam.buffer(0.3).buffer(-0.3)
    wanted = affine_transform(LETTERS["C"], [a, c, b, d, x, y])
    assert wanted.difference(stitched).area < 0.03 * wanted.area
    assert stitched.difference(wanted.buffer(plan.objects[0].pull_comp_mm_per_side)).area < 0.03 * wanted.area


@pytest.mark.parametrize("angle", [0, 20])
def test_width_decides_between_satin_and_area(profiles: Profiles, tmp_path: Path, angle: float) -> None:
    """Unter 0,5 mm ein Laufstich, genau 6 mm werden noch Satin."""
    bars = [rotate(box(x, 10, x + width, 40), angle) for x, width in ((10, 0.45), (25, 0.55), (40, 6), (60, 6.01))]
    assert types(plan_of(tmp_path, profiles, path(*bars))) == ["running", "satin", "satin", "fill"]


def small_e(width: float) -> Any:
    """Ein e mit dieser Strichbreite. Der Querstrich ist wie in den meisten Schriften dünner."""
    arc = LineString([(5 * width * math.cos(a), 5 * width * math.sin(a)) for a in np.linspace(0.7, 2 * math.pi, 60)])
    bar = LineString([(-5 * width, 0), (5 * width, 0)])
    return translate(arc.buffer(width / 2, cap_style="flat") | bar.buffer(0.42 * width, cap_style="square"), 30, 30)


@pytest.mark.parametrize(("width", "kind"), [(0.35, "running"), (0.45, "running"), (0.6, "satin"), (1, "satin")])
def test_fine_letters_keep_their_hole(profiles: Profiles, tmp_path: Path, width: float, kind: str) -> None:
    """Als Füllstich liefen sie zu."""
    letter = small_e(width)
    plan = plan_of(tmp_path, profiles, path(letter))
    assert set(types(plan)) == {kind}
    hole = Polygon(letter.interiors[0])
    needle = LineString([(s.x_mm, s.y_mm) for s in plan.needle_points(layer="cover")])
    assert hole.difference(needle.buffer(0.2)).area > 0.4 * hole.area


def test_fine_shape_is_one_line_with_sharp_corners(profiles: Profiles, tmp_path: Path) -> None:
    """Hin und zurück, deshalb ohne Sprung und überall gleich dick."""
    shape = unary_union([box(10, 10, 10.4, 20), box(10, 19.6, 16, 20), box(10, 14, 14, 14.4)])
    plan = plan_of(tmp_path, profiles, path(shape))
    assert types(plan) == ["running"]
    stitches = [s for block in plan.blocks for s in block.stitches]
    assert not any(s.command == "jump" for s in stitches[2:])
    needle = [Point(s.x_mm, s.y_mm) for s in plan.needle_points(layer="cover")]
    assert min(Point(10.2, 19.8).distance(point) for point in needle) < 0.1
    assert shape.buffer(0.05).contains(LineString(needle))
    assert LineString(needle).length == pytest.approx(2 * (9.6 + 5.7 + 3.7), rel=0.1)


def test_line_does_not_break_at_a_thin_place(profiles: Profiles, tmp_path: Path) -> None:
    shape = Polygon([(10, 10), (30, 10.35), (50, 10), (50, 10.8), (30, 10.4), (10, 10.8)])
    plan = plan_of(tmp_path, profiles, path(shape))
    assert "fill" not in types(plan)
    seam = LineString([(s.x_mm, s.y_mm) for s in plan.needle_points(layer="cover")])
    assert seam.bounds[0] < 10.6 and seam.bounds[2] > 49.4


def test_shape_larger_than_the_machine_is_not_searched(
    profiles: Profiles, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Eine falsch skalierte SVG bräuchte sonst sehr viel Speicher, bevor sie als zu groß gemeldet wird."""
    searched = []
    monkeypatch.setattr(columns, "find", lambda area, *_: searched.append(area.bounds))
    with pytest.raises(TooLargeError):
        plan_of(tmp_path, profiles, path(box(0, 0, 20000, 3), box(0, 10, 50, 13)))
    assert searched == [pytest.approx((0, 10, 50, 13))]


def test_column_may_use_the_whole_pattern(profiles: Profiles, tmp_path: Path) -> None:
    assert types(plan_of(tmp_path, profiles, path(box(0, 0, 260, 3)))) == ["satin"]
    rounded = LineString([(1.5, 1.5), (259.5, 1.5)]).buffer(1.5)  # 261 mm lang, die Spalte aber nur knapp 260
    assert types(plan_of(tmp_path, profiles, path(rounded))) == ["satin"]


def test_invisible_splinters_are_not_reported(profiles: Profiles, tmp_path: Path) -> None:
    """Sie entstehen, wo ein Umriss sich selbst berührt."""
    splinter = "M20 20 L20.00001 20 L20 20.00001Z"
    plan = plan_of(tmp_path, profiles, path(LETTERS["I"]).replace(' d="', f' d="{splinter}'))
    assert types(plan) == ["satin"]
    assert plan.skipped == ()


def test_letters_are_stitched_as_drawn(profiles: Profiles, tmp_path: Path) -> None:
    """Auch wenn der erste aus zwei Teilen besteht, die jeweils im anderen beginnen."""
    d = "M9 7V20H7V5H9Z M8 6H20V8H8Z M40 5H42V30H40Z M60 5H62V30H60Z"
    plan = plan_of(tmp_path, profiles, f'<path d="{d}"/>')
    lefts = [min(s.x_mm for s in plan.needle_points(obj.id, "cover")) for obj in plan.objects]
    assert lefts == sorted(lefts)


def test_many_dots_in_one_path_are_quick(profiles: Profiles, tmp_path: Path) -> None:
    dots = [box(x / 2, y / 2, x / 2 + 0.2, y / 2 + 0.2) for x in range(60) for y in range(60)]
    svg = tmp_path / "a.svg"
    svg.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 60" width="80mm">{path(*dots)}</svg>')
    start = time.perf_counter()
    assert len(load(svg, None, lambda _: True, lambda part, *_: columns.find(part, *LIMITS)).nodes) == 3600
    assert time.perf_counter() - start < 10  # vorher 19 s, jetzt rund 2 s


def test_switch_keeps_areas(profiles: Profiles, tmp_path: Path) -> None:
    letter = path(LETTERS["C"])
    assert types(plan_of(tmp_path, profiles, letter)) == ["satin"]
    assert types(plan_of(tmp_path, Settings(narrow_as_satin=False).apply(profiles), letter)) == ["fill"]


def test_clipped_letters_stay_areas(profiles: Profiles, tmp_path: Path) -> None:
    """Ink/Stitch übergeht Beschneidungen bei Satin."""
    clip = '<clipPath id="c"><rect width="10" height="20"/></clipPath>'
    assert types(plan_of(tmp_path, profiles, clip + path(LETTERS["O"], extra='clip-path="url(#c)"'))) == ["fill"]


def test_unexpected_trouble_leaves_an_area(profiles: Profiles, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: object) -> None:
        raise ValueError("unerwartet")

    monkeypatch.setattr(columns, "find", fail)
    assert types(plan_of(tmp_path, profiles, path(LETTERS["C"]))) == ["fill"]


def test_plates_keep_their_stitch_types(profiles: Profiles, tmp_path: Path) -> None:
    """Der Keil für Flächen auf Platte 1 ist schmal und muss trotzdem eine Fläche bleiben."""
    first = plate.build(1, profiles)
    svg = tmp_path / "platte.svg"
    svg.write_bytes(first.svg())
    with_rule, without = (
        types(digitize(svg, p, variants=first.variants).plan)
        for p in (profiles, Settings(narrow_as_satin=False).apply(profiles))
    )
    assert with_rule == without
    assert "fill" in with_rule
