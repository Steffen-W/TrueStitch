"""Liest eine SVG und bereitet die Formen so auf, dass Ink/Stitch sie richtig versteht.

Ink/Stitch übergeht oder missversteht manches, was in einer SVG erlaubt ist. Hier wird es entweder
umgeformt, ohne dass sich das Bild ändert, oder mit einer Meldung abgelehnt.
"""

import math
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from shapely import LinearRing, MultiLineString, MultiPoint, Point, Polygon, STRtree, polygonize, unary_union
from shapely.errors import ShapelyError

from truestitch import inkstitch
from truestitch.columns import Column, Run
from truestitch.edits import Stitching
from truestitch.plan import Bounds, Page, Skipped, UnstitchableError
from truestitch.rework import FindColumns, Rework

Ring = list[tuple[float, float]]  # Punkte eines Teilpfads in Pixeln

_SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}
_NOT_DRAWN = {"defs", "clipPath", "mask", "symbol", "pattern", "marker"}  # nur über einen Verweis sichtbar
_TEXT = ("Text kann nicht direkt gestickt werden.", "In Inkscape: Pfad → Objekt in Pfad umwandeln.")
_TEXT_TAGS = {"text", "flowRoot", "foreignObject"}
_REFUSED_TAGS = dict.fromkeys(_TEXT_TAGS, _TEXT) | {  # Grund und Rat
    "image": ("Fotos und Bilder können nicht direkt gestickt werden.", "In Inkscape: Pfad → Bitmap nachzeichnen."),
    "use": ("Klone können nicht gestickt werden.", "In Inkscape: Bearbeiten → Klon → Klonverbindung auftrennen."),
    "svg": ("Eine SVG in der SVG wird nicht unterstützt.", "Bitte die Gruppe auflösen."),
}

_INKSCAPE = "{http://www.inkscape.org/namespaces/inkscape}"
_CONNECTOR = [_INKSCAPE + name for name in ("connector-type", "connection-start", "connection-end")]
_INKSTITCH = "{http://inkstitch.org/namespace}"
_KEPT_SETTINGS = {_INKSTITCH + "trim_after", _INKSTITCH + "stop_after"}  # Schnitt und Halt nach einer Form

# Bezugsgröße von Prozentwerten: Breite, Höhe oder Diagonale der Zeichenfläche
_PERCENT_OF = dict.fromkeys(("x", "width", "cx", "rx", "x1", "x2"), 0)
_PERCENT_OF |= dict.fromkeys(("y", "height", "cy", "ry", "y1", "y2"), 1)
_PERCENT_OF |= dict.fromkeys(("r", "stroke-width"), 2)

_VISIBLE = 1e-6  # kleinste sichtbare Länge oder Fläche in Pixeln


@dataclass(frozen=True, slots=True)
class Extent:
    place: Bounds  # ohne Strichbreite
    line_mm: float  # Strichbreite, bei Flächen 0
    is_chosen: bool  # Stichart von Hand festgelegt, also in jeder Breite stickbar


@dataclass(frozen=True, slots=True)
class Drawing:
    svg: Any
    page: Page
    nodes: list[Any]  # sichtbare Formen in Zeichenreihenfolge, jede mit eigener ID und nur Füllung oder nur Kontur
    skipped: list[Skipped]
    rework: Rework
    columns: set[str] = field(default_factory=set)  # IDs der Satinspalten, die aus Flächen entstanden sind
    wishes: dict[str, Stitching] = field(default_factory=dict)  # von Hand festgelegt, je ID
    sources: dict[str, str] = field(default_factory=dict)  # je ID die der gezeichneten Form, aus der sie entstanden ist

    def extents(self) -> list[Extent]:
        places = [(node, self._place(node)) for node in self.nodes]
        chosen = {name for name, wish in self.wishes.items() if wish.stitch}
        return [Extent(p, self._line_mm(node), node.get("id") in chosen) for node, p in places if p is not None]

    def _line_mm(self, node: Any) -> float:
        return width_mm(node) if _has(node, "stroke") and node.get("id") not in self.columns else 0

    def has_strays(self) -> bool:
        """Ob Formen ganz außerhalb der Zeichenfläche liegen, dort übersieht man sie leicht."""
        width, height = self.page.size_mm
        places = filter(None, map(self._place, self.nodes))
        return any(p.right < 0 or p.bottom < 0 or p.left > width or p.top > height for p in places)

    def skip(self, node: Any, error: UnstitchableError, previous: Any = None) -> None:
        """Merkt sich eine ausgelassene Form. Schnitt und Halt danach gehen an die Form davor."""
        self.skipped.append(Skipped(error.problem, error.advice, self._place(node)))
        self.pass_on(node, previous)

    def pass_on(self, node: Any, previous: Any) -> None:
        for setting in _KEPT_SETTINGS & set(node.attrib):
            if previous is not None and node.get(setting).lower() == "true":
                previous.set(setting, "true")

    def require(self, rest: list[Any]) -> None:
        """Bricht ab, wenn nichts zum Sticken übrig ist, wenn möglich mit dem Grund."""
        if not rest and self.skipped:
            raise ValueError(f"{self.skipped[0].problem} {self.skipped[0].advice}")
        if not rest and any(part.stitch == "skip" for part in self.rework.parts):
            raise ValueError(
                "Alle Formen stehen auf „Weglassen“. „Alles automatisch“ in der Ansicht „Aufbau“ holt sie zurück."
            )
        if not rest:
            raise ValueError("Die SVG enthält keine stickbaren Formen.")

    def _place(self, node: Any) -> Bounds | None:
        try:
            box = node.bounding_box(node.getparent().composed_transform())
        except (AttributeError, TypeError, ValueError, RecursionError):  # Klone ohne Ziel oder von sich selbst
            box = None
        if box is None or node.TAG in _TEXT_TAGS:  # inkex kennt die Größe von Text nicht
            return None
        left, top, _width, _height = self.svg.get_viewbox()
        scale = self.page.mm_per_unit
        return Bounds(
            (box.left - left) * scale, (box.top - top) * scale, (box.right - left) * scale, (box.bottom - top) * scale
        )


