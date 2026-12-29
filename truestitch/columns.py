"""Zerlegt schmale Flächen, zum Beispiel Buchstaben, in Satinspalten.

Als Fläche gefüllt wirken sie stufig, denn die Reihen liegen alle gleich. In einer Spalte liegen die
Stiche dagegen quer zum Strich. Der Weg dorthin:

1. Mittellinie suchen. Äste, die nur in eine Ecke laufen, fallen weg.
2. An Ecken und Kreuzungen trennen, denn dort hat ein Strich keine eindeutige Breite.
3. Jeden Strich bis zum Umriss oder bis zum Nachbarn verlängern, sanfte Biegungen wieder verbinden.
4. Prüfen, wie gut die Spalten die Form treffen. Passt es nicht, bleibt sie eine Fläche.
5. Enden um einen halben Faden zurücknehmen, denn so weit ragt der letzte darüber hinaus.

Für ganz feine Formen genügt die Mittellinie selbst, sie wird Laufstich.

Alle Längen sind in mm.
"""

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from itertools import combinations, pairwise
from typing import Any, Literal

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely import LineString, Point, Polygon
from shapely.geometry.base import BaseGeometry

Array = NDArray[np.float64]
Node = tuple[float, ...]
Arm = tuple[int, int]  # Ende eines Strichs: Nummer und 0 für den Anfang, 1 für das Ende
Mode = Literal["joined", "split"]  # ob die Naht um eine Ecke herumläuft oder dort neu ansetzt

# Vielfache des halben Abstands der Kanten an der jeweiligen Stelle
_CORNER_BRANCH = 2.4  # kürzere Äste laufen in eine Ecke und sind kein eigener Strich
_SHARP_CORNER = 1.2  # ab dieser Länge ist es eine Ecke und keine Rundung
_JUNCTION = 0.9  # so weit reicht eine Kreuzung mindestens

_NARROWING = 0.1  # solange sich die Form so stark verjüngt, gehört sie noch zur Kreuzung
_THIN_END = 0.35  # schmaler wird die Mittellinie nur, wo sie in einen Winkel zwischen zwei Strichen läuft
_CLEAR = 0.9  # Anteil der Breite, der in der Form liegen muss, damit ein Weg als frei gilt
_STRAIGHT = 0.8  # Kosinus, ab dem zwei Striche geradeaus ineinander übergehen
_BEND = 0.65  # Kosinus, ab dem sie als Biegung verbunden werden
_TIP = 0.5  # so weit dürfen Spitze und Innenwinkel einer Ecke neben dem Umriss liegen
_FAN = 2.0  # so weit vor einer Ecke beginnen die Stiche sich zu drehen, Vielfache des Wegs bis zum Innenwinkel

_LONGEST_GAP = 1.5  # Vielfache der Strichbreite, die an einer Stelle fehlen dürfen
_AT_RIM = 0.3  # Vielfaches der Strichbreite, näher am Umriss zählt als daran
_LEAST_INNER_EDGE = 0.25  # so lang muss die innere Kante im Vergleich zur äußeren sein
_BLUR_MM = 0.05  # kleinere Abweichungen sieht niemand
_LEAST_LENGTH = 3  # so viel länger als breit muss eine Form sein, damit eine Linie zu ihr passt
_LINE_UP_TO_MM = 1.0  # so breit darf eine Form sein, die ersatzweise eine Linie wird. Breiter wirkte sie dünn.
END_MARGIN_MM = 0.2  # halbe Dicke eines Fadens, so weit ragt der letzte über das Ende einer Spalte hinaus


@dataclass(frozen=True, slots=True)
class Column:
    """Zwei Kanten mit gleich vielen Punkten, gegenüberliegende gehören zusammen."""

    left: Array
    right: Array
    width_mm: float  # mittlere Breite

    @property
    def points(self) -> Array:
        """Mittellinie."""
        return np.asarray((self.left + self.right) / 2)

    def area(self) -> BaseGeometry:
        corners = np.stack([self.left[:-1], self.left[1:], self.right[1:], self.right[:-1]], axis=1)
        return shapely.union_all(shapely.convex_hull(shapely.multipoints(corners)))


