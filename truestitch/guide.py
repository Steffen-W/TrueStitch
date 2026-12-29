"""Führt durch die drei Testplatten: was zu tun ist und was wo abzulesen ist, für Oberfläche und Kommandozeile.

``state`` ist überall der Stand aus ``calibration.describe``.
"""

import datetime
from typing import Any

from truestitch import plate

SATIN_CHANGED = (
    "Der Satinabstand hat sich geändert, deshalb gelten die Werte von Platte 2 und 3 nicht mehr. Bitte neu sticken."
)
WIDTH_CHANGED = "Platte 2 hat sich geändert, deshalb bitte auch Platte 3 neu sticken."

HOW_TO_COUNT = (
    "Vom geschlossenen Ende an zählen: Der erste Strich ist 0, der lange 5, der längste 10. Es zählt der Strich, bei "
    "dem erstmals Stoff zwischen den Balken zu sehen ist. Halbe sind erlaubt. Ist der Spalt schon ganz am Anfang "
    "offen, 0 eintragen. Bleibt er bis zum Ende zu, 14."
)
_TODO = "Platte herunterladen, sticken, ablesen und hier eintragen."
_PURPOSE = {
    1: "Sie zeigt wie eine Musterkarte, wie fein und wie dicht sich der Stoff besticken lässt.",
    2: "Sie zeigt, wie breit Linien auf dem Stoff wirklich werden.",
    3: "Sie prüft, ob die Messwerte stimmen.",
}
_PREPARE = [
    "Stoff, Vlies, Garn und Nadel wie später beim Motiv nehmen, Garn in kräftigem Kontrast zum Stoff.",
    "Bis nach Platte 3 nichts davon ändern, auch nicht Fadenspannung und Tempo.",
    "Ein Reststück von etwa 20 × 20 cm mit dem Vlies in den Rahmen 100 × 100 mm einspannen.",
    "Es soll glatt liegen, aber nicht gedehnt sein. Die Maschen laufen von oben nach unten.",
    "Die PES auf den USB-Stick kopieren und eine ältere Datei derselben Platte dort ersetzen.",
    "An der Maschine nachsehen, ob die Nummern lesbar und nicht gespiegelt sind.",
    "Das Abschneiden der Sprungstiche einschalten. Dann sticken.",
]
_READ = [
    "Den Stoff aus dem Rahmen nehmen, flach hinlegen und nicht ziehen. Gutes Licht von der Seite hilft.",
    "Fäden zwischen den Formen abschneiden, Folie entfernen. Dann ablesen.",
    f"Keile: {HOW_TO_COUNT}",
]
_COUNT_FIELDS = "Felder und Linien immer von links nach rechts zählen."

_MARKS = "0 bis 14, auch halbe wie 7,5"
_GAP = "Bei welchem Strich ist zwischen den beiden Balken zum ersten Mal Stoff zu sehen?"
_COVERED = "Welches ist das letzte Feld, durch das kein Stoff scheint?"
_FIELDS = "1 bis 5, von links gezählt. 0 = keins, überall scheint Stoff durch"

_LIMITS = {"fill_wedge": "1 Keil", "satin_field": "2 Satin", "line_field": "3 Linien", "fill_field": "4 Flächen"}

# Beschriftung der Bilder, "" steht ganz unten. Ohne Umlaute, denn die mitgelieferte Schrift von Pillow kennt keine.
_ONLY_PREVIEW = "Das Bild ist nur eine Vorschau, abgelesen wird am Stoff."
_ALL_WEDGES = {"": f"Je Keil: Strich, bei dem der Spalt aufgeht. Halbe sind erlaubt. {_ONLY_PREVIEW}"}
CAPTIONS = {
    1: {
        "fill_wedge": "Strich, bei dem der Spalt aufgeht",
        "satin_field": "letztes Feld, durch das kein Stoff scheint",
        "line_field": "erste saubere, geschlossene Linie",
        "fill_field": "letztes Feld, durch das kein Stoff scheint",
        "": f"Die Zahlen 25 zeigen nur, wie klein Schrift noch lesbar ist. {_ONLY_PREVIEW}",
    },
    2: _ALL_WEDGES,
    3: _ALL_WEDGES,
}


