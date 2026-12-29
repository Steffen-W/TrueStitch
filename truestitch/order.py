"""Ordnet die Formen so, dass die Sprünge dazwischen kurz sind und das Bild gleich bleibt.

Was sich überdeckt oder berührt, behält seine Reihenfolge. Alles andere kommt in den frühesten
passenden Block seiner Farbe und dort dahin, wo der Weg am kürzesten wird.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely import STRtree
from shapely.geometry.base import BaseGeometry

_DETOUR = 4  # Umweg in Vielfachen von ``margin``, der sich lohnt, um in der Reihenfolge der Zeichnung zu bleiben
_ROUNDS = 2  # danach wird der Weg kaum noch kürzer
_MOST = 1000  # so viele Formen werden auf einmal geordnet, mehr brauchen zu viel Zeit und Speicher

Matrix = NDArray[np.bool_]


@dataclass(frozen=True, slots=True)
class Form:
    source: str  # Teile derselben gezeichneten Form haben untereinander keine Reihenfolge
    color: str
    cover: BaseGeometry  # alles, was die Fäden bedecken
    entry: BaseGeometry  # wo die Naht beginnen kann
    exit: BaseGeometry  # wo sie enden kann, bei Linien fest das andere Ende
    is_last: bool  # danach folgt ein Schnitt oder Halt, darüber hinweg darf nichts wandern


def arrange(forms: Sequence[Form], margin: float) -> list[tuple[int, bool]]:
    """Nummern der Formen in Stickreihenfolge, dazu ob eine Linie an ihrem Ende beginnt.

    Bis zum Abstand ``margin`` gelten Formen als benachbart.
    """
    before = _before(forms, margin)
    result = []
    parts = [block[i : i + _MOST] for block in _blocks(forms, before) for i in range(0, len(block), _MOST)]
    for block in parts:
        cost = _distances([forms[i].entry for i in block], [forms[i].exit for i in block])
        steps = _Way(before[np.ix_(block, block)], cost, margin).shortest()
        for backward, number in (divmod(step, len(block)) for step in steps):
            form = forms[block[number]]
            result.append((block[number], bool(backward) and form.entry is not form.exit))
    return result


def _before(forms: Sequence[Form], margin: float) -> Matrix:
    """Feld [i, j]: Form i muss vor Form j gestickt werden."""
    covers = [form.cover for form in forms]
    sources = np.array([form.source for form in forms])
    first, second = STRtree(covers).query(covers, predicate="dwithin", distance=margin)
    before = np.zeros((len(forms), len(forms)), dtype=bool)
    before[first, second] = sources[first] != sources[second]
    is_last = np.array([form.is_last for form in forms])
    section = np.cumsum(is_last) - is_last
    before |= (section[:, None] < section) | is_last
    return np.triu(before, 1)


def _blocks(forms: Sequence[Form], before: Matrix) -> list[list[int]]:
    """Verteilt die Formen auf Farbblöcke. Es werden nie mehr als in der Zeichnung."""
    blocks: list[list[int]] = []
    place = np.zeros(len(forms), dtype=int)
    for number, form in enumerate(forms):
        earliest = place[before[:, number]].max(initial=0)
        fitting = (i for i in range(earliest, len(blocks)) if forms[blocks[i][0]].color == form.color)
        place[number] = next(fitting, len(blocks))
        if place[number] == len(blocks):
            blocks.append([])
        blocks[place[number]].append(number)
    return blocks


def _distances(entries: list[BaseGeometry], exits: list[BaseGeometry]) -> Any:
    """Weg vom Ende jeder Form zum Anfang jeder anderen, erst vorwärts, dann rückwärts gestickt."""
    unique = list({id(end): end for end in entries + exits}.values())  # meist sind Eingang und Ausgang gleich
    number = {id(end): i for i, end in enumerate(unique)}
    rows, columns = np.triu_indices(len(unique), 1)
    apart = np.zeros((len(unique), len(unique)))
    places = np.array(unique)
    apart[rows, columns] = apart[columns, rows] = shapely.distance(places[rows], places[columns])
    starts, ends = ([number[id(end)] for end in both] for both in (entries + exits, exits + entries))
    return apart[np.ix_(ends, starts)]


class _Way:
    """Weg durch einen Farbblock.

    Jede Form gibt es zweimal, ab ``count`` rückwärts gestickt. Die letzte Nummer ist ein gedachter Punkt vor
    dem Anfang und nach dem Ende, der von überall gleich nah ist.
    """

    def __init__(self, before: Matrix, cost: Any, margin: float) -> None:
        self.count, self.before, self.pairs, self.margin = len(before), before, np.nonzero(before), margin
        is_near = cost[: self.count, : self.count] <= margin
        letter = np.cumsum(~np.triu(is_near, 1).any(axis=0))  # Teile, die sich berühren, bilden einen Buchstaben
        is_far = np.abs(letter[:, None] - letter) > 1
        self.cost = np.pad(cost + np.tile(is_far, (2, 2)) * _DETOUR * margin, (0, 1))
        self.steps = np.array([])

    def shortest(self) -> list[int]:
        """Beginnt einmal mit der Reihenfolge der Zeichnung und einmal ohne, denn beides führt nur in die Nähe."""
        forms, rim = np.arange(self.count), [2 * self.count]
        self.steps = np.concatenate([rim, forms, rim])
        drawn = self.shorten()
        self.steps = np.concatenate([rim, rim])
        for form in forms:
            self.insert(np.array([form]), np.array([form + self.count]))
        return min(drawn, self.shorten())[1]

    def shorten(self) -> tuple[float, list[int]]:
        """Verbessert den Weg und liefert ihn mit seiner Länge."""
        for _ in range(_ROUNDS):
            while self.turn():
                pass
            is_gap = self.cost[self.steps[1:-2], self.steps[2:-1]] > self.margin
            letters = np.split(self.steps[1:-1], np.flatnonzero(is_gap) + 1)
            for piece in [*letters, *self.steps[1:-1, None]]:
                self.steps = self.steps[(self.steps[:, None] != piece).all(axis=1)]
                self.insert(piece)
        return float(self.cost[self.steps[:-1], self.steps[1:]].sum()), self.steps[1:-1].tolist()

    def insert(self, *variants: Any) -> None:
        """Setzt Formen am Stück dort ein, wo der Weg am wenigsten länger wird, im Zweifel spät."""
        forms, new = self.steps[1:-1] % self.count, variants[0] % self.count
        first = np.flatnonzero(self.before[forms[:, None], new].any(axis=1)).max(initial=-1) + 1
        last = np.flatnonzero(self.before[new[:, None], forms].any(axis=0)).min(initial=len(forms)) + 1
        a, b = self.steps[first:last][::-1], self.steps[first + 1 : last + 1][::-1]
        extra = [self.cost[a, piece[0]] + self.cost[piece[-1], b] - self.cost[a, b] for piece in variants]
        best, place = np.unravel_index(np.argmin(extra), (len(variants), len(a)))
        self.steps = np.insert(self.steps, last - place, variants[best])

    def turn(self) -> bool:
        """Dreht nacheinander ab jeder Form das Stück um, bei dem der Weg dadurch am kürzesten wird."""
        is_changed, reach = False, self.reach()
        for i, end in enumerate(reach):
            a, piece, after = self.steps[i], self.steps[i + 1 : end + 1], self.steps[i + 2 : end + 2]
            back = (piece + self.count) % (2 * self.count)
            saved = self.cost[a, piece[0]] + self.cost[piece, after] - self.cost[a, back] - self.cost[back[0], after]
            j = int(saved.argmax())
            if saved[j] > 1e-6:
                self.steps[i + 1 : i + j + 2] = back[j::-1]
                is_changed = True
                reach[:] = self.reach()  # gilt ab hier auch für die Schleife
        return is_changed

    def reach(self) -> Any:
        """Wie weit ein umgedrehtes Stück ab jeder Form reichen darf, ohne eine feste Reihenfolge zu verletzen."""
        places = np.argsort(self.steps[1:-1] % self.count)
        limit = np.full(self.count, self.count)
        first, second = self.pairs
        np.minimum.at(limit, places[first], places[second])
        return np.minimum.accumulate(limit[::-1])[::-1]