@dataclass(frozen=True, slots=True)
class Run:
    """Eine Linie für Laufstich."""

    points: Array
    width_mm: float


@dataclass(frozen=True, slots=True)
class Corner:
    """Eine Ecke oder Kreuzung der Mittellinie."""

    x: float
    y: float
    mode: Mode


@dataclass(frozen=True, slots=True)
class Layout:
    """Wie eine Form zerlegt ist."""

    pieces: list[Column] | list[Run]
    corners: list[Corner]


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
    places: dict[int, Array] = field(default_factory=dict)
    modes: dict[int, Mode] = field(default_factory=dict)  # von Hand festgelegt
    sharp: list[Array] = field(default_factory=list)  # Punkte, an denen die Naht um eine Ecke herumläuft


def find(
    shape: Polygon, narrowest_mm: float, widest_mm: float, max_error: float, wishes: Sequence[Corner] = ()
) -> Layout | None:
    """Die Spalten der Form oder ``None``, wenn sie sich nicht gut genug darin zerlegen lässt.

    ``wishes`` legt einzelne Ecken fest. Sonst läuft die Naht herum, solange der schräge Stich in die Spitze
    höchstens ``widest_mm`` lang wird. Je spitzer die Ecke, desto schmaler muss der Strich dafür sein.

    Im Mittel schmaler als ``narrowest_mm`` wird sie eine Linie. Bis 1 mm auch, wenn Spalten nicht passen, denn
    eine so schmale Fläche liefe zu.
    """
    simplified = shape.simplify(_BLUR_MM / 5)  # mit sehr vielen Punkten dauert es sonst zu lange
    if not isinstance(simplified, Polygon):
        return None
    shape = simplified
    width = 2 * shape.area / shape.length  # stimmt genau bei einem langen Strich
    if not _BLUR_MM <= width <= widest_mm:  # Haarlinien sind meist Reste und bräuchten sehr viele Randpunkte
        return None
    if width < narrowest_mm and 2 * shapely.minimum_bounding_radius(shape) < _LEAST_LENGTH * width:
        return None  # ein Punkt. Seine Mittellinie wäre zu kurz, und sie zu suchen dauert.
    skeleton = _skeleton(shape, width / 8)
    if not isinstance(shapely.union_all(skeleton.lines).buffer(_BLUR_MM / 50), Polygon):
        skeleton = _skeleton(shape, width / 24)  # an sehr dünnen Stellen riss sie ab
    layout = None
    if width >= narrowest_mm:
        limits = narrowest_mm, widest_mm, max_error
        layout = _columns(shape, skeleton, *limits, widest_mm, wishes) or _columns(shape, skeleton, *limits, 0, wishes)
    if layout is None and width < max(narrowest_mm, _LINE_UP_TO_MM):
        return _run(shape, skeleton.lines, width, narrowest_mm, max_error)
    return layout


def line(shape: Polygon) -> Layout | None:
    """Laufstich auf der Mittellinie, egal wie breit die Form ist. ``None``: Sie hat keine."""
    width = 2 * shape.area / shape.length
    if width < _BLUR_MM:
        return None
    return _run(shape, _skeleton(shape, width / 8).lines, width, width, 1)


