"""Ablesungen der Testplatten: speichern, prüfen und auf ein Profil anwenden.

Gespeichert wird nur, was abgelesen wurde. Alles andere ergibt sich daraus, siehe
``doc/09-kalibrieren.md``.
"""

import datetime
import hashlib
import json
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from itertools import pairwise
from pathlib import Path
from statistics import mean
from typing import Annotated, Any, Final, Literal

import filelock
import platformdirs
from pydantic import BaseModel, ConfigDict, Field, field_validator

from truestitch import guide, plate
from truestitch.profiles import Profiles, Width, machine

SCHEMA_VERSION: Final = 3
TOLERANCE_MM = 0.2  # bis hierher ist die Kontrolle bestanden, siehe doc/05-digitaler-zwilling.md

_WEDGES = 2 * len(plate.WEDGE_WIDTHS_MM)  # senkrecht und waagerecht
_CONTROLS = 2 * len(plate.CONTROL_WIDTHS_MM)

Mark = Annotated[float, Field(ge=0, le=plate.LAST_MARK, multiple_of=0.5, allow_inf_nan=False)]
Choice = Annotated[int, Field(ge=0, le=5)]  # 0: keins davon ist brauchbar
Marks = Annotated[list[Mark | None], Field(min_length=_WEDGES, max_length=_WEDGES)]

# outdated: für ein früheres Profil oder Format gemessen, damaged: nicht lesbar oder widersprüchlich
Status = Literal["none", "current", "outdated", "damaged"]

# Gehört nicht zu den Bedingungen: Namen und Werte, die erst die Kalibrierung festlegt
_NO_CONDITION = {"schema_version", "label", "status", "fallback_pull_comp"}


class Conflict(RuntimeError):
    """Seit dem Laden hat jemand anderes gespeichert, zum Beispiel ein zweites Fenster."""

    def __init__(self) -> None:
        super().__init__(
            "Inzwischen haben sich die gespeicherten Messwerte geändert, zum Beispiel in einem anderen Fenster."
        )


class Readings(BaseModel):
    """Was auf den Platten abgelesen wurde. ``None``: nicht abgelesen."""

    model_config = ConfigDict(extra="forbid")

    fill_wedge: Mark | None = None
    satin_field: Choice | None = None
    line_field: Choice | None = None
    fill_field: Choice | None = None
    wedges: Annotated[list[Marks], Field(max_length=2)] = []  # je gestickter Platte 2 eine Liste
    control: list[Mark | None] = []  # Platte 3, leer oder ein Eintrag je Keil
    note: Annotated[str, Field(max_length=200)] = ""  # womit gestickt wurde, nur zur Erinnerung

    @field_validator("control")
    @classmethod
    def _is_whole(cls, control: list[float | None]) -> list[float | None]:
        if len(control) not in (0, _CONTROLS):
            raise ValueError(f"Platte 3 hat {_CONTROLS} Keile")
        return control

    def is_empty(self) -> bool:
        return self == Readings(note=self.note)

    def by_name(self) -> dict[str, Any]:
        """Jede Ablesung einzeln, mit den Namen aus ``guide.QUESTIONS``."""
        unread: list[Mark | None] = [None] * _WEDGES
        first, second = [*self.wedges, unread, unread][:2]
        rows = {"wedge": first, "second_wedge": second, "control": self.control or unread[:_CONTROLS]}
        marks = {f"{name}{number}": mark for name, row in rows.items() for number, mark in enumerate(row, 1)}
        return self.model_dump(exclude={"wedges", "control"}) | marks

    @classmethod
    def from_names(cls, values: dict[str, Any]) -> "Readings":
        """Umkehrung von ``by_name``. Was fehlt oder leer ist, gilt als nicht abgelesen."""
        values = {name: value for name, value in values.items() if value not in (None, "")}

        def row(name: str, count: int) -> list[Any]:
            marks = [values.pop(f"{name}{number}", None) for number in range(1, count + 1)]
            return [] if marks == [None] * count else marks

        wedges = [marks for name in ("wedge", "second_wedge") if (marks := row(name, _WEDGES))]
        return cls.model_validate({"wedges": wedges, "control": row("control", _CONTROLS), **values})


class _Record(BaseModel):
    """Aufbau der gespeicherten Datei."""

    schema_version: Literal[3] = SCHEMA_VERSION
    date: datetime.date
    conditions: dict[str, Any]
    readings: Readings


def folder() -> Path:
    return platformdirs.user_data_path("truestitch", appauthor=False) / "kalibrierung"


@dataclass(frozen=True, slots=True)
class _Stored:
    """Was gespeichert ist. Gilt nichts davon, bleibt von ``readings`` höchstens die Notiz."""

    status: Status = "none"
    readings: Readings = field(default_factory=Readings)
    date: str | None = None
    revision: str = ""  # ändert sich mit Inhalt und Bedingungen


def load(material: str) -> Profiles:
    """Profil des Stoffs mit den gemessenen Werten, soweit vorhanden und gültig."""
    return load_with_state(material)[0]


