"""Nacharbeit: was an der automatischen Aufteilung von Hand geändert ist.

Die Liste steht als JSON in der SVG selbst. So bleibt sie beim Speichern, Weitergeben und Ändern der Größe
erhalten, und Oberfläche, Kommandozeile und Texteditor benutzen dasselbe:

    <metadata><nacharbeit xmlns="urn:truestitch">[
      {"form": "wort", "cut": [[12.5, 4], [14, 9.2]]},
      {"form": "wort", "at": [13, 6], "stitch": "fill", "angle_deg": 45},
      {"form": "wort", "at": [20, 5], "corner": "joined"}
    ]</nacharbeit></metadata>

Alle Punkte sind in Einheiten der SVG, wie im ``viewBox``. ``form`` ist die ``id``. Ohne ``id`` heißt eine Form nach
ihrer Stelle in der Zeichnung: ``form3``. ``at`` sagt, welcher Teil gemeint ist. Die Einträge gelten der Reihe nach:
Was nach einem Schnitt steht, betrifft nur noch einen der beiden Teile.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

_TAG = "{urn:truestitch}nacharbeit"

_Number = Annotated[float, Field(ge=-1e12, le=1e12)]  # mit noch größeren ließe sich nicht mehr rechnen
Place = tuple[_Number, _Number]


class _Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    form: str


class Cut(_Edit):
    """Schneidet eine Fläche zwischen zwei Punkten auf ihrem Umriss durch. Ein Ring wird dadurch zu einem Bogen."""

    cut: tuple[Place, Place]


class Corner(_Edit):
    """Ob die Naht um eine Ecke herumläuft (``joined``) oder dort neu ansetzt (``split``)."""

    at: Place
    corner: Literal["joined", "split"]


class Stitching(_Edit):
    """Stichart eines Teils, ohne ``at`` der ganzen Form, ohne ``stitch`` automatisch.

    ``angle_deg`` ist die Richtung der Reihen einer Fläche.
    """

    at: Place | None = None
    stitch: Literal["satin", "running", "fill", "skip"] | None = None
    angle_deg: _Number | None = None


Edit = Cut | Corner | Stitching
_EDITS: TypeAdapter[list[Edit]] = TypeAdapter(list[Edit])


def read(svg: Any) -> list[Edit]:
    """Die Nacharbeit einer geladenen SVG."""
    try:
        return [edit for node in svg.iter(_TAG) for edit in _EDITS.validate_json((node.text or "").strip() or "[]")]
    except ValidationError as error:
        raise ValueError(
            "Die Nacharbeit in dieser Datei ist nicht lesbar. „Alles automatisch“ in der Ansicht „Aufbau“ entfernt sie."
        ) from error
