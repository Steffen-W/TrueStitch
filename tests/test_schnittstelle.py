"""Die Verbindung zu Ink/Stitch hält, was das Konzept braucht."""

import copy
import importlib
import importlib.metadata
import json
import math
from collections import Counter
from contextlib import nullcontext
from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from statistics import median

import numpy as np
import pytest
from shapely import LineString, Point, box
from shapely.ops import unary_union

from truestitch import digitize as steps
from truestitch import inkstitch, rules, sheet
from truestitch.check import compare
from truestitch.digitize import Result, digitize
from truestitch.plan import ColorBlock, Stitch, TooLargeError
from truestitch.profiles import DEFAULT_MATERIAL, PROFILE_DIR, Profiles, machine, materials
from truestitch.reader import read

ROOT = Path(__file__).parent.parent
TEST_SVG = Path(__file__).parent / "daten" / "schnittstelle.svg"


@pytest.fixture(scope="module")
def profiles() -> Profiles:
    return Profiles.load("tshirt_jersey")


@pytest.fixture(scope="module")
def result(profiles: Profiles) -> Result:
    return digitize(TEST_SVG, profiles)


def test_profile_names_the_installed_versions(profiles: Profiles) -> None:
    engine = profiles.digitizing["engine"]
    assert engine["version"] == inkstitch.VERSION
    assert engine["svg_version"] == inkstitch.SVG_VERSION
    assert engine["pystitch_version"] == importlib.metadata.version("pystitch")


def test_every_needle_point_knows_its_object(result: Result) -> None:
    assert {s.object_id for s in result.plan.needle_points()} == {"satin_schmal", "satin_breit", "flaeche"}


def test_layers_are_distinguishable(result: Result) -> None:
    """Die Reihenfolge ist frei: Ink/Stitch stickt bei geteilten Spalten einen Teil der Deckstiche vor der Unterlage."""
    for obj in result.plan.objects:
        assert {"underlay", "cover"} <= {s.layer for s in result.plan.needle_points(obj.id)}, obj.id


def test_underlay_follows_target_width(result: Result) -> None:
    assert [obj.underlay for obj in result.plan.objects] == [("center_walk",), ("contour",), ("fill",)]


def test_satin_cover_lies_on_the_edges(profiles: Profiles) -> None:
    """Deckstiche treffen nur die Kanten, auch wenn Ink/Stitch eine Spalte teilt. Ausnahme: der Teilungspunkt."""
    plan = digitize(ROOT / "beispiele" / "truestitch.svg", profiles).plan
    beam = next(obj for obj in plan.objects if obj.id == "t_balken")
    assert beam.target_width_mm is not None
    ys = [s.y_mm for s in plan.needle_points("t_balken", "cover")]
    half = beam.target_width_mm / 2 + beam.pull_comp_mm_per_side
    center = (max(ys) + min(ys)) / 2
    off_edge = [y for y in ys if abs(abs(y - center) - half) > 0.01]
    assert len(off_edge) <= 2, off_edge


@pytest.mark.parametrize("object_id", ["satin_schmal", "satin_breit"])
def test_satin_is_target_width_plus_compensation(result: Result, object_id: str) -> None:
    """SVG -> mm: Lage und Breite stimmen, die Kompensation wirkt genau einmal je Seite."""
    obj = next(o for o in result.plan.objects if o.id == object_id)
    assert obj.target_width_mm is not None
    xs = [s.x_mm for s in result.plan.needle_points(object_id, "cover")]
    assert max(xs) - min(xs) == pytest.approx(obj.target_width_mm + 2 * obj.pull_comp_mm_per_side, abs=0.01)
    assert (max(xs) + min(xs)) / 2 == pytest.approx({"satin_schmal": 5, "satin_breit": 9}[object_id], abs=0.01)


def test_gap_is_jumped_and_cut_is_kept(result: Result) -> None:
    red, blue = result.plan.blocks
    assert (red.color, blue.color) == ("#d02020", "#2040c0")
    before_gap = max(i for i, s in enumerate(red.stitches) if s.object_id == "satin_schmal")
    after_gap = min(i for i, s in enumerate(red.stitches) if s.object_id == "satin_breit")
    assert "jump" in [s.command for s in red.stitches[before_gap + 1 : after_gap]]
    assert "trim" in [s.command for s in red.stitches]


@pytest.mark.parametrize("svg", [TEST_SVG, ROOT / "beispiele" / "truestitch.svg"], ids=lambda p: p.stem)
def test_pes_matches_plan_and_export_is_repeatable(svg: Path, profiles: Profiles, tmp_path: Path) -> None:
    files = [tmp_path / "a.pes", tmp_path / "b.pes"]
    plans = []
    for file in files:
        run = digitize(svg, profiles)
        run.write(file)
        plans.append(run.plan)
        assert compare(run.plan, file) == []
    assert plans[0] == plans[1]
    assert files[0].read_bytes() == files[1].read_bytes()


def test_check_notices_a_moved_stitch(result: Result, tmp_path: Path) -> None:
    """Ohne diesen Test wüssten wir nicht, ob der Vergleich überhaupt etwas findet."""
    pes = tmp_path / "a.pes"
    result.write(pes)
    first, *others = result.plan.blocks
    stitches = list(first.stitches)
    old = stitches[20]
    stitches[20] = Stitch(old.x_mm + 0.2, old.y_mm, old.command, old.layer, old.object_id)
    moved = replace(result.plan, blocks=(ColorBlock(first.color, tuple(stitches)), *others))
    assert len(compare(moved, pes)) == 1


def test_check_notices_missing_jumps_and_color_changes(result: Result, tmp_path: Path) -> None:
    pes = tmp_path / "a.pes"
    result.write(pes)
    for command, message in [("jump", "Sprünge"), ("color_change", "Farbwechsel")]:
        blocks = tuple(
            ColorBlock(b.color, tuple(s for s in b.stitches if s.command != command)) for b in result.plan.blocks
        )
        assert any(message in problem for problem in compare(replace(result.plan, blocks=blocks), pes))


