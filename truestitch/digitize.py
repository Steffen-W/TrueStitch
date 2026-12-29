"""SVG -> Stichplan und PES, beides aus demselben Durchlauf von Ink/Stitch."""

import math
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from types import MappingProxyType
from typing import Any

from shapely import Polygon
from shapely.errors import ShapelyError

from truestitch import columns, inkstitch
from truestitch.check import compare
from truestitch.columns import Column
from truestitch.drawing import Drawing, Extent, Page, column_to_grain_deg, load
from truestitch.drawing import width_mm as stroke_width_mm
from truestitch.plan import (
    Bounds,
    ColorBlock,
    Command,
    Layer,
    Plan,
    Stitch,
    StitchObject,
    TooLargeError,
    UnstitchableError,
    bounds,
)
from truestitch.profiles import Compensation, Profiles, StitchType, machine, rules

Report = Callable[[str, int, int], None]  # Arbeitsschritt, erledigte und alle Formen

MAX_COLORS = 64  # so viele Garne hat die Palette einer PES

# Gemessen an fertigen Stichen: So weit legt Ink/Stitch 3.3.0 bei Flächen einen Rand um jede Reihe, sobald
# eine Kompensation gesetzt ist, in Teilen des Reihenabstands (adjust_shape_for_pull_compensation).
_FILL_BORDER = 0.4
_LARGEST_COMP_MM = 2  # so viel wächst ein Motiv höchstens durch die Zugabe, beide Seiten zusammen
_LEAST_MM = 0.001  # schaltet den Rand ein, ohne selbst etwas beizutragen

_OBJECT_TAG = "truestitch:"
_UNDERLAY_TAGS = {"satin_column_underlay", "fill_underlay"}
_SATIN_COVER_TAGS = {"satin_column_edge", "satin_split_stitch"}
_UNDERLAY_LAYERS = ("center_walk", "contour", "zigzag")


@dataclass(frozen=True, slots=True)
class Result:
    plan: Plan
    svg: Any  # SVG mit Ink/Stitch-Attributen
    raw_plan: Any  # Stichplan von Ink/Stitch, nur zum Schreiben

    def write(self, path: Path) -> None:
        """Schreibt die PES und liest sie zur Kontrolle zurück.

        Erst eine geprüfte Datei ersetzt eine vorhandene, sonst ginge die alte bei einem Fehler verloren.
        """
        with tempfile.TemporaryDirectory(prefix=".truestitch-", dir=path.parent) as folder:
            draft = Path(folder) / path.name
            engine = inkstitch.load()
            try:
                engine.output.write_embroidery_file(str(draft), self.raw_plan, self.svg, {})
            except (engine.error, SystemExit) as error:  # so meldet Ink/Stitch Fehler an Inkscape
                raise ValueError("Die PES lässt sich nicht schreiben.") from error
            problems = compare(self.plan, draft)
            if problems:
                raise ValueError("Die PES entspricht nicht dem Stichplan: " + "; ".join(problems))
            draft.replace(path)


