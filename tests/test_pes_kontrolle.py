"""Die Kontrolle der PES gleicht nur Rundung aus, jede echte Abweichung muss auffallen."""

from pathlib import Path

import pytest

from truestitch import check
from truestitch.plan import ColorBlock, Command, Plan, Stitch

Steps = list[tuple[float, float, Command]]


def stitches(*xs: float) -> Steps:
    return [(x, 0, "stitch") for x in xs]


def compare(monkeypatch: pytest.MonkeyPatch, planned: Steps, written: Steps) -> list[str]:
    def blocks(steps: Steps) -> tuple[ColorBlock, ...]:
        return (ColorBlock("#000000", tuple(Stitch(x, y, command, "cover", "a") for x, y, command in steps)),)

    monkeypatch.setattr(check, "read", lambda _: blocks(written))
    return check.compare(Plan((), blocks(planned), (10, 10), ()), Path("a.pes"))


@pytest.mark.parametrize(
    ("planned", "written"),
    [
        (stitches(-1, 0, 0.1, 1), stitches(-1, 0, 0.1, 1)),
        (stitches(-1, 0, 0.04, 1), stitches(-1, 0, 1)),  # fällt gerundet auf den vorigen
        (stitches(-1, 0, 0.05, 1), stitches(-1, 0, 1)),  # genau auf der Grenze ist beides richtig
        (stitches(-1, 0, 0.05, 1), stitches(-1, 0, 0.1, 1)),
        (stitches(-1, 0.02, 0.08, 1), stitches(-1, 0, 0.1, 1)),
        (stitches(-1, 1), stitches(-1, -1, 1, 1)),  # Nullstiche, wie sie der Export ergänzt
        (
            [*stitches(-1, 0, 0.04), (0.5, 0, "jump"), *stitches(1)],
            [*stitches(-1, 0), (0.5, 0, "jump"), *stitches(1)],
        ),
        (  # erst der Sprung zeigt, zu welcher Seite gerundet wurde
            [*stitches(-1, 0, 0.05), (0.1, 0, "jump"), *stitches(0.1, 1)],
            [*stitches(-1, 0, 0), (0.1, 0, "jump"), *stitches(0.1, 1)],
        ),
        (
            [*stitches(-1, 0, 0.05), (0.1, 0, "jump"), *stitches(0.1, 1)],
            [*stitches(-1, 0, 0.1), (0.1, 0, "jump"), *stitches(0.1, 1)],
        ),
        (
            [*stitches(-1, 0, 0.05), (0.05, 0, "stop"), *stitches(0.1, 1)],
            [*stitches(-1, 0, 0), (0, 0, "stop"), *stitches(0.1, 1)],
        ),
        (stitches(-1, 0, 0.05, 0, 0.1, 1), stitches(-1, 0, 0, 0, 0.1, 1)),  # oder erst ein späterer Einstich
        (stitches(-1, 0, 0.05, 0, 0.1, 1), stitches(-1, 0, 0.1, 0, 0.1, 1)),
    ],
)
def test_rounding_is_no_difference(monkeypatch: pytest.MonkeyPatch, planned: Steps, written: Steps) -> None:
    assert compare(monkeypatch, planned, written) == []


@pytest.mark.parametrize(
    ("planned", "written"),
    [
        (stitches(-1, 0, 0.1, 1), stitches(-1, 0, -0.1, 1)),  # beide dicht am vorigen, aber 0,2 mm auseinander
        (stitches(-1, 0, 0.1, 1), stitches(-1, 0, 1)),  # ein kleiner Einstich fehlt
        (stitches(-1, 0, 1), stitches(-1, 0, 0.1, 1)),  # ein kleiner Einstich zu viel
        (stitches(-1, 0, 0.1, 0.2, 1), stitches(-1, 0, 0.2, 1)),
        (stitches(-1, 0, 1), stitches(-1, 1)),
        ([*stitches(-1, 0), (0.5, 0, "jump"), *stitches(1)], stitches(-1, 0, 1)),
        ([*stitches(-1, 0), (0, 0, "stop"), *stitches(0.04, 1)], stitches(-1, 0, 1)),
        ([*stitches(-1, 0, 0.05), (0.1, 0, "jump"), *stitches(0.1, 1)], stitches(-1, 0, 0.1, 1)),
    ],
)
def test_real_differences_are_found(monkeypatch: pytest.MonkeyPatch, planned: Steps, written: Steps) -> None:
    assert compare(monkeypatch, planned, written)
