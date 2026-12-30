"""Lädt Ink/Stitch als Python-Code.

Ink/Stitch ist nicht als Bibliothek gedacht. Alles, was dafür nötig ist, steckt nur in
dieser Datei: der Suchpfad, ein Ersatz für wxPython, eigene Einstellungen und ein paar Ersetzungen.
"""

import importlib
import importlib.abc
import importlib.machinery
import itertools
import json
import os
import sys
import tempfile
import types
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any
from unittest.mock import patch

import numpy as np
import platformdirs
import shapely
import shapely.affinity

from truestitch.download import INKSTITCH_VERSION, engine_dir

VERSION = INKSTITCH_VERSION
SVG_VERSION = 4


class _WxModule(types.ModuleType):
    """Ersatz für wxPython: Jeder Name ist eine leere Klasse.

    Ink/Stitch importiert wx auch in Modulen, die wir brauchen, benutzt es aber nur in Fenstern.
    """

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.__path__: list[str] = []

    def __getattr__(self, name: str) -> type:
        if name.startswith("__"):
            raise AttributeError(name)
        return type(name, (), {})


class _WxFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(
        self, fullname: str, path: Sequence[str] | None, target: types.ModuleType | None = None
    ) -> importlib.machinery.ModuleSpec | None:
        if fullname == "wx" or fullname.startswith("wx."):
            return importlib.machinery.ModuleSpec(fullname, self, is_package=True)
        return None

    def create_module(self, spec: importlib.machinery.ModuleSpec) -> types.ModuleType:
        return _WxModule(spec.name)

    def exec_module(self, module: types.ModuleType) -> None:
        pass


@dataclass(frozen=True, slots=True)
class Engine:
    """Die von uns benutzten Teile von Ink/Stitch."""

    inkex: Any
    pystitch: Any
    pec: Any  # Garnpalette des PES-Exports
    elements: Any
    stitch_plan: Any
    output: Any
    metadata: Any
    thread_color: Any
    node_transform: Any
    clip_area: Any
    error: type[Exception]
    pixels_per_mm: float


def _keep_cover_tags(satin_column: Any) -> None:
    """Behält die Markierung der Deckstiche.

    Endet eine Satinspalte nicht an ihrem Ende, teilt Ink/Stitch 3.3.0 die Deckstiche und legt
    sie ohne Markierung neu an. Sie wären dann nicht von Verbindungsstichen zu unterscheiden.
    Die Stiche selbst ändern sich hier nicht.
    """
    split = satin_column._split_top_layer

    def split_and_tag(self: Any, stitch_group: Any, end_point: Any) -> Any:
        parts = split(self, stitch_group, end_point)
        for part in parts:
            part.add_tags(("satin_column", "satin_column_edge"))
        return parts

    satin_column._split_top_layer = split_and_tag


def _join_border_quickly(clamp_path: Any) -> None:
    """Beschleunigt große Füllflächen bei gleichen Stichen.

    Ink/Stitch 3.3.0 fügt den Rand einer Form Punkt für Punkt in Python zusammen, und das bei
    jedem Weg entlang des Rands. numpy erledigt das in einem Schritt.
    """

    def fix_starting_point(pieces: Any) -> Any:
        if len(pieces) != 3:  # der Rand wurde genau am Startpunkt geteilt
            return pieces
        start, middle, end = (shapely.get_coordinates(piece) for piece in pieces)
        return [shapely.LineString(middle), shapely.LineString(np.concatenate([end, start[1:]]))]

    clamp_path.fix_starting_point = fix_starting_point


def _remember_last[T](make: Callable[[Any], T]) -> Callable[[Any], T]:
    """Merkt sich, was ``make`` für die zuletzt benutzte Form ergab.

    Ink/Stitch reicht dieselbe Form immer als dasselbe Objekt weiter. Alle Punkte zu vergleichen, wie es
    ``lru_cache`` täte, wäre bei großen Formen selbst eine Bremse.
    """
    last: tuple[Any, T] | None = None

    def remember(shape: Any) -> T:
        nonlocal last
        if last is None or last[0] is not shape:
            last = (shape, make(shape))
        return last[1]

    return remember


def _clamp_quickly(clamp_path: Any, tatami_fill: Any) -> None:
    """Bereitet eine Füllfläche nur einmal für die Suche nach Wegen in ihr vor.

    Ink/Stitch 3.3.0 tut es für jeden Weg neu.
    """
    clamp = clamp_path.clamp_path_to_polygon

    @_remember_last
    def prepared(shape: Any) -> Any:
        return types.SimpleNamespace(
            boundary=shape.boundary,
            exterior=shape.exterior,
            interiors=list(shape.interiors),
            buffer=cache(shape.buffer),
        )

    tatami_fill.clamp_path_to_polygon = lambda path, shape: clamp(path, prepared(shape))


