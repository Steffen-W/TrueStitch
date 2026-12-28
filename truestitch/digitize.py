"""SVG -> Stichplan und PES, beides aus demselben Durchlauf von Ink/Stitch."""

import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from truestitch import inkstitch
from truestitch.check import compare
from truestitch.drawing import Page, load
from truestitch.drawing import width_mm as stroke_width_mm
from truestitch.plan import ColorBlock, Command, Layer, Plan, Stitch, StitchObject, bounds
from truestitch.profiles import Profiles, StitchType, machine

Report = Callable[[str, int, int], None]  # Arbeitsschritt, erledigte und alle Formen

MAX_COLORS = 64  # so viele Garne hat die Palette einer PES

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
            with _explained("Die PES lässt sich nicht schreiben."):
                inkstitch.load().output.write_embroidery_file(str(draft), self.raw_plan, self.svg, {})
            problems = compare(self.plan, draft)
            if problems:
                raise ValueError("Die PES entspricht nicht dem Stichplan: " + "; ".join(problems))
            draft.replace(path)


def digitize(
    svg_path: Path, profiles: Profiles, width_mm: float | None = None, report: Report = lambda *_: None
) -> Result:
    """Erzeugt die Stiche. ``width_mm`` ist die Breite der Zeichenfläche, sonst gilt die der SVG."""
    engine = inkstitch.load()
    drawing = load(svg_path, width_mm, lambda width: profiles.stitch_type(width) == "satin")
    _check_size(*drawing.size_mm())  # vorab, denn große Flächen zu berechnen dauert lange

    metadata = engine.metadata.InkStitchMetadata(drawing.svg)
    metadata["inkstitch_svg_version"] = inkstitch.SVG_VERSION
    metadata["min_satin_stroke_width_mm"] = 0  # die Stichart legen wir selbst fest

    objects = tuple(_prepare(node, profiles) for node in drawing.nodes)
    colors = len({obj.color for obj in objects})
    if colors > MAX_COLORS:
        raise ValueError(
            f"Das Motiv hat {colors} Farben, eine PES kennt nur {MAX_COLORS}. Bitte Farben zusammenfassen."
        )

    # Erst nach dem Setzen der Attribute neu lesen, denn sie bestimmen die Stichart.
    elements = engine.elements.nodes_to_elements(drawing.nodes)
    raw_plan = _stitch(elements, metadata, report)
    _drop_idle_stops(raw_plan)
    satins = {obj.id for obj in objects if obj.type == "satin"}
    plan = Plan(objects, _convert(raw_plan, satins, drawing.page), drawing.page.size_mm)
    _check_size(*bounds(plan.stitches()).size)  # auch Sprünge müssen in den Rahmen passen
    return Result(plan, drawing.svg, raw_plan)


@contextmanager
def _explained(message: str) -> Iterator[None]:
    """Ink/Stitch meldet Fehler an Inkscape oder beendet das Programm. Hier wird daraus eine normale Meldung."""
    try:
        yield
    except (inkstitch.load().error, SystemExit) as error:
        raise ValueError(message) from error


def _check_size(width_mm: float, height_mm: float) -> None:
    long, short = machine()["max_pattern_mm"]
    if max(width_mm, height_mm) > long or min(width_mm, height_mm) > short:
        raise ValueError(
            f"Das Motiv ist {width_mm:.1f} × {height_mm:.1f} mm groß, die Maschine schafft höchstens "
            f"{long} × {short} mm. Bitte eine kleinere Breite eintragen."
        )


def _prepare(node: Any, profiles: Profiles) -> StitchObject:
    """Legt Stichart, Unterlage und Kompensation fest und schreibt sie als Attribute an die Form."""
    engine = inkstitch.load()
    element = engine.elements.EmbroideryElement(node)
    digitizing = profiles.digitizing
    attributes: dict[str, object] = {"min_jump_stitch_length_mm": digitizing["min_jump_stitch_length_mm"]}
    underlay: list[str] = []
    pull_comp = 0.0
    kind: StitchType

    if element.stroke_color is None:
        kind, width, color = "fill", None, element.fill_color
        pull_comp = profiles.material["fallback_pull_comp"][-1]["mm_per_side"]
        underlay = ["fill"]
        attributes |= {
            "row_spacing_mm": profiles.material["fill_spacing_mm"],
            "max_stitch_length_mm": digitizing["fill"]["max_stitch_length_mm"],
            "pull_compensation_mm": pull_comp,
            "fill_underlay": True,
        }
    else:
        color = element.stroke_color
        width = stroke_width_mm(node)
        kind = profiles.stitch_type(width)
        if kind == "fill":
            raise ValueError(
                f"{node.get_id()}: Linie mit {width:g} mm ist zu breit für Satin. "
                "Bitte als Fläche anlegen oder eine kleinere Breite eintragen."
            )
        if kind == "running":
            attributes |= {
                "stroke_method": "running_stitch",
                "running_stitch_length_mm": digitizing["running"]["stitch_length_mm"],
            }
        else:
            pull_comp = round(profiles.fallback_pull_comp(width), 4)
            underlay = profiles.underlay(width)
            options = digitizing["underlay"]
            attributes |= {
                "satin_column": True,
                "zigzag_spacing_mm": digitizing["satin"]["zigzag_spacing_mm"],
                "pull_compensation_mm": pull_comp,
                "contour_underlay_inset_mm": options["contour_inset_mm"],
                "zigzag_underlay_spacing_mm": options["zigzag_spacing_mm"],
                "zigzag_underlay_max_stitch_length_mm": options["zigzag_max_stitch_length_mm"],
            }
            attributes |= {f"{layer}_underlay": layer in underlay for layer in _UNDERLAY_LAYERS}

    for name, value in attributes.items():
        text = str(value).lower() if isinstance(value, bool) else str(value)
        node.set(engine.inkex.addNS(name, "inkstitch"), text)

    return StitchObject(
        node.get_id(), kind, _hex(engine.thread_color(color)), width, tuple(underlay), pull_comp, "fallback"
    )


def _stitch(elements: list[Any], metadata: Any, report: Report) -> Any:
    """Wie ``elements_to_stitch_groups`` in Ink/Stitch, markiert aber jeden Stich mit seinem Objekt."""
    groups: list[Any] = []
    for done, (element, following) in enumerate(zip(elements, [*elements[1:], None], strict=True)):
        report("stitches", done, len(elements))
        name = element.node.get_id()
        message = f"{name}: Diese Form ist zu klein oder zu eng zum Sticken. Bitte entfernen oder die Breite erhöhen."
        with _explained(message):
            new = element.embroider(groups[-1] if groups else None, following)
        if not any(group.stitches for group in new):
            raise ValueError(message)
        for group in new:
            group.add_tag(_OBJECT_TAG + name)
        groups.extend(new)
    return inkstitch.load().stitch_plan.stitch_groups_to_stitch_plan(
        groups, collapse_len=metadata["collapse_len_mm"], min_stitch_len=metadata["min_stitch_len_mm"]
    )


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
