"""Zerlegt schmale Flächen, zum Beispiel Buchstaben, in Satinspalten.

Als Fläche gefüllt wirken sie stufig, denn die Reihen liegen alle gleich. In einer Spalte liegen die
Stiche dagegen quer zum Strich. Der Weg dorthin:

1. Mittellinie suchen. Äste, die nur in eine Ecke laufen, fallen weg.
2. An Ecken und Kreuzungen trennen, denn dort hat ein Strich keine eindeutige Breite.
3. Jeden Strich bis zum Umriss oder bis zum Nachbarn verlängern, sanfte Biegungen wieder verbinden.
4. Prüfen, wie gut die Spalten die Form treffen. Passt es nicht, bleibt sie eine Fläche.
5. Enden um einen halben Faden zurücknehmen, denn so weit ragt der letzte darüber hinaus.

Alle Längen sind in mm.
"""

from collections import defaultdict
from dataclasses import dataclass, field, replace
from itertools import combinations, pairwise
from typing import Any

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely import LineString, Point, Polygon
from shapely.geometry.base import BaseGeometry

Array = NDArray[np.float64]
Node = tuple[float, ...]
Arm = tuple[int, int]  # Ende eines Strichs: Nummer und 0 für den Anfang, 1 für das Ende

# Vielfache des halben Abstands der Kanten an der jeweiligen Stelle
_CORNER_BRANCH = 2.4  # kürzere Äste laufen in eine Ecke und sind kein eigener Strich
_SHARP_CORNER = 1.2  # ab dieser Länge ist es eine Ecke und keine Rundung
_JUNCTION = 0.9  # so weit reicht eine Kreuzung mindestens

_NARROWING = 0.1  # solange sich die Form so stark verjüngt, gehört sie noch zur Kreuzung
_THIN_END = 0.35  # schmaler wird die Mittellinie nur, wo sie in einen Winkel zwischen zwei Strichen läuft
_CLEAR = 0.9  # Anteil der Breite, der in der Form liegen muss, damit ein Weg als frei gilt
_STRAIGHT = 0.8  # Kosinus, ab dem zwei Striche geradeaus ineinander übergehen
_BEND = 0.5  # Kosinus, ab dem sie als Biegung verbunden werden
_LONGEST_GAP = 1.5  # Vielfache der Strichbreite, die an einer Stelle fehlen dürfen
_LEAST_INNER_EDGE = 0.25  # so lang muss die innere Kante im Vergleich zur äußeren sein
_BLUR_MM = 0.05  # kleinere Abweichungen sieht niemand
END_MARGIN_MM = 0.2  # halbe Dicke eines Fadens, so weit ragt der letzte über das Ende einer Spalte hinaus


@dataclass(frozen=True, slots=True)
class Column:
    """Zwei Kanten mit gleich vielen Punkten, gegenüberliegende gehören zusammen."""

    left: Array
    right: Array
    width_mm: float  # mittlere Breite

    def area(self) -> BaseGeometry:
        corners = np.stack([self.left[:-1], self.left[1:], self.right[1:], self.right[:-1]], axis=1)
        return shapely.union_all(shapely.convex_hull(shapely.multipoints(corners)))


@dataclass(slots=True)
class _Stroke:
    """Ein Strich zwischen zwei Kreuzungen: Mittellinie und halbe Breite an jedem Punkt."""

    points: Array
    half: Array
    junctions: list[int | None]  # an Anfang und Ende, None: freies Ende

    def tip(self, end: int) -> tuple[Array, float]:
        return self.points[-end], float(self.half[-end])

    def outward(self, end: int) -> Array:
        """Richtung über das Ende hinaus, über gut eine halbe Breite gemittelt."""
        points = self.points[::-1] if end else self.points
        line = LineString(points)
        inside = line.interpolate(min(1.2 * float(self.half.mean()), 0.6 * line.length))
        return _unit(points[0] - np.array(inside.coords[0]))

    def extend(self, end: int, point: Array) -> None:
        half = self.half[-end]
        self.points = np.vstack([self.points, point] if end else [point, self.points])
        self.half = np.append(self.half, half) if end else np.insert(self.half, 0, half)


@dataclass(slots=True)
class _Chain:
    """Striche, die ineinander übergehen."""

    points: Array
    half: Array
    is_closed: bool
    is_free: tuple[bool, bool]  # ob Anfang und Ende am Umriss liegen statt an einem Nachbarn


