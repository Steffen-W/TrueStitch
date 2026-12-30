"""Zeichnet die fertige Stickerei als Bild: Garn auf Stoff, Lineal in mm am Rand, Hinweise als nummerierte Rahmen.

Einfacher als das Garnbild der Oberfläche (``web/twin.js``), dafür ohne Browser.
"""

import math
from typing import Any

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont

from truestitch.plate import LAST_MARK, Reading

Section = tuple[float, float, float, float]  # links, oben, rechts, unten in mm

_SIZE = 1400  # Pixel der längeren Seite, ohne Lineal
_RULER = 44  # Pixel
_MARGIN_MM = 3
_THREAD_MM = 0.25
_FABRIC = "#c9ccce"  # wie in der Oberfläche
_FRAME = "#ff6a00"


def draw(answer: dict[str, Any], section: Section | None = None) -> Image.Image:
    """``answer`` ist die Antwort von ``/api/plan``. Ohne ``section`` ist das ganze Motiv zu sehen."""
    left, top, right, bottom = section or _whole(answer)
    scale = _SIZE / max(right - left, bottom - top)
    size = [max(1, round(side * scale)) for side in (right - left, bottom - top)]
    picture = Image.new("RGB", (size[0] * 2, size[1] * 2), _FABRIC)  # doppelt so groß, das glättet beim Verkleinern
    _draw_threads(picture, answer, np.array([left, top]), 2 * scale)
    picture = picture.reduce(2)
    _draw_frames(picture, answer["findings"], left, top, scale)

    whole = Image.new("RGB", (size[0] + _RULER, size[1] + _RULER), "white")
    whole.paste(picture, (_RULER, _RULER))
    _draw_ruler(ImageDraw.Draw(whole), (left, top, right, bottom), scale)
    return whole


def draw_plate(answer: dict[str, Any], readings: dict[str, Reading], captions: dict[str, str]) -> Image.Image:
    """Eine Testplatte zum Ablesen, Felder und Striche sind beschriftet. Der Text unter ``""`` steht ganz unten."""
    width, height = answer["page_mm"]
    whole = draw(answer, (0, 0, width, height))
    pen, font, scale = ImageDraw.Draw(whole), ImageFont.load_default(24), _SIZE / max(width, height)

    def write(x: float, y: float, text: str, anchor: str) -> None:
        at = (_RULER + x * scale, _RULER + y * scale)
        pen.text(at, text, _FRAME, font, anchor, stroke_width=3, stroke_fill="white")

    for name, place in readings.items():
        for number, (left, top, right, bottom) in enumerate(place.boxes, 1):
            pen.rectangle([_RULER + side * scale for side in (left, top, right, bottom)], outline=_FRAME, width=2)
            if not place.marks:
                write((left + right) / 2, top, str(number), "mm")
        if place.marks:
            (_, first), (_, last) = place.marks
            for mark in (0, 5, 10, LAST_MARK):
                x, y = (a + (b - a) * mark / LAST_MARK for a, b in zip(first, last, strict=True))
                write(x, y, str(mark), "mm")
        left, top, *_ = place.boxes[0]
        write(left, top - (1.2 if place.marks else 2), captions.get(name, ""), "lm")
    write(3, height - 2, captions[""], "ls")
    return whole


def _whole(answer: dict[str, Any]) -> Section:
    points = np.array([s[:2] for block in answer["blocks"] for s in block["stitches"] if s[2] == "stitch"])
    (left, top), (right, bottom) = points.min(0) - _MARGIN_MM, points.max(0) + _MARGIN_MM
    return left, top, right, bottom


