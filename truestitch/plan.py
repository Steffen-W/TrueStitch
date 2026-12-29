"""Stichplan: jeder Einstich mit Objekt und Lage. Grundlage für Vorschau, Prüfung und Zwilling."""

import math
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from typing import Any, Literal

from truestitch.edits import Edit, Place
from truestitch.profiles import CompSource, StitchType

Command = Literal["stitch", "jump", "trim", "color_change", "stop"]
Layer = Literal["cover", "underlay", "travel", "lock"]  # travel: Verbindungsstich in einer Satinspalte


@dataclass(frozen=True, slots=True)
class Stitch:
    x_mm: float
    y_mm: float
    command: Command
    layer: Layer | None  # nur bei command == "stitch"
    object_id: str | None  # nur bei command == "stitch"


@dataclass(frozen=True, slots=True)
class Bounds:
    left: float
    top: float
    right: float
    bottom: float

    @property
    def size(self) -> tuple[float, float]:
        return self.right - self.left, self.bottom - self.top

    @property
    def center(self) -> tuple[float, float]:
        return (self.left + self.right) / 2, (self.top + self.bottom) / 2


def bounds(stitches: Iterable[Stitch]) -> Bounds:
    left = top = math.inf
    right = bottom = -math.inf
    for stitch in stitches:
        left, right = min(left, stitch.x_mm), max(right, stitch.x_mm)
        top, bottom = min(top, stitch.y_mm), max(bottom, stitch.y_mm)
    return Bounds(left, top, right, bottom)


@dataclass(frozen=True, slots=True)
class ColorBlock:
    color: str
    stitches: tuple[Stitch, ...]

    def stitch_count(self) -> int:
        return sum(stitch.command == "stitch" for stitch in self.stitches)


@dataclass(frozen=True, slots=True)
class StitchObject:
    id: str
    type: StitchType
    color: str
    target_width_mm: float | None  # bei Füllflächen unbekannt
    underlay: tuple[str, ...]
    pull_comp_mm_per_side: float
    pull_comp_source: CompSource
    deviation_mm: float  # erwartete Breite auf dem Stoff minus Nadelbreite
    end_margin_mm: float = 0.0  # so weit hören die Stiche vor dem gezeichneten Ende einer Satinspalte auf


class UnstitchableError(ValueError):
    """Eine einzelne Form lässt sich nicht sticken. Den Rest des Motivs soll das nicht aufhalten."""

    def __init__(self, problem: str, advice: str) -> None:
        super().__init__(f"{problem} {advice}")
        self.problem, self.advice = problem, advice


class TooLargeError(ValueError):
    """Das Motiv passt nicht in den größten Rahmen. Ohne Breite: Verkleinern hilft nicht sinnvoll."""

    def __init__(self, problem: str, fitting_width_mm: int | None) -> None:
        super().__init__(problem, fitting_width_mm)  # beides, sonst kommt der Fehler nicht aus dem Rechenprozess heraus
        self.problem, self.fitting_width_mm = problem, fitting_width_mm

    def __str__(self) -> str:
        if self.fitting_width_mm is None:
            return f"{self.problem} Bitte im Zeichenprogramm die Seite an die Zeichnung anpassen."
        return f"{self.problem} Bitte die Breite der Zeichenfläche auf {self.fitting_width_mm} mm verringern."


@dataclass(frozen=True, slots=True)
class Skipped:
    """Eine Form der Vorlage, die in der Stickerei fehlt."""

    problem: str
    advice: str
    place: Bounds | None  # None: unbekannt, zum Beispiel bei Text


@dataclass(frozen=True, slots=True)
class Page:
    """Zeichenfläche und der Versatz, der die Stiche auf ihren Ursprung oben links bringt."""

    size_mm: tuple[float, float]
    mm_per_unit: float
    offset_mm: tuple[float, float]
    origin: tuple[float, float]  # links und oben im viewBox


@dataclass(frozen=True, slots=True)
class Part:
    """Ein zusammenhängender Teil einer Form und wie er gestickt wird. Alles in Einheiten der SVG."""

    form: str
    at: Place | None  # ein Punkt darin. None: eine Linie, sie gilt immer als Ganzes
    kind: StitchType
    stitch: str | None  # von Hand festgelegt, None: automatisch
    angle_deg: float | None
    outline: str  # SVG-Pfad
    center: str  # Mittellinien
    columns: tuple[str, ...]  # Umrisse der Satinspalten
    corners: tuple[tuple[Place, Literal["joined", "split"]], ...]


@dataclass(frozen=True, slots=True)
class Plan:
    objects: tuple[StitchObject, ...]
    blocks: tuple[ColorBlock, ...]
    page_mm: tuple[float, float]  # Größe der Zeichenfläche, Ursprung oben links
    skipped: tuple[Skipped, ...] = ()
    parts: tuple[Part, ...] = ()
    units: tuple[float, float, float] = (0, 0, 1)  # links und oben im viewBox, mm je Einheit
    edits: tuple[Edit, ...] = ()  # Nacharbeit aus der SVG
    misfits: tuple[Skipped, ...] = ()  # was davon sich nicht umsetzen ließ

    def stitches(self) -> Iterator[Stitch]:
        """Alle Bewegungen in Stickreihenfolge, auch Sprünge."""
        return (stitch for block in self.blocks for stitch in block.stitches)

    def needle_points(self, object_id: str | None = None, layer: Layer | None = None) -> list[Stitch]:
        """Alle Einstiche in Stickreihenfolge, wahlweise nur ein Objekt oder eine Lage."""
        return [
            stitch
            for stitch in self.stitches()
            if stitch.command == "stitch"
            and (object_id is None or stitch.object_id == object_id)
            and (layer is None or stitch.layer == layer)
        ]

    def stitch_count(self) -> int:
        """Alle Einstiche."""
        return sum(block.stitch_count() for block in self.blocks)

    def size_mm(self) -> tuple[float, float]:
        """Größe des gestickten Motivs, ohne Sprünge."""
        return bounds(s for s in self.stitches() if s.command == "stitch").size

    def to_json(self) -> dict[str, Any]:
        """Stiche als Listen, damit die Datei klein bleibt. Reihenfolge siehe ``stitch_fields``."""
        return {
            "stitch_fields": ["x_mm", "y_mm", "command", "layer", "object_id"],
            "page_mm": self.page_mm,
            "units": self.units,
            "edits": [edit.model_dump(exclude_none=True) for edit in self.edits],
            "parts": [asdict(part) for part in self.parts],
            "objects": [asdict(obj) for obj in self.objects],
            "blocks": blocks_to_json(self.blocks),
        }


def blocks_to_json(blocks: tuple[ColorBlock, ...]) -> list[dict[str, Any]]:
    return [
        {
            "color": block.color,
            "stitches": [[round(s.x_mm, 4), round(s.y_mm, 4), s.command, s.layer, s.object_id] for s in block.stitches],
        }
        for block in blocks
    ]
