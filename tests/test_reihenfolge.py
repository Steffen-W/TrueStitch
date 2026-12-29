"""Die Reihenfolge spart Sprünge, ohne das Bild zu ändern."""

from pathlib import Path

import pytest
from shapely import box

from truestitch.digitize import digitize
from truestitch.order import Form, arrange
from truestitch.plan import Plan
from truestitch.profiles import Profiles


def dot(x: float, y: float = 0, color: str = "red", source: str = "", is_last: bool = False) -> Form:
    area = box(x, y, x + 8, y + 8)
    return Form(source or f"{x} {y}", color, area, area, area, is_last)


def order(*forms: Form) -> list[int]:
    return [index for index, _ in arrange(forms, 1)]


def test_neighbors_follow_each_other() -> None:
    assert order(*map(dot, (0, 40, 10, 30, 20))) in ([0, 2, 4, 3, 1], [1, 3, 4, 2, 0])


def test_rows_are_stitched_back_and_forth() -> None:
    steps = order(*(dot(x, y) for y in (0, 11, 22) for x in (0, 10, 20, 30)))
    for row in range(3):
        across = [i % 4 for i in steps[4 * row : 4 * row + 4]]
        assert across == ([0, 1, 2, 3] if across[0] == 0 else [3, 2, 1, 0])
        assert len({i // 4 for i in steps[4 * row : 4 * row + 4]}) == 1


def test_touching_forms_keep_their_order() -> None:
    assert order(dot(8.5), dot(30), dot(0)) == [1, 0, 2]
    assert order(dot(8.5, source="a"), dot(30), dot(0, source="a")) in ([1, 0, 2], [2, 0, 1])


def test_colors_are_joined_where_nothing_lies_between() -> None:
    assert order(dot(0), dot(20, color="blue"), dot(40)) == [0, 2, 1]
    assert order(dot(0), dot(8, color="blue"), dot(16)) == [0, 1, 2]


def test_nothing_moves_across_a_stop() -> None:
    assert order(dot(0), dot(40), dot(20, is_last=True), dot(10), dot(30)) in ([0, 1, 2, 3, 4], [0, 1, 2, 4, 3])
    assert order(dot(0, is_last=True), dot(20, color="blue"), dot(40)) == [0, 2, 1]


def test_stitches_follow_the_order(tmp_path: Path) -> None:
    """Farben zusammengelegt, die Linie umgedreht und Teile eines Pfads einzeln geordnet."""

    def stitch(content: str) -> Plan:
        svg = tmp_path / "a.svg"
        svg.write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="80mm" height="40mm" viewBox="0 0 80 40">{content}</svg>'
        )
        return digitize(svg, Profiles.load("tshirt_jersey")).plan

    line = '<path id="{}" d="{}" fill="none" stroke="{}" stroke-width="{}"/>'
    plan = stitch(
        line.format("a", "M5 5H40", "red", 2)
        + line.format("b", "M5 30H40", "blue", 2)
        + line.format("c", "M5 9H42", "red", 0.5)
    )
    assert [obj.id for obj in plan.objects] == ["a", "c", "b"]
    assert len(plan.blocks) == 2
    plan = stitch('<path id="d" d="M0 0h8v8h-8Z M60 0h8v8h-8Z M20 0h8v8h-8Z"/>')
    lefts = [min(s.x_mm for s in plan.needle_points(obj.id)) for obj in plan.objects]
    assert lefts == pytest.approx(sorted(lefts))