def load(
    path: Path, width_mm: float | None, is_satin: Callable[[float], bool], find_columns: FindColumns = lambda *_: None
) -> Drawing:
    """Liest die Formen. Was sich nicht sticken lässt, kommt in ``Drawing.skipped``.

    ``is_satin`` sagt zu einer Strichbreite in mm, ob daraus Satin wird.

    ``find_columns`` zerlegt eine schmale Fläche in Satinspalten oder lehnt das ab.
    """
    svg = _read(path)
    misplaced = _drop_bad_transforms(svg)
    page = _set_page(svg, width_mm)
    _freeze_styles(svg)
    _lift_clips(svg)
    _drop_root_transform(svg)
    shapes = [node for node in svg.iter("*") if _is_shape(node, svg)]
    taken = set(svg.xpath("//@id"))
    _name(shapes, taken)
    ready = {node for node in shapes if node.get(_INKSTITCH + "satin_column", "").lower() == "true"}
    _drop_settings(svg)

    def split(node: Any) -> list[Any]:
        if node.TAG in ("text", "flowRoot") and not "".join(node.itertext()).strip():
            return []  # leere Reste, wie Inkscape sie hinterlässt
        if node.TAG in _REFUSED_TAGS:
            raise UnstitchableError(*_REFUSED_TAGS[node.TAG])
        if node in ready:
            raise UnstitchableError(
                "Fertige Satinspalten aus Ink/Stitch werden nicht unterstützt.",
                "Bitte eine Linie mit der gewünschten Breite zeichnen.",
            )
        if misplaced.intersection([node, *node.iterancestors()]):
            raise UnstitchableError("Die Lage einer Form ist nicht lesbar.", "Bitte neu zeichnen.")
        _resolve_lengths(node, svg)
        points = _points(node)  # weiterreichen statt neu berechnen, denn Kurven anzunähern kostet Zeit
        _simplify_paint(node, points)
        if not (_has(node, "fill") or _has(node, "stroke")):
            return []
        _refuse_unsupported(node)
        if _has(node, "stroke"):
            return _split(node, points, is_satin, taken, drawing) if _is_drawn(node, _lines(points)) else []
        area, has_false_hole = _filled_area(node, points, "fill-rule")
        if not _is_drawn(node, area):
            return []
        pieces = _split_area(node, points, area, find_columns, taken, drawing)
        return [_fill_nonzero(node, area) if has_false_hole else node] if pieces is None else pieces

    def previous() -> Any:
        return drawing.nodes[-1] if drawing.nodes else None

    drawing = Drawing(svg, page, [], [], Rework(svg, page))
    for node in shapes:
        source = node.get("id")
        try:
            parts = split(node)
        except UnstitchableError as error:
            drawing.skip(node, error, previous())
            continue
        except ShapelyError:
            problem = UnstitchableError("Eine Form ist zu verschlungen.", "Bitte in einfachere Formen aufteilen.")
            drawing.skip(node, problem, previous())
            continue
        except (ArithmeticError, LookupError, TypeError, ValueError):  # je nach Fehler in der Datei etwas anderes
            problem = UnstitchableError("Eine Form ist nicht lesbar.", "Bitte neu zeichnen.")
            drawing.skip(node, problem, previous())
            continue
        if not parts:  # zum Beispiel, weil sie auf „Weglassen“ steht
            drawing.pass_on(node, previous())
        for part in parts:
            drawing.sources[part.get("id")] = source
            if _has(part, "stroke") and _is_tiny(part, part.get_path()):
                problem = UnstitchableError("Eine Linie ist zu kurz zum Sticken.", "Bitte entfernen oder verlängern.")
                drawing.skip(part, problem, previous())
            else:
                drawing.nodes.append(part)
    drawing.rework.finish()
    drawing.require(drawing.nodes)
    return drawing