def test_check_notices_other_thread_colors(result: Result, tmp_path: Path) -> None:
    pes = tmp_path / "a.pes"
    result.write(pes)
    blocks = tuple(replace(block, color="#abcdef") for block in result.plan.blocks)
    assert [p.split(" ab ")[0] for p in compare(replace(result.plan, blocks=blocks), pes)] == ["Garnfarben verschieden"]


def test_similar_colors_and_stops_pass_the_check(profiles: Profiles, tmp_path: Path) -> None:
    """Ähnliche Farben fallen in der Garnpalette nicht zusammen, und ein Halt ist kein Farbwechsel."""
    colors = ["#d02020", "#d02020", "#c81e1e", "#d02020"]
    shapes = [f'<rect x="{12 * i}" width="12" height="8" fill="{color}"/>' for i, color in enumerate(colors)]
    shapes[0] = shapes[0].replace("/>", ' inkstitch:stop_after="true"/>')
    result = digitize(_draw(tmp_path, "".join(shapes)), profiles)
    result.write(tmp_path / "a.pes")
    assert [s.command for s in result.plan.stitches() if s.command in ("stop", "color_change")] == [
        "stop",
        "color_change",
        "color_change",
    ]


@pytest.mark.parametrize("stops", ["1000", "0100", "0001", "1111"])
def test_stop_after_any_shape_passes_the_check(profiles: Profiles, tmp_path: Path, stops: str) -> None:
    shapes = [
        f'<rect x="{10 * i}" width="10" height="8" fill="{color}" inkstitch:stop_after="{"true" if stop == "1" else "false"}"/>'
        for i, (color, stop) in enumerate(zip(["red", "red", "blue", "red"], stops, strict=True))
    ]
    result = digitize(_draw(tmp_path, "".join(shapes)), profiles)
    result.write(tmp_path / "a.pes")
    planned = [s.command for s in result.plan.stitches() if s.command in ("stop", "color_change")]
    assert planned == ["stop"] * int(stops[0]) + ["color_change"] * 2


def test_too_many_colors_are_refused(profiles: Profiles, tmp_path: Path) -> None:
    shapes = [f'<rect x="{i % 8 * 5}" y="{i // 8 * 4}" width="4" height="3" fill="#{i:02x}00ff"/>' for i in range(65)]
    with pytest.raises(ValueError, match="65 Farben"):
        digitize(_draw(tmp_path, "".join(shapes)), profiles)
    result = digitize(_draw(tmp_path, "".join(shapes[:64])), profiles)
    result.write(tmp_path / "a.pes")


def test_only_refused_shapes_are_explained(profiles: Profiles, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="zu breit für Satin"):
        digitize(_draw(tmp_path, '<path d="M10 20H30" stroke="red" stroke-width="12"/>'), profiles)


FAR_LINE = '<path d="M500 0V20" stroke="red" stroke-width="8"/>'  # zu breit für Satin


def test_skipped_line_does_not_count_for_the_size(profiles: Profiles, tmp_path: Path) -> None:
    plan = digitize(_draw(tmp_path, SQUARE + FAR_LINE), profiles).plan
    assert len(plan.objects) == len(plan.skipped) == 1


def test_only_refused_shapes_that_are_too_large_get_a_width(profiles: Profiles, tmp_path: Path) -> None:
    """Kleiner gestickt sind die Linien womöglich schmal genug."""
    svg = _draw(tmp_path, FAR_LINE + FAR_LINE.replace("500", "10"))
    with pytest.raises(TooLargeError) as refusal:
        digitize(svg, profiles)
    assert len(digitize(svg, profiles, refusal.value.fitting_width_mm).plan.objects) == 2

    # Passend zur Maschine wäre diese Linie immer noch zu breit für Satin.
    svg = _draw(tmp_path, '<path d="M10 10H400" stroke="red" stroke-width="20"/>')
    with pytest.raises(TooLargeError) as refusal:
        digitize(svg, profiles)
    [line] = digitize(svg, profiles, refusal.value.fitting_width_mm).plan.objects
    assert line.type == "satin"


@pytest.mark.parametrize(
    ("width", "height", "shape"),
    [
        (600, 330, '<path d="M20 10h20v20h-20Z M554 302h20v20h-20Z"/>'),  # Flächen, nur an den Ecken, das geht schnell
        (300, 900, '<path d="M50 20V880" stroke="red" stroke-width="20"/>'),  # hochkant, die Linie zählt mit
        (400, 400, '<path d="M10 10L390 390" stroke="red" stroke-width="1"/>'),
        # Die dicke Linie wird erst beim Verkleinern schmal genug für Satin und zählt dann mit.
        (700, 80, '<path d="M10 10H480" stroke="red"/><path d="M10 40H690" stroke="red" stroke-width="8"/>'),
    ],
)
def test_suggested_width_fits(width: int, height: int, shape: str, profiles: Profiles, tmp_path: Path) -> None:
    svg = tmp_path / "a.svg"
    svg.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}mm" height="{height}mm" '
        f'viewBox="0 0 {width} {height}">{shape}</svg>'
    )
    with pytest.raises(TooLargeError, match="schafft höchstens") as refusal:
        digitize(svg, profiles)
    result = digitize(svg, profiles, refusal.value.fitting_width_mm)
    assert not sheet.describe(result.plan, profiles)["hoop"]["is_tight"]
    long, short = machine()["max_pattern_mm"]
    size = sorted(result.plan.size_mm())
    assert max(size[1] / long, size[0] / short) > 0.9  # und nicht unnötig klein


def test_tiny_page_gets_no_width(profiles: Profiles, tmp_path: Path) -> None:
    svg = tmp_path / "a.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="2mm" height="2mm" viewBox="0 0 2 2">'
        '<rect width="2000" height="1000"/></svg>'
    )
    with pytest.raises(TooLargeError, match="Seite an die Zeichnung anpassen") as refusal:
        digitize(svg, profiles)
    assert refusal.value.fitting_width_mm is None