def _widen_exactly(tatami_fill: Any) -> None:
    """Verlängert jede Reihe genau um die Zugabe. Ink/Stitch 3.3.0 setzt den Rand aus runden Reihenenden zusammen."""

    def widen(shape: Any, angle: float, spacing: float, comp: Any, _percent: Any) -> Any:
        way = np.array([np.cos(angle), -np.sin(angle)]) * float(np.max(comp))
        parts = [shapely.affinity.translate(shape, *(sign * way)) for sign in (-1, 0, 1)]
        for ring in (shape.exterior, *shape.interiors):
            points = shapely.get_coordinates(ring)
            for start, end in itertools.pairwise(points):
                parts.append(shapely.Polygon([start - way, end - way, end + way, start + way]).buffer(0))
        area = tatami_fill.ensure_polygon(shapely.union_all(parts))
        holes = [hole for hole in area.interiors if shapely.Polygon(hole).area > spacing**2]  # ohne Splitter
        return shapely.Polygon(area.exterior, holes)

    tatami_fill.adjust_shape_for_pull_compensation = widen


def _tag_nodes_quickly(tatami_fill: Any) -> None:
    """Ordnet alle Punkte einer Füllfläche in einem Schritt ihrer Stelle auf dem Rand zu.

    Ink/Stitch 3.3.0 läuft dafür für jeden einzelnen Punkt zweimal den ganzen Rand ab.
    """

    @_remember_last
    def border(shape: Any) -> tuple[Any, ...]:
        """Alle Strecken des Rands: Suchbaum, Strecken, Nummer ihrer Linie und Weg vom Anfang der Linie bis dorthin."""
        pieces: list[Any] = []
        for line in shapely.get_parts(shape.boundary):
            points = shapely.get_coordinates(line)
            pieces.append(shapely.linestrings(np.stack([points[:-1], points[1:]], axis=1)))
        starts = [np.cumsum([0.0, *shapely.length(line)[:-1]]) for line in pieces]
        numbers = [np.full(len(line), number) for number, line in enumerate(pieces)]
        every: Any = np.concatenate(pieces)
        return shapely.STRtree(every), every, np.concatenate(numbers), np.concatenate(starts)

    def tag(graph: Any, shape: Any, nodes: Any) -> None:
        nodes = list(nodes)
        if not nodes:
            return
        tree, pieces, numbers, starts = border(shape)
        points = shapely.points(nodes)
        found, near = tree.query_nearest(points)
        nearest = np.full(len(nodes), len(pieces))
        np.minimum.at(nearest, found, near)  # bei gleichem Abstand gilt wie im Original die erste Strecke
        places = starts[nearest] + shapely.line_locate_point(pieces[nearest], points)
        for node, outline, place in zip(nodes, numbers[nearest].tolist(), places.tolist(), strict=True):
            graph.add_node(node, outline=outline, projection=place)

    tatami_fill.tag_nodes_with_outline_and_projection = tag


@cache
def load() -> Engine:
    """Importiert Ink/Stitch einmal je Prozess."""
    sys.path.insert(0, str(engine_dir()))
    sys.meta_path.insert(0, _WxFinder())

    # Eigene Einstellungen: Eine vorhandene Ink/Stitch-Installation darf das Ergebnis nicht
    # beeinflussen und wird nicht verändert. Der Zwischenspeicher ist aus: Er läge auf
    # der Platte und verliert die Markierungen der Stiche. Ink/Stitch liest die Einstellungen nur beim Import.
    # Den Ordner von Inkscape sucht es im fertigen Programm unter Windows mit win32api, das dort fehlt.
    with tempfile.TemporaryDirectory(prefix="truestitch-") as config:
        (Path(config) / "settings.json").write_text(json.dumps({"cache_size": 0}))
        with (
            patch.object(platformdirs, "user_config_dir", lambda *_args, **_kwargs: config),
            patch.dict(os.environ, INKSCAPE_PROFILE_DIR=config),
        ):
            elements = importlib.import_module("lib.elements")
            _keep_cover_tags(elements.SatinColumn)
            clamp_path = importlib.import_module("lib.utils.clamp_path")
            tatami_fill = importlib.import_module("lib.stitches.tatami_fill")
            _join_border_quickly(clamp_path)
            _clamp_quickly(clamp_path, tatami_fill)
            _tag_nodes_quickly(tatami_fill)
            _widen_exactly(tatami_fill)
            return Engine(
                inkex=importlib.import_module("inkex"),
                pystitch=importlib.import_module("pystitch"),
                pec=importlib.import_module("pystitch.PecWriter"),
                elements=elements,
                stitch_plan=importlib.import_module("lib.stitch_plan"),
                output=importlib.import_module("lib.output"),
                metadata=importlib.import_module("lib.metadata"),
                thread_color=importlib.import_module("lib.threads").ThreadColor,
                node_transform=importlib.import_module("lib.svg.path").get_node_transform,
                clip_area=importlib.import_module("lib.svg.clip")._clip_paths,
                error=importlib.import_module("lib.exceptions").InkstitchException,
                pixels_per_mm=importlib.import_module("lib.svg").PIXELS_PER_MM,
            )
