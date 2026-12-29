"""Sagt vor dem Sticken, was sich schlecht sticken lässt.

Geprüft wird nur der Stichplan, denn er zeigt, was die Nadel wirklich tut. Die Grenzwerte stehen in
``profile/digitalisierung/pruefregeln.json``, ``null`` schaltet eine Regel aus. Im Zweifel schweigt
eine Regel: Ein Fehlalarm schadet mehr als eine fehlende Warnung.
"""

import logging
import math
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import partial
from itertools import groupby, pairwise
from typing import Any

import numpy as np
import shapely
from shapely import LineString, MultiLineString, STRtree, box
from shapely.affinity import translate
from shapely.errors import ShapelyError
from shapely.geometry.base import BaseGeometry

from truestitch.plan import Bounds, Plan, Skipped, Stitch, StitchObject
from truestitch.profiles import Profiles, rules

MAX_PLACES = 20

_log = logging.getLogger(__name__)

# Radius, der die Zwischenräume der Fäden schließt, in Teilen ihres Abstands. Ab der Hälfte entsteht eine Fläche,
# viel mehr verschlösse gewollte Öffnungen.
_CLOSING = 0.6
_MIN_CLOSING_MM = 0.3  # in engen Kurven liegen die Fäden außen weiter auseinander
_THREAD_MM = 0.4  # so breit ist ein Laufstich auf dem Stoff
_TOUCHING_MM = 0.15  # so genau zeigen Satinstiche, wo eine Form in der Vorlage endet
_LUMP_MM = 3.0  # schmalere Stapel sind Nähte und Kreuzungen, wie sie in jeder Schrift vorkommen
_MARGIN_MM = 0.5  # Rand um eine Stelle, damit sie im Bild zu erkennen ist

Point = tuple[float, float]


@dataclass(frozen=True, slots=True)
class Finding:
    rule: str  # Kennung der Regel, wie in pruefregeln.json, „skipped“ oder „incomplete“
    text: str
    advice: str
    places: tuple[Bounds, ...]  # wichtigste zuerst; leer, wenn es das ganze Motiv betrifft


@dataclass(frozen=True, slots=True)
class _Shape:
    """Gestickte Fläche eines Objekts."""

    object: StitchObject
    needle: BaseGeometry
    closing_mm: float  # Radius, mit dem sie rekonstruiert ist
    runs: list[Any]  # Deckstiche am Stück, je Zeile x und y in mm


def check(plan: Plan, profiles: Profiles) -> list[Finding]:
    """Alle Auffälligkeiten, wichtigste zuerst, je Regel höchstens eine. Davor steht, was ausgelassen wurde.

    Scheitert die Geometrie an einer Form oder einer Regel, wird der Rest geprüft, und am Ende steht ein
    Hinweis darauf. Die Stickdatei gibt es trotzdem.
    """
    limits = rules()
    warning, hint = limits["warning"], limits["hint"]
    shapes, is_complete = _shapes(plan, profiles)
    findings = _missing_parts(plan.skipped)
    checks: list[tuple[bool, partial[Finding | None]]] = [  # ob die Regel alle Formen braucht, und die Regel
        (False, partial(_long_stitches, plan, warning["stitch_length_max_mm"])),
        (False, partial(_wide_satin, shapes, warning["satin_unsplit_needle_width_max_mm"])),
        (False, partial(_dense_points, shapes, warning["penetrations"])),
        (True, partial(_closing_gaps, shapes, warning["needle_gap_min_mm"], profiles)),
        (False, partial(_stacked_layers, shapes, warning["cover_layers_max"])),
        (True, partial(_visible_travel, plan, shapes, warning["visible_travel_max_mm"])),
        (False, partial(_many_stitches, plan, hint["stitch_count"])),
        (True, partial(_color_changes, plan, shapes, hint["avoidable_color_changes"])),
    ]
    has_all_shapes = is_complete
    for needs_all_shapes, rule in checks:
        if needs_all_shapes and not has_all_shapes:
            continue  # was eine fehlende Form verdeckt oder berührt, meldete diese Regel zu Unrecht
        try:
            if finding := rule():
                findings.append(finding)
        except ShapelyError as error:
            _log.warning("Prüfregel %s gescheitert: %s", rule.func.__name__, error)
            is_complete = False
    if not is_complete:
        findings.append(
            Finding(
                "incomplete",
                "Ein Teil der Stickerei ließ sich nicht prüfen, deshalb fehlen vielleicht Hinweise.",
                "Bitte die Vorschau vor dem Sticken genau ansehen.",
                (),
            )
        )
    return findings