def _columns(
    shape: Polygon,
    skeleton: _Skeleton,
    narrowest_mm: float,
    widest_mm: float,
    max_error: float,
    longest_mm: float,
    wishes: Sequence[Corner],
) -> Layout | None:
    """``longest_mm``: So lang darf der Stich in die Spitze einer Ecke werden, sonst setzt die Naht dort neu an."""
    width = 2 * shape.area / shape.length
    strokes, junctions = _strokes(shape, skeleton, width, wishes)
    if not strokes:
        return None
    _add_stubs(shape, strokes, junctions, width)
    links = _join(shape, strokes, junctions, longest_mm)
    columns = []
    open_ends = []
    for chain in _chains(strokes, links):
        half = chain.half
        typical = round(2 * float(np.median(half)), 4)  # so genau wie die Breite einer Linie
        if LineString(chain.points).length < typical:
            continue  # nur der Rest einer Ecke. Fehlte doch etwas, zeigt es die Prüfung unten.
        # Feine Querstriche dürfen dünner sein, damit nicht der ganze Buchstabe an ihnen scheitert.
        is_even = 2 * half.max() <= 1.2 * widest_mm and 2 * np.percentile(half, 10) >= 0.4 * narrowest_mm
        if typical > widest_mm or not is_even:
            return None
        column = _column(chain, width / 4, junctions.sharp)
        columns.append(column if chain.is_closed else _trimmed(column, shape, chain.is_free))
        open_ends.append(not chain.is_closed)
    if not columns or any(map(_is_fan, columns)):
        return None
    covered = cover(columns)
    if error(shape, covered) > max_error or _longest_gap(shape, covered) > _LONGEST_GAP * width:
        return None
    columns = [
        _trimmed(column, shape, (False, False), END_MARGIN_MM) if is_open else column
        for column, is_open in zip(columns, open_ends, strict=True)
    ]
    corners = [
        Corner(x, y, "joined" if any(arm in links for arm in arms) else "split")
        for number, arms in junctions.arms.items()
        if len(arms) > 1
        for x, y in [junctions.places[number]]
    ]
    return Layout(columns, corners)


def _run(shape: Polygon, lines: list[LineString], width: float, reach_mm: float, max_error: float) -> Layout | None:
    """Ein Zug durch die ganze Form, jeder Strich einmal hin und einmal zurück. So braucht es keinen Sprung."""
    too_far = shape.difference(shapely.union_all(shapely.buffer(lines, reach_mm)))
    if sum(line.length for line in lines) < _LEAST_LENGTH * width or too_far.area > max_error * shape.area:
        return None  # ein Punkt oder ein Klecks
    onward: dict[Node, list[Array]] = defaultdict(list)
    for line in lines:
        points: Array = shapely.get_coordinates(line.simplify(_BLUR_MM / 2))
        onward[line.coords[0]].append(points)
        onward[line.coords[-1]].append(points[::-1])
    start = min(onward)
    path: list[tuple[Node, Array]] = [(start, np.array([start]))]
    way = []
    while path:  # Rundweg nach Hierholzer
        if following := onward[path[-1][0]]:
            points = following.pop()
            path.append((tuple(points[-1]), points[1:]))  # doppelte Punkte übersähe Ink/Stitch als Wende
        else:
            way.append(path.pop()[1])
    return Layout([Run(np.concatenate(way[::-1]), width)], [])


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


def _skeleton(shape: Polygon, step: float) -> _Skeleton:
    """Mittellinie aus den Grenzen zwischen dicht gesetzten Randpunkten (Voronoi)."""
    rim = np.unique(shapely.get_coordinates(shapely.segmentize(shape.boundary, step)).round(9), axis=0)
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


def _strokes(
    shape: Polygon, skeleton: _Skeleton, width: float, wishes: Sequence[Corner]
) -> tuple[list[_Stroke], _Junctions]:
    """Trennt die Mittellinie an Kreuzungen und scharfen Ecken."""
    degrees = _degrees(skeleton.lines)
    nodes = [node for node, degree in degrees.items() if degree > 2]
    nodes += [node for node in skeleton.corners if degrees[node] in (0, 2)]
    modes: dict[int, Mode] = {}
    for wish in wishes:  # Liegt dort keine Ecke, wird die nächste Stelle der Mittellinie eine.
        place = np.array([wish.x, wish.y])
        gaps = [float(np.hypot(*(np.array(node) - place))) for node in nodes]
        if min(gaps, default=math.inf) > width:
            nodes.append(shapely.shortest_line(shapely.union_all(skeleton.lines), Point(place)).coords[0])
            gaps.append(0)
        modes[int(np.argmin(gaps))] = wish.mode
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
    junctions.places = {number: centers[number] for number in set(group)}
    junctions.modes = {group[number]: mode for number, mode in modes.items()}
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


def _join(
    shape: Polygon, strokes: list[_Stroke], junctions: _Junctions, longest_mm: float
) -> dict[Arm, tuple[Arm, Array | None]]:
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
    for number, arms in junctions.arms.items():
        crossing = _Crossing(shape, strokes, arms, links, junctions.sharp)
        crossing.solve(junctions.modes.get(number, "joined" if crossing.is_plain_corner(longest_mm) else None))
    return links