@dataclass(slots=True)
class _Skeleton:
    lines: list[LineString]
    corners: dict[Node, list[Array]]  # Eckpunkte des Umrisses je Knoten, von dem der Ast dorthin abging


@dataclass(slots=True)
class _Junctions:
    arms: dict[int, list[Arm]] = field(default_factory=lambda: defaultdict(list))
    corners: dict[int, list[Array]] = field(default_factory=lambda: defaultdict(list))


def find(shape: Polygon, narrowest_mm: float, widest_mm: float, max_error: float) -> list[Column] | None:
    """Die Spalten der Form oder ``None``, wenn sie sich nicht gut genug darin zerlegen lässt."""
    simplified = shape.simplify(_BLUR_MM / 5)  # mit sehr vielen Punkten dauert es sonst zu lange
    if not isinstance(simplified, Polygon):
        return None
    shape = simplified
    width = 2 * shape.area / shape.length  # stimmt genau bei einem langen Strich
    if not 0.6 * narrowest_mm <= width <= widest_mm:
        return None
    strokes, junctions = _strokes(shape, _skeleton(shape, width), width)
    if not strokes:
        return None
    _add_stubs(shape, strokes, junctions, width)
    links = _join(shape, strokes, junctions)
    columns = []
    open_ends = []
    for chain in _chains(strokes, links):
        half = chain.half
        typical = round(2 * float(np.median(half)), 4)  # so genau wie die Breite einer Linie
        is_even = 2 * half.max() <= 1.2 * widest_mm and 2 * np.percentile(half, 10) >= 0.6 * narrowest_mm
        if LineString(chain.points).length < typical:
            continue  # nur der Rest einer Ecke. Fehlte doch etwas, zeigt es die Prüfung unten.
        if not (narrowest_mm <= typical <= widest_mm and is_even):
            return None
        columns.append(_trimmed(_column(chain, width / 4), shape, chain.is_free))
        open_ends.append(not chain.is_closed)
    if not columns or any(map(_is_fan, columns)):
        return None
    covered = cover(columns)
    if error(shape, covered) > max_error or _longest_gap(shape, covered) > _LONGEST_GAP * width:
        return None
    return [
        _trimmed(column, shape, (False, False), END_MARGIN_MM) if is_open else column
        for column, is_open in zip(columns, open_ends, strict=True)
    ]


def cover(columns: list[Column]) -> BaseGeometry:
    """Die Fläche, die alle Spalten zusammen bedecken."""
    return shapely.union_all([column.area() for column in columns])


def _longest_gap(shape: Polygon, covered: BaseGeometry) -> float:
    """Länge der größten Lücke. An einer großen Form fiele ihr Anteil sonst kaum auf."""
    missing = shape.difference(covered).buffer(-2 * _BLUR_MM)
    circles = shapely.minimum_bounding_radius(shapely.get_parts(missing))
    return 2 * float(circles.max(initial=0))


def _is_fan(column: Column) -> bool:
    """Ob alle Stiche fast in einem Punkt zusammenlaufen, wie bei einem Kreis mit kleinem Loch."""
    shorter, longer = sorted(LineString(rail).length for rail in (column.left, column.right))
    return shorter < _LEAST_INNER_EDGE * longer


def error(shape: Polygon, covered: BaseGeometry) -> float:
    """Wie schlecht die Spalten die Form treffen: was fehlt und was übersteht, als Anteil ihrer Fläche."""
    missing = shape.difference(covered.buffer(_BLUR_MM))
    excess = covered.difference(shape.buffer(_BLUR_MM))
    return float((missing.area + excess.area) / shape.area)