def _missing_parts(skipped: Iterable[Skipped]) -> list[Finding]:
    """Je Grund ein Hinweis."""
    reasons: dict[tuple[str, str], list[Bounds | None]] = {}
    for part in skipped:
        reasons.setdefault((part.problem, part.advice), []).append(part.place)
    return [
        Finding(
            "skipped",
            ("Ein Teil fehlt" if len(places) == 1 else f"{len(places)} Teile fehlen") + f" in der Stickerei: {problem}",
            advice,
            _places(box(place.left, place.top, place.right, place.bottom) for place in places if place),
        )
        for (problem, advice), places in reasons.items()
    ]


def _long_stitches(plan: Plan, limit: float | None) -> Finding | None:
    if limit is None:
        return None
    long = [LineString([_xy(a), _xy(b)]) for a, b in _connections(plan) if math.dist(_xy(a), _xy(b)) > limit]
    if not long:
        return None
    return Finding(
        "stitch_length_max_mm",
        f"Einzelne Stiche sind sehr lang, der längste misst {_number(max(line.length for line in long))} mm.",
        "Lange Fäden bleiben leicht hängen. Bitte die Form dort schmaler machen oder als Fläche anlegen.",
        _places(long),
    )


def _wide_satin(shapes: list[_Shape], limit: float | None) -> Finding | None:
    def width(shape: _Shape) -> float:
        return (shape.object.target_width_mm or 0) + 2 * shape.object.pull_comp_mm_per_side

    if limit is None:
        return None
    wide = [shape for shape in shapes if shape.object.type == "satin" and width(shape) > limit]
    if not wide:
        return None
    return Finding(
        "satin_unsplit_needle_width_max_mm",
        f"Eine Linie wird mit {_number(max(map(width, wide)))} mm sehr breit gestickt, die Fäden liegen dort lose.",
        "Bitte die Linie dünner zeichnen oder als gefüllte Fläche anlegen.",
        _places(shape.needle for shape in wide),
    )


def _dense_points(shapes: list[_Shape], limits: dict[str, Any] | None) -> Finding | None:
    """Enge Innenbögen von Satin, dort treffen sich die Einstiche einer Kante.

    Unterlage und Verbindungsstiche zählen nicht mit: Jede Spalte beginnt und endet mit mehreren davon.
    Einstiche verschiedener Formen auch nicht, für die gibt es die Regel zu den Decklagen.
    """
    if limits is None or None in (limits["max_count"], limits["radius_mm"]):
        return None
    dense: list[BaseGeometry] = []
    for shape in shapes:
        if shape.object.type == "satin":
            # Auf 0,1 mm genau wie die Maschine. Wo Ink/Stitch eine Spalte neu ansetzt, trifft es denselben Punkt erneut.
            points = shapely.points(np.unique(np.concatenate(shape.runs).round(1), axis=0))
            near, _ = STRtree(points).query(points, predicate="dwithin", distance=limits["radius_mm"])
            dense += points[np.bincount(near, minlength=len(points)) > limits["max_count"]].tolist()
    if not dense:
        return None
    return Finding(
        "penetrations",
        "In engen Kurven sticht die Nadel sehr oft fast an dieselbe Stelle, das kann den Stoff beschädigen.",
        "Bitte die Form dort runder oder schmaler zeichnen.",
        _places(dense),
    )