def width_mm(node: Any) -> float:
    """Strichbreite nach allen Transformationen."""
    return round(float(_element(node).stroke_width) / inkstitch.load().pixels_per_mm, 4)


def reverse(node: Any) -> Any:
    """Dreht eine Linie um."""
    return _replace(node, [node.get_path().reverse()], [node.get("id")])[0]


def column_to_grain_deg(node: Any) -> float:
    """Richtung einer Linie, über ihre Länge gemittelt: 0 senkrecht, also entlang der Maschen, 90 waagerecht."""
    steps = np.concatenate([np.diff(np.array(ring), axis=0) for ring in _points(node) if len(ring) > 1])
    angles = np.degrees(np.arctan2(np.abs(steps[:, 0]), np.abs(steps[:, 1])))
    return float(np.average(angles, weights=np.hypot(steps[:, 0], steps[:, 1])))


def _read(path: Path) -> Any:
    try:
        ET.parse(path)  # inkex würde eine beschädigte Datei stillschweigend nur zum Teil lesen
        svg = inkstitch.load().inkex.load_svg(str(path)).getroot()
    except SyntaxError:  # Oberklasse der XML-Fehler
        svg = None
    if svg is None or not str(svg.tag).endswith("}svg"):
        raise ValueError("Diese Datei ist keine gültige SVG. Bitte im Zeichenprogramm als SVG speichern.")
    return svg


def _set_page(svg: Any, width_mm: float | None) -> Page:
    """Legt die Größe fest, ohne zu verzerren.

    Ink/Stitch 3.3.0 skaliert den Anfang des viewBox nicht mit. Beginnt er nicht bei 0/0, sind
    alle Stiche verschoben. Der Versatz gleicht das aus.
    """
    if width_mm is not None and not (math.isfinite(width_mm) and width_mm > 0):
        raise ValueError("Die Breite muss größer als 0 mm sein.")
    pixels_per_mm = inkstitch.load().pixels_per_mm
    width, height = svg.viewport_width / pixels_per_mm, svg.viewport_height / pixels_per_mm
    if svg.get("viewBox") is None:
        svg.set("viewBox", f"0 0 {svg.viewport_width} {svg.viewport_height}")
    left, top, box_width, box_height = svg.get_viewbox()
    if min(width, height, box_width, box_height) <= 0:
        raise ValueError("Die SVG hat keine gültige Größe.")
    has_width, has_height = (svg.get(name, "%").strip()[-1:] not in ("%", "") for name in ("width", "height"))
    if has_width and not has_height:  # die fehlende Seite ergibt sich aus dem Seitenverhältnis
        height = width * box_height / box_width
    if has_height and not has_width:
        width = height * box_width / box_height
    if re.search("none|slice", svg.get("preserveAspectRatio", "")) and not math.isclose(
        width * box_height, height * box_width, rel_tol=0.01
    ):
        raise ValueError(
            "Die SVG ist verzerrt oder abgeschnitten eingestellt (preserveAspectRatio). Bitte neu speichern."
        )

    scale = min(width / box_width, height / box_height) if width_mm is None else width_mm / box_width
    size = (box_width * scale, box_height * scale)
    svg.set("width", f"{size[0]}mm")
    svg.set("height", f"{size[1]}mm")
    svg.attrib.pop("preserveAspectRatio", None)
    correction = 1 / pixels_per_mm - scale
    return Page(size, scale, (left * correction, top * correction), (left, top))


def _freeze_styles(svg: Any) -> None:
    """Schreibt jeder Form ihren geltenden Stil direkt an. Danach ändern neue IDs oder Formen nichts mehr."""
    styles = [(node, str(node.specified_style())) for node in svg.iter("*")]
    for node, style in styles:
        node.set("style", re.sub(r"""url\(\s*["']?(.*?)["']?\s*\)""", r"url(\1)", style))
    for sheet in list(svg.iter("{http://www.w3.org/2000/svg}style")):
        sheet.delete()
    svg.root.stylesheet_cache.clear()