def test_jumps_must_fit_the_frame_too(profiles: Profiles, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    result = digitize(_draw(tmp_path, SQUARE), profiles)
    far = ColorBlock("#ff0000", (*result.plan.blocks[0].stitches, Stitch(300, 0, "jump", None, None)))
    monkeypatch.setattr("truestitch.digitize._convert", lambda *_: (far,))
    with pytest.raises(ValueError, match="schafft höchstens"):
        digitize(tmp_path / "a.svg", profiles)


def test_almost_equal_needle_points_are_no_difference(profiles: Profiles, tmp_path: Path) -> None:
    """Hier liegen zwei Einstiche fast aufeinander und genau auf einer Rundungsgrenze der PES."""
    outline = (
        "M34.27713154132272 28.83217867833077 L34.110693206483646 28.62565471382533 L32.13581950016905 "
        "29.131535032421784 L30.47855570614479 29.556056931436732 L31.32759950417468 32.870584519485256 "
        "L33.78026734484406 32.24231326108436 L34.96609057596788 33.07513474501747 L36.02607836364973 "
        "31.9591143098621 L37.20423658982132 30.718676758096127 L34.72336148628938 28.362360305752944Z"
    )
    svg = _draw(tmp_path, f"<path d='{outline}'/>")
    svg.write_text(svg.read_text().replace('"40mm"', '"80mm"').replace("0 0 40 40", "0 0 80 80"))
    digitize(svg, profiles).write(tmp_path / "a.pes")


def test_failed_export_keeps_the_old_file(result: Result, tmp_path: Path) -> None:
    pes = tmp_path / "a.pes"
    pes.write_bytes(b"alt")
    wrong = replace(result, plan=replace(result.plan, blocks=result.plan.blocks[:1]))
    with pytest.raises(ValueError, match="entspricht nicht"):
        wrong.write(pes)
    assert pes.read_bytes() == b"alt"
    assert list(tmp_path.iterdir()) == [pes]


@pytest.mark.parametrize("suffix", [".dst", ".exp"])
@pytest.mark.parametrize("data", [b"", b"\x80\x04\x05\x05"])  # nichts, nur ein Sprung (EXP)
def test_file_without_stitches_is_refused(tmp_path: Path, suffix: str, data: bytes) -> None:
    path = tmp_path / f"a{suffix}"
    path.write_bytes(data)
    with pytest.raises(ValueError, match="keine Stiche"):
        read(path)


def _draw(folder: Path, content: str) -> Path:
    svg = folder / "a.svg"
    names = 'xmlns="http://www.w3.org/2000/svg" xmlns:inkstitch="http://inkstitch.org/namespace"'
    svg.write_text(f'<svg {names} width="40mm" height="40mm" viewBox="0 0 40 40">{content}</svg>', encoding="utf-8")
    return svg


LINE = 'fill="none" stroke="#000"'


def test_profile_values_reach_the_stitches(profiles: Profiles, tmp_path: Path) -> None:
    """Mit Werten, die Ink/Stitch nicht von sich aus nimmt. Sonst fiele ein falscher Attributname nicht auf."""
    material = copy.deepcopy(profiles.material) | {"fill_spacing_mm": 0.8}
    digitizing = copy.deepcopy(profiles.digitizing)
    digitizing["running"]["stitch_length_mm"] = 3.0
    digitizing["fill"]["max_stitch_length_mm"] = 2.5
    digitizing["satin"]["zigzag_spacing_mm"] = 1.0
    digitizing["underlay"]["contour_inset_mm"] = 0.7
    svg = _draw(
        tmp_path,
        f'<path id="lauf" d="M5 5H35" {LINE} stroke-width="0.5"/>'
        f'<path id="satin" d="M5 10V30" {LINE} stroke-width="3"/>'
        '<rect id="flaeche" x="15" y="10" width="20" height="20"/>',
    )
    plan = digitize(svg, Profiles(material, digitizing)).plan

    run = [s.x_mm for s in plan.needle_points("lauf", "cover")]
    # Ink/Stitch teilt die 30 mm gleichmäßig auf, von sich aus in Stiche von 2,5 mm.
    assert 2.6 < median(abs(b - a) for a, b in pairwise(run)) <= 3

    fill = plan.needle_points("flaeche", "cover")
    # Eine Reihe hat viele Stiche auf gleicher Höhe, Wege zwischen den Reihen nicht.
    heights = Counter(round(s.y_mm, 2) for s in fill)
    rows = sorted(y for y, count in heights.items() if count >= 5)
    assert median(b - a for a, b in pairwise(rows)) == pytest.approx(0.8, abs=0.02)
    assert max(math.dist((a.x_mm, a.y_mm), (b.x_mm, b.y_mm)) for a, b in pairwise(fill)) < 2.6

    left = sorted({round(s.y_mm, 2) for s in plan.needle_points("satin", "cover") if s.x_mm < 4})
    assert median(b - a for a, b in pairwise(left)) == pytest.approx(1, abs=0.02)

    # Kontur-Unterlage: 0,7 mm innerhalb der 3 mm breiten Linie, nicht in der Mitte
    assert median(abs(s.x_mm - 5) for s in plan.needle_points("satin", "underlay")) == pytest.approx(0.8, abs=0.01)


def test_line_of_several_pieces_is_not_one_wide_column(profiles: Profiles, tmp_path: Path) -> None:
    svg = _draw(tmp_path, f'<path id="a" d="m5 5v10m15 0v-10" {LINE} stroke-width="2"/>')
    plan = digitize(svg, profiles).plan
    assert [obj.id for obj in plan.objects] == ["a-1", "a-2"]
    for obj, center in zip(plan.objects, (5, 20), strict=True):
        assert all(abs(s.x_mm - center) < 1.5 for s in plan.needle_points(obj.id, "cover"))


def test_settings_inside_the_svg_do_not_change_the_result(profiles: Profiles, tmp_path: Path) -> None:
    line = f'<path id="a" d="M5 5V15" {LINE} stroke-width="2"'
    plain = digitize(_draw(tmp_path, line + "/>"), profiles).plan
    settings = 'inkstitch:pull_compensation_percent="50" inkstitch:satin_method="e_stitch"'
    metadata = "<metadata><inkstitch:min_stitch_len_mm>2</inkstitch:min_stitch_len_mm></metadata>"
    assert digitize(_draw(tmp_path, f"{metadata}{line} {settings}/>"), profiles).plan == plain


def test_only_visible_shapes_are_stitched(profiles: Profiles, tmp_path: Path) -> None:
    shape = 'd="M20 5V15" fill="none" stroke="#000" stroke-width="2"'
    hidden = "".join(
        [
            f'<path {shape} visibility="hidden"/>',
            f'<path {shape} stroke-opacity="0"/>',
            f'<path {shape} style="stroke-width:0"/>',
            f'<g opacity="0"><path {shape}/></g>',
            f"<symbol><path {shape}/></symbol>",
        ]
    )
    svg = _draw(tmp_path, f'{hidden}<path id="a" d="M5 5V15" {LINE} stroke-width="2"/>')
    assert [obj.id for obj in digitize(svg, profiles).plan.objects] == ["a"]


def _outline(profiles: Profiles, folder: Path, content: str) -> tuple[list[float], str]:
    """Umriss der Stiche und Farbe, um zwei Schreibweisen derselben Zeichnung zu vergleichen."""
    plan = digitize(_draw(folder, content), profiles).plan
    points = [(s.x_mm, s.y_mm) for s in plan.needle_points()]
    xs, ys = zip(*points, strict=True)
    return [round(v, 2) for v in (min(xs), max(xs), min(ys), max(ys), len(points))], plan.blocks[0].color


BAR = '<path d="M5 10H25" fill="none" stroke="red" stroke-width="2"/>'
SQUARE = '<rect x="10" y="10" width="20" height="10" fill="red"/>'


@pytest.mark.parametrize(
    ("content", "same_as"),
    [
        ('<line x1="5" y1="10" x2="25" y2="10" stroke="red" stroke-width="2"/>', BAR),  # ohne fill="none"
        ('<path d="M5 10H25" stroke="#ff0000ff" fill="transparent" stroke-width="2"/>', BAR),
        ('<path d="M5 10H25" stroke="red" fill="rgba(0,0,0,0)" style="stroke-width:5%"/>', BAR),
        ('<g transform="translate(5 10) rotate(90) scale(2)"><path d="M0 0V-10" stroke="red"/></g>', BAR),
        (SQUARE.replace("red", "rgb(100%,0%,0%)"), SQUARE),
        (SQUARE.replace("red", "rgb(255 0 0 / 50%)"), SQUARE),
        ("<style>path{fill:none!important}</style>" + BAR.replace('fill="none"', ""), BAR),
        ('<g color="red">' + SQUARE.replace('"red"', '"currentColor"') + "</g>", SQUARE),
        ('<rect x="25%" y="25%" width="50%" height="25%" fill="red"/>', SQUARE),
        (SQUARE + '<rect width="0" height="5"/>', SQUARE),
        (SQUARE + '<rect width="9" height="9" fill="#00000000"/>', SQUARE),
        (
            '<clipPath id="c"><rect width="5" height="5"/></clipPath>'
            + SQUARE
            + SQUARE.replace("/>", ' clip-path="url(#c)"/>'),
            SQUARE,
        ),
        (
            '<linearGradient id="g"><stop stop-color="red"/></linearGradient>' + SQUARE.replace('"red"', '"url(#g)"'),
            SQUARE,
        ),
    ],
)
def test_same_picture_gives_same_stitches(profiles: Profiles, tmp_path: Path, content: str, same_as: str) -> None:
    assert _outline(profiles, tmp_path, content) == _outline(profiles, tmp_path, same_as)


@pytest.mark.parametrize(
    ("path", "has_hole"),
    [
        ('d="M5 5H35V35H5Z M15 15H25V25H15Z"', False),
        ('d="M5 5H35V35H5Z M15 15H25V25H15Z" fill-rule="evenodd"', True),
        ('d="M5 5H35V35H5Z M15 15V25H25V15Z"', True),  # gegenläufig
        ('d="M5 5H25V25H5Z M15 15H35V35H15Z"', False),  # Überlappung
        ('transform="translate(40) scale(-1 1)" d="M5 5H25V25H5Z M15 15H35V35H15Z"', False),
    ],
)
def test_fill_rule_decides_about_holes(profiles: Profiles, tmp_path: Path, path: str, has_hole: bool) -> None:
    plan = digitize(_draw(tmp_path, f"<path {path}/>"), profiles).plan
    in_the_middle = [s for s in plan.needle_points(layer="cover") if abs(s.x_mm - 20) < 3.5 and abs(s.y_mm - 20) < 3.5]
    assert bool(in_the_middle) is not has_hole


CLIP = '<clipPath id="c"><rect x="10" y="10" width="20" height="10"/></clipPath>'
BIG = '<rect width="40" height="40" fill="red" clip-path="url(#c)"/>'


@pytest.mark.parametrize(
    "content",
    [
        f"<defs>{CLIP}</defs>{BIG}",
        f'<g transform="translate(-60 -30)"><g transform="translate(60 30)">{CLIP}{BIG}</g></g>',  # wie von Affinity
        CLIP.replace('id="c"', 'id="c" transform="translate(5 5)"').replace('x="10" y="10"', 'x="5" y="5"') + BIG,
        CLIP.replace("</clip", '<rect x="12" y="12" width="5" height="5"/></clip') + BIG,  # Überlappung ist kein Loch
        '<defs><rect id="u" x="10" y="10" width="20" height="10"/></defs>'
        '<clipPath id="c"><use href="#u"/></clipPath>' + BIG,  # wie von Illustrator
        CLIP.replace("><rect", "><!-- Kommentar --><title>t</title><rect") + BIG,
        CLIP.replace('x="10" y="10" width="20" height="10"', 'x="25%" y="25%" width="50%" height="25%"') + BIG,
        CLIP.replace("</clip", '<rect width="40" height="40" display="none"/></clip') + BIG,
        '<clipPath id="c"><path d="M10 10H30V20H10Z M12 12H20V18H12Z"/></clipPath>' + BIG,  # nonzero: kein Loch
        '<defs><rect id="u" width="10" height="5" transform="scale(2)"/></defs>'
        '<clipPath id="c"><use href="#u" x="25%" y="10"/></clipPath>' + BIG,
        CLIP.replace("</clip", '<g><rect width="40" height="40"/></g></clip') + BIG,  # Gruppen gelten hier nicht
        CLIP + BIG.replace('clip-path="url(#c)"', """style="clip-path:url('#c')" """),
    ],
)
def test_clip_lies_where_it_is_drawn(profiles: Profiles, tmp_path: Path, content: str) -> None:
    (left, right, top, bottom, count), _ = _outline(profiles, tmp_path, content)
    (*_, plain), _ = _outline(profiles, tmp_path, SQUARE)
    assert (left, right, top, bottom) == pytest.approx((10, 30, 10, 20), abs=0.6)
    assert count == pytest.approx(plain, rel=0.05)


def test_open_triangle_clips(profiles: Profiles, tmp_path: Path) -> None:
    clip = '<clipPath id="c"><path d="M10 10H30L20 30{end}"/></clipPath>' + BIG
    open_, closed = (_outline(profiles, tmp_path, clip.replace("{end}", end)) for end in ("", "Z"))
    assert open_ == closed
    assert open_[0][1] < 31


@pytest.mark.parametrize("effect", ["hide_clip", "flatten", "inverse"])
def test_clip_effect_of_inkscape_changes_nothing(profiles: Profiles, tmp_path: Path, effect: str) -> None:
    ink = 'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"'
    lpe = f'<defs><inkscape:path-effect {ink} id="e" effect="powerclip" {effect}="true"/></defs>'
    shape = BIG.replace("<rect", f'<rect {ink} inkscape:path-effect="#e"')
    assert _outline(profiles, tmp_path, lpe + CLIP + shape) == _outline(profiles, tmp_path, CLIP + BIG)


@pytest.mark.parametrize(
    "shape", ['<rect x="30" y="10" width="0.1" height="5"/>', '<path d="M30 15H38" stroke="red" fill="none"/>']
)
def test_shape_only_touching_the_clip_is_hidden(profiles: Profiles, tmp_path: Path, shape: str) -> None:
    content = f'{CLIP}<g clip-path="url(#c)"><rect id="r" width="40" height="40"/>{shape}</g>'
    assert [obj.id for obj in digitize(_draw(tmp_path, content), profiles).plan.objects] == ["r"]


@pytest.mark.parametrize("length", ["0", "0.01"])
def test_dot_of_an_icon_becomes_a_circle(profiles: Profiles, tmp_path: Path, length: str) -> None:
    line = (
        f'<path id="i" d="M20 5V15M20 25h{length}" fill="none" stroke="red" stroke-width="3" stroke-linecap="round"/>'
    )
    plan = digitize(_draw(tmp_path, line), profiles).plan
    assert [(obj.id, obj.type) for obj in plan.objects] == [("i-1", "satin"), ("i-2", "fill")]
    assert all(math.dist((s.x_mm, s.y_mm), (20, 25)) < 2.2 for s in plan.needle_points("i-2"))


def test_open_shape_inside_a_clip_is_kept(profiles: Profiles, tmp_path: Path) -> None:
    clip = '<clipPath id="c"><rect width="40" height="40"/></clipPath>'
    plan = digitize(_draw(tmp_path, f'{clip}<path id="t" d="M10 10H20V20" clip-path="url(#c)"/>'), profiles).plan
    assert plan.needle_points("t")


@pytest.mark.parametrize(
    "inner",
    [
        "",
        "<!-- leer --><title>t</title>",
        '<rect width="5" height="5"/>',
        '<rect width="40" height="40" display="none"/>',
    ],
)
def test_clip_without_common_area_hides_the_shape(profiles: Profiles, tmp_path: Path, inner: str) -> None:
    other = f'<clipPath id="d">{inner}</clipPath>'
    content = f'{other}{CLIP}<g clip-path="url(#d)">{BIG}</g><rect id="r" y="30" width="5" height="5"/>'
    assert [obj.id for obj in digitize(_draw(tmp_path, content), profiles).plan.objects] == ["r"]


@pytest.mark.parametrize(
    "size", ['width="40mm"', 'height="80mm" preserveAspectRatio="none"', 'width="40mm" height="100%"']
)
def test_missing_side_follows_the_viewbox(profiles: Profiles, tmp_path: Path, size: str) -> None:
    svg = tmp_path / "a.svg"
    svg.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 80" {size}>{SQUARE}</svg>')
    assert digitize(svg, profiles).plan.page_mm == pytest.approx((40, 80))


def test_new_names_do_not_collide(profiles: Profiles, tmp_path: Path) -> None:
    lines = '<path id="a" d="M5 5H15M5 10H15" stroke="red" stroke-width="2"/><path id="a-1" d="M5 20H15" stroke="red"/>'
    names = [obj.id for obj in digitize(_draw(tmp_path, lines), profiles).plan.objects]
    assert names == ["a-1_", "a-2", "a-1"]


@pytest.mark.parametrize("stroke", ["", 'stroke="blue" stroke-width="0"', 'stroke="#0000"'])
def test_dashes_do_not_matter_without_a_line(profiles: Profiles, tmp_path: Path, stroke: str) -> None:
    assert digitize(_draw(tmp_path, f'<g stroke-dasharray="3 2" {stroke}>{SQUARE}</g>'), profiles).plan.objects


@pytest.mark.parametrize(("height", "is_refused"), [("40mm", False), ("80mm", True)])
def test_distorted_page_is_refused(profiles: Profiles, tmp_path: Path, height: str, is_refused: bool) -> None:
    svg = tmp_path / "a.svg"
    size = f'width="40mm" height="{height}" viewBox="0 0 40 40" preserveAspectRatio="none"'
    svg.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" {size}>{SQUARE}</svg>')
    with pytest.raises(ValueError, match="verzerrt") if is_refused else nullcontext():
        digitize(svg, profiles)


def test_equal_names_keep_their_own_style(profiles: Profiles, tmp_path: Path) -> None:
    style = "<style>#a{fill:red} path:nth-of-type(2){fill:blue}</style>"
    svg = _draw(tmp_path, f'{style}<path id="a" d="M5 5H15V15Z"/><path id="b" d="M20 5H30V15Z"/>')
    assert [obj.color for obj in digitize(svg, profiles).plan.objects] == ["#ff0000", "#0000ff"]


def test_shapes_get_stable_unique_names(profiles: Profiles, tmp_path: Path) -> None:
    line = f'{LINE} stroke-width="2"'
    svg = _draw(
        tmp_path, f'<path id="a" d="M5 5V15" {line}/><path id="a" d="M9 5V15" {line}/><path d="M15 5V15" {line}/>'
    )
    assert [obj.id for obj in digitize(svg, profiles).plan.objects] == ["a", "form2", "form3"]


@pytest.mark.parametrize("width_mm", [0, -40, math.nan, math.inf])
def test_impossible_width_is_refused(profiles: Profiles, width_mm: float) -> None:
    with pytest.raises(ValueError, match="größer als 0"):
        digitize(TEST_SVG, profiles, width_mm)


def test_border_is_joined_as_in_inkstitch() -> None:
    """Die schnellere Fassung ergibt dieselben Punkte wie die ursprüngliche."""
    inkstitch.load()
    pieces = [LineString(points) for points in ([(0, 0), (1, 0)], [(2, 0), (2, 2)], [(1, 2), (0, 2), (0, 0)])]
    fix_starting_point = importlib.import_module("lib.utils.clamp_path").fix_starting_point
    middle, joined = fix_starting_point(pieces)
    assert list(middle.coords) == [(2, 0), (2, 2)]
    assert list(joined.coords) == [(1, 2), (0, 2), (0, 0), (1, 0)]
    assert fix_starting_point(pieces[:2]) == pieces[:2]


def test_faster_fill_steps_match_inkstitch() -> None:
    inkstitch.load()
    clamp_path = importlib.import_module("lib.utils.clamp_path").clamp_path_to_polygon
    fill = importlib.import_module("lib.stitches.tatami_fill")
    holes = [Point(x, 20).buffer(6) for x in (12, 28)]
    shape = box(0, 0, 40, 40).difference(unary_union(holes))
    nodes = [(x, y) for x in np.linspace(0, 40, 41).tolist() for y in (0.0, 13.7, 20.0, 40.0)]  # auch gleich weite
    graph = fill.networkx.MultiGraph()
    fill.tag_nodes_with_outline_and_projection(graph, shape, nodes)
    for node in nodes:
        outline = fill.which_outline(shape, node)
        assert graph.nodes[node] == {"outline": outline, "projection": fill.project(shape, node, outline)}
    for start, end in pairwise(nodes):
        path = [fill.InkstitchPoint(*point) for point in (start, (20, 20), end)]
        assert fill.clamp_path_to_polygon(path, shape) == clamp_path(path, shape)


def test_only_changed_shapes_are_computed_again(
    profiles: Profiles, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def stitch(target: Profiles, width: int) -> Result:
        fills = f"<rect width='{width}' height='9' fill='red'/><rect y='15' width='20' height='9' fill='blue'/>"
        return digitize(_draw(tmp_path, f"{fills}<path d='M0 30H20' stroke='red' stroke-width='.3'/>"), target)

    denser = profiles.changed({"fill_spacing_mm": 0.5})
    stitch(profiles, 20)
    # Gestickt wird erst Rot, dann Blau. Die Linie bleibt immer gleich, bei neuer Breite auch die blaue Fläche.
    for target, width, unchanged in [(profiles, 20, 3), (profiles, 30, 2), (denser, 30, 1)]:
        before = steps._finished
        warm = stitch(target, width)
        assert len(before.keys() & steps._finished.keys()) == unchanged
        monkeypatch.setattr(steps, "_finished", {})
        assert warm.plan == stitch(target, width).plan


def test_width_scales_the_drawing(profiles: Profiles) -> None:
    plan = digitize(TEST_SVG, profiles, width_mm=80).plan
    assert [obj.target_width_mm for obj in plan.objects] == [3.2, 6.0, None]


def test_too_wide_line_is_skipped(profiles: Profiles) -> None:
    plan = digitize(TEST_SVG, profiles, width_mm=100).plan
    assert "satin_breit" not in {obj.id for obj in plan.objects}
    assert [part.problem for part in plan.skipped] == ["Eine Linie ist zu breit für Satin."]


@pytest.mark.parametrize(
    "size",
    ['viewBox="10 20 40 30" width="40mm" height="30mm"', 'viewBox="10 20 40 30" width="80mm" height="30mm"'],
)
def test_stitches_lie_on_the_drawing(profiles: Profiles, tmp_path: Path, size: str) -> None:
    """Auch wenn der viewBox nicht bei 0/0 beginnt."""
    svg = tmp_path / "a.svg"
    line = '<path id="a" d="M 15 25 V 45" fill="none" stroke="red" stroke-width="2"/>'
    svg.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" {size}>{line}</svg>')
    for width_mm, center in [(None, 5), (80, 10)]:
        plan = digitize(svg, profiles, width_mm).plan
        xs = [s.x_mm for s in plan.needle_points("a", "cover")]
        assert (max(xs) + min(xs)) / 2 == pytest.approx(center, abs=0.01)
        assert plan.page_mm == pytest.approx((2 * center * 4, 2 * center * 3))


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("", "keine gültige SVG"),
        ("kein XML", "keine gültige SVG"),
        ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 9 9'/>", "keine stickbaren Formen"),
    ],
)
def test_unusable_svg_is_explained(profiles: Profiles, tmp_path: Path, content: str, message: str) -> None:
    svg = tmp_path / "a.svg"
    svg.write_text(content)
    with pytest.raises(ValueError, match=message):
        digitize(svg, profiles)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("<text id='t'>A</text>", "Objekt in Pfad umwandeln"),
        ("<image id='i' width='9' height='9'/>", "Bitmap nachzeichnen"),
        ("<defs><path id='p' d='M0 0H9V9Z'/></defs><use id='u' href='#p'/>", "Klon"),
        ("<path id='p' d='M0 0H5V5Z' fill='red' stroke='blue'/>", "Füllung und Kontur"),
        ("<svg id='s'><path d='M0 0H5V5Z'/></svg>", "SVG in der SVG"),
        ("<linearGradient id='g'><stop/><stop/></linearGradient><path d='M0 0H5V5Z' fill='url(#g)'/>", "Verläufe"),
        ("<path d='M5 5V9M8 5V9' fill='none' stroke='red' inkstitch:satin_column='true'/>", "Fertige Satinspalten"),
        ("<rect width='0.1' height='0.1'/>", "zu klein"),
        ("<path d='M5 5 Q'/>", "keine stickbaren Formen"),
        ("<circle cx='9' cy='9' r='1' fill='none' stroke='red' stroke-width='5'/>", "zu eng"),
        (f"<mask id='m'/><g mask='url(#m)'>{SQUARE}</g>", "Masken"),
        (f"<clipPath id='c'><rect width='15' height='40'/></clipPath><g clip-path='url(#c)'>{BAR}</g>", "Beschnittene"),
        (BAR.replace("/>", " stroke-dasharray='3 2'/>"), "Gestrichelte"),
        (BAR.replace('"2"', '"0.5"').replace("/>", " stroke-dasharray='3 5'/>"), "Gestrichelte"),
        (f"<filter id='x'><feOffset dx='10'/></filter><g filter='url(#x)'>{SQUARE}</g>", "Filter"),
        (f"<g transform='scale(1 1.5)'>{BAR}</g>", "verzerrten"),
        (BAR.replace("/>", " vector-effect='non-scaling-stroke'/>"), "verzerrten"),
        (BAR.replace("/>", " marker-end='url(#m)'/>"), "Pfeilspitzen"),
        (SQUARE.replace("/>", " style='clip-path:circle(5px)'/>"), "Art der Beschneidung"),
        (f"<clipPath id='c'><text>A</text></clipPath><g clip-path='url(#c)'>{SQUARE}</g>", "Art der Beschneidung"),
        (CLIP.replace("/></clip", " clip-path='url(#d)'/></clip") + BIG, "Art der Beschneidung"),
        (
            "<defs><rect id='u' width='9' height='9'/></defs>"
            "<clipPath id='c'><use href='#u' clip-path='url(#d)'/></clipPath>" + BIG,
            "Art der Beschneidung",
        ),
        (f"<g style='transform:scale(2)'>{SQUARE}</g>", "CSS"),
        ("<foreignObject id='f'/>", "Text"),
        (SQUARE.replace("red", "var(--c)"), "nicht lesbar"),
        (BAR.replace('"2"', '"calc(1px + 2px)"'), "Strichbreite"),
        (BAR.replace("H25", "h0.1"), "zu kurz"),
        ("<text>&nbsp;</text>", "keine gültige SVG"),
        ("<rect width='300' height='20'/>", "300 × 20 mm.*260 × 160"),
    ],
)
def test_unstitchable_shape_is_explained(profiles: Profiles, tmp_path: Path, content: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        digitize(_draw(tmp_path, content), profiles)


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        ("<text x='3' y='30'>A</text>", "Text"),
        ("<image id='i' x='5' y='25' width='9' height='9'/>", "Bilder"),
        ("<svg><path d='M0 0H5V5Z'/></svg>", "SVG in der SVG"),
        ("<path d='M5 25H9V29Z' fill='red' stroke='blue'/>", "Füllung und Kontur"),
        ("<rect x='5' y='25' width='0.1' height='0.1'/>", "zu klein"),
        ("<path d='M5 25H20' fill='none' stroke='red' stroke-width='9'/>", "zu breit"),
        ("<path d='M5 25H5.1' fill='none' stroke='red' stroke-width='2'/>", "zu kurz"),
        ("<path d='M5 25V29M8 25V29' fill='none' stroke='red' inkstitch:satin_column='true'/>", "Fertige Satinspalten"),
        ("<path d='M5 25H9V29Z' fill='var(--c)'/>", "nicht lesbar"),
        ("<path d='M5 25H9V29Z' fill='#gggg'/>", "nicht lesbar"),
        ("<path d='M5 25H9V29Z' fill='rgb(1 2)'/>", "nicht lesbar"),
        ("<path d='M5 25H9V29Z' fill='device-cmyk(1,1,1,1)'/>", "nicht lesbar"),
        ("<path d='M5 25H9V29Z' fill='hsl(1)'/>", "nicht lesbar"),
        ("<path d='M5 25H9V29Z' fill='url(#fehlt)'/>", "fehlt in der Datei"),
    ],
)
def test_one_bad_shape_does_not_stop_the_rest(profiles: Profiles, tmp_path: Path, content: str, problem: str) -> None:
    result = digitize(_draw(tmp_path, content + SQUARE + BAR), profiles)
    assert [obj.type for obj in result.plan.objects] == ["fill", "satin"]
    result.write(tmp_path / "a.pes")
    [skipped] = result.plan.skipped
    assert problem in skipped.problem
    assert skipped.advice
    if "<text" not in content and "<svg" not in content:
        assert skipped.place is not None
        assert (skipped.place.left, skipped.place.top) == pytest.approx((5, 25), abs=0.01)
    finding = rules.check(result.plan, profiles)[0]
    assert finding.rule == "skipped"
    assert finding.text.startswith("Ein Teil fehlt in der Stickerei: ")


