"""Liest die JSON-Profile und leitet daraus Werte für ein Stickobjekt ab."""

import json
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any, Literal

from truestitch import data_path

PROFILE_DIR = data_path("profile")

DEFAULT_MATERIAL = "tshirt_jersey"
DIGITIZING = "standard"

StitchType = Literal["running", "satin", "fill"]


def _read(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


@dataclass(frozen=True, slots=True)
class Profiles:
    material: dict[str, Any]
    digitizing: dict[str, Any]

    @classmethod
    def load(cls, material: str) -> "Profiles":
        path = _material_paths().get(material)
        if path is None:
            raise ValueError(f"Unbekannter Stoff: {material}. Vorhanden: {', '.join(_material_paths())}")
        return cls(_read(path), _read(PROFILE_DIR / "digitalisierung" / f"{DIGITIZING}.json"))

    def stitch_type(self, stroke_width_mm: float) -> StitchType:
        """Stichart einer Linie nach ihrer Sollbreite."""
        limits = self.digitizing["stitch_type_by_width_mm"]
        if stroke_width_mm < limits["running_below"]:
            return "running"
        return "satin" if stroke_width_mm <= limits["satin_up_to"] else "fill"

    def underlay(self, target_width_mm: float) -> list[str]:
        """Unterlage nach Sollbreite, also vor der Kompensation."""
        for rule in self.digitizing["underlay_by_target_width"]:
            if rule["below_mm"] is None or target_width_mm < rule["below_mm"]:
                return list(rule["layers"])
        raise ValueError("underlay_by_target_width braucht einen letzten Eintrag mit below_mm: null")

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


def materials() -> dict[str, str]:
    """Kennung und Anzeigename aller Stoffe."""
    return {name: _read(path)["label"] for name, path in _material_paths().items()}


def _material_paths() -> dict[str, Path]:
    return {path.stem: path for path in sorted((PROFILE_DIR / "material").glob("*.json"))}
