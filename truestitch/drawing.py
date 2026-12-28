"""Liest eine SVG und bereitet die Formen so auf, dass Ink/Stitch sie richtig versteht.

Ink/Stitch übergeht oder missversteht manches, was in einer SVG erlaubt ist. Hier wird es entweder
umgeformt, ohne dass sich das Bild ändert, oder mit einer Meldung abgelehnt.
"""

import math
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from shapely import LinearRing, MultiLineString, MultiPoint, Point, Polygon, polygonize, unary_union

from truestitch import inkstitch

Ring = list[tuple[float, float]]  # Punkte eines Teilpfads in Pixeln

_SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}
_NOT_DRAWN = {"defs", "clipPath", "mask", "symbol", "pattern", "marker"}  # nur über einen Verweis sichtbar
_TEXT = "Text kann nicht direkt gestickt werden. In Inkscape: Pfad → Objekt in Pfad umwandeln."
_REFUSED_TAGS = {
    "text": _TEXT,
    "flowRoot": _TEXT,
    "foreignObject": _TEXT,
    "image": "Fotos und Bilder können nicht direkt gestickt werden. In Inkscape: Pfad → Bitmap nachzeichnen.",
    "use": "Klone können nicht gestickt werden. In Inkscape: Bearbeiten → Klon → Klonverbindung auftrennen.",
    "svg": "Eine SVG in der SVG wird nicht unterstützt. Bitte die Gruppe auflösen.",
}

_INKSCAPE = "{http://www.inkscape.org/namespaces/inkscape}"
_CONNECTOR = [_INKSCAPE + name for name in ("connector-type", "connection-start", "connection-end")]
_INKSTITCH = "{http://inkstitch.org/namespace}"
_KEPT_SETTINGS = {_INKSTITCH + "trim_after", _INKSTITCH + "stop_after"}  # Schnitt und Halt nach einer Form

# Bezugsgröße von Prozentwerten: Breite, Höhe oder Diagonale der Zeichenfläche
_PERCENT_OF = dict.fromkeys(("x", "width", "cx", "rx", "x1", "x2"), 0)
_PERCENT_OF |= dict.fromkeys(("y", "height", "cy", "ry", "y1", "y2"), 1)
_PERCENT_OF |= dict.fromkeys(("r", "stroke-width"), 2)


@dataclass(frozen=True, slots=True)
class Page:
    """Zeichenfläche und der Versatz, der die Stiche auf ihren Ursprung oben links bringt."""

    size_mm: tuple[float, float]
    mm_per_unit: float
    offset_mm: tuple[float, float]


@dataclass(frozen=True, slots=True)
class Drawing:
    svg: Any
    page: Page
    nodes: list[Any]  # sichtbare Formen in Zeichenreihenfolge, jede mit eigener ID und nur Füllung oder nur Kontur

    def size_mm(self) -> tuple[float, float]:
        """Größe ohne Strichbreite."""
        boxes = [node.bounding_box(node.getparent().composed_transform()) for node in self.nodes]
        total = sum((box for box in boxes if box is not None), inkstitch.load().inkex.BoundingBox())
        return total.width * self.page.mm_per_unit, total.height * self.page.mm_per_unit


def load(path: Path, width_mm: float | None, is_satin: Callable[[float], bool]) -> Drawing:
    """``is_satin`` sagt zu einer Strichbreite in mm, ob daraus Satin wird."""
    svg = _read(path)
    page = _set_page(svg, width_mm)
    _freeze_styles(svg)
    _lift_clips(svg)
    _drop_root_transform(svg)
    shapes = [node for node in svg.iter("*") if _is_shape(node, svg)]
    taken = set(svg.xpath("//@id"))
    _name(shapes, taken)
    _drop_settings(svg)

    nodes = []
    for node in shapes:
        _resolve_lengths(node, svg)
        points = _points(node)  # einmal je Form, denn Kurven anzunähern kostet die meiste Zeit
        _simplify_paint(node, points)
        if not (_has(node, "fill") or _has(node, "stroke")):
            continue
        _refuse_unsupported(node)
        if _is_drawn(node, points):
            nodes += _split(node, points, is_satin, taken) if _has(node, "stroke") else [_fill_nonzero(node, points)]
    if not nodes:
        raise ValueError("Die SVG enthält keine stickbaren Formen.")
    return Drawing(svg, page, nodes)


def width_mm(node: Any) -> float:
    """Strichbreite nach allen Transformationen."""
    return round(float(_element(node).stroke_width) / inkstitch.load().pixels_per_mm, 4)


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
    return Page(size, scale, (left * correction, top * correction))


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
            if clone.href is not None:
                _inherit_clip(clip, clone)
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