def test_only_the_short_piece_of_a_line_is_skipped(profiles: Profiles, tmp_path: Path) -> None:
    plan = digitize(_draw(tmp_path, BAR.replace("H25", "H25M5 20h0.1")), profiles).plan
    assert (len(plan.objects), len(plan.skipped)) == (1, 1)


def test_same_problems_are_told_once(profiles: Profiles, tmp_path: Path) -> None:
    dots = "".join(f"<rect x='{x}' y='30' width='0.1' height='0.1'/>" for x in (5, 15, 25))
    plan = digitize(_draw(tmp_path, SQUARE + dots), profiles).plan
    [finding] = rules.check(plan, profiles)
    assert finding.text.startswith("3 Teile fehlen")
    assert len(finding.places) == 3


def test_place_is_right_when_the_page_is_moved(profiles: Profiles, tmp_path: Path) -> None:
    svg = _draw(tmp_path, SQUARE + "<rect x='30' y='25' width='0.1' height='0.1'/>")
    svg.write_text(svg.read_text().replace('viewBox="0 0 40 40"', 'viewBox="10 5 20 20"'))
    [skipped] = digitize(svg, profiles).plan.skipped
    assert skipped.place is not None
    assert (skipped.place.left, skipped.place.top) == pytest.approx((40, 40), abs=0.01)