def _closing_gaps(shapes: list[_Shape], limit: float | None, profiles: Profiles) -> Finding | None:
    """Lücken, die gezeichnet sind, aber beim Sticken zugehen. Was sich in der Vorlage berührt, ist Absicht."""
    shapes = [shape for shape in shapes if shape.object.type != "running"]
    if limit is None or not shapes:
        return None
    tree = STRtree([shape.needle for shape in shapes])
    row_spacing = profiles.material["fill_spacing_mm"]
    row_angle = math.radians(profiles.digitizing["fill"]["angle_deg"])
    pairs = tree.query([shape.needle for shape in shapes], predicate="dwithin", distance=limit)
    pairs = pairs[:, pairs[0] < pairs[1]]  # jedes Paar nur einmal
    drawn = {index: _drawn(shapes[index], row_angle) for index in np.unique(pairs).tolist()}
    gaps: list[BaseGeometry] = []
    for first, second in pairs.T:  # ohne Liste, es können Millionen sein
        a, b = shapes[first], shapes[second]
        # Zwischen zwei Füllungen, die sich berühren, liegt bis zu ein Reihenabstand.
        blur = _TOUCHING_MM + (row_spacing if "fill" in (a.object.type, b.object.type) else 0)
        if drawn[first].distance(drawn[second]) <= blur:
            continue
        gap = a.needle.buffer(limit / 2).intersection(b.needle.buffer(limit / 2))
        gap = gap.difference(shapely.union_all([drawn[first], drawn[second]]))
        for other in tree.query(gap, predicate="intersects").tolist():
            # Darüber gestickt oder in gleicher Farbe hinterlegt: Diese Lücke sieht man ohnehin nicht.
            same_color = shapes[other].object.color in (a.object.color, b.object.color)
            if other not in (first, second) and (other > first or same_color):
                gap = gap.difference(shapes[other].needle)
        gaps += _parts(gap)
    if not gaps:
        return None
    return Finding(
        "needle_gap_min_mm",
        "Zwischen zwei Teilen ist so wenig Platz, dass die Lücke beim Sticken wahrscheinlich zugeht.",
        "Bitte die Teile weiter auseinanderrücken oder dünner zeichnen. "
        "Soll dort keine Lücke sein, die Teile etwas überlappen lassen.",
        _places(gaps),
    )


def _stacked_layers(shapes: list[_Shape], limit: int | None) -> Finding | None:
    areas = [shape.needle for shape in shapes if shape.object.type != "running"]
    if limit is None or not areas:
        return None
    tree, thick = STRtree(areas), []
    for index, area in enumerate(areas):
        # Nummer n: der Teil dieser Form, unter dem schon mindestens n andere liegen
        stacked: list[BaseGeometry] = [area] + [shapely.Point()] * limit
        for below in sorted(tree.query(area, predicate="intersects").tolist()):
            if below < index:
                for count in range(limit, 0, -1):
                    stacked[count] = stacked[count].union(stacked[count - 1].intersection(areas[below]))
        thick += [part for part in _parts(stacked[limit]) if not part.buffer(-_LUMP_MM / 2).is_empty]
    if not thick:
        return None
    return Finding(
        "cover_layers_max",
        f"An manchen Stellen liegen mehr als {limit} gestickte Formen übereinander, dort wird es dick und hart.",
        "Bitte die unteren Formen dort aussparen, wo sie ohnehin verdeckt sind.",
        _places(thick),
    )