def describe(material: str) -> dict[str, Any]:
    """Stand der Kalibrierung samt Rat, für Oberfläche und Kommandozeile."""
    state = load_with_state(material)[1]
    return state | guide.texts(state)


def load_with_state(material: str) -> tuple[Profiles, dict[str, Any]]:
    """Beides aus einem Lesevorgang, damit es sicher zusammenpasst."""
    profiles = Profiles.load(material)
    stored = _stored(profiles)
    readings = stored.readings
    measured = _apply(profiles, readings)
    marks = list(zip(*readings.wedges, strict=True)) or [()] * _WEDGES
    missing_wedges = [number for number, both in enumerate(marks, 1) if all(mark is None for mark in both)]
    control = readings.control or [None] * _CONTROLS
    errors = [None if mark is None else round(plate.deviation_mm(mark), 3) for mark in control]
    state = {
        "material": material,
        "status": stored.status,
        "date": stored.date,
        "revision": stored.revision,
        "readings": readings.model_dump(),
        "basis": _basis(readings, measured) | {"conditions": _revision(b"", profiles)},
        "missing_wedges": missing_wedges,
        "missing_controls": [number for number, error in enumerate(errors, 1) if error is None],
        "errors_mm": errors,
        "tolerance_mm": TOLERANCE_MM,
        # Nur wenn alles gemessen ist: Sonst prüfte die Kontrolle zum Teil geschätzte Werte.
        "is_passed": not missing_wedges and all(error is not None and abs(error) <= TOLERANCE_MM for error in errors),
    }
    return measured, state


def change(material: str, values: dict[str, str]) -> str:
    """Ändert nur die genannten Ablesungen, sonst wie ``save``."""
    profiles = Profiles.load(material)
    with _alone(profiles):
        stored = _stored(profiles)
        return _save(profiles, Readings.from_names(stored.readings.by_name() | values), stored)


def save(material: str, readings: Readings, revision: str) -> str:
    """Prüft und speichert die Ablesungen. Ohne Werte gilt wieder das geschätzte Profil.

    ``revision`` ist der Stand, auf dem die Eingaben beruhen. Wurde inzwischen etwas anderes gespeichert,
    bleibt es erhalten.

    Spätere Platten bauen auf den früheren auf. Ändert sich eine frühere, werden ihre Werte gelöscht,
    denn sie passen nicht mehr zu dem, was gestickt wurde. Zurück kommt dann der Grund, sonst nichts.
    """
    profiles = Profiles.load(material)
    with _alone(profiles):
        stored = _stored(profiles)
        if revision != stored.revision:
            raise Conflict
        return _save(profiles, readings, stored)


@contextmanager
def _alone(profiles: Profiles) -> Iterator[None]:
    """Hält Oberfläche und weitere Aufrufe der Kommandozeile auf, bis gespeichert ist. Sonst ginge etwas verloren."""
    path = _path(profiles)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with filelock.FileLock(path.with_suffix(".lock"), timeout=10):
            yield
    except filelock.Timeout as error:
        raise ValueError(
            "Gerade speichert ein anderes Fenster oder die Kommandozeile. Bitte gleich noch einmal versuchen."
        ) from error
    except OSError as error:
        raise ValueError(
            f"Die Messwerte lassen sich nicht in {path.parent} speichern. Ist der Speicher voll oder der Ordner gesperrt?"
        ) from error


def _save(profiles: Profiles, readings: Readings, stored: _Stored) -> str:
    old, given = stored.readings, readings
    before, after = (_basis(each, _apply(profiles, each)) for each in (old, readings))
    if old.wedges and before["wedges"] != after["wedges"]:
        readings = readings.model_copy(update={"wedges": [], "control": []})
    if old.control and before["control"] != after["control"]:
        readings = readings.model_copy(update={"control": []})
    _check(readings, profiles)
    record = _Record(date=datetime.date.today(), conditions=_conditions(profiles), readings=readings)
    _replace(_path(profiles), stored, None if readings == Readings() else record)
    if readings == given:
        return ""
    return guide.SATIN_CHANGED if before["wedges"] != after["wedges"] else guide.WIDTH_CHANGED


def _replace(path: Path, stored: _Stored, record: _Record | None) -> None:
    """Fasst das Alte erst an, wenn das Neue sicher geschrieben ist."""
    with tempfile.TemporaryDirectory(prefix=".truestitch-", dir=path.parent) as drafts:
        draft = Path(drafts) / path.name
        if record is not None:
            text = json.dumps(record.model_dump(mode="json"), ensure_ascii=False, indent=2)
            draft.write_text(text + "\n", encoding="utf-8")
        if stored.status == "damaged":  # vielleicht lässt sich von Hand noch etwas retten
            path.replace(path.with_suffix(f".{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}.defekt"))
        if record is None:
            path.unlink(missing_ok=True)
        else:
            draft.replace(path)


def _path(profiles: Profiles) -> Path:
    return folder() / f"{profiles.material['id']}.json"