def _drop_root_transform(svg: Any) -> None:
    """Gibt ein ``transform`` der SVG selbst an ihren Inhalt weiter, denn Ink/Stitch übergeht es dort."""
    transform = inkstitch.load().inkex.Transform(svg.attrib.pop("transform", None))
    for child in svg.iterchildren("*"):
        if child.TAG not in _NOT_DRAWN and hasattr(child, "transform"):
            child.transform = transform @ child.transform


def _is_shape(node: Any, svg: Any) -> bool:
    """Ob die Form zu zeichnen ist. Was sich nie sticken lässt, wird gleich abgelehnt."""
    if node is svg or (node.TAG not in _SHAPES and node.TAG not in _REFUSED_TAGS):
        return False
    if _style(node, "visibility", "visible") != "visible":
        return False
    for part in [node, *node.iterancestors()]:
        if part.TAG in _NOT_DRAWN or _style(part, "display") == "none" or _number(_style(part, "opacity", "1")) == 0:
            return False
    if node.TAG == "foreignObject" and node.getparent().TAG == "switch":  # Beigabe von Illustrator, nie sichtbar
        return False
    if node.TAG in _REFUSED_TAGS:
        raise ValueError(f"{node.get('id') or node.TAG}: {_REFUSED_TAGS[node.TAG]}")
    return True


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
        if node.get(_INKSTITCH + "satin_column", "").lower() == "true":
            raise ValueError(
                f"{node.get('id')}: Fertige Satinspalten aus Ink/Stitch werden nicht unterstützt. "
                "Bitte eine Linie mit der gewünschten Breite zeichnen."
            )
        if node.tag.startswith(_INKSTITCH):
            node.getparent().remove(node)
            continue
        node.attrib.pop(_INKSCAPE + "path-effect", None)  # der fertige Umriss und die Beschneidung stehen in der SVG
        for name in list(node.attrib):
            if name.startswith(_INKSTITCH) and name not in _KEPT_SETTINGS:
                del node.attrib[name]


def _refuse_unsupported(node: Any) -> None:
    """Lehnt ab, was Ink/Stitch übergehen oder falsch darstellen würde."""
    problem = None
    if any(node.get(name) for name in _CONNECTOR):
        problem = "Verbinder und Ink/Stitch-Befehle werden nicht unterstützt. Bitte als normalen Pfad zeichnen."
    if any(_style(node, f"marker-{place}", "none") != "none" for place in ("start", "mid", "end")):
        problem = "Pfeilspitzen und Markierungen bitte als eigene Form zeichnen."
    for part in [node, *node.iterancestors()]:
        if _style(part, "mask", "none") != "none":
            problem = "Masken werden nicht unterstützt. Bitte die Form selbst zuschneiden."
        if _style(part, "filter", "none") != "none":
            problem = "Filter wie Schatten oder Unschärfe können nicht gestickt werden. Bitte entfernen."
        if _style(part, "transform", "none") != "none":
            problem = "Eine Transformation im Stil (CSS) wird nicht unterstützt. Bitte als normale SVG exportieren."
        if _has_strange_clip(part):
            problem = "Diese Art der Beschneidung wird nicht unterstützt. Bitte die Form selbst zuschneiden."
    dashes = re.split(r"[\s,]+", _style(node, "stroke-dasharray", "none"))
    if _has(node, "stroke") and any(_number(length) > 0 for length in dashes):
        problem = "Gestrichelte Linien werden nicht unterstützt. Bitte die Striche einzeln zeichnen."
    if problem:
        raise ValueError(f"{node.get('id')}: {problem}")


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
        raise ValueError(f"{node.get('id')}: Die Strichbreite „{stroke_width}“ ist nicht lesbar. Bitte neu zuweisen.")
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
    with_alpha = re.fullmatch(r"#(?:(\w{6})(\w{2})|(\w{3})(\w))", color)
    if with_alpha:  # inkex übergeht die Deckkraft in dieser Schreibweise
        if int(with_alpha[2] or with_alpha[4], 16) == 0:
            return "none"
        color = f"#{with_alpha[1] or with_alpha[3]}"

    inkex = inkstitch.load().inkex
    try:
        parsed = inkex.Color(color)
    except (inkex.ColorError, ValueError) as error:
        raise ValueError(f"{node.get('id')}: Die Farbe „{color}“ ist nicht lesbar. Bitte neu zuweisen.") from error
    return "none" if parsed.alpha == 0 else str(parsed.to_rgb())


def _swatch(node: Any, paint: str) -> str:
    """Inkscape speichert benannte Farben als Verlauf mit nur einer Farbe."""
    gradient = node.get_computed_style(paint)
    stops = getattr(gradient, "stops", [])
    if len(stops) != 1:
        raise ValueError(
            f"{node.get('id')}: Verläufe und Muster können nicht gestickt werden. Bitte eine Farbe wählen."
        )
    return _style(stops[0], "stop-color", "black")