def _visible_travel(plan: Plan, shapes: list[_Shape], limit: float | None) -> Finding | None:
    if limit is None:
        return None
    tree = STRtree([shape.needle for shape in shapes])
    visible = []
    for line in _travels(plan):
        near = [shapes[i].needle for i in tree.query(line, predicate="dwithin", distance=_MARGIN_MM).tolist()]
        open_parts = [part for part in _parts(line.difference(shapely.union_all(near))) if part.length > limit]
        if open_parts:
            # Am Ende einer Satinspalte läuft der Faden genau auf der Kante, dort fällt er nicht auf.
            edges = shapely.union_all([area.buffer(_MARGIN_MM) for area in near])
            visible += [part for part in open_parts if not edges.covers(part)]
    if not visible:
        return None
    return Finding(
        "visible_travel_max_mm",
        "Zwischen gestickten Formen läuft ein Faden offen über den Stoff.",
        "Bitte die Formen dort etwas überlappen lassen, dann verschwindet der Faden darunter.",
        _places(visible),
    )


def _many_stitches(plan: Plan, limit: int | None) -> Finding | None:
    if limit is None or (count := plan.stitch_count()) <= limit:
        return None
    return Finding(
        "stitch_count",
        f"Das Motiv hat sehr viele Stiche ({_thousands(count)}), es dauert lange und wird steif.",
        "Bitte kleiner sticken oder große Flächen weglassen, zum Beispiel den Stoff als Hintergrund nutzen.",
        (),
    )


def _color_changes(plan: Plan, shapes: list[_Shape], is_on: bool | None) -> Finding | None:
    """Zieht jeden Farbblock so weit vor, wie er keine andere Form berührt, und zählt, was sich zusammenlegen lässt."""
    if not is_on or not shapes:
        return None
    tree = STRtree([shape.needle for shape in shapes])
    merged: list[tuple[str, set[str | None]]] = []
    for block in plan.blocks:
        names, near = {stitch.object_id for stitch in block.stitches}, set[str]()
        if any(color == block.color for color, _ in merged):  # sonst gibt es nichts zusammenzulegen
            for shape in shapes:
                if shape.object.id in names:
                    found = tree.query(shape.needle, predicate="dwithin", distance=_MARGIN_MM)
                    near |= {shapes[index].object.id for index in found.tolist()}
        for color, others in reversed(merged):
            if color == block.color:
                others |= names
                break
            if others & near:
                merged.append((block.color, names))
                break
        else:
            merged.append((block.color, names))
    saved = len(plan.blocks) - len(merged)
    if not saved:
        return None
    return Finding(
        "avoidable_color_changes",
        f"Dieselbe Farbe kommt mehrfach an die Reihe, {saved} Farbwechsel "
        f"{'ließe' if saved == 1 else 'ließen'} sich sparen.",
        "Bitte in der Zeichnung Formen gleicher Farbe direkt hintereinander anordnen. Das Bild bleibt gleich.",
        (),
    )


def _shapes(plan: Plan, profiles: Profiles) -> tuple[list[_Shape], bool]:
    """Flächen aller Objekte in Stickreihenfolge, rekonstruiert aus den Deckstichen, und ob das bei allen gelang."""
    runs: dict[str | None, list[Any]] = {}
    for block in plan.blocks:
        for (layer, name), group in groupby(block.stitches, key=lambda s: (s.layer, s.object_id)):
            if layer == "cover" and len(points := [_xy(s) for s in group]) > 1:
                runs.setdefault(name, []).append(np.array(points))
    spacing = {
        "satin": profiles.digitizing["satin"]["zigzag_spacing_mm"],
        "fill": profiles.material["fill_spacing_mm"],
        "running": 0,
    }
    shapes, is_complete = [], True
    for obj in plan.objects:
        if obj.id in runs:
            try:
                shapes.append(_shape(obj, runs[obj.id], spacing[obj.type]))
            except ShapelyError as error:
                _log.warning("Eine Form (%s) ließ sich nicht prüfen: %s", obj.type, error)
                is_complete = False
    return shapes, is_complete


def _shape(obj: StitchObject, runs: list[Any], spacing_mm: float) -> _Shape:
    closing_mm = max(_CLOSING * spacing_mm, _MIN_CLOSING_MM)
    is_running = obj.type == "running"
    needle = MultiLineString(runs).buffer(_THREAD_MM / 2) if is_running else _area(runs, closing_mm)
    return _Shape(obj, needle, closing_mm, runs)


