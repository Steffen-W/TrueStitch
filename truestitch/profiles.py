"""Liest die JSON-Profile und leitet daraus Werte für ein Stickobjekt ab."""

import json
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from truestitch import data_path

PROFILE_DIR = data_path("profile")

DEFAULT_MATERIAL = "tshirt_jersey"
DIGITIZING = "standard"

StitchType = Literal["running", "satin", "fill"]
CompSource = Literal["fallback", "calibration"]
FALLBACK: CompSource = "fallback"
CALIBRATION: CompSource = "calibration"

MIN_NEEDLE_WIDTH_MM = 0.5  # schmaler liegen die Einstiche fast aufeinander


def _read(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


@dataclass(frozen=True, slots=True)
class Width:
    """Gemessen an der Testplatte: wie viel breiter oder schmaler eine Spalte auf dem Stoff wird."""

    underlay: tuple[str, ...]
    column_to_grain_deg: int  # 0 oder 90
    needle_width_mm: float
    deviation_mm: float


@dataclass(frozen=True, slots=True)
class Compensation:
    mm_per_side: float
    source: CompSource
    deviation_mm: float  # erwartete Breite auf dem Stoff minus Nadelbreite


@dataclass(frozen=True, slots=True)
class Profiles:
    material: dict[str, Any]
    digitizing: dict[str, Any]
    widths: tuple[Width, ...] = ()
    fill_deviation_mm: float | None = None  # gemessen, sonst None
    extra_comp_mm: float = 0.0  # vom Nutzer, zusätzlich je Seite
    is_plain: bool = False  # ohne Kompensation, damit Testplatten zeigen, was der Stoff tut

    @classmethod
    def load(cls, material: str) -> "Profiles":
        path = _material_paths().get(material)
        if path is None:
            raise ValueError(f"Unbekannter Stoff: {material}. Vorhanden: {', '.join(_material_paths())}")
        return cls(_read(path), _read(PROFILE_DIR / "digitalisierung" / f"{DIGITIZING}.json"))

    def changed(self, material: dict[str, Any] | None = None, digitizing: dict[str, Any] | None = None) -> "Profiles":
        """Kopie, in der die genannten Einträge ersetzt sind."""
        return replace(self, material=self.material | (material or {}), digitizing=self.digitizing | (digitizing or {}))

    def without_underlay(self) -> "Profiles":
        nothing: list[dict[str, Any]] = [{"below_mm": None, "layers": []}]
        fill = self.digitizing["fill"] | {"underlay": False}
        changed = self.changed(digitizing={"underlay_by_target_width": nothing, "fill": fill})
        return replace(changed, fill_deviation_mm=None)  # gemessen wurde mit Unterlage, bei Satin ebenso

    def stitch_type(self, stroke_width_mm: float) -> StitchType:
        """Stichart einer Linie nach ihrer Sollbreite."""
        limits = self.digitizing["stitch_type_by_width_mm"]
        if stroke_width_mm < limits["running_below"]:
            return "running"
        return "satin" if stroke_width_mm <= limits["satin_up_to"] else "fill"

    def narrow_areas(self) -> tuple[float, float, float] | None:
        """Schmale Flächen werden Satin: kleinste und größte Breite, höchster Anteil, der danebenliegen darf.

        Darunter wird es Laufstich. Die Grenze liegt tiefer als bei Linien, denn einzeln wirkte er dort zu dünn.
        """
        limits, rule = self.digitizing["stitch_type_by_width_mm"], self.digitizing["narrow_area"]
        if not rule["as_satin"]:
            return None
        return rule["satin_from_share"] * limits["running_below"], limits["satin_up_to"], rule["error_max"]

    def underlay(self, target_width_mm: float) -> list[str]:
        """Unterlage nach Sollbreite, also vor der Kompensation."""
        for rule in self.digitizing["underlay_by_target_width"]:
            if rule["below_mm"] is None or target_width_mm < rule["below_mm"]:
                return list(rule["layers"])
        raise ValueError("underlay_by_target_width braucht einen letzten Eintrag mit below_mm: null")

    def fill_compensation(self) -> Compensation:
        """Flächen werden nie schmaler gestickt als gezeichnet, das kann Ink/Stitch nicht."""
        deviation, source = self.fill_deviation_mm, CALIBRATION
        if deviation is None:
            deviation, source = -2 * self.material["fallback_pull_comp"][-1]["mm_per_side"], FALLBACK
        comp = 0 if self.is_plain else max(0, self.extra_comp_mm - deviation / 2)
        return Compensation(round(comp, 4), source, round(deviation, 4))

    def satin_compensation(self, target_width_mm: float, column_to_grain_deg: float) -> Compensation:
        """Gemessen, falls alle Keile dieser Unterlage abgelesen wurden, sonst geschätzt.

        Gesucht ist die Nadelbreite, die auf dem Stoff die Sollbreite ergibt. Außerhalb der
        gemessenen Breiten gilt die Abweichung am Rand.
        """
        points = sorted({0.0, *(width.needle_width_mm for width in self.widths), 2 * target_width_mm + 10})
        deviations = self._deviations(tuple(self.underlay(target_width_mm)), column_to_grain_deg, points)
        source = FALLBACK if deviations is None else CALIBRATION
        if deviations is None:
            deviations = np.full(len(points), -2 * self.fallback_pull_comp(target_width_mm))
        needle_width = target_width_mm
        if not self.is_plain:
            needle_width = float(np.interp(target_width_mm, points + deviations, points)) + 2 * self.extra_comp_mm
            needle_width = max(needle_width, MIN_NEEDLE_WIDTH_MM)
        return Compensation(
            round((needle_width - target_width_mm) / 2, 4),
            source,
            round(float(np.interp(needle_width, points, deviations)), 4),
        )

    def _deviations(
        self, underlay: tuple[str, ...], column_to_grain_deg: float, needle_widths: list[float]
    ) -> NDArray[np.float64] | None:
        directions = []
        for direction in (0, 90):
            own = [w for w in self.widths if w.underlay == underlay and w.column_to_grain_deg == direction]
            if len(own) < 2:  # aus nur einer Breite lässt sich nicht auf andere schließen
                return None
            own.sort(key=lambda width: width.needle_width_mm)
            directions.append(np.interp(needle_widths, [w.needle_width_mm for w in own], [w.deviation_mm for w in own]))
        share = column_to_grain_deg / 90
        return np.asarray((1 - share) * directions[0] + share * directions[1])

    def fallback_pull_comp(self, target_width_mm: float) -> float:
        """Startwert der Zugkompensation je Seite, zwischen den Punkten linear."""
        points = [(p["target_width_mm"], p["mm_per_side"]) for p in self.material["fallback_pull_comp"]]
        if target_width_mm <= points[0][0]:
            return float(points[0][1])
        for (x0, y0), (x1, y1) in pairwise(points):
            if target_width_mm <= x1:
                return float(y0 + (target_width_mm - x0) / (x1 - x0) * (y1 - y0))
        return float(points[-1][1])


def machine() -> dict[str, Any]:
    return _read(PROFILE_DIR / "maschine" / "brother_nv880e.json")


def rules() -> dict[str, Any]:
    """Grenzwerte für die Hinweise vor dem Sticken."""
    return _read(PROFILE_DIR / "digitalisierung" / "pruefregeln.json")


def materials() -> dict[str, str]:
    """Kennung und Anzeigename aller Stoffe."""
    return {name: _read(path)["label"] for name, path in _material_paths().items()}


def _material_paths() -> dict[str, Path]:
    return {path.stem: path for path in sorted((PROFILE_DIR / "material").glob("*.json"))}
