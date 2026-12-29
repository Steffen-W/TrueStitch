"""Wendet die Nacharbeit aus der SVG an und beschreibt für die Ansicht „Aufbau“, wie jede Form gestickt wird."""

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from typing import Any, Literal

import numpy as np
from shapely import LineString, Point, Polygon
from shapely.affinity import affine_transform, scale
from shapely.ops import nearest_points

from truestitch import columns, edits, inkstitch
from truestitch.plan import Bounds, Page, Part, Skipped
from truestitch.profiles import StitchType

# Zerlegt eine Fläche in mm in Satinspalten oder eine Linie. Ohne gewünschte Stichart lehnt es das bei breiten ab.
FindColumns = Callable[[Polygon, Literal["satin", "running"] | None, list[columns.Corner]], columns.Layout | None]

_SLIT = 0.01  # Breite eines Schnitts in Pixeln, unsichtbar schmal
_OVERLAP_MM = 0.3  # so weit reichen beide Teile über den Schnitt, sonst klafft dort eine Lücke
_REACH = 0.01  # so weit darf ein Schnitt neben dem Umriss beginnen, Anteil der Diagonale der Zeichenfläche


@dataclass(frozen=True, slots=True, eq=False)
class _Slit:
    line: LineString
    seam: Any  # Fläche um den Schnitt, auf der beide Teile sich überlappen


@dataclass(frozen=True, slots=True)
class Piece:
    """Zusammenhängender Teil einer Fläche in Pixeln und was für ihn gewünscht ist."""

    area: Polygon
    wish: edits.Stitching | None = None
    corners: list[columns.Corner] = field(default_factory=list)
    slits: tuple[_Slit, ...] = ()