def _lift_clips(svg: Any) -> None:
    """Hängt Beschneidungen direkt an die SVG und lässt nur ihre sichtbare Fläche darin.

    Wo sie stehen, ist für das Bild egal. Ink/Stitch 3.3.0 aber verschiebt sie zusätzlich mit der
    Gruppe, in der sie stehen, übergeht ihr eigenes ``transform`` sowie offene Dreiecke und macht aus
    Überlappungen Löcher. Ist keine Fläche übrig, bleibt die Beschneidung
    leer, und nichts davon ist zu sehen.
    """
    engine = inkstitch.load()
    for clip in list(svg.iter("{http://www.w3.org/2000/svg}clipPath")):
        own = engine.inkex.Transform(clip.attrib.pop("transform", None))
        svg.append(clip)
        for clone in list(clip.iterchildren("{http://www.w3.org/2000/svg}use")):  # so schreibt es Illustrator
            if clone.href is not None and clone.href not in (clone, *clone.iterancestors()):
                _inherit_clip(clip, clone)
                clone.style["stroke-width"] = "0"  # die Linie zählt hier nicht
                _resolve_lengths(clone, svg)
                shift = tuple(clone.to_dimensionless(clone.attrib.pop(name, "0")) for name in ("x", "y"))
                clone.transform @= engine.inkex.Transform(translate=shift)  # unlink() setzte ihn an die falsche Stelle
                clone.unlink()
        areas = []
        for child in list(clip):  # auch Kommentare
            tag = child.TAG if isinstance(child.tag, str) else None
            if tag in ("text", "use"):
                continue  # wird abgelehnt, falls die Beschneidung benutzt wird
            if (
                tag in _SHAPES
                and _style(child, "display") != "none"
                and _style(child, "visibility", "visible") == "visible"
            ):
                _inherit_clip(clip, child)
                child.transform = own @ child.transform
                child.style.pop("stroke-width", None)  # die Linie zählt hier nicht
                child.set("stroke-width", "0")
                _resolve_lengths(child, svg)
                areas.append(_filled_area(child, _points(child), "clip-rule")[0])
            clip.remove(child)
        outline = _outline(unary_union(areas))
        if outline:
            clip.append(engine.inkex.PathElement(d=str(outline.transform(-engine.node_transform(clip)))))


def _inherit_clip(clip: Any, child: Any) -> None:
    """Merkt sich an der Beschneidung, dass ihr Inhalt selbst beschnitten ist. Das wird später abgelehnt."""
    if _style(child, "clip-path", "none") != "none":
        clip.style["clip-path"] = _style(child, "clip-path")


def _drop_bad_transforms(svg: Any) -> set[Any]:
    """Entfernt jedes ``transform``, das inkex nicht lesen kann, und liefert die betroffenen Elemente."""
    found = set()
    for node in svg.xpath("//*[@transform]"):
        try:
            is_good = np.isfinite(inkstitch.load().inkex.Transform(node.get("transform")).matrix).all()
        except (TypeError, ValueError):
            is_good = False
        if not is_good:
            del node.attrib["transform"]
            found.add(node)
    return found


def _drop_root_transform(svg: Any) -> None:
    """Gibt ein ``transform`` der SVG selbst an ihren Inhalt weiter, denn Ink/Stitch übergeht es dort."""
    transform = inkstitch.load().inkex.Transform(svg.attrib.pop("transform", None))
    for child in svg.iterchildren("*"):
        if child.TAG not in _NOT_DRAWN and hasattr(child, "transform"):
            child.transform = transform @ child.transform


def _is_shape(node: Any, svg: Any) -> bool:
    """Ob die Form oder etwas, das sich nie sticken lässt, zu sehen ist."""
    if node is svg or (node.TAG not in _SHAPES and node.TAG not in _REFUSED_TAGS):
        return False
    if _style(node, "visibility", "visible") != "visible":
        return False
    for part in [node, *node.iterancestors()]:
        if part.TAG in _NOT_DRAWN or _style(part, "display") == "none" or _number(_style(part, "opacity", "1")) == 0:
            return False
        if part.TAG in _REFUSED_TAGS and part is not node and part is not svg:  # wird als Ganzes ausgelassen
            return False
    return not (node.TAG == "foreignObject" and node.getparent().TAG == "switch")  # Beigabe von Illustrator


def _name(nodes: list[Any], taken: set[str]) -> None:
    """Gibt jeder Form eine eindeutige ID, denn darüber werden die Stiche zugeordnet."""
    seen: set[str] = set()
    for number, node in enumerate(nodes, 1):
        if node.get("id") in seen or not node.get("id"):
            node.set("id", _free_name(f"form{number}", taken))
        seen.add(node.get("id"))


def _free_name(wish: str, taken: set[str]) -> str:
    """``wish`` oder, falls in der SVG schon vergeben, eine Abwandlung davon."""
    while wish in taken:
        wish += "_"
    taken.add(wish)
    return wish