class _Crossing:
    """Löst eine Kreuzung auf: Was geradeaus geht, läuft durch. Alles andere stößt daran an."""

    def __init__(
        self,
        shape: Polygon,
        strokes: list[_Stroke],
        arms: list[Arm],
        links: dict[Arm, tuple[Arm, Array | None]],
        sharp: list[Array],
    ) -> None:
        self.shape, self.strokes, self.links, self.sharp = shape, strokes, links, sharp
        self.free = sorted(arms, key=lambda arm: -LineString(strokes[arm[0]].points).length)
        self.tip = {arm: strokes[arm[0]].tip(arm[1]) for arm in arms}
        self.direction = {arm: strokes[arm[0]].outward(arm[1]) for arm in arms}
        # Ein Stiel füllt seinen Weg bis zum Ende ganz aus, eine Rundung nur das erste Stück.
        self.room, self.clear_room = (
            {arm: _straight_room(shape, *self.tip[arm], self.direction[arm], share) for arm in arms}
            for share in (0.5, _CLEAR)
        )
        self.placed: list[LineString] = []  # Mittellinien, an die sich weitere Striche anschließen

    def is_plain_corner(self, longest: float) -> bool:
        """Ob hier zwei Striche enden, mit Spitze außen und Winkel innen, und der Stich dazwischen kurz genug ist."""
        if len(self.free) != 2:
            return False
        a, b = self.free
        middle = _meeting(self.tip[a][0], self.direction[a], self.tip[b][0], self.direction[b])
        if middle is None or not self._has_tip(a, b, middle):
            return False
        half = max(self.tip[a][1], self.tip[b][1])
        beyond = max(self.clear_room[arm] - np.hypot(*(middle - self.tip[arm][0])) for arm in self.free)
        # Reicht der Weg weiter, läuft einer der Striche über die Ecke hinaus wie der Stiel am n.
        return bool(2 * half <= longest * self._cosine(a, b) and beyond <= 1.5 * half)

    def _cosine(self, a: Arm, b: Arm) -> float:
        """Kosinus des halben Knicks. So viel kürzer als der Stich in die Spitze ist die Breite."""
        return float(np.hypot(*(self.direction[a] - self.direction[b]))) / 2

    def _has_tip(self, a: Arm, b: Arm, middle: Array) -> bool:
        half = max(self.tip[a][1], self.tip[b][1])
        across = _unit(self.direction[a] + self.direction[b]) * half / max(self._cosine(a, b), 0.1)
        return bool((_to_rim(self.shape, np.stack([middle + across, middle - across])) < _TIP * half).all())

    def solve(self, mode: Mode | None) -> None:
        """Ohne ``mode`` entscheidet der Winkel."""
        if mode != "split":
            self._link(_STRAIGHT if mode is None else -1, lambda a, b: True)
        if mode is None:
            self._link(_BEND, self._is_bend)
        if mode == "split" and len(self.free) == 2:
            (a, b), middle = self.free, sum(self.tip[arm][0] for arm in self.free) / 2
            if -self.direction[a] @ self.direction[b] >= _STRAIGHT:  # mitten im Strich, beide reichen etwas darüber
                for arm in self.free:
                    self.strokes[arm[0]].extend(arm[1], middle + 2 * END_MARGIN_MM * self.direction[arm])
                return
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
            if corner is not None and self._has_tip(a, b, corner):
                self.sharp.append(corner)
            elif corner is not None and self.shape.boundary.distance(Point(corner)) < 0.95 * half:
                corner = (from_ + 2 * corner + to) / 4  # auf den Bogen, eine Ecke stünde außen über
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
        ray = LineString([tip, tip + 8 * float(np.median(self.strokes[arm[0]].half)) * direction])
        hits = np.concatenate(
            [np.empty((0, 2)), *(shapely.get_coordinates(ray.intersection(line)) for line in self.placed)]
        )
        if not len(hits) and self.placed and room < 1.5 * half:  # verfehlt den Nachbarn: auf kürzestem Weg hin
            nearest = shapely.shortest_line(Point(tip), shapely.union_all(self.placed))
            target = shapely.get_coordinates(nearest)[-1]
        else:
            way = float(((hits - tip) @ direction).min()) if len(hits) else room
            crosses = room > way + 1.1 * max(half for _, half in self.tip.values())  # ragt auf der anderen Seite heraus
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