@pytest.mark.parametrize(
    "content",
    [
        "<polygon/>",
        "<path d='M5 25H1e999V29Z'/>",
        "<path d='M5 25H9V29Z' transform='rotate()'/>",
        "<g transform='matrix(5 5)'><path d='M5 25H9V29Z'/></g>",
        "<path d='M5 25H9V29Z' transform='scale(1e999)'/>",
        "<path d='M5 25H9V29Z' clip-path='url(\"#a b\")'/>",
        "<use id='u' href='#u'/>",
        "<g id='a'><use href='#b'/></g><use id='b' href='#a'/>",
        "<clipPath id='c'><use id='u' href='#u'/></clipPath><g clip-path='url(#c)'><path d='M5 25H9V29Z'/></g>",
        "<clipPath id='c'><use id='u' href='#c'/></clipPath><g clip-path='url(#c)'><path d='M5 25H9V29Z'/></g>",
        "<clipPath id='c' clip-path='url(#c)'><path d='M0 0H9V9Z'/></clipPath><path d='M5 5H9V9Z' clip-path='url(#c)'/>",
    ],
)
def test_broken_part_does_not_stop_the_rest(profiles: Profiles, tmp_path: Path, content: str) -> None:
    plan = digitize(_draw(tmp_path, content + SQUARE), profiles).plan
    assert len(plan.objects) == 1
    assert plan.skipped