def _drop_settings(svg: Any) -> None:
    """Entfernt fremde Ink/Stitch-Einstellungen, denn sie würden die Werte aus den Profilen verfälschen."""
    for node in list(svg.iter("*")):
        if node.tag.startswith(_INKSTITCH):
            node.getparent().remove(node)
            continue
        node.attrib.pop(_INKSCAPE + "path-effect", None)  # der fertige Umriss und die Beschneidung stehen in der SVG
        for name in list(node.attrib):
            if name.startswith(_INKSTITCH) and name not in _KEPT_SETTINGS:
                del node.attrib[name]


def _refuse_unsupported(node: Any) -> None:
    """Lehnt ab, was Ink/Stitch übergehen oder falsch darstellen würde."""
    problem: tuple[str, str] | None = None
    if _has(node, "fill") and _has(node, "stroke"):
        problem = ("Eine Form hat Füllung und Kontur zugleich.", "Bitte in zwei Formen trennen.")
    if any(node.get(name) for name in _CONNECTOR):
        problem = ("Verbinder und Ink/Stitch-Befehle werden nicht unterstützt.", "Bitte als normalen Pfad zeichnen.")
    if any(_style(node, f"marker-{place}", "none") != "none" for place in ("start", "mid", "end")):
        problem = ("Pfeilspitzen und Markierungen werden nicht unterstützt.", "Bitte als eigene Form zeichnen.")
    for part in [node, *node.iterancestors()]:
        if _style(part, "mask", "none") != "none":
            problem = ("Masken werden nicht unterstützt.", "Bitte die Form selbst zuschneiden.")
        if _style(part, "filter", "none") != "none":
            problem = ("Filter wie Schatten oder Unschärfe können nicht gestickt werden.", "Bitte entfernen.")
        if _style(part, "transform", "none") != "none":
            problem = (
                "Eine Transformation im Stil (CSS) wird nicht unterstützt.",
                "Bitte als normale SVG exportieren.",
            )
        if _has_strange_clip(part):
            problem = ("Diese Art der Beschneidung wird nicht unterstützt.", "Bitte die Form selbst zuschneiden.")
    dashes = re.split(r"[\s,]+", _style(node, "stroke-dasharray", "none"))
    if _has(node, "stroke") and any(_number(length) > 0 for length in dashes):
        problem = ("Gestrichelte Linien werden nicht unterstützt.", "Bitte die Striche einzeln zeichnen.")
    if problem:
        raise UnstitchableError(*problem)


def _has_strange_clip(part: Any) -> bool:
    reference = _style(part, "clip-path", "none")
    if reference == "none":
        return False
    if part.TAG != "g" and part.TAG not in _SHAPES or not reference.startswith("url("):
        return True
    return part.clip is not None and (
        part.clip.get("clipPathUnits") == "objectBoundingBox"
        or _style(part.clip, "clip-path", "none") != "none"
        or any(child.TAG in ("use", "text") for child in part.clip.iterchildren("*"))
    )


def _resolve_lengths(node: Any, svg: Any) -> None:
    """Rechnet Prozentwerte um. inkex hielte 100 % für 100 Einheiten."""
    _left, _top, width, height = svg.get_viewbox()
    sizes = (width, height, math.hypot(width, height) / math.sqrt(2))
    for name, reference in _PERCENT_OF.items():
        value = node.get(name, "")
        if value.endswith("%"):
            node.set(name, str(_number(value) * sizes[reference]))
    stroke_width = _style(node, "stroke-width", "1")
    if not re.fullmatch(r"[-+.\de]+\s*([a-z]+|%)?", stroke_width, re.IGNORECASE):
        raise UnstitchableError(f"Die Strichbreite „{stroke_width}“ ist nicht lesbar.", "Bitte neu zuweisen.")
    if stroke_width.endswith("%"):
        node.style["stroke-width"] = str(_number(stroke_width) * sizes[2])


def _simplify_paint(node: Any, points: list[Ring]) -> None:
    """Setzt Füllung und Kontur auf eine feste Farbe oder, falls nichts davon zu sehen ist, auf ``none``."""
    node.style["fill"] = _plain_color(node, "fill", "black") if _has_area(points) else "none"
    node.style["stroke"] = _plain_color(node, "stroke", "none") if _element(node).stroke_width > 0 else "none"


