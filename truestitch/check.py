"""Liest eine geschriebene PES zurück und vergleicht sie mit dem Stichplan.

Der Export verschiebt den Ursprung, rundet auf 0,1 mm, ergänzt Nullstiche, kodiert Sprünge um und
ersetzt jede Farbe durch die ähnlichste der Brother-Garnpalette. Beide Seiten werden deshalb zuerst
auf dieselbe Form gebracht. Nicht verglichen werden Schnitte, denn der Export schreibt sie zu jedem
Sprung, und Zwischenziele von Sprüngen.
"""

import math
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from truestitch import inkstitch
from truestitch.plan import ColorBlock, Command, Plan, bounds
from truestitch.reader import read

TOLERANCE_MM = 0.06  # halber Rasterschritt je Achse und etwas Reserve für Rechenfehler
_EQUAL_MM = 1e-6  # so genau stimmen Abstände trotz Rechenfehlern überein

Point = tuple[float, float]


@dataclass(frozen=True, slots=True)
class NeedlePath:
    """Einstiche ohne Nullbewegungen. Sprünge und Wechsel stehen vor dem Einstich mit dieser Nummer."""

    points: list[Point] = field(default_factory=list)
    jumps: set[int] = field(default_factory=set)
    changes: dict[int, tuple[Command, ...]] = field(default_factory=dict)  # Farbwechsel und Halte in Reihenfolge

    def add(self, command: Command) -> None:
        number = len(self.points)
        if command == "jump":
            self.jumps.add(number)
        elif command in ("color_change", "stop"):
            self.changes[number] = (*self.changes.get(number, ()), command)

    def with_point(self, point: Point) -> "NeedlePath":
        return NeedlePath([*self.points, point], set(self.jumps), dict(self.changes))

    def before(self, number: int) -> tuple[bool, tuple[Command, ...]]:
        return number in self.jumps, self.changes.get(number, ())


def compare(plan: Plan, pes: Path) -> list[str]:
    """Abweichungen in Worten. Eine leere Liste heißt: Die Datei entspricht dem Plan."""
    blocks = read(pes)
    planned = bounds(plan.stitches())
    written = bounds(stitch for block in blocks for stitch in block.stitches)
    # Ink/Stitch legt den Ursprung in die Mitte aller Bewegungen.
    actual = _written_path(_steps(blocks, (0, 0)))
    expected = _planned_path(_steps(plan.blocks, planned.center), actual)
    if len(expected.points) != len(actual.points):
        return [f"{len(actual.points)} Einstiche in der Datei, {len(expected.points)} geplant"]

    problems = []
    for number, (want, have) in enumerate(zip(expected.points, actual.points, strict=True)):
        if _distance(want, have) > TOLERANCE_MM:
            problems.append(
                f"Einstich {number}: geplant {want[0]:.2f}/{want[1]:.2f} mm, Datei {have[0]:.2f}/{have[1]:.2f} mm"
            )
            break  # danach ist meist alles verschoben, eine Meldung genügt
    if expected.jumps != actual.jumps:
        problems.append(f"Sprünge verschieden vor Einstich {sorted(expected.jumps ^ actual.jumps)[:5]}")
    if expected.changes != actual.changes:
        changes = [list(path.changes.items()) for path in (expected, actual)]
        problems.append(f"Farbwechsel oder Halte verschieden{_first_difference(*changes)}")
    if any(abs(a - b) > 2 * TOLERANCE_MM for a, b in zip(planned.size, written.size, strict=True)):
        problems.append(f"Stickfeld verschieden: geplant {planned.size}, Datei {written.size} mm")
    colors, written_colors = _palette([block.color for block in plan.blocks]), [block.color for block in blocks]
    if colors != written_colors:
        problems.append(f"Garnfarben verschieden{_first_difference(colors, written_colors)}")
    return problems


def _distance(a: Point, b: Point) -> float:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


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


def _written_path(steps: Iterable[tuple[Command, Point]]) -> NeedlePath:
    path = NeedlePath()
    for command, point in steps:
        if command != "stitch":
            path.add(command)
        elif not path.points or path.points[-1] != point:
            path.points.append(point)
    path.jumps.discard(len(path.points))  # ein Sprung am Ende hat keinen Einstich mehr, vor dem er stehen könnte
    return path


def _planned_path(steps: Iterable[tuple[Command, Point]], actual: NeedlePath) -> NeedlePath:
    """Weg des Plans ohne die Einstiche, die gerundet auf den vorigen fallen.

    Das entscheidet die Datei, nicht eine eigene Rundung. Genau auf der Grenze ist beides möglich, dann zeigt erst
    das Folgende, was zutrifft. So lange werden beide Wege verfolgt.
    """
    paths = [NeedlePath()]
    for command, point in steps:
        if command != "stitch":
            for path in paths:
                path.add(command)
            continue
        following = []
        for path in paths:
            rests, moves = _readings(path, point, actual)
            if rests and moves:
                following += [path, path.with_point(point)]
            elif rests:
                following.append(path)
            else:
                path.points.append(point)
                following.append(path)
        paths = _matching(following, actual) if len(following) > 1 else following
    for path in paths:
        path.jumps.discard(len(path.points))
    return next((path for path in paths if len(path.points) == len(actual.points)), paths[0])


def _readings(path: NeedlePath, point: Point, actual: NeedlePath) -> tuple[bool, bool]:
    """Ob ein geplanter Einstich auf dem vorigen liegen kann und ob er der nächste sein kann."""
    number = len(path.points)
    if not 0 < number <= len(actual.points):
        return False, True
    back = _distance(point, actual.points[number - 1])
    if back > TOLERANCE_MM:
        return False, True
    ahead = _distance(point, actual.points[number]) if number < len(actual.points) else math.inf
    return back < ahead + _EQUAL_MM, ahead < back + _EQUAL_MM


def _matching(paths: list[NeedlePath], actual: NeedlePath) -> list[NeedlePath]:
    """Wege, die bis hierher zur Datei passen, jeder nur einmal. Passt keiner, bleibt der erste."""
    result: dict[object, NeedlePath] = {}
    for path in paths:
        last = len(path.points) - 1
        if (
            last < len(actual.points)
            and _distance(path.points[last], actual.points[last]) <= TOLERANCE_MM
            and path.before(last) == actual.before(last)
        ):
            result.setdefault((last, path.before(last + 1)), path)
    return list(result.values()) or paths[:1]
