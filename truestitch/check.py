"""Liest eine geschriebene PES zurück und vergleicht sie mit dem Stichplan.

Der Export verschiebt den Ursprung, rundet auf 0,1 mm, ergänzt Nullstiche, kodiert Sprünge um und
ersetzt jede Farbe durch die ähnlichste der Brother-Garnpalette. Beide Seiten werden deshalb zuerst
auf dieselbe Form gebracht. Nicht verglichen werden Schnitte, denn der Export schreibt sie zu jedem
Sprung, und Zwischenziele von Sprüngen.
"""

import math
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from truestitch import inkstitch
from truestitch.plan import ColorBlock, Command, Plan, bounds
from truestitch.reader import UNITS_PER_MM, read

TOLERANCE_MM = 0.06  # halber Rasterschritt je Achse und etwas Reserve für Rechenfehler

Point = tuple[float, float]


@dataclass(frozen=True, slots=True)
class NeedlePath:
    """Einstiche ohne Nullbewegungen. Sprünge und Wechsel stehen vor dem Einstich mit dieser Nummer."""

    points: list[Point]
    jumps: set[int]
    changes: list[tuple[int, Command]]  # Farbwechsel und Halte in Reihenfolge


def compare(plan: Plan, pes: Path) -> list[str]:
    """Abweichungen in Worten. Eine leere Liste heißt: Die Datei entspricht dem Plan."""
    blocks = read(pes)
    planned = bounds(plan.stitches())
    written = bounds(stitch for block in blocks for stitch in block.stitches)
    # Ink/Stitch legt den Ursprung in die Mitte aller Bewegungen.
    expected, actual = _normalize(_steps(plan.blocks, planned.center)), _normalize(_steps(blocks, (0, 0)))
    if len(expected.points) != len(actual.points):
        return [f"{len(actual.points)} Einstiche in der Datei, {len(expected.points)} geplant"]

    problems = []
    for number, (want, have) in enumerate(zip(expected.points, actual.points, strict=True)):
        if max(abs(want[0] - have[0]), abs(want[1] - have[1])) > TOLERANCE_MM:
            problems.append(
                f"Einstich {number}: geplant {want[0]:.2f}/{want[1]:.2f} mm, Datei {have[0]:.2f}/{have[1]:.2f} mm"
            )
            break  # danach ist meist alles verschoben, eine Meldung genügt
    if expected.jumps != actual.jumps:
        problems.append(f"Sprünge verschieden vor Einstich {sorted(expected.jumps ^ actual.jumps)[:5]}")
    if expected.changes != actual.changes:
        problems.append(f"Farbwechsel oder Halte verschieden{_first_difference(expected.changes, actual.changes)}")
    if any(abs(a - b) > 2 * TOLERANCE_MM for a, b in zip(planned.size, written.size, strict=True)):
        problems.append(f"Stickfeld verschieden: geplant {planned.size}, Datei {written.size} mm")
    colors, written_colors = _palette([block.color for block in plan.blocks]), [block.color for block in blocks]
    if colors != written_colors:
        problems.append(f"Garnfarben verschieden{_first_difference(colors, written_colors)}")
    return problems


def _first_difference(planned: Sequence[object], written: Sequence[object]) -> str:
    for number, (want, have) in enumerate(zip(planned, written, strict=False), 1):
        if want != have:
            return f" ab Nummer {number}: geplant {want}, Datei {have}"
    return f": {len(planned)} geplant, {len(written)} in der Datei"


def _palette(colors: list[str]) -> list[str]:
    """Farben der Garnpalette, die der Export für diese Farben wählt."""
    engine = inkstitch.load()
    pec = engine.pec
    threads = pec.get_thread_set()
    wanted = [engine.pystitch.EmbThread(color) for color in colors]
    return [pec.get_thread_set()[index].hex_color() for index in pec.build_unique_palette(threads, wanted)]


def _steps(blocks: tuple[ColorBlock, ...], origin: Point) -> Iterator[tuple[Command, Point]]:
    return ((s.command, (s.x_mm - origin[0], s.y_mm - origin[1])) for block in blocks for s in block.stitches)


def _normalize(steps: Iterable[tuple[Command, Point]]) -> NeedlePath:
    path = NeedlePath([], set(), [])
    for command, point in steps:
        if command == "jump":
            path.jumps.add(len(path.points))
        elif command in ("color_change", "stop"):
            path.changes.append((len(path.points), command))
        elif command == "stitch" and not (path.points and _to_grid(path.points[-1]) == _to_grid(point)):
            path.points.append(point)
    path.jumps.discard(len(path.points))  # ein Sprung am Ende hat keinen Einstich mehr, vor dem er stehen könnte
    return path


def _to_grid(point: Point) -> tuple[int, int]:
    return math.floor(point[0] * UNITS_PER_MM + 0.5), math.floor(point[1] * UNITS_PER_MM + 0.5)