def _stored(profiles: Profiles) -> _Stored:
    """Eine unbrauchbare Datei hält nichts auf: Dann gelten die geschätzten Werte, und die Oberfläche sagt es."""
    try:
        content = _path(profiles).read_bytes()
    except FileNotFoundError:
        return _Stored(revision=_revision(b"", profiles))
    except OSError:
        return _Stored("damaged", revision=_revision(b"nicht lesbar", profiles))
    revision = _revision(content, profiles)
    try:
        raw = json.loads(content)
        if raw["schema_version"] in range(1, SCHEMA_VERSION):
            return _Stored("outdated", revision=revision)
        record = _Record.model_validate(raw)
        if record.readings.is_empty():  # eine Notiz allein ist keine Messung und kann nicht veralten
            return _Stored("none", record.readings, revision=revision)
        if record.conditions != _conditions(profiles):
            return _Stored("outdated", Readings(note=record.readings.note), revision=revision)
        _check(record.readings, profiles)
    except (ValueError, KeyError, TypeError, RecursionError):
        return _Stored("damaged", revision=revision)
    return _Stored("current", record.readings, record.date.isoformat(), revision)


def _revision(content: bytes, profiles: Profiles) -> str:
    """Mit den Bedingungen, sonst machte eine vor einer Aktualisierung geöffnete Seite alte Messwerte wieder gültig."""
    return hashlib.sha256(content + json.dumps(_conditions(profiles)).encode()).hexdigest()[:16]


def _conditions(profiles: Profiles) -> dict[str, Any]:
    """Alles, wovon die Ablesungen abhängen. Ändert sich etwas davon, gelten sie nicht mehr."""
    digitizing = profiles.digitizing
    return {
        "plate_version": plate.VERSION,
        "machine": machine()["id"],
        "material": {name: value for name, value in profiles.material.items() if name not in _NO_CONDITION},
        **{name: digitizing[name] for name in ("engine", "satin", "fill", "underlay", "underlay_by_target_width")},
    }


def _basis(readings: Readings, measured: Profiles) -> dict[str, Any]:
    """Womit Platte 2 und 3 gestickt werden. Ändert sich das, passen ihre Ablesungen nicht mehr."""
    spacing = measured.digitizing["satin"]["zigzag_spacing_mm"]
    return {"wedges": spacing, "control": [spacing, readings.wedges]}


def _apply(profiles: Profiles, readings: Readings) -> Profiles:
    material: dict[str, Any] = {}
    digitizing: dict[str, Any] = {}
    if readings.fill_field is not None:
        material["fill_spacing_mm"] = plate.FILL_SPACINGS_MM[max(readings.fill_field, 1) - 1]
    if readings.satin_field is not None:
        digitizing["satin"] = profiles.digitizing["satin"] | {
            "zigzag_spacing_mm": plate.SATIN_SPACINGS_MM[max(readings.satin_field, 1) - 1]
        }
    if readings.line_field is not None:
        limits = profiles.digitizing["stitch_type_by_width_mm"]
        narrowest = plate.LINE_WIDTHS_MM[readings.line_field - 1]  # keine sauber: Index -1, also die breiteste
        digitizing["stitch_type_by_width_mm"] = limits | {"running_below": narrowest}
    return replace(
        profiles.changed(material, digitizing),
        widths=_widths(readings.wedges, profiles),
        fill_deviation_mm=None if readings.fill_wedge is None else plate.deviation_mm(readings.fill_wedge),
    )


def _widths(plates: Sequence[Marks], profiles: Profiles) -> tuple[Width, ...]:
    """Mittelwert je Keil über alle gestickten Platten."""
    result = []
    for wedge in plate.wedges(plate.WEDGE_WIDTHS_MM):
        marks = [mark for marks in plates if (mark := marks[wedge.number - 1]) is not None]
        if marks:
            deviation = plate.deviation_mm(mean(marks))
            underlay = tuple(profiles.underlay(wedge.width_mm))
            result.append(Width(underlay, wedge.column_to_grain_deg, wedge.width_mm, deviation))
    return tuple(result)


def _check(readings: Readings, profiles: Profiles) -> None:
    """Je Unterlage und Richtung muss der breitere Balken auch breiter wirken, sonst ist etwas falsch abgelesen."""
    numbers = {(w.width_mm, w.column_to_grain_deg): w.number for w in plate.wedges(plate.WEDGE_WIDTHS_MM)}
    for narrow, wide in pairwise(_widths(readings.wedges, profiles)):
        if (narrow.underlay, narrow.column_to_grain_deg) != (wide.underlay, wide.column_to_grain_deg):
            continue
        if narrow.needle_width_mm + narrow.deviation_mm >= wide.needle_width_mm + wide.deviation_mm:
            first, second = (numbers[w.needle_width_mm, w.column_to_grain_deg] for w in (narrow, wide))
            raise ValueError(
                f"Keil {first} und {second} passen nicht zusammen: Der breitere wäre auf dem Stoff schmaler. "
                "Bitte beide noch einmal ablesen."
            )