def _plain_color(node: Any, paint: str, default: str) -> str:
    color = _style(node, paint, default)
    if color.lower() == "currentcolor":
        color = _style(node, "color", "black")
    if color.lower() in ("none", "transparent") or _number(_style(node, f"{paint}-opacity", "1")) == 0:
        return "none"
    if color.startswith("url("):
        color = _swatch(node, paint)
    modern = re.fullmatch(r"(rgb|hsl)a?\(([^,/]+)(?:/([^,]+))?\)", color)  # rgb(255 0 0 / 50%)
    if modern:
        if _number((modern[3] or "1").strip()) == 0:
            return "none"
        color = f"{modern[1]}({','.join(modern[2].split())})"
    with_alpha = re.fullmatch(r"#(?:([\da-f]{6})([\da-f]{2})|([\da-f]{3})([\da-f]))", color, re.ASCII | re.IGNORECASE)
    if with_alpha:  # inkex übergeht die Deckkraft in dieser Schreibweise
        if int(with_alpha[2] or with_alpha[4], 16) == 0:
            return "none"
        color = f"#{with_alpha[1] or with_alpha[3]}"

    inkex = inkstitch.load().inkex
    try:
        parsed = inkex.Color(color)
        return "none" if parsed.alpha == 0 else str(parsed.to_rgb())
    except (inkex.ColorError, ValueError, IndexError, TypeError) as error:
        raise UnstitchableError(f"Die Farbe „{color}“ ist nicht lesbar.", "Bitte neu zuweisen.") from error


def _swatch(node: Any, paint: str) -> str:
    """Inkscape speichert benannte Farben als Verlauf mit nur einer Farbe."""
    try:
        gradient = node.get_computed_style(paint)
    except ValueError as error:
        raise UnstitchableError("Die Farbe einer Form fehlt in der Datei.", "Bitte neu zuweisen.") from error
    stops = getattr(gradient, "stops", [])
    if len(stops) != 1:
        raise UnstitchableError("Verläufe und Muster können nicht gestickt werden.", "Bitte eine Farbe wählen.")
    return _style(stops[0], "stop-color", "black")


def _is_drawn(node: Any, visible: Any) -> bool:
    """Ob von den Linien oder der Fläche etwas zu sehen ist, auch nach dem Beschneiden."""
    if visible.length == 0:
        return _has(node, "stroke") and _style(node, "stroke-linecap") == "round"  # ein Punkt
    for part in [node, *node.iterancestors("{http://www.w3.org/2000/svg}g")]:
        if part.clip is None:
            continue
        if len(part.clip) == 0:
            return False
        visible = visible.intersection(inkstitch.load().clip_area(part))
    size = visible.length if _has(node, "stroke") else visible.area
    return float(size) > _VISIBLE  # nur berührt ist nicht sichtbar


def _split(
    node: Any, points: list[Ring], is_satin: Callable[[float], bool], taken: set[str], drawing: Drawing
) -> list[Any]:
    """Teilt eine Linie aus mehreren Stücken und macht aus Punkten gefüllte Kreise.

    Bei Satin hielte Ink/Stitch die Stücke für die Kanten einer Spalte, sonst stickte es sie der Reihe nach. An
    einer Linie fast ohne Länge, wie Icons sie für Punkte benutzen, rechnet es minutenlang.
    """
    wish = drawing.rework.of_line(node.get("id"))
    kind = (wish.stitch if wish else None) or ("satin" if is_satin(width_mm(node)) else "running")
    drawing.rework.show_line(node.get("id"), _lines(points), _element(node).stroke_width, kind, wish)
    if kind == "skip":
        return []
    _refuse_distorted(node)
    if kind == "satin":
        _refuse_clipped(node, points)
    pieces = node.get_path().break_apart()
    tiny = [_is_tiny(node, piece) for piece in pieces]
    dots = [is_tiny and _style(node, "stroke-linecap") == "round" for is_tiny in tiny]
    is_clipped = kind != "satin" and _element(node).clip_shape is not None  # ein Stück außerhalb gälte als fehlend
    if not any(tiny) and (is_clipped or len(pieces) < 2):
        if wish:
            drawing.wishes[node.get("id")] = wish
        return [node]

    names = _part_names(node.get("id"), len(pieces), taken)
    parts = _replace(node, [_circle(node, p) if dot else p for p, dot in zip(pieces, dots, strict=True)], names)
    for part, dot in zip(parts, dots, strict=True):
        if wish:
            drawing.wishes[part.get("id")] = wish
        if dot:
            part.style["fill"] = part.style["stroke"]
            part.style["stroke"] = "none"
    return parts


def _part_names(name: str, count: int, taken: set[str]) -> list[str]:
    return [name] if count == 1 else [_free_name(f"{name}-{number}", taken) for number in range(1, count + 1)]


def _refuse_clipped(node: Any, points: list[Ring]) -> None:
    """Ink/Stitch übergeht Beschneidungen bei Satin."""
    element = _element(node)
    if element.clip_shape is not None:
        line = _lines(points).buffer(element.stroke_width / 2, cap_style="flat")
        if not element.clip_shape.contains(line):
            raise UnstitchableError("Beschnittene Linien werden nicht unterstützt.", "Bitte die Linie kürzen.")