def digitize(
    svg_path: Path,
    profiles: Profiles,
    width_mm: float | None = None,
    report: Report = lambda *_: None,
    variants: Mapping[str, Profiles] = MappingProxyType({}),
) -> Result:
    """Erzeugt die Stiche. ``width_mm`` ist die Breite der Zeichenfläche, sonst gilt die der SVG.

    Formen, die sich nicht sticken lassen, fehlen und stehen in ``Plan.skipped``.
    ``variants`` gibt einzelnen Formen andere Profile, wie es die Testplatten brauchen.
    """
    engine = inkstitch.load()
    limits = profiles.narrow_areas()
    largest_mm = machine()["max_pattern_mm"]

    def find_columns(area: Polygon) -> list[Column] | None:
        if limits is None or variants:  # auf den Testplatten liegt die Stichart fest
            return None
        width, height = Bounds(*area.bounds).size
        ends = limits[1]  # höchstens um so viel wird eine Spalte an runden Enden kürzer als ihre Form
        if _is_too_large((width - ends, height - ends), largest_mm):  # die Suche bräuchte sehr viel Zeit und Speicher
            return None
        try:
            return columns.find(area, *limits)
        except (ArithmeticError, LookupError, ValueError, ShapelyError):  # ausgefallene Form, als Fläche geht sie
            return None

    drawing = load(svg_path, width_mm, lambda width: profiles.stitch_type(width) == "satin", find_columns)

    metadata = engine.metadata.InkStitchMetadata(drawing.svg)
    metadata["inkstitch_svg_version"] = inkstitch.SVG_VERSION
    metadata["min_satin_stroke_width_mm"] = 0  # die Stichart legen wir selbst fest

    extents = drawing.extents()
    prepared: list[tuple[Any, StitchObject]] = []
    for node in drawing.nodes:
        try:
            obj = _prepare(node, variants.get(node.get_id(), profiles))
        except UnstitchableError as error:
            drawing.skip(node, error, prepared[-1][0] if prepared else None)
            continue
        margin = columns.END_MARGIN_MM if obj.id in drawing.columns else 0.0
        prepared.append((node, replace(obj, end_margin_mm=margin)))
    if prepared:  # sonst ist alles zu breit, und für den Rat zum Verkleinern zählen alle Formen
        drawing.nodes[:] = [node for node, _ in prepared]
    check_size = partial(_check_size, drawing, extents, profiles, largest_mm)
    check_size(_size(drawing.extents()))  # vorab, denn große Flächen dauern lange
    drawing.require(prepared)
    objects = [obj for _, obj in prepared]
    colors = len({obj.color for obj in objects})
    if colors > MAX_COLORS:
        raise ValueError(
            f"Das Motiv hat {colors} Farben, eine PES kennt nur {MAX_COLORS}. Bitte Farben zusammenfassen."
        )

    # Erst nach dem Setzen der Attribute neu lesen, denn sie bestimmen die Stichart.
    elements = engine.elements.nodes_to_elements([node for node, _ in prepared])
    raw_plan, stitched = _stitch(elements, metadata, drawing, report)
    if variants and drawing.skipped:
        raise ValueError(f"Die Testplatte ist nicht vollständig. {drawing.skipped[0].problem}")
    _drop_idle_stops(raw_plan)
    satins = {obj.id for obj in objects if obj.type == "satin"}
    plan = Plan(
        tuple(obj for obj in objects if obj.id in stitched),
        _convert(raw_plan, satins, drawing.page),
        drawing.page.size_mm,
        tuple(drawing.skipped),
    )
    check_size(bounds(plan.stitches()).size)  # auch Sprünge müssen in den Rahmen passen
    return Result(plan, drawing.svg, raw_plan)


def _is_too_large(size_mm: tuple[float, float], largest_mm: list[float]) -> bool:
    return any(side > limit for side, limit in zip(sorted(size_mm, reverse=True), largest_mm, strict=True))


def _size(extents: list[Extent]) -> tuple[float, float]:
    """Größe samt der breitesten Linie."""
    if not extents:
        return 0, 0
    places = [extent.place for extent in extents]
    line_mm = max(extent.line_mm for extent in extents)
    return (
        max(place.right for place in places) - min(place.left for place in places) + line_mm,
        max(place.bottom for place in places) - min(place.top for place in places) + line_mm,
    )


def _check_size(
    drawing: Drawing, extents: list[Extent], profiles: Profiles, largest_mm: list[float], size_mm: tuple[float, float]
) -> None:
    """``extents``: alle Formen, auch die für Satin zu breiten Linien, denn kleiner lassen sie sich sticken."""
    if not _is_too_large(size_mm, largest_mm):
        return
    outside = " Einige Formen liegen ganz außerhalb der Zeichenfläche." if drawing.has_strays() else ""
    raise TooLargeError(
        f"Das Motiv ist {size_mm[0]:.0f} × {size_mm[1]:.0f} mm groß, die Maschine schafft höchstens "
        f"{largest_mm[0]} × {largest_mm[1]} mm.{outside}",
        _fitting_width(drawing.page.size_mm[0], extents, profiles, largest_mm, size_mm),
    )


def _fitting_width(
    page_mm: float, extents: list[Extent], profiles: Profiles, largest_mm: list[float], size_mm: tuple[float, float]
) -> int | None:
    """Breite der Zeichenfläche, bei der das Motiv passt.

    Kleiner werden auch Linien schmal genug für Satin, die vorher fehlten. Deshalb wird jede Breite noch einmal
    geprüft, bis nichts mehr dazukommt.
    """
    reserve = 2 * (rules()["warning"]["hoop_margin_min_mm"] or 0) + _LARGEST_COMP_MM

    def fitting(size: tuple[float, float]) -> int:
        sides = sorted(size, reverse=True)
        return math.floor(
            page_mm * min((limit - reserve) / side for side, limit in zip(sides, largest_mm, strict=True) if side)
        )

    def stitchable(scale: float) -> list[Extent]:
        return [extent for extent in extents if profiles.stitch_type(extent.line_mm * scale) != "fill"]

    width = fitting(size_mm) if stitchable(1) else math.floor(page_mm)
    while width:
        if stitched := stitchable(width / page_mm):
            smaller = fitting(_size(stitched))
        else:
            widest = profiles.digitizing["stitch_type_by_width_mm"]["satin_up_to"]
            smaller = math.floor(page_mm * widest / min(extent.line_mm for extent in extents))
        if smaller >= width:
            break
        width = smaller
    return width or None  # unter 1 mm ist die Seite winzig gegen die Zeichnung


