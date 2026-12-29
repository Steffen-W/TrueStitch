"""Drei Testplatten, aus denen sich die Werte eines Stoffs mit bloßem Auge ablesen lassen.

Platte 1 zeigt Felder in Stufen: Welches ist gerade noch brauchbar? Platte 2 besteht aus Keilen,
also zwei gleich breiten Satinbalken, die langsam auseinanderlaufen. Wo der Stoff dazwischen
gerade sichtbar wird, ist der Abstand ihrer Mitten genau die sichtbare Breite eines Balkens. Ein
Strich der Skala daneben sind 0,1 mm, auf dem Stoff aber 2,2 mm Weg. Platte 3 sind Keile, die mit
den Messwerten schon ausgeglichen sind: Dort muss der Spalt überall beim selben Strich aufgehen.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace

from truestitch.profiles import Profiles

VERSION = 1  # erhöhen, sobald sich eine Platte ändert, denn alte Ablesungen gelten dann nicht mehr

# Platte 1, jeweils von links nach rechts
FILL_SPACINGS_MM = (0.20, 0.25, 0.30, 0.35, 0.40)
SATIN_SPACINGS_MM = (0.30, 0.35, 0.40, 0.45, 0.50)
LINE_WIDTHS_MM = (0.6, 0.8, 1.0, 1.2, 1.4)
_LETTER_HEIGHTS_MM = (4, 5, 6, 8)

# Platte 2: je Unterlage die schmalste und die breiteste Spalte, siehe underlay_by_target_width
WEDGE_WIDTHS_MM = (1.0, 1.9, 2.1, 3.9, 4.1, 6.0)
# Platte 3: andere Breiten, sonst prüfte sie nur, was schon gemessen ist
CONTROL_WIDTHS_MM = (1.4, 3.0, 5.0)

LAST_MARK = 14
EXACT_MARK = 10  # hier ist die sichtbare Breite gleich der Balkenbreite
_STEP_MM = 0.1  # um so viel laufen die Balken je Strich auseinander
_MARK_MM = 2.2  # Weg von Strich zu Strich
_OVERHANG_MM = 1.5  # Balkenenden ziehen sich anders zusammen und werden nicht abgelesen

_PAGE_MM = 100
_THIN_MM = 0.3  # Beschriftung als Laufstich
_DIGITS = {  # Linienzüge in einem Feld von 2 × 4
    "0": "00 20 24 04 00",
    "1": "01 10 14",
    "2": "00 20 22 02 04 24",
    "3": "00 20 22 02 22 24 04",
    "4": "00 02 22 20 24",
    "5": "20 00 02 22 24 04",
    "6": "20 00 04 24 22 02",
    "7": "00 20 14",
    "8": "00 20 24 04 00 02 22",
    "9": "22 02 00 20 24 04",
}

Point = tuple[float, float]


Box = tuple[float, float, float, float]  # links, oben, rechts, unten in mm


@dataclass(frozen=True, slots=True)
class Wedge:
    number: int
    width_mm: float  # auf Platte 2 die Nadelbreite, auf Platte 3 die Sollbreite
    column_to_grain_deg: int  # 0: Balken senkrecht, also entlang der Maschen; 90: waagerecht
    origin: Point  # Mitte des geraden Balkens beim Strich 0


@dataclass(frozen=True, slots=True)
class Reading:
    """Wo eine Ablesung auf der Platte liegt, damit die Oberfläche sie zeigen kann."""

    boxes: tuple[Box, ...]  # ein Keil oder die fünf Felder von links nach rechts
    marks: tuple[tuple[Point, Point], tuple[Point, Point]] | None = None  # quer über den Keil: erster, letzter Strich


@dataclass(slots=True)
class Plate:
    profiles: Profiles
    readings: dict[str, Reading] = field(default_factory=dict)
    lines: list[str] = field(default_factory=list)
    variants: dict[str, Profiles] = field(default_factory=dict)  # abweichende Werte je Form

    def svg(self) -> bytes:
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{_PAGE_MM}mm" height="{_PAGE_MM}mm" '
            f'viewBox="0 0 {_PAGE_MM} {_PAGE_MM}" fill="none" stroke="#1a3c8c">\n'
            + "\n".join(self.lines)
            + "\n</svg>\n"
        ).encode()

    def line(self, name: str, points: list[Point], width_mm: float, profiles: Profiles | None = None) -> None:
        self.lines.append(f'  <path id="{name}" d="{_path(points)}" stroke-width="{width_mm:g}"/>')
        self.variants[name] = profiles or self.profiles

    def area(self, name: str, points: list[Point], profiles: Profiles) -> None:
        self.lines.append(f'  <path id="{name}" d="{_path(points)} Z" fill="#1a3c8c" stroke="none"/>')
        self.variants[name] = profiles

    def number(
        self, name: str, text: str, left: float, top: float, height: float = 4, width_mm: float = _THIN_MM
    ) -> None:
        scale = height / 4
        for position, digit in enumerate(text):
            points = [
                (left + (position * 3 + int(x)) * scale, top + int(y) * scale)
                for x, y in map(tuple, _DIGITS[digit].split())
            ]
            self.line(f"{name}-{position + 1}", points, width_mm)


def build(number: int, profiles: Profiles) -> Plate:
    if number not in (1, 2, 3):
        raise ValueError("Es gibt nur Platte 1 bis 3.")
    plate = Plate(profiles)
    if number == 1:
        _limits(plate)
    elif number == 2:
        for wedge in wedges(WEDGE_WIDTHS_MM):
            _wedge(plate, wedge, replace(profiles, is_plain=True))
    else:
        for wedge in wedges(CONTROL_WIDTHS_MM):
            _wedge(plate, wedge, profiles)
    return plate


def deviation_mm(mark: float) -> float:
    """Sichtbare Breite minus Balkenbreite, wenn der Spalt bei diesem Strich aufgeht."""
    return (mark - EXACT_MARK) * _STEP_MM


def wedges(widths_mm: tuple[float, ...]) -> list[Wedge]:
    """Oben die senkrechten Keile, darunter die waagerechten in zwei Spalten."""

    def across(width_mm: float) -> float:
        return 2 * width_mm + 7.8  # zwei Balken, Skala und Abstand zum nächsten Keil

    result: list[Wedge] = []
    x = 8.0
    for width in widths_mm:
        result.append(Wedge(len(result) + 1, width, 0, (x + width / 2, 13)))
        x += across(width)
    below = [49.5, 49.5]
    for width in widths_mm:
        column = below.index(min(below))
        result.append(Wedge(len(result) + 1, width, 90, (16 + 43 * column, below[column] + width / 2)))
        below[column] += across(width)
    return result


def _limits(plate: Plate) -> None:
    """Oben links ein Keil aus Füllstich, daneben Satindichte und schmale Linien, unten Fülldichte und Schrift."""
    profiles = plate.profiles
    plate.number("nummer1", "1", 12, 5)
    _halves(plate, "fill_wedge", 10, (13, 13), replace(profiles, is_plain=True), is_vertical=True, is_fill=True)

    plate.number("nummer2", "2", 44, 12)
    for index, spacing in enumerate(SATIN_SPACINGS_MM):
        x = 54.0 + 9 * index
        variant = profiles.changed(digitizing={"satin": profiles.digitizing["satin"] | {"zigzag_spacing_mm": spacing}})
        plate.line(f"satin{index + 1}", [(x, 7), (x, 21)], 4, variant)
    plate.readings["satin_field"] = Reading(tuple((50 + 9.0 * i, 6, 58 + 9.0 * i, 22) for i in range(5)))

    plate.number("nummer3", "3", 44, 32)
    limits = profiles.digitizing["stitch_type_by_width_mm"] | {"running_below": 0}
    for index, width in enumerate(LINE_WIDTHS_MM):
        x = 54 + 9 * index
        variant = profiles.changed(digitizing={"stitch_type_by_width_mm": limits})
        plate.line(f"linie{index + 1}", [(x, 27), (x, 41)], width, variant)
    plate.readings["line_field"] = Reading(tuple((50 + 9.0 * i, 26, 58 + 9.0 * i, 42) for i in range(5)))

    plate.number("nummer4", "4", 8, 56)
    for index, spacing in enumerate(FILL_SPACINGS_MM):
        x, y = 16 + 15.5 * index, 52.0
        variant = profiles.changed(material={"fill_spacing_mm": spacing})
        plate.area(f"flaeche{index + 1}", [(x, y), (x + 12, y), (x + 12, y + 12), (x, y + 12)], variant)
    plate.readings["fill_field"] = Reading(tuple((15 + 15.5 * i, 51, 29 + 15.5 * i, 65) for i in range(5)))

    x = 16.0
    for height in _LETTER_HEIGHTS_MM:
        plate.number(f"schrift{height}", "25", x, 80 - height, height, round(height / 7, 2))
        x += 1.5 * height + 9


def _wedge(plate: Plate, wedge: Wedge, profiles: Profiles) -> None:
    is_vertical = wedge.column_to_grain_deg == 0
    _halves(
        plate, f"keil{wedge.number}", wedge.width_mm, wedge.origin, profiles, is_vertical=is_vertical, is_fill=False
    )
    digits, (x, y) = str(wedge.number), wedge.origin
    left, top = (x - 1, y - 8) if is_vertical else (x - 2 - 3 * len(digits) - 1, y - 2)
    plate.number(f"keil{wedge.number}-nummer", digits, left, top)


def _halves(
    plate: Plate, name: str, width: float, origin: Point, profiles: Profiles, *, is_vertical: bool, is_fill: bool
) -> None:
    """Ein gerader und ein schräger Balken samt Skala.

    Gestickt wird der erste zum geschlossenen Ende hin und der zweite von dort weg. Sonst liefe der Faden
    dazwischen quer über den Spalt, den man ablesen soll. Balken sind immer Satin, egal was Platte 1 ergab.
    """
    profiles = profiles.changed(
        digitizing={
            "satin": profiles.digitizing["satin"] | {"ends_at_nearest_point": False},
            "stitch_type_by_width_mm": profiles.digitizing["stitch_type_by_width_mm"] | {"running_below": 0},
        }
    )

    def center(along: float) -> float:
        """Mitte des schrägen Balkens."""
        return width + deviation_mm(along / _MARK_MM)

    def place(across: float, along: float) -> Point:
        x, y = (across, along) if is_vertical else (along, across)
        return origin[0] + x, origin[1] + y

    start, end = -_OVERHANG_MM, LAST_MARK * _MARK_MM + _OVERHANG_MM
    for part, first, last in (("gerade", 0.0, 0.0), ("schraeg", center(start), center(end))):
        if is_fill:
            half = width / 2
            corners = [(first - half, start), (first + half, start), (last + half, end), (last - half, end)]
            plate.area(f"{name}-{part}", [place(*corner) for corner in corners], profiles)
        else:
            points = [place(first, start), place(last, end)]
            plate.line(f"{name}-{part}", points[::-1] if part == "gerade" else points, width, profiles)
    plate.line(f"{name}-skala", [place(*point) for point in _scale(center, width)], _THIN_MM)

    edges = [
        (place(-width / 2 - 1, along), place(center(along) + width / 2 + 5, along)) for along in (0, end - _OVERHANG_MM)
    ]
    (left, top), (right, bottom) = place(-width / 2 - 1, start), place(width * 1.5 + 6, end)
    plate.readings[name] = Reading(((left, top, right, bottom),), (edges[0], edges[1]))


def _scale(center: Callable[[float], float], width: float) -> Iterator[Point]:
    """Ein einziger Linienzug, damit die Maschine nicht zwischen den Strichen springt."""
    for mark in range(LAST_MARK + 1):
        along = mark * _MARK_MM
        foot = center(along) + width / 2 + 1.2
        yield foot, along
        yield foot + {5: 2.8, 10: 4.0}.get(mark, 1.5), along
        yield foot, along


def _path(points: list[Point]) -> str:
    return "M" + " L".join(f"{x:.4f} {y:.4f}" for x, y in points)