def _questions() -> dict[str, dict[str, str]]:
    """Je Ablesung: Frage, erlaubte Antworten und Stelle auf der Platte."""
    lines = "1 bis 5, von links gezählt. 0 = keine ist sauber"
    rows = {
        "fill_wedge": (_GAP, _MARKS, "oben links, neben der gestickten 1, Strich 0 ist oben"),
        "satin_field": (_COVERED, _FIELDS, "oben rechts, neben der gestickten 2"),
        "line_field": ("Welches ist die erste saubere, geschlossene Linie?", lines, "rechts, neben der gestickten 3"),
        "fill_field": (_COVERED, _FIELDS, "Quadrate in der Mitte, neben der gestickten 4"),
    }
    result = {name: (f"{_LIMITS[name]}: {question}", *rest) for name, (question, *rest) in rows.items()}
    for prefix, widths in (
        ("wedge", plate.WEDGE_WIDTHS_MM),
        ("second_wedge", plate.WEDGE_WIDTHS_MM),
        ("control", plate.CONTROL_WIDTHS_MM),
    ):
        for wedge in plate.wedges(widths):
            side = "links" if wedge.origin[0] < 50 else "rechts"
            is_vertical = wedge.column_to_grain_deg == 0
            place = "oben" if is_vertical else f"unten {side}"
            place += f", neben der gestickten {wedge.number}, Strich 0 ist {'oben' if is_vertical else 'links'}"
            result[f"{prefix}{wedge.number}"] = (f"Keil {wedge.number}: {_GAP}", _MARKS, place)
    note = "Womit wurde gestickt? Zum Beispiel: weißes T-Shirt, Schneidvlies, Garn blau"
    result["note"] = (note, "freier Text bis 200 Zeichen, nur zur Erinnerung", "")
    return {name: dict(zip(("question", "answers", "place"), row, strict=True)) for name, row in result.items()}


QUESTIONS = _questions()


def texts(state: dict[str, Any]) -> dict[str, Any]:
    """Was die Oberfläche zum Stand sagt, je Platte ein Eintrag."""
    return {
        "quality": _quality(state),
        "advice": [_advise_limits(state), _advise_width(state), _advise_control(state)],
        "too_early": ["", *_too_early(state)],
        "how_to_count": HOW_TO_COUNT,
        "changed": {"wedges": SATIN_CHANGED, "control": WIDTH_CHANGED},
    }


def next_step(state: dict[str, Any], written: int | None = None) -> dict[str, Any]:
    """Was als Nächstes zu tun ist, samt Fragen. ``written``: Diese Platte wurde gerade geschrieben."""
    action, number, names = ("stitch", written, _all_names(state, written)) if written else _due(state)
    if action == "done":
        steps = ["Motive für diesen Stoff neu umrechnen. Früher geschriebene PES kennen die Messwerte noch nicht."]
    else:
        steps = [*([] if action == "read" else _PREPARE), *_READ, *([_COUNT_FIELDS] if number == 1 else [])]
    if action == "stitch":
        text = f"Platte {number} sticken, dann ablesen und eintragen. {_PURPOSE[number]}"
    else:  # wiederholt wird Platte 2 wegen der Kontrolle auf Platte 3
        text = state["advice"][2 if action == "repeat" else number - 1]
    return {
        "next": {"action": action, "plate": None if action == "done" else number, "text": text, "steps": steps},
        "questions": [{"name": name, **QUESTIONS[name]} for name in names],
    }


def _due(state: dict[str, Any]) -> tuple[str, int, list[str]]:
    """Aufgabe, Platte und offene Ablesungen."""
    if limits := [name for name in _LIMITS if state["readings"][name] is None]:
        is_new = len(limits) == len(_LIMITS)
        return ("stitch", 1, _all_names(state, 1)) if is_new else ("read", 1, limits)
    if missing := state["missing_wedges"]:
        return "stitch" if len(missing) == 12 else "read", 2, [f"wedge{n}" for n in missing]
    if state["is_passed"]:
        return "done", 3, []
    errors = _known_errors(state)
    if errors and _worst(errors) > state["tolerance_mm"]:
        return "repeat", 2, _all_names(state, 2)
    return "read" if errors else "stitch", 3, [f"control{n}" for n in state["missing_controls"]]


def _all_names(state: dict[str, Any], number: int) -> list[str]:
    """Alle Ablesungen einer frisch gestickten Platte."""
    if number == 1:
        return [*_LIMITS, *([] if state["readings"]["note"] else ["note"])]
    if number == 3:
        return [f"control{n}" for n in range(1, 7)]
    is_first = not state["readings"]["wedges"] or _worse_attempt(state) == 1
    return [f"{'wedge' if is_first else 'second_wedge'}{n}" for n in range(1, 13)]


def _worse_attempt(state: dict[str, Any]) -> int:
    """Welches Mal von Platte 2 schlechter zur Kontrolle passt. Fehlt das zweite noch, ist es das zweite."""
    errors, attempts = _known_errors(state), state["readings"]["wedges"]
    if not errors or len(attempts) < 2:
        return 2
    first_minus_second = sum(a - b for a, b in zip(*attempts, strict=True) if None not in (a, b))
    return 1 if first_minus_second * sum(errors) < 0 else 2  # zu breit: Das Mal mit den höheren Strichen passt besser


def _known_errors(state: dict[str, Any]) -> list[float]:
    return [error for error in state["errors_mm"] if error is not None]


def _worst(errors: list[float]) -> float:
    return max(map(abs, errors))