def _is_drawn(node: Any, points: list[Ring]) -> bool:
    """Ob von der Form etwas zu sehen ist, auch nach dem Beschneiden."""
    if _has(node, "fill") and _has(node, "stroke"):
        raise ValueError(f"{node.get('id')}: Füllung und Kontur bitte in zwei Formen trennen.")
    lines = _lines(points)
    if lines.length == 0:
        return _has(node, "stroke") and _style(node, "stroke-linecap") == "round"  # ein Punkt
    visible = lines if _has(node, "stroke") else _filled_area(node, points, "fill-rule")[0]
    for part in [node, *node.iterancestors("{http://www.w3.org/2000/svg}g")]:
        if part.clip is None:
            continue
        if len(part.clip) == 0:
            return False
        visible = visible.intersection(inkstitch.load().clip_area(part))
    return (visible.length if _has(node, "stroke") else visible.area) > 1e-6  # nur berührt ist nicht sichtbar


def _split(node: Any, points: list[Ring], is_satin: Callable[[float], bool], taken: set[str]) -> list[Any]:
    """Teilt eine Satinlinie aus mehreren Stücken und macht aus Punkten gefüllte Kreise.

    Ink/Stitch hielte die Stücke für die Kanten einer Spalte. An einer Linie fast ohne Länge, wie
    Icons sie für Punkte benutzen, rechnet es minutenlang.
    """
    _refuse_distorted(node)
    satin = is_satin(width_mm(node))
    if satin:
        _refuse_clipped(node, points)
    pieces = node.get_path().break_apart()
    dots = [_is_dot(node, piece) for piece in pieces]
    if not any(dots) and (not satin or len(pieces) < 2):
        return [node]

    name = node.get("id")
    names = (
        [name] if len(pieces) == 1 else [_free_name(f"{name}-{number}", taken) for number in range(1, len(pieces) + 1)]
    )
    parts = _replace(node, [_circle(node, p) if dot else p for p, dot in zip(pieces, dots, strict=True)], names)
    for part, dot in zip(parts, dots, strict=True):
        if dot:
            part.style["fill"] = part.style["stroke"]
            part.style["stroke"] = "none"
    for part in parts[:-1]:
        for setting in _KEPT_SETTINGS:  # gilt erst nach dem letzten Stück
            part.attrib.pop(setting, None)
    return parts


def _refuse_clipped(node: Any, points: list[Ring]) -> None:
    """Ink/Stitch übergeht Beschneidungen bei Satin."""
    element = _element(node)
    if element.clip_shape is not None:
        line = _lines(points).buffer(element.stroke_width / 2, cap_style="flat")
        if not element.clip_shape.contains(line):
            raise ValueError(f"{node.get('id')}: Beschnittene Linien werden nicht unterstützt. Bitte die Linie kürzen.")


def _is_dot(node: Any, piece: Any) -> bool:
    """Ob das Stück kürzer als ein Pixel ist, also rund 0,26 mm."""
    box = piece.transform(inkstitch.load().node_transform(node)).bounding_box()
    if math.hypot(box.width, box.height) >= 1:
        return False
    if _style(node, "stroke-linecap") != "round":
        raise ValueError(f"{node.get('id')}: Diese Linie ist zu kurz zum Sticken. Bitte entfernen oder verlängern.")
    return True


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
        raise ValueError(
            f"{node.get('id')}: Die Breite dieser verzerrten Linie ist nicht eindeutig. "
            "Bitte neu zeichnen oder in Inkscape: Pfad → Kontur in Pfad umwandeln."
        )


def _fill_nonzero(node: Any, points: list[Ring]) -> Any:
    """Vereinigt sich überlappende Teile.

    Ink/Stitch macht aus jeder Überlappung ein Loch. In einer SVG gilt das nur bei der Füllregel
    ``evenodd``. Üblich ist ``nonzero``: Ein Loch entsteht nur, wo sich die Umläufe aufheben.
    """
    area, has_false_hole = _filled_area(node, points, "fill-rule")
    if not has_false_hole:
        return node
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
    """Ersetzt ``node`` durch Formen mit denselben Eigenschaften und anderem Umriss."""
    parts = []
    for path in paths:
        part = inkstitch.load().inkex.PathElement(attrib={k: v for k, v in node.attrib.items() if k != "id"})
        part.set("d", str(path))
        node.addprevious(part)
        parts.append(part)
    node.delete()
    for part, name in zip(parts, names, strict=True):  # erst jetzt ist der alte Name frei
        part.set("id", name)
    return parts


def _element(node: Any) -> Any:
    return inkstitch.load().elements.EmbroideryElement(node)


def _points(node: Any) -> list[Ring]:
    """Punkte je Teilpfad in Pixeln, Kurven so angenähert wie beim Sticken."""
    return [[(float(x), float(y)) for x, y in path] for path in _element(node).paths]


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