def _prepare(node: Any, profiles: Profiles) -> StitchObject:
    """Legt Stichart, Unterlage und Kompensation fest und schreibt sie als Attribute an die Form."""
    engine = inkstitch.load()
    element = engine.elements.EmbroideryElement(node)
    digitizing = profiles.digitizing
    attributes: dict[str, object] = {"min_jump_stitch_length_mm": digitizing["min_jump_stitch_length_mm"]}
    underlay: list[str] = []
    comp = Compensation(0, "fallback", 0)
    kind: StitchType

    if element.stroke_color is None:
        kind, width, color = "fill", None, element.fill_color
        row_spacing = profiles.material["fill_spacing_mm"]
        comp = _achievable(profiles.fill_compensation(), row_spacing)
        underlay = ["fill"] if digitizing["fill"]["underlay"] else []
        attributes |= {
            "row_spacing_mm": row_spacing,
            "angle": digitizing["fill"]["angle_deg"],
            "max_stitch_length_mm": digitizing["fill"]["max_stitch_length_mm"],
            "pull_compensation_mm": max(
                comp.mm_per_side - _FILL_BORDER * row_spacing, _LEAST_MM if comp.mm_per_side else 0
            ),
            "fill_underlay": bool(underlay),
        }
    else:
        color = element.stroke_color
        width = stroke_width_mm(node)
        kind = profiles.stitch_type(width)
        if kind == "fill":
            raise UnstitchableError(
                "Eine Linie ist zu breit für Satin.",
                "Bitte als Fläche anlegen oder eine kleinere Breite eintragen.",
            )
        if kind == "running":
            attributes |= {
                "stroke_method": "running_stitch",
                "running_stitch_length_mm": digitizing["running"]["stitch_length_mm"],
            }
        else:
            # Nur Messwerte hängen von der Richtung ab.
            comp = profiles.satin_compensation(width, column_to_grain_deg(node) if profiles.widths else 0)
            underlay = profiles.underlay(width)
            options = digitizing["underlay"]
            attributes |= {
                "satin_column": True,
                "zigzag_spacing_mm": digitizing["satin"]["zigzag_spacing_mm"],
                "short_stitch_distance_mm": digitizing["satin"]["short_stitch_distance_mm"],
                "short_stitch_inset": " ".join(map(str, digitizing["satin"]["short_stitch_inset_percent"])),
                "start_at_nearest_point": digitizing["satin"]["ends_at_nearest_point"],
                "end_at_nearest_point": digitizing["satin"]["ends_at_nearest_point"],
                "pull_compensation_mm": comp.mm_per_side,
                "contour_underlay_inset_mm": options["contour_inset_mm"],
                "zigzag_underlay_spacing_mm": options["zigzag_spacing_mm"],
                "zigzag_underlay_max_stitch_length_mm": options["zigzag_max_stitch_length_mm"],
            }
            attributes |= {f"{layer}_underlay": layer in underlay for layer in _UNDERLAY_LAYERS}

    for name, value in attributes.items():
        text = str(value).lower() if isinstance(value, bool) else str(value)
        node.set(engine.inkex.addNS(name, "inkstitch"), text)

    return StitchObject(
        node.get_id(),
        kind,
        _hex(engine.thread_color(color)),
        width,
        tuple(underlay),
        comp.mm_per_side,
        comp.source,
        comp.deviation_mm,
    )


def _achievable(comp: Compensation, row_spacing_mm: float) -> Compensation:
    """Ink/Stitch 3.3.0 verbreitert Flächen immer um mindestens den Rand oder gar nicht. Hier gilt, was näher liegt."""
    border = _FILL_BORDER * row_spacing_mm
    if comp.mm_per_side >= border:
        return comp
    return replace(comp, mm_per_side=round(border, 4) if comp.mm_per_side > border / 2 else 0)