def _quality(state: dict[str, Any]) -> str:
    """Worauf die Werte des Stoffs beruhen."""
    if state["status"] == "outdated":
        return "Die Messwerte gelten nicht mehr, weil sich das Programm geändert hat. Bitte neu kalibrieren."
    if state["status"] == "damaged":
        return "Die gespeicherten Messwerte sind beschädigt, deshalb gelten geschätzte. Bitte neu kalibrieren."
    if state["status"] == "none":
        return "Geschätzte Werte. Genauer wird es mit „Stoff kalibrieren“."
    date = datetime.date.fromisoformat(state["date"])
    day = f"{date.day}.{date.month}.{date.year}"
    if state["missing_wedges"] or state["readings"]["fill_wedge"] is None:
        return f"Zum Teil gemessen, zuletzt am {day}. Der Rest ist geschätzt."
    return f"Mit Messwerten vom {day}."


def _too_early(state: dict[str, Any]) -> tuple[str, str]:
    """Warnung, bevor jemand Platte 2 oder 3 umsonst stickt."""
    second = third = ""
    if state["readings"]["satin_field"] is None:
        second = "Bitte zuerst Platte 1 sticken und „2 Satin“ eintragen. Sonst musst du Platte 2 vielleicht noch einmal sticken."
    if missing := state["missing_wedges"]:
        third = (
            "Bitte zuerst Platte 2 sticken und eintragen. Vorher gibt es hier nichts zu prüfen."
            if len(missing) == 12
            else f"Bitte zuerst Platte 2 vervollständigen, es {_list(missing)}. "
            "Sonst prüft diese Platte zum Teil nur geschätzte Werte."
        )
    return second, third


def _advise_limits(state: dict[str, Any]) -> str:
    readings = state["readings"]
    missing = [label for name, label in _LIMITS.items() if readings[name] is None]
    if len(missing) == len(_LIMITS):
        return f"Notiz gespeichert. {_TODO}" if readings["note"] else _TODO
    if missing:
        return f"Gespeichert. Es fehlt noch: {', '.join(missing)}."
    return "Gespeichert und vollständig. Weiter mit „2 Breite“."


def _advise_width(state: dict[str, Any]) -> str:
    missing = state["missing_wedges"]
    if len(missing) == 12:
        return _TODO
    doubts = attempt_notes(state)
    if missing:
        text = f"Gespeichert, es {_list(missing)}. Bis dahin gelten für diese Linienbreiten geschätzte Werte."
        return " ".join([text, *doubts])
    return " ".join(doubts) or "Gespeichert. Weiter mit „3 Kontrolle“."


def attempt_notes(state: dict[str, Any]) -> list[str]:
    """Hinweise, falls die beiden Male von Platte 2 nicht zusammenpassen."""
    marks = list(enumerate(zip(*state["readings"]["wedges"], strict=True), 1))
    notes = []
    if apart := [str(n) for n, both in marks if None not in both and max(both) - min(both) > 2]:
        notes.append(
            f"Keil {', '.join(apart)}: Die beiden Male liegen weit auseinander. Bitte noch einmal ablesen. "
            "Vielleicht war der Stoff verschieden fest eingespannt."
        )
    for attempt in range(len(state["readings"]["wedges"])):
        if missing := [n for n, both in marks if both[attempt] is None and any(mark is not None for mark in both)]:
            notes.append(f"Vom {attempt + 1}. Mal {_list(missing)}. Lässt sich dort nichts ablesen, geht es auch ohne.")
    return notes


def _advise_control(state: dict[str, Any]) -> str:
    errors = _known_errors(state)
    if state["missing_wedges"]:
        return "Gespeichert." if errors else ""  # was fehlt, steht schon oben
    if not errors:
        return _TODO
    worst = f"{_worst(errors):.2f}".replace(".", ",")
    if state["is_passed"]:
        areas = " Für Flächen fehlt noch „1 Keil“ auf Platte 1." if state["readings"]["fill_wedge"] is None else ""
        return f"Bestanden: höchstens {worst} mm daneben. Linien sind für diesen Stoff kalibriert.{areas}"
    if _worst(errors) <= state["tolerance_mm"]:
        return f"Bisher gut, es {_list(state['missing_controls'])}. Bestanden ist erst, wenn alle Keile stimmen."
    advice = (
        "Am besten Platte 2 noch einmal sticken und als „2. Mal“ eintragen."
        if len(state["readings"]["wedges"]) < 2
        else "Waren Vlies, Garn, Nadel und Einspannen immer gleich? Dann Platte 2 neu sticken und damit das "
        f"{_worse_attempt(state)}. Mal ersetzen, es passt schlechter."
    )
    total = round(sum(errors), 3)
    trend = f", im Mittel {'zu breit' if total > 0 else 'zu schmal'}" if total else ""
    return f"Bis zu {worst} mm daneben{trend}. {advice}"


def _list(numbers: list[int]) -> str:
    names = ", ".join(map(str, numbers))
    return f"fehlt noch Keil {names}" if len(numbers) == 1 else f"fehlen noch die Keile {names}"