def _is_tiny(node: Any, piece: Any) -> bool:
    """Ob das Stück kürzer als ein Pixel ist, also rund 0,26 mm."""
    box = piece.transform(inkstitch.load().node_transform(node)).bounding_box()
    return math.hypot(box.width, box.height) < 1


def _circle(node: Any, piece: Any) -> Any:
    box = piece.bounding_box()
    radius = _element(node).stroke_width / 2 / _stretch(node)[0]
    arc = f"a{radius} {radius} 0 1 0"
    return inkstitch.load().inkex.Path(
        f"M{box.center.x - radius} {box.center.y} {arc} {2 * radius} 0 {arc} {-2 * radius} 0Z"
    )


def _stretch(node: Any) -> tuple[float, float]:
    """Größte und kleinste Streckung durch alle Transformationen, in Pixeln je Einheit."""
    widest, narrowest = np.linalg.svd(np.array(inkstitch.load().node_transform(node).matrix)[:, :2], compute_uv=False)
    return float(widest), float(narrowest)


def _refuse_distorted(node: Any) -> None:
    """Ink/Stitch kennt nur eine Breite je Linie. Verzerrt wäre sie je nach Richtung verschieden."""
    widest, narrowest = _stretch(node)
    if widest > 1.02 * narrowest or _style(node, "vector-effect", "none") != "none":
        raise UnstitchableError(
            "Die Breite einer verzerrten Linie ist nicht eindeutig.",
            "Bitte neu zeichnen oder in Inkscape: Pfad → Kontur in Pfad umwandeln.",
        )


def _split_area(
    node: Any, points: list[Ring], area: Any, find_columns: FindColumns, taken: set[str], drawing: Drawing
) -> list[Any] | None:
    """Macht aus schmalen Teilen einer Fläche Satinspalten oder Linien, jeder Buchstabe eines Worts zählt einzeln.

    ``None``: Hängt alles zusammen und ist nichts schmal oder von Hand geändert, bleibt die Fläche, wie sie ist.
    """
    name, rework = node.get("id"), drawing.rework
    is_clipped = _element(node).clip_shape is not None  # Beschneidungen übergeht Ink/Stitch bei Satin
    # Wo eine Kurve sich selbst berührt, bleiben unsichtbare Splitter.
    areas = _in_order([part for part in getattr(area, "geoms", [area]) if part.area > _VISIBLE], points)
    parts = rework.pieces(name, areas, not is_clipped)
    found = []
    is_changed = len(parts) > 1 and not is_clipped
    for part in parts:
        layout = rework.layout(part, (lambda *_: None) if is_clipped else find_columns)
        rework.show(name, part, layout)
        is_changed = is_changed or layout is not None or part.wish is not None
        if part.wish is None or part.wish.stitch != "skip":
            found += [(part, piece) for piece in (layout.pieces if layout else [None])]
    if not is_changed:
        return None

    pixels_per_mm = inkstitch.load().pixels_per_mm
    to_node = -inkstitch.load().node_transform(node)
    paths = [
        (_line(piece, pixels_per_mm) if piece else _outline(part.area)).transform(to_node) for part, piece in found
    ]
    nodes = _replace(node, paths, _part_names(name, len(paths), taken))
    for new, (part, piece) in zip(nodes, found, strict=True):
        if part.wish:
            drawing.wishes[new.get("id")] = part.wish
        if piece:
            new.style |= {"stroke": new.style["fill"], "fill": "none", "stroke-width": "1"}
            new.style["stroke-width"] = str(piece.width_mm * pixels_per_mm / _element(new).stroke_width)
        if isinstance(piece, Column):
            drawing.columns.add(new.get("id"))
    return nodes


def _in_order(areas: list[Polygon], points: list[Ring]) -> list[Polygon]:
    """Teile in der Reihenfolge, in der sie gezeichnet sind."""
    first = [len(points)] * len(areas)
    starts = [Point(ring[0]) for ring in points]
    for start, part in STRtree(areas).query(starts, predicate="dwithin", distance=1e-6).T.tolist():
        first[part] = min(first[part], start)
    return [areas[i] for i in sorted(range(len(areas)), key=first.__getitem__)]


def _line(piece: Column | Run, pixels_per_mm: float) -> Any:
    """Beide Kanten als Teilpfade, denn Ink/Stitch verbindet gleich viele Punkte der Reihe nach. Oder die Linie."""
    lines = (piece.left, piece.right) if isinstance(piece, Column) else (piece.points,)
    paths = (" L".join(f"{x} {y}" for x, y in line * pixels_per_mm) for line in lines)
    return inkstitch.load().inkex.Path(" ".join(f"M{path}" for path in paths))