def _stitch(elements: list[Any], metadata: Any, drawing: Drawing, report: Report) -> tuple[Any, set[str]]:
    """Wie ``elements_to_stitch_groups`` in Ink/Stitch, markiert aber jeden Stich mit seinem Objekt.

    Dazu die IDs der gestickten Formen. Woran Ink/Stitch scheitert, wird ausgelassen.
    """
    groups: list[Any] = []
    stitched = set()
    for done, (element, following) in enumerate(zip(elements, [*elements[1:], None], strict=True)):
        report("stitches", done, len(elements))
        name = element.node.get_id()
        try:
            new = element.embroider(groups[-1] if groups else None, following)
        except (inkstitch.load().error, SystemExit):  # so meldet Ink/Stitch Fehler an Inkscape
            new = []
        if not any(group.stitches for group in new):
            problem = UnstitchableError(
                "Eine Form ist zu klein oder zu eng zum Sticken.", "Bitte entfernen oder die Breite erhöhen."
            )
            drawing.skip(element.node, problem)
            if groups:  # Schnitt und Halt der ausgelassenen Form
                groups[-1].trim_after |= element.trim_after
                groups[-1].stop_after |= element.stop_after
            continue
        stitched.add(name)
        for group in new:
            group.add_tag(_OBJECT_TAG + name)
        groups.extend(new)
    drawing.require(groups)
    plan = inkstitch.load().stitch_plan.stitch_groups_to_stitch_plan(
        groups, collapse_len=metadata["collapse_len_mm"], min_stitch_len=metadata["min_stitch_len_mm"]
    )
    return plan, stitched


def _drop_idle_stops(raw_plan: Any) -> None:
    """Entfernt Halte direkt vor einem Farbwechsel und am Ende, denn dort hält die Maschine ohnehin.

    PES schreibt einen Halt als Farbwechsel. Zwei hintereinander wären nicht mehr zu unterscheiden.
    """
    for block in raw_plan:
        end = len(block) - 1 if len(block) and block[-1].color_change else len(block)
        while end and block[end - 1].stop:
            end -= 1
            del block[end]


def _convert(raw_plan: Any, satins: set[str], page: Page) -> tuple[ColorBlock, ...]:
    return tuple(ColorBlock(_hex(block.color), _convert_block(list(block), satins, page)) for block in raw_plan)


def _convert_block(raw: list[Any], satins: set[str], page: Page) -> tuple[Stitch, ...]:
    pixels_per_mm = inkstitch.load().pixels_per_mm
    owners = _owners(raw)
    result = []
    for stitch, owner in zip(raw, owners, strict=True):
        command = _command(stitch)
        is_stitch = command == "stitch"
        result.append(
            Stitch(
                stitch.x / pixels_per_mm + page.offset_mm[0],
                stitch.y / pixels_per_mm + page.offset_mm[1],
                command,
                _layer(stitch, owner in satins) if is_stitch else None,
                owner if is_stitch else None,
            )
        )
    return tuple(result)


def _command(stitch: Any) -> Command:
    if stitch.jump:
        return "jump"
    if stitch.trim:
        return "trim"
    if stitch.color_change:
        return "color_change"
    return "stop" if stitch.stop else "stitch"


def _layer(stitch: Any, is_satin: bool) -> Layer:
    if "lock_stitch" in stitch.tags:
        return "lock"
    if _UNDERLAY_TAGS & stitch.tags:
        return "underlay"
    return "travel" if is_satin and not _SATIN_COVER_TAGS & stitch.tags else "cover"


def _owners(raw: list[Any]) -> list[str | None]:
    """Objekt je Stich. Vernähstiche kennen ihres nicht.

    Nach einem Sprung gehören sie zum folgenden Objekt, sonst zum vorherigen.
    """
    owners = [_tagged_object(stitch) for stitch in raw]
    following: str | None = None
    for i in reversed(range(len(raw))):
        if owners[i] is not None:
            following = owners[i]
        elif raw[i].jump:
            owners[i] = following
    current: str | None = None
    for i, owner in enumerate(owners):
        current = owners[i] = owner or current
    return owners


def _tagged_object(stitch: Any) -> str | None:
    return next((tag.removeprefix(_OBJECT_TAG) for tag in stitch.tags if tag.startswith(_OBJECT_TAG)), None)


def _hex(color: Any) -> str:
    red, green, blue = color.rgb
    return f"#{red:02x}{green:02x}{blue:02x}"