def _column(chain: _Chain, step: float, sharp: list[Array]) -> Column:
    """Kanten links und rechts der Mittellinie. ``sharp``: Punkte, an denen sie um eine Ecke läuft."""
    points, half, is_closed = chain.points, chain.half, chain.is_closed
    bends = [i for i, point in enumerate(points) if any(np.allclose(point, corner) for corner in sharp)]
    corners = points[bends]
    if is_closed:
        start = bends[0] // 2 if bends else 0  # nicht mitten in einer Ecke
        points, half = np.roll(points, -start, axis=0), np.roll(half, -start)
        points, half = np.vstack([points, points[:1]]), np.append(half, half[0])
    is_new = np.append(True, np.hypot(*np.diff(points, axis=0).T) > 1e-6)
    points, half = points[is_new], half[is_new]
    way = np.append(0, np.cumsum(np.hypot(*np.diff(points, axis=0).T)))
    length = way[-1]

    def at(places: Array) -> Array:
        places = places % length if is_closed else np.clip(places, 0, length)
        return np.stack([np.interp(places, way, points[:, axis]) for axis in (0, 1)], axis=1)

    turns = [float(way[np.hypot(*(points - corner).T).argmin()]) for corner in corners]
    places = np.unique(np.append(np.linspace(0, length, max(int(length / step), 2) + 1), turns))
    along = at(places + step) - at(places - step)
    normal = np.stack([-along[:, 1], along[:, 0]], axis=1) / np.maximum(np.hypot(*along.T), 1e-9)[:, None]
    offset = normal * np.interp(places, way, half)[:, None]
    column = Column(at(places) + offset, at(places) - offset, 2 * float(np.median(half)))
    for turn in turns:
        _turn(column, places, turn, float(np.interp(turn, way, half)))
    return column


def _turn(column: Column, places: Array, corner: float, half: float) -> None:
    """Dreht die Stiche vor und nach einer Ecke gleichmäßig, damit sie die Spitze füllen und sich innen nicht kreuzen."""

    def index(place: float) -> int:
        return int(np.abs(places - place).argmin())

    points = column.points
    near, far = index(corner - 1.2 * half), index(corner + 1.2 * half)
    if near < 1 or far > len(places) - 2:
        return  # zu nah am Ende
    before, after = _unit(points[near] - points[near - 1]), _unit(points[far + 1] - points[far])
    knee = float(np.arccos(np.clip(before @ after, -1, 1)))
    fan = _FAN * half * math.tan(min(knee, 2.4) / 2)
    first, last = index(max(corner - fan, corner / 2)), index(min(corner + fan, (corner + places[-1]) / 2))
    way = places[first : last + 1]
    share = np.interp(way, [way[0], corner, way[-1]], [0, 1, 0])[:, None]
    for rail in (column.left, column.right):
        start, stop = rail[first].copy(), rail[last].copy()
        if (tip := _intersection(start, before, stop, after)) is not None:
            ends = np.where((way <= corner)[:, None], start, stop)
            rail[first : last + 1] = ends + share * (tip - ends)


def _trimmed(column: Column, shape: Polygon, is_free: tuple[bool, bool], margin_mm: float = 0) -> Column:
    """Lässt beide Kanten um ``margin_mm`` vor dem Ende der Form enden, auch wenn es schräg ist."""
    rails, width = [column.left, column.right], column.width_mm
    for may_grow in is_free:  # erst der Anfang, dann das Ende
        outward = [_outward(rail, width) for rail in rails]
        if ways := _to_corners(rails, shape, outward, width):
            lengths = [float(way @ out) for way, out in zip(ways, outward, strict=True)]
        else:
            lengths = [
                _way_to_rim(shape, rail[0] + 0.1 * (other[0] - rail[0]), out, width)
                for rail, other, out in zip(rails, rails[::-1], outward, strict=True)
            ]
            ways = [
                length * out if math.isfinite(length) else out for length, out in zip(lengths, outward, strict=True)
            ]
        # An einem Nachbarn darf sie nur kürzer werden, denn dahinter geht die Form weiter. Außer der Umriss
        # ist schon ganz nah, wie an einer Ecke.
        may_grow = may_grow or min(lengths) < _AT_RIM * width
        for i, (way, length, out) in enumerate(zip(ways, lengths, outward, strict=True)):
            if math.isfinite(length):
                rails[i] = _shifted(
                    rails[i], way - margin_mm * out if may_grow else min(length - margin_mm, 0) * out, width
                )
        rails = [rail[::-1] for rail in rails]
    return replace(column, left=rails[0], right=rails[1])