class Rework:
    def __init__(self, svg: Any, page: Page) -> None:
        self.edits = edits.read(svg)
        self.parts: list[Part] = []
        self.misfits: list[Skipped] = []  # was sich nicht umsetzen ließ
        self._page = page
        self._unused = list(self.edits)
        factor = 1 / inkstitch.load().pixels_per_mm / page.mm_per_unit
        left, top = (start + shift / page.mm_per_unit for start, shift in zip(page.origin, page.offset_mm, strict=True))
        self._to_units = [factor, 0, 0, factor, left, top]  # von Pixeln, passend zu ``affine_transform``

    def of_line(self, form: str) -> edits.Stitching | None:
        """Der Wunsch für eine Linie. Sie gilt immer als Ganzes."""
        wish = None
        for edit in self._of(form):
            if isinstance(edit, edits.Stitching) and edit.stitch != "fill":
                wish = edit
                self._unused.remove(edit)
        return wish

    def pieces(self, form: str, areas: list[Polygon], may_cut: bool) -> list[Piece]:
        """Teile einer Form nach allen Schnitten."""
        pieces = [Piece(area) for area in areas]
        for edit in self._of(form):
            if isinstance(edit, edits.Cut):
                chosen = self._to_cut(pieces, edit) if may_cut else []
                new = [piece for i in chosen for piece in self._cut(pieces[i], edit)]
            else:
                chosen = [i for i, piece in enumerate(pieces) if edit.at is None or self._is_in(piece.area, edit.at)]
                new = [
                    replace(pieces[i], wish=edit)
                    if isinstance(edit, edits.Stitching)
                    else replace(pieces[i], corners=[*pieces[i].corners, self._corner(edit)])
                    for i in chosen
                ]
            if chosen:
                pieces[chosen[0] : chosen[-1] + 1] = new
                self._unused.remove(edit)
        return [self._closed(piece, pieces) for piece in pieces]

    def layout(self, piece: Piece, find_columns: FindColumns) -> columns.Layout | None:
        """Satinspalten oder Linie. ``None``: bleibt eine Fläche."""
        kind = piece.wish.stitch if piece.wish else None
        if kind == "fill" or kind == "skip":
            return None
        shrink = 1 / inkstitch.load().pixels_per_mm
        area = scale(piece.area, shrink, shrink, origin=(0, 0))
        wishes = [replace(corner, x=corner.x * shrink, y=corner.y * shrink) for corner in piece.corners]
        layout = find_columns(area, kind, wishes)
        if wishes and layout is None:
            at = _rounded(self._shown(Point(piece.corners[0].x, piece.corners[0].y)))
            self._misfit("Eine Ecke oder ein Schnitt lässt sich nicht so sticken wie gewünscht.", at)
            layout = find_columns(area, kind, [])
        if kind and layout is None:
            name = {"satin": "Satin", "running": "eine Linie"}[kind]
            self._misfit(f"Eine Form ist für {name} nicht geeignet und bleibt eine Fläche.", self._place_in(piece.area))
        return layout

    def show_line(
        self, form: str, lines: Any, width: float, kind: StitchType | Literal["skip"], wish: edits.Stitching | None
    ) -> None:
        """``lines`` und ``width`` in Pixeln."""
        area = self._shown(lines.buffer(width / 2, cap_style="flat"))
        if area.area > 0:
            center = _path_of(self._shown(lines).geoms)
            stitch = wish.stitch if wish else None
            self.parts.append(
                Part(form, None, "running" if kind == "skip" else kind, stitch, None, _area_path(area), center, (), ())
            )

    def show(self, form: str, piece: Piece, layout: columns.Layout | None) -> None:
        per_mm = inkstitch.load().pixels_per_mm

        def shown(points: Any) -> Any:
            return self._shown(LineString(points * per_mm))

        found = layout.pieces if layout else []
        seams = [column for column in found if isinstance(column, columns.Column)]
        self.parts.append(
            Part(
                form,
                self._place_in(piece.area),
                "satin" if seams else "running" if found else "fill",
                piece.wish.stitch if piece.wish else None,
                piece.wish.angle_deg if piece.wish else None,
                _area_path(self._shown(piece.area)),
                _path_of(shown(line.points) for line in found),
                tuple(_path_of([shown(np.vstack([c.left, c.right[::-1], c.left[:1]]))]) for c in seams),
                tuple(
                    (_rounded(self._shown(Point(corner.x * per_mm, corner.y * per_mm))), corner.mode)
                    for corner in (layout.corners if layout else [])
                ),
            )
        )

    def finish(self) -> None:
        """Meldet, was zu keiner Form passt."""
        for edit in self._unused:
            self._misfit(
                "Eine Nacharbeit passt nicht mehr zur Zeichnung und fehlt.",
                edit.cut[0] if isinstance(edit, edits.Cut) else edit.at,
            )

    def _of(self, form: str) -> list[edits.Edit]:
        return [edit for edit in self.edits if edit.form == form]

    def _misfit(self, problem: str, at: edits.Place | None) -> None:
        place = None
        if at is not None:
            x, y = (
                (value - start) * self._page.mm_per_unit for value, start in zip(at, self._page.origin, strict=True)
            )
            place = Bounds(x - 1, y - 1, x + 1, y + 1)
        self.misfits.append(Skipped(problem, "Bitte in der Ansicht „Aufbau“ nachsehen und neu festlegen.", place))

    def _to_cut(self, pieces: list[Piece], edit: edits.Cut) -> list[int]:
        """Der Teil, zu dem beide Enden am besten passen, sofern sie nah genug am Umriss liegen."""
        ends = [Point(self._to_pixels(end)) for end in edit.cut]
        gaps = [max(piece.area.boundary.distance(end) for end in ends) for piece in pieces]
        reach = _REACH * math.hypot(*self._page.size_mm) * inkstitch.load().pixels_per_mm
        return [int(np.argmin(gaps))] if min(gaps, default=math.inf) <= reach else []

    def _cut(self, piece: Piece, edit: edits.Cut) -> list[Piece]:
        ends = (nearest_points(piece.area.boundary, Point(self._to_pixels(end)))[0] for end in edit.cut)
        a, b = (np.array(end.coords[0]) for end in ends)
        ahead = (b - a) / max(float(np.hypot(*(b - a))), 1e-9) * 10 * _SLIT  # etwas darüber hinaus
        rest = piece.area.difference(LineString([a - ahead, b + ahead]).buffer(_SLIT / 2, cap_style="flat"))
        line = LineString([a, b])
        seam = line.buffer(_OVERLAP_MM * inkstitch.load().pixels_per_mm, cap_style="flat").intersection(piece.area)
        slits = (*piece.slits, _Slit(line, seam))
        return [replace(piece, area=part, slits=slits) for part in _polygons(rest)]

    def _closed(self, piece: Piece, pieces: list[Piece]) -> Piece:
        """Schließt die Schnitte wieder. Was einer nicht trennt, wie einen Ring, setzt dort nur die Naht neu an."""

        def touches(other: Piece, slit: _Slit) -> bool:
            return slit in other.slits and other.area.distance(slit.line) < 2 * _SLIT

        area: Any = piece.area
        corners = [corner for corner in piece.corners if piece.area.contains(Point(corner.x, corner.y))]
        for slit in piece.slits:
            if not touches(piece, slit):
                continue
            if any(touches(other, slit) for other in pieces if other is not piece):
                area = max(_polygons(area.union(slit.seam)), key=lambda grown: grown.area)
            else:
                middle = slit.line.interpolate(0.5, normalized=True)
                area = area.union(slit.line.buffer(_SLIT, cap_style="flat"))
                corners.insert(0, columns.Corner(middle.x, middle.y, "split"))  # von Hand Festgelegtes geht vor
        return replace(piece, area=area, corners=corners)

    def _corner(self, edit: edits.Corner) -> columns.Corner:
        return columns.Corner(*self._to_pixels(edit.at), edit.corner)

    def _is_in(self, area: Polygon, at: edits.Place) -> bool:
        return bool(area.contains(Point(self._to_pixels(at))))

    def _place_in(self, area: Polygon) -> edits.Place:
        return _rounded(self._shown(area.representative_point()))

    def _shown(self, shape: Any) -> Any:
        return affine_transform(shape, self._to_units)

    def _to_pixels(self, place: edits.Place) -> edits.Place:
        factor, _, _, _, left, top = self._to_units
        return (place[0] - left) / factor, (place[1] - top) / factor


def _rounded(point: Point) -> edits.Place:
    return round(point.x, 3), round(point.y, 3)


def _polygons(area: Any) -> list[Polygon]:
    return [part for part in getattr(area, "geoms", [area]) if isinstance(part, Polygon) and part.area > 1e-6]


def _path_of(lines: Iterable[Any]) -> str:
    return "".join("M" + "L".join(f"{x:.3f} {y:.3f}" for x, y in line.coords) for line in lines)


def _area_path(area: Any) -> str:
    return _path_of(ring for polygon in _polygons(area) for ring in (polygon.exterior, *polygon.interiors))