def _drawn(shape: _Shape, row_angle: float) -> BaseGeometry:
    """Fläche ohne die Zugabe, also etwa wie in der Vorlage."""
    comp = shape.object.pull_comp_mm_per_side
    if shape.object.type == "satin":
        runs = [_narrowed(run, comp) for run in shape.runs]
        area = _area(runs, shape.closing_mm)
        if margin := shape.object.end_margin_mm:  # quer zu den Stichen, also nur über die Enden hinaus
            stitches = shapely.linestrings(np.concatenate([np.stack([run[:-1], run[1:]], axis=1) for run in runs]))
            area = shapely.union_all([area, *shapely.buffer(stitches, margin, cap_style="flat")])
        return area
    x, y = comp * math.cos(row_angle), -comp * math.sin(row_angle)  # die Zugabe wirkt an den Enden der Reihen
    return shape.needle.intersection(translate(shape.needle, x, y)).intersection(translate(shape.needle, -x, -y))


def _area(runs: list[Any], closing_mm: float) -> BaseGeometry:
    """Verdickt die Fäden, bis sie sich berühren, und zieht den Rand wieder zurück."""
    # Kurze Stücke, denn über einen langen verschlungenen Faden rechnet shapely viel länger.
    lines = [LineString(run[i : i + 61]) for run in runs for i in range(0, len(run) - 1, 60)]
    area = shapely.union_all(shapely.buffer(lines, closing_mm, quad_segs=4)).buffer(-closing_mm, quad_segs=4)
    return area.buffer(0)  # GEOS liefert manchmal Teile, die sich überschneiden. Damit rechnet es nicht weiter.


def _narrowed(run: Any, comp: float) -> Any:
    """Schiebt die Einstiche einer Satinspalte um die Zugabe nach innen, also zur Gegenseite."""
    before, after = np.vstack([run[1], run[:-1]]), np.vstack([run[1:], run[-2]])
    inward = (before + after) / 2 - run
    length = np.maximum(np.hypot(*inward.T), 1e-9)
    return run + inward * (np.minimum(comp, length / 2) / length)[:, None]


def _connections(plan: Plan) -> Iterator[tuple[Stitch, Stitch]]:
    """Alle Fäden zwischen zwei Einstichen, also ohne Sprünge, Schnitte und Farbwechsel."""
    for block in plan.blocks:
        for a, b in pairwise(block.stitches):
            if a.command == b.command == "stitch":
                yield a, b


def _travels(plan: Plan) -> Iterator[LineString]:
    """Verbindungsfäden am Stück. Jede Unterbrechung beendet sie, also auch ein Sprung oder ein Deckstich."""
    for block in plan.blocks:
        points: list[Point] = []
        for a, b in pairwise(block.stitches):
            if a.command == b.command == "stitch" and _is_travel(a, b):
                points.extend([_xy(b)] if points else [_xy(a), _xy(b)])
            elif points:
                yield LineString(points)
                points = []
        if points:
            yield LineString(points)


def _is_travel(a: Stitch, b: Stitch) -> bool:
    return a.object_id != b.object_id or "travel" in (a.layer, b.layer)


def _xy(stitch: Stitch) -> Point:
    return stitch.x_mm, stitch.y_mm


def _parts(geometry: BaseGeometry) -> list[BaseGeometry]:
    return [part for part in shapely.get_parts(geometry).tolist() if not part.is_empty]


def _places(geometries: Iterable[BaseGeometry]) -> tuple[Bounds, ...]:
    """Umrisse der Stellen, größte zuerst. Was dicht beieinander liegt, ist eine Stelle."""
    spots = _parts(shapely.union_all([geometry.buffer(_MARGIN_MM) for geometry in geometries]))
    return tuple(Bounds(*spot.bounds) for spot in sorted(spots, key=lambda spot: -spot.area)[:MAX_PLACES])


def _number(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def _thousands(count: int) -> str:
    return f"{count:,}".replace(",", ".")
