"""Stichplan: jeder Einstich mit Objekt und Lage. Grundlage für Vorschau, Prüfung und Zwilling."""

import math
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from typing import Any, Literal

from truestitch.profiles import StitchType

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


@dataclass(frozen=True, slots=True)
class StitchObject:
    id: str
    type: StitchType
    color: str
    target_width_mm: float | None  # bei Füllflächen unbekannt
    underlay: tuple[str, ...]
    pull_comp_mm_per_side: float
    pull_comp_source: Literal["fallback", "calibration", "manual"]


@dataclass(frozen=True, slots=True)
class Plan:
    objects: tuple[StitchObject, ...]
    blocks: tuple[ColorBlock, ...]
    page_mm: tuple[float, float]  # Größe der Zeichenfläche, Ursprung oben links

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

    def size_mm(self) -> tuple[float, float]:
        """Größe des gestickten Motivs, ohne Sprünge."""
        return bounds(s for s in self.stitches() if s.command == "stitch").size

    def to_json(self) -> dict[str, Any]:
        """Stiche als Listen, damit die Datei klein bleibt. Reihenfolge siehe ``stitch_fields``."""
        return {
            "stitch_fields": ["x_mm", "y_mm", "command", "layer", "object_id"],
            "page_mm": self.page_mm,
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
