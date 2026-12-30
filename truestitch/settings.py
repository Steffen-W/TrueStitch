"""Feineinstellungen aus Oberfläche und Kommandozeile. Ohne Eingabe gelten die Werte des Stoffs."""

from dataclasses import replace
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from truestitch.profiles import Profiles

# Abstand der Reihen im Vergleich zum Wert des Stoffs
_COVERAGE = {"light": 1.2, "normal": 1.0, "dense": 0.8}


def _range(low: float, high: float, meaning: str) -> Any:
    return Field(ge=low, le=high, allow_inf_nan=False, description=meaning)


class Settings(BaseModel):
    """Die Grenzen sind weit gefasst: Sie halten nur Tippfehler und unstickbare Werte fern."""

    model_config = ConfigDict(extra="forbid")

    coverage: Annotated[
        Literal["light", "normal", "dense"],
        Field(description="Deckung der Flächen. dense für starken Kontrast, fill_spacing_mm hat Vorrang"),
    ] = "normal"
    satin_spacing_mm: Annotated[float, _range(0.2, 1.0, "Satin, Abstand der Stiche (kleiner = dichter)")] | None = None
    fill_spacing_mm: Annotated[float, _range(0.15, 1.5, "Flächen, Abstand der Reihen (kleiner = dichter)")] | None = (
        None
    )
    extra_comp_mm: Annotated[float, _range(-0.3, 0.5, "alles breiter oder schmaler, je Seite")] | None = None
    fill_angle_deg: Annotated[float, _range(-90, 90, "Flächen, Richtung der Reihen (0 = waagerecht)")] | None = None
    fill_stitch_mm: Annotated[float, _range(1, 7, "Flächen, Stichlänge")] | None = None
    running_stitch_mm: Annotated[float, _range(1, 5, "dünne Linien, Stichlänge")] | None = None
    satin_from_mm: Annotated[float, _range(0.5, 3, "Satin ab dieser Strichbreite, darunter Laufstich")] | None = None
    satin_up_to_mm: Annotated[float, _range(3, 9, "Satin bis zu dieser Strichbreite")] | None = None
    narrow_as_satin: Annotated[bool, Field(description="schmale Flächen wie Buchstaben als Satin")] = True
    underlay: Annotated[bool, Field(description="Unterlage sticken")] = True

    @classmethod
    def of(cls, profiles: Profiles) -> "Settings":
        """Die Werte, die gerade gelten."""
        digitizing = profiles.digitizing
        limits = digitizing["stitch_type_by_width_mm"]
        return cls(
            satin_spacing_mm=digitizing["satin"]["zigzag_spacing_mm"],
            fill_spacing_mm=profiles.material["fill_spacing_mm"],
            extra_comp_mm=profiles.extra_comp_mm,
            fill_angle_deg=digitizing["fill"]["angle_deg"],
            fill_stitch_mm=digitizing["fill"]["max_stitch_length_mm"],
            running_stitch_mm=digitizing["running"]["stitch_length_mm"],
            satin_from_mm=limits["running_below"],
            satin_up_to_mm=limits["satin_up_to"],
            narrow_as_satin=digitizing["narrow_area"]["as_satin"],
            underlay=digitizing["fill"]["underlay"],
        )

    def apply(self, profiles: Profiles) -> Profiles:
        """Ersetzt nur, was eingegeben wurde."""
        digitizing = {name: dict(profiles.digitizing[name]) for name in ("satin", "fill", "running", "narrow_area")}
        limits = dict(profiles.digitizing["stitch_type_by_width_mm"])
        for section, name, value in (
            (digitizing["satin"], "zigzag_spacing_mm", self.satin_spacing_mm),
            (digitizing["fill"], "angle_deg", self.fill_angle_deg),
            (digitizing["fill"], "max_stitch_length_mm", self.fill_stitch_mm),
            (digitizing["running"], "stitch_length_mm", self.running_stitch_mm),
            (limits, "running_below", self.satin_from_mm),
            (limits, "satin_up_to", self.satin_up_to_mm),
        ):
            if value is not None:
                section[name] = value
        digitizing["narrow_area"]["as_satin"] &= self.narrow_as_satin
        row_spacing = self.fill_spacing_mm or round(profiles.material["fill_spacing_mm"] * _COVERAGE[self.coverage], 3)
        result = profiles.changed(
            {"fill_spacing_mm": row_spacing},
            digitizing | {"stitch_type_by_width_mm": limits},
        )
        if not self.underlay:
            result = result.without_underlay()
        return replace(result, extra_comp_mm=self.extra_comp_mm or 0.0)