def _skeleton(shape: Polygon, width: float) -> _Skeleton:
    """Mittellinie aus den Grenzen zwischen dicht gesetzten Randpunkten (Voronoi)."""
    rim = np.unique(shapely.get_coordinates(shapely.segmentize(shape.boundary, width / 8)).round(9), axis=0)
    edges = shapely.get_parts(shapely.voronoi_polygons(shapely.multipoints(rim), only_edges=True))
    pieces = np.concatenate([np.stack([c[:-1], c[1:]], axis=1) for c in map(shapely.get_coordinates, edges)]).round(9)
    is_inside = shapely.contains_xy(shape, pieces[..., 0], pieces[..., 1]).all(axis=1)
    pieces = pieces[is_inside & (pieces[:, 0] != pieces[:, 1]).any(axis=1)]
    lines = _merged(list(shapely.linestrings(pieces)))

    degrees = _degrees(lines)
    kept: list[LineString] = []
    corners: dict[Node, list[Array]] = defaultdict(list)
    for line in lines:
        ends = (line.coords[0], line.coords[-1])
        if (degrees[ends[0]] == 1) != (degrees[ends[1]] == 1):
            tip, base = ends if degrees[ends[0]] == 1 else ends[::-1]
            length = line.length / shape.boundary.distance(Point(base))
            if length <= _CORNER_BRANCH:
                if length >= _SHARP_CORNER:
                    corners[base].append(np.array(tip))
                continue
        kept.append(line)
    return _Skeleton(_merged(kept), corners)


def _strokes(shape: Polygon, skeleton: _Skeleton, width: float) -> tuple[list[_Stroke], _Junctions]:
    """Trennt die Mittellinie an Kreuzungen und scharfen Ecken."""
    degrees = _degrees(skeleton.lines)
    nodes = [node for node, degree in degrees.items() if degree > 2]
    nodes += [node for node in skeleton.corners if degrees[node] in (0, 2)]
    centers = np.array(nodes).reshape(-1, 2)
    reach = _to_rim(shape, centers)
    group = list(range(len(nodes)))  # Kreuzungen, die ineinander übergehen, zählen als eine

    parts = []
    for line in skeleton.lines:
        points = shapely.get_coordinates(shapely.segmentize(line, width / 12))
        half = _to_rim(shape, points)
        owner = _owners(points, half, centers, reach)
        parts.append((points, half, owner))
        for a, b in pairwise(owner):
            if a >= 0 and b >= 0:
                old, new = group[a], group[b]
                group = [new if number == old else number for number in group]

    strokes: list[_Stroke] = []
    junctions = _Junctions()
    for points, half, owner in parts:
        inside = np.concatenate([[False], owner < 0, [False]])
        starts, stops = np.flatnonzero(inside[1:] & ~inside[:-1]), np.flatnonzero(inside[:-1] & ~inside[1:])
        for start, stop in zip(starts, stops, strict=True):
            ends = [group[owner[start - 1]] if start else None, group[owner[stop]] if stop < len(owner) else None]
            is_wide = half[start:stop] >= _THIN_END * np.median(half[start:stop])
            usable = slice(start + int(is_wide.argmax()), stop - int(is_wide[::-1].argmax()))
            if usable.stop - usable.start < 3:
                continue
            for end, junction in enumerate(ends):
                if junction is not None:
                    junctions.arms[junction].append((len(strokes), end))
            strokes.append(_Stroke(points[usable], half[usable], ends))
    for node, tips in skeleton.corners.items():
        if node in nodes:
            junctions.corners[group[nodes.index(node)]] += tips
    return strokes, junctions