def test_bad_clip_does_not_stop_the_rest(profiles: Profiles, tmp_path: Path) -> None:
    clip = "<clipPath id='c'><rect width='20' height='20' stroke-width='abc'/></clipPath>"
    assert len(digitize(_draw(tmp_path, clip + SQUARE), profiles).plan.objects) == 1


def test_empty_text_is_no_problem(profiles: Profiles, tmp_path: Path) -> None:
    assert digitize(_draw(tmp_path, SQUARE + "<text x='3' y='5'> <tspan/></text>"), profiles).plan.skipped == ()


@pytest.mark.parametrize("bad", ["M30 30h0.1v0.1h-0.1Z", "M30 30H31"])
def test_stop_after_a_skipped_part_remains(profiles: Profiles, tmp_path: Path, bad: str) -> None:
    """Der Halt gehört ans Ende der ganzen Form, auch wenn ihr letztes Stück fehlt."""
    good = "M5 5h2v10h6v2h-8Z"
    paint = "fill='red'" if "Z" in bad else "fill='none' stroke='red' stroke-width='9'"
    shapes = [f"<path d='{good}' fill='red'/>", f"<path d='{bad}' {paint} inkstitch:stop_after='true'/>"]
    if "Z" in bad:
        shapes = [f"<path d='{good}{bad}' fill='red' inkstitch:stop_after='true'/>"]
    plan = digitize(_draw(tmp_path, "".join(shapes) + BAR.replace("M5 10H25", "M5 25H25")), profiles).plan
    assert len(plan.skipped) == 1
    assert [s.command for s in plan.stitches()].count("stop") == 1


def test_forgotten_shape_off_the_page_is_mentioned(profiles: Profiles, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="außerhalb der Zeichenfläche"):
        digitize(_draw(tmp_path, SQUARE + "<rect x='400' width='5' height='5'/>"), profiles)


def test_all_profiles_load() -> None:
    for path in (PROFILE_DIR / "material").glob("*.json"):
        profile = Profiles.load(path.stem)
        assert json.loads(path.read_text(encoding="utf-8")) == profile.material
        assert profile.material["fill_spacing_mm"] > 0
        points = [(p["target_width_mm"], p["mm_per_side"]) for p in profile.material["fallback_pull_comp"]]
        assert points
        assert points == sorted(points)
        assert all(profile.underlay(width) for width in (0.5, 3, 100))
    assert DEFAULT_MATERIAL in materials()
    assert min(machine()["max_pattern_mm"]) > 0