def _draw_threads(picture: Image.Image, answer: dict[str, Any], origin: Any, scale: float) -> None:
    """Jeder Faden ist eine dunkle Linie mit einer helleren darauf. Umkehrpunkte wandern nach innen wie auf dem Stoff."""
    pen = ImageDraw.Draw(picture)
    stitches = [(*stitch, block["color"]) for block in answer["blocks"] for stitch in block["stitches"]]
    if len(stitches) < 2:
        return
    pulls = {o["id"]: max(0, -o["deviation_mm"] / 2) for o in answer["objects"] if o["type"] != "running"}
    points = np.array([stitch[:2] for stitch in stitches])
    is_needle = np.array([stitch[2] == "stitch" for stitch in stitches])
    is_cover = np.array([stitch[3] == "cover" and stitch[4] in pulls for stitch in stitches[1:]], bool)

    way = points[1:] - points[:-1]
    length = np.hypot(*way.T)
    way /= np.maximum(length, 1e-9)[:, None]
    is_thread = is_needle[:-1] & is_needle[1:] & (length > 0.005)
    turns = np.ones(len(points), bool)  # wo die Naht nicht geradeaus weitergeht
    turns[1:-1] = ~(is_thread[:-1] & is_thread[1:] & ((way[:-1] * way[1:]).sum(1) > 0.9))
    is_thread &= ~(is_cover & (length <= 0.6) & turns[:-1] & turns[1:])  # verbinden nur zwei Reihen
    # Eine Reihe wird als Ganzes kürzer, auch wenn ihr letzter Stich kurz ist
    first = np.flatnonzero(turns[:-1])
    last = np.append(first[1:], len(length)) - 1
    row = np.cumsum(turns[:-1]) - 1
    done = np.cumsum(length)
    done -= (done - length)[first][row]
    total = done[last][row]
    pull = np.minimum([pulls.get(stitch[4], 0) for stitch in stitches[1:]], 0.45 * total)
    shapes = np.array([str(stitch[4]) for stitch in stitches])
    # Ein Faden zur nächsten Form bleibt ganz, sonst fehlte er im Bild
    turns[1:-1] &= (shapes[:-2] == shapes[2:]) | ~is_needle[:-2] | ~is_needle[2:]
    low, high = pull * turns[first][row], total - pull * turns[last + 1][row]
    starts, ends = (
        (points[:-1] + way * (np.clip(at, low, high) - done + length)[:, None] - origin) * scale
        for at in (done - length, done)
    )
    is_thread &= (done > low) & (done - length < high)

    edge = _THREAD_MM * scale
    is_thread &= (np.maximum(starts, ends) > -edge).all(1) & (
        np.minimum(starts, ends) < np.add(picture.size, edge)
    ).all(1)
    for i in np.flatnonzero(is_thread):
        color = ImageColor.getrgb(stitches[i + 1][-1])
        line = [*starts[i], *ends[i]]
        pen.line(line, tuple(round(part * 0.62) for part in color), max(1, round(edge)))
        pen.line(line, color, max(1, round(edge * 0.6)))


def _draw_frames(picture: Image.Image, findings: list[dict[str, Any]], left: float, top: float, scale: float) -> None:
    pen = ImageDraw.Draw(picture)
    width, height = picture.size
    for number, finding in enumerate(findings, 1):
        for place in finding["places"]:
            x0, x1 = ((place[side] - left) * scale for side in ("left", "right"))
            y0, y1 = ((place[side] - top) * scale for side in ("top", "bottom"))
            if x1 < 0 or y1 < 0 or x0 > width or y0 > height:
                continue
            x0, y0, x1, y1 = max(x0, 2), max(y0, 2), min(x1, width - 3), min(y1, height - 3)
            pen.rectangle([x0, y0, max(x0, x1), max(y0, y1)], outline=_FRAME, width=3)
            at = (min(x1 + 4, width - 20), y0)
            pen.text(at, str(number), "black", ImageFont.load_default(26), stroke_width=3, stroke_fill="white")


def _draw_ruler(pen: ImageDraw.ImageDraw, section: Section, scale: float) -> None:
    font = ImageFont.load_default(15)
    # Beschriftet wird so dicht, wie es lesbar bleibt, dazwischen stehen vier kleine Striche.
    step = next((step for step in (0.1, 0.5, 1, 5, 10) if step * scale >= 50), 50) / 5
    left, top, right, bottom = section
    for start, end, is_across in ((left, right, True), (top, bottom, False)):
        for number in range(math.ceil(start / step), math.floor(end / step) + 1):
            at = _RULER + (number * step - start) * scale
            long = number % 5 == 0
            line = [at, _RULER - (12 if long else 5), at, _RULER]
            pen.line(line if is_across else [line[1], at, line[3], at], "black")
            if long:
                place, anchor = ((at, 26), "mb") if is_across else ((_RULER - 15, at), "rm")
                pen.text(place, f"{number * step:g}", "black", font, anchor)
    pen.text((3, 3), "mm", "black", font)