def _owners(points: Array, half: Array, centers: Array, reach: Array) -> NDArray[np.int64]:
    """Kreuzung, zu der jeder Punkt gehört, sonst -1."""
    if not len(centers):
        return np.full(len(points), -1)
    blocks = np.split(points, range(256, len(points), 256))  # auf einmal bräuchte ein großes Gitter mehrere GB
    nearest = np.concatenate([np.hypot(*(b[:, None] - centers).transpose(2, 0, 1)).argmin(axis=1) for b in blocks])
    distance = np.hypot(*(points - centers[nearest]).T)
    limit = _JUNCTION * np.minimum(reach[nearest], 1.6 * np.median(half))
    owner = np.where(distance <= limit, nearest, -1)

    span = 6
    slope = np.zeros(len(points))
    if len(points) > span:
        step = LineString(points).length / (len(points) - 1)
        slope[span // 2 : -span // 2] = (half[span:] - half[:-span]) / (span * step)
        slope[: span // 2], slope[-span // 2 :] = slope[span // 2], slope[-span // 2 - 1]
    for order, sign in ((range(1, len(points)), 1), (range(len(points) - 2, -1, -1), -1)):
        for i in order:
            if owner[i] < 0 <= owner[i - sign] and slope[i] * sign < -_NARROWING:
                owner[i] = owner[i - sign]
    return owner


def _add_stubs(shape: Polygon, strokes: list[_Stroke], junctions: _Junctions, width: float) -> None:
    """Ergänzt kurze Querstriche wie am t. Von ihrer Mittellinie bleiben nur die Äste in beide Ecken."""
    for number, tips in junctions.corners.items():
        arms = junctions.arms[number]
        if len(arms) < 2:
            continue
        middle = np.mean([strokes[stroke].tip(end)[0] for stroke, end in arms], axis=0)
        free = list(range(len(tips)))
        for i, k in combinations(range(len(tips)), 2):
            across = tips[i] - tips[k]
            size, end = float(np.hypot(*across)), (tips[i] + tips[k]) / 2
            outward = _unit(np.array([-across[1], across[0]]))
            outward *= np.sign(outward @ (end - middle)) or 1
            is_flat_end = (
                0.6 * width <= size <= 1.6 * width
                and shape.boundary.distance(Point(end)) <= 0.03 * width
                and _unit(end - middle) @ outward > 0.94
            )
            if is_flat_end and i in free and k in free:
                free = [tip for tip in free if tip not in (i, k)]
                points = np.array([end - outward * size / 4, end])
                arms.append((len(strokes), 0))
                strokes.append(_Stroke(points, np.full(2, size / 2), [number, None]))


def _join(shape: Polygon, strokes: list[_Stroke], junctions: _Junctions) -> dict[Arm, tuple[Arm, Array | None]]:
    """Verlängert alle Striche bis dahin, wo sie enden sollen.

    Zurück kommt, welche Enden ineinander übergehen, dazu der Punkt, an dem sich ihre Richtungen treffen.
    """
    for stroke in strokes:
        is_ring = np.allclose(stroke.points[0], stroke.points[-1])
        for end in (0, 1):
            tip, half = stroke.tip(end)
            if stroke.junctions[end] is None and not is_ring and shape.boundary.distance(Point(tip)) > 1e-6:
                direction = stroke.outward(end)
                stroke.extend(end, tip + direction * _room(shape, tip, direction, half))
    links: dict[Arm, tuple[Arm, Array | None]] = {}
    for arms in junctions.arms.values():
        _Crossing(shape, strokes, arms, links).solve()
    return links


class _Crossing:
    """Löst eine Kreuzung auf: Was geradeaus geht, läuft durch. Alles andere stößt daran an."""

    def __init__(
        self, shape: Polygon, strokes: list[_Stroke], arms: list[Arm], links: dict[Arm, tuple[Arm, Array | None]]
    ) -> None:
        self.shape, self.strokes, self.links = shape, strokes, links
        self.free = sorted(arms, key=lambda arm: -LineString(strokes[arm[0]].points).length)
        self.tip = {arm: strokes[arm[0]].tip(arm[1]) for arm in arms}
        self.direction = {arm: strokes[arm[0]].outward(arm[1]) for arm in arms}
        # Ein Stiel füllt seinen Weg bis zum Ende ganz aus, eine Rundung nur das erste Stück.
        self.room, self.clear_room = (
            {arm: _straight_room(shape, *self.tip[arm], self.direction[arm], share) for arm in arms}
            for share in (0.5, _CLEAR)
        )
        self.placed: list[LineString] = []  # Mittellinien, an die sich weitere Striche anschließen

    def solve(self) -> None:
        self._link(_STRAIGHT, lambda a, b: True)
        self._link(_BEND, self._is_bend)
        for arm in self.free:
            self._attach(arm)

    def _link(self, least: float, fits: Any) -> None:
        """Verbindet Paare, das geradeste zuerst."""
        while pairs := [pair for pair in combinations(self.free, 2) if fits(*pair)]:
            cosines = [-float(self.direction[a] @ self.direction[b]) for a, b in pairs]
            best = int(np.argmax(cosines))
            if cosines[best] < least:
                return
            a, b = pairs[best]
            (from_, half), (to, _) = self.tip[a], self.tip[b]
            corner = _meeting(from_, self.direction[a], to, self.direction[b])
            if corner is not None and np.hypot(*(corner - from_)) > 4 * half:
                corner = None
            self.links[a], self.links[b] = (b, corner), (a, corner)
            self.placed.append(LineString([from_, *([] if corner is None else [corner]), to]))
            self.free = [arm for arm in self.free if arm not in (a, b)]

    def _is_bend(self, a: Arm, b: Arm) -> bool:
        """Beide stoßen bald an den Umriss. Sonst ist einer davon ein Stiel, der weiterläuft."""
        gap = float(np.hypot(*(self.tip[a][0] - self.tip[b][0]))) / 2
        room = sorted((self.clear_room[a], self.clear_room[b]))
        half = sorted((self.tip[a][1], self.tip[b][1]))
        return room[0] < gap + 1.3 * half[0] and room[1] < gap + 2 * half[1]

    def _attach(self, arm: Arm) -> None:
        tip, half = self.tip[arm]
        direction, room = self.direction[arm], self.room[arm]
        ray = LineString([tip, tip + 8 * half * direction])
        hits = np.concatenate(
            [np.empty((0, 2)), *(shapely.get_coordinates(ray.intersection(line)) for line in self.placed)]
        )
        if not len(hits) and self.placed and room < 1.5 * half:  # verfehlt den Nachbarn: auf kürzestem Weg hin
            nearest = shapely.shortest_line(Point(tip), shapely.union_all(self.placed))
            target = shapely.get_coordinates(nearest)[-1]
        else:
            way = float(((hits - tip) @ direction).min()) if len(hits) else room
            crosses = room > way + 1.7 * half  # ragt auf der anderen Seite deutlich heraus
            target = tip + direction * max(room if crosses else way, 1e-3)
        self.strokes[arm[0]].extend(arm[1], target)
        self.placed.append(LineString([tip - direction * half, target]))


def _chains(strokes: list[_Stroke], links: dict[Arm, tuple[Arm, Array | None]]) -> list[_Chain]:
    ends = [(stroke, end) for stroke in range(len(strokes)) for end in (0, 1)]
    done: set[int] = set()
    chains: list[_Chain] = []
    for start in [arm for arm in ends if arm not in links] + ends:  # Ringe haben kein freies Ende
        if start[0] in done:
            continue
        points, halves, is_closed = [], [], False
        arm = start
        while True:
            stroke, end = strokes[arm[0]], arm[1]
            done.add(arm[0])
            points.append(stroke.points[::-1] if end else stroke.points)
            halves.append(stroke.half[::-1] if end else stroke.half)
            last = (arm[0], 1 - end)
            if (following := links.get(last)) is None:
                break
            arm, corner = following
            if corner is not None:
                points.append(corner[None])
                halves.append(np.array([(halves[-1][-1] + strokes[arm[0]].tip(arm[1])[1]) / 2]))
            if arm[0] in done:
                is_closed = True
                break
        line = np.concatenate(points)
        is_closed = is_closed or bool(np.allclose(line[0], line[-1]))
        starts_free, ends_free = (not is_closed and strokes[s].junctions[e] is None for s, e in (start, last))
        chains.append(_Chain(line, np.concatenate(halves), is_closed, (starts_free, ends_free)))
    return chains


def _column(chain: _Chain, step: float) -> Column:
    """Kanten links und rechts der Mittellinie."""
    points, half, is_closed = chain.points, chain.half, chain.is_closed
    if is_closed:
        points, half = np.vstack([points, points[:1]]), np.append(half, half[0])
    is_new = np.append(True, np.hypot(*np.diff(points, axis=0).T) > 1e-6)
    points, half = points[is_new], half[is_new]
    way = np.append(0, np.cumsum(np.hypot(*np.diff(points, axis=0).T)))
    length = way[-1]

    def at(places: Array) -> Array:
        places = places % length if is_closed else np.clip(places, 0, length)
        return np.stack([np.interp(places, way, points[:, axis]) for axis in (0, 1)], axis=1)

    places = np.linspace(0, length, max(int(length / step), 2) + 1)
    along = at(places + step) - at(places - step)
    normal = np.stack([-along[:, 1], along[:, 0]], axis=1) / np.maximum(np.hypot(*along.T), 1e-9)[:, None]
    offset = normal * np.interp(places, way, half)[:, None]
    return Column(at(places) + offset, at(places) - offset, 2 * float(np.median(half)))


def _trimmed(column: Column, shape: Polygon, is_free: tuple[bool, bool], margin_mm: float = 0) -> Column:
    """Lässt jede Kante um ``margin_mm`` vor dem Ende der Form enden, auch wenn es schräg ist."""
    left, right = column.left, column.right
    for may_grow in is_free:  # erst der Anfang, dann das Ende
        left, right = (
            _fitted(left, right[0], shape, column.width_mm, margin_mm, may_grow),
            _fitted(right, left[0], shape, column.width_mm, margin_mm, may_grow),
        )
        left, right = left[::-1], right[::-1]
    return replace(column, left=left, right=right)


def _fitted(rail: Array, opposite: Array, shape: Polygon, width: float, margin: float, may_grow: bool) -> Array:
    """Schiebt den Anfang einer Kante auf den Umriss. Die nächsten Punkte rücken anteilig mit.

    An einem Nachbarn darf sie nur kürzer werden, denn dahinter geht die Form weiter.
    """
    way = np.append(0, np.cumsum(np.hypot(*np.diff(rail, axis=0).T)))
    reach = min(2 * width, way[-1] / 2)
    outward = _unit(rail[0] - rail[int(np.searchsorted(way, min(width / 2, reach)))])
    start = rail[0] + 0.1 * (opposite - rail[0])  # etwas innen, die Kante selbst liegt genau auf dem Umriss
    probe = LineString([start - outward * 0.9 * reach, start + outward * 0.9 * reach])
    inside = [
        (shapely.get_coordinates(part) - start) @ outward for part in shapely.get_parts(probe.intersection(shape))
    ]
    # Nur bis zur nächsten Lücke, dahinter liegt ein anderer Strich.
    limit = 1e-6 - 0.9 * reach if may_grow else 1e-6
    ends = [float(part.max()) for part in inside if part.min() <= limit]
    if not ends or max(ends) > 0.89 * reach:
        return rail  # der Umriss liegt nicht in der Nähe
    shift = max(ends) - margin if may_grow else min(max(ends) - margin, 0)
    return np.asarray(rail + np.maximum(1 - way / reach, 0)[:, None] * shift * outward)


def _room(shape: Polygon, tip: Array, direction: Array, half: float) -> float:
    """Wie weit ein freies Ende reichen muss, damit die Fläche stimmt, auch wenn es rund oder schräg ist."""
    side, ahead = np.array([-direction[1], direction[0]]) * 1.5 * half, direction * 3 * half
    beyond = shape.intersection(Polygon([tip + side, tip + side + ahead, tip - side + ahead, tip - side]))
    area = sum(part.area for part in shapely.get_parts(beyond) if part.distance(Point(tip)) < 1e-3)
    return min(area / (2 * half), 3 * half)


def _straight_room(shape: Polygon, tip: Array, half: float, direction: Array, share: float) -> float:
    """So weit geht es geradeaus weiter, solange mindestens dieser Anteil der Breite in der Form liegt."""
    side, step, count = np.array([-direction[1], direction[0]]) * half, direction * half / 4, 32
    start = tip + np.arange(count)[:, None] * step
    boxes = shapely.polygons(np.stack([start + side, start + side + step, start - side + step, start - side], axis=1))
    is_inside = shapely.area(shapely.intersection(boxes, shape)) >= share * shapely.area(boxes)
    return half / 4 * (count if is_inside.all() else int(is_inside.argmin()))


def _to_rim(shape: Polygon, points: Array) -> Array:
    return np.asarray(shapely.distance(shape.boundary, shapely.points(points)))


def _meeting(a: Array, toward_a: Array, b: Array, toward_b: Array) -> Array | None:
    """Schnittpunkt zweier Strahlen. ``None``: fast parallel oder nicht vor beiden Enden."""
    matrix = np.stack([toward_a, -toward_b], axis=1)
    if abs(np.linalg.det(matrix)) < 0.1:
        return None
    ways = np.linalg.solve(matrix, b - a)
    return None if (ways < -1e-6).any() else np.asarray(a + ways[0] * toward_a)


def _merged(lines: list[LineString]) -> list[LineString]:
    return list(shapely.get_parts(shapely.line_merge(shapely.multilinestrings(lines)))) if lines else []


def _degrees(lines: list[LineString]) -> dict[Node, int]:
    """Wie viele Linien an jedem Knoten enden."""
    degrees: dict[Node, int] = defaultdict(int)
    for line in lines:
        for node in (line.coords[0], line.coords[-1]):
            degrees[node] += 1
    return degrees


def _unit(vector: Array) -> Array:
    return np.asarray(vector / max(float(np.hypot(*vector)), 1e-12))