def _to_corners(rails: list[Array], shape: Polygon, outward: list[Array], width: float) -> list[Array] | None:
    """Wege vom Anfang beider Kanten zu den Ecken, zwischen denen die Form endet. ``None``: Sie endet nicht gerade."""
    left, right = rails[0][0], rails[1][0]
    ahead = _unit(outward[0] + outward[1])
    near, middle, far = (_way_to_rim(shape, left + share * (right - left), ahead, width) for share in (0.35, 0.5, 0.65))
    if not abs(near + far - 2 * middle) < 0.03 * width:  # auch, wenn der Umriss nirgends in der Nähe liegt
        return None
    slope = (far - near) / 0.3
    ends = np.stack([left + (near - 0.35 * slope) * ahead, right + (far + 0.35 * slope) * ahead])
    along = 0.15 * (ends[1] - ends[0])
    # Knapp innen an der Endkante entlang: Wo die Form aufhört, sind ihre Ecken.
    inside = LineString([ends[0] - along, ends[1] + along] - 0.02 * width * ahead).intersection(shape)
    for part in shapely.get_parts(inside):
        corners = shapely.get_coordinates(part)
        if len(corners) == 2 and part.distance(Point(ends.mean(axis=0))) < 0.1 * width:
            for i, limit in enumerate((ends[0] - along, ends[1] + along)):
                if np.hypot(*(corners[i] + 0.02 * width * ahead - limit)) > 0.01 * width:  # sonst geht sie dort weiter
                    ends[i] = corners[i] + 0.02 * width * ahead
    return [ends[0] - left, ends[1] - right]


def _outward(rail: Array, width: float) -> Array:
    line = LineString(rail)
    inside = line.interpolate(min(width, line.length) / 2)
    return _unit(rail[0] - np.array(inside.coords[0]))


def _way_to_rim(shape: Polygon, start: Array, outward: Array, width: float) -> float:
    """Wie weit es bis zum Umriss ist. Negativ: Er liegt schon dahinter. Unendlich: Er ist nicht in der Nähe."""
    probe = LineString([start - outward * 1.8 * width, start + outward * 1.8 * width])
    inside = [
        (shapely.get_coordinates(part) - start) @ outward for part in shapely.get_parts(probe.intersection(shape))
    ]
    # Nur bis zur nächsten Lücke, dahinter liegt ein anderer Strich.
    end = max((float(part.max()) for part in inside if len(part) and part.min() <= 1e-6), default=math.inf)
    return end if end < 1.78 * width else math.inf


def _shifted(rail: Array, move: Array, width: float) -> Array:
    """Verschiebt den Anfang einer Kante. Die nächsten Punkte rücken anteilig mit, damit sich der Winkel sanft dreht."""
    way = np.append(0, np.cumsum(np.hypot(*np.diff(rail, axis=0).T)))
    reach = min(max(width, 3 * float(np.hypot(*move))), way[-1] / 2)
    return np.asarray(rail + np.maximum(1 - way / reach, 0)[:, None] * move)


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
    point = _intersection(a, toward_a, b, toward_b)
    is_ahead = point is not None and (point - a) @ toward_a >= -1e-6 and (point - b) @ toward_b >= -1e-6
    return point if is_ahead else None


def _intersection(a: Array, along_a: Array, b: Array, along_b: Array) -> Array | None:
    """Schnittpunkt zweier Geraden. ``None``: fast parallel."""
    matrix = np.stack([along_a, -along_b], axis=1)
    if abs(np.linalg.det(matrix)) < 0.1:
        return None
    return np.asarray(a + np.linalg.solve(matrix, b - a)[0] * along_a)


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