def _fill_nonzero(node: Any, area: Any) -> Any:
    """Vereinigt sich überlappende Teile.

    Ink/Stitch macht aus jeder Überlappung ein Loch. In einer SVG gilt das nur bei der Füllregel
    ``evenodd``. Üblich ist ``nonzero``: Ein Loch entsteht nur, wo sich die Umläufe aufheben.
    """
    to_node = -inkstitch.load().node_transform(node)
    return _replace(node, [_outline(area).transform(to_node)], [node.get("id")])[0]


def _filled_area(node: Any, points: list[Ring], rule: str) -> tuple[Any, bool]:
    """Fläche in Pixeln und ob ``evenodd`` darin ein Loch ließe, das die Form nicht hat."""
    rings = [ring for ring in points if len(set(ring)) > 2]
    if not rings:
        return Polygon(), False
    if len(rings) == 1 and LinearRing(rings[0]).is_simple:
        return Polygon(rings[0]), False
    faces = polygonize([unary_union([LinearRing(ring) for ring in rings])]).geoms
    windings = _windings([face.representative_point() for face in faces], rings)
    is_evenodd = _style(node, rule, "nonzero") == "evenodd"
    filled = [face for face, w in zip(faces, windings, strict=True) if (w % 2 if is_evenodd else w)]
    return unary_union(filled), not is_evenodd and any(w and w % 2 == 0 for w in windings)


def _windings(points: list[Point], rings: list[Ring]) -> list[int]:
    """Wie oft die Ringe jeden Punkt umlaufen, gezählt an einem Strahl nach rechts."""
    closed = [np.array([*ring, ring[0]]) for ring in rings]
    x0, y0 = np.concatenate([ring[:-1] for ring in closed]).T
    x1, y1 = np.concatenate([ring[1:] for ring in closed]).T
    result = []
    for point in points:
        side = (x1 - x0) * (point.y - y0) - (point.x - x0) * (y1 - y0)
        upward = (y0 <= point.y) & (y1 > point.y) & (side > 0)
        downward = (y0 > point.y) & (y1 <= point.y) & (side < 0)
        result.append(int(upward.sum()) - int(downward.sum()))
    return result


def _outline(area: Any) -> Any:
    """Umriss einer Fläche als SVG-Pfad."""
    polygons = [part for part in getattr(area, "geoms", [area]) if part.area > 0]
    rings = [ring.coords[:-1] for polygon in polygons for ring in (polygon.exterior, *polygon.interiors)]
    return inkstitch.load().inkex.Path(" ".join("M" + " L".join(f"{x} {y}" for x, y in ring) + " Z" for ring in rings))


def _replace(node: Any, paths: list[Any], names: list[str]) -> list[Any]:
    """Ersetzt ``node`` durch Formen mit denselben Eigenschaften und anderem Umriss.

    Schnitt und Halt gelten erst nach der letzten.
    """
    parts = []
    for path in paths:
        part = inkstitch.load().inkex.PathElement(attrib={k: v for k, v in node.attrib.items() if k != "id"})
        part.set("d", str(path))
        node.addprevious(part)
        parts.append(part)
    node.delete()
    for part, name in zip(parts, names, strict=True):  # erst jetzt ist der alte Name frei
        part.set("id", name)
    for part in parts[:-1]:
        for setting in _KEPT_SETTINGS:
            part.attrib.pop(setting, None)
    return parts


def _element(node: Any) -> Any:
    return inkstitch.load().elements.EmbroideryElement(node)


def _points(node: Any) -> list[Ring]:
    """Punkte je Teilpfad in Pixeln, Kurven so angenähert wie beim Sticken."""
    element = _element(node)
    if not all(math.isfinite(x + y) for path in element.parse_path() for bend in path for x, y in bend):
        raise UnstitchableError("Eine Form reicht ins Unendliche.", "Bitte neu zeichnen.")  # Ink/Stitch hinge sonst
    return [[(float(x), float(y)) for x, y in path] for path in element.paths]


def _lines(points: list[Ring]) -> MultiLineString:
    return MultiLineString([line for line in points if len(line) > 1])


def _has_area(points: list[Ring]) -> bool:
    return any(MultiPoint(ring).convex_hull.area > 1e-6 for ring in points if len(ring) > 2)


def _has(node: Any, paint: str) -> bool:
    return _style(node, paint, "none") != "none"


def _style(node: Any, name: str, default: str = "") -> str:
    return str(node.style.get(name, default)).strip()


def _number(text: str) -> float:
    """Zahl oder Prozentwert. Einheiten zählen nicht, es geht nur um den Betrag."""
    match = re.match(r"[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?", text, re.IGNORECASE)
    if match is None:
        return 0 if text == "none" else 1
    return float(match[0]) / (100 if text.endswith("%") else 1)
