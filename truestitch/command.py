"""Die Kommandozeile: rechnet eine SVG um, zeigt das Ergebnis auch in der offenen Oberfläche und kalibriert Stoffe."""

import argparse
import base64
import contextlib
import http.client
import json
import math
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from pydantic import ValidationError

from truestitch import calibration, guide, picture, plate, server, sheet
from truestitch.profiles import DEFAULT_MATERIAL, materials
from truestitch.settings import Settings

_GUIDE = """\
{settings}

Beispiele:
  truestitch                                      Oberfläche öffnen
  truestitch logo.svg --stoff pique --breite 80   schreibt nach ausgabe: logo-stickerei.pes und .png
  truestitch logo.svg --einstellung satin_spacing_mm=0.35 --einstellung underlay=false
  truestitch logo.svg --ausschnitt=10,5,25,15     dazu logo-stickerei-ausschnitt.png
  truestitch --weiter --breite 60                 das Motiv aus der Oberfläche, nur schmaler

Einen Stoff kalibrieren:
  truestitch --stoff pique --stand                zeigt, was schon gemessen ist und was als Nächstes kommt
  truestitch --stoff pique --platte 1             schreibt nach ausgabe: platte1-pique.pes und .png
  truestitch --stoff pique --ablesung satin_field=3 --ablesung fill_wedge=7,5

So arbeitet ein KI-Agent damit:
  1. Aufrufen mit --json. Auf stdout steht dann genau eine Zeile JSON, alles andere auf stderr.
  2. Das PNG ansehen. Es zeigt die Stickerei, wie sie auf dem Stoff zu erwarten ist, mit einem Lineal in mm.
     Orange Rahmen tragen die Nummern der Hinweise. Einzelheiten zeigt --ausschnitt.
  3. Einstellungen oder die SVG ändern und noch einmal aufrufen. Jeder Aufruf ersetzt die Dateien des vorigen.
     Es gilt nur, was dabeisteht. Mit --weiter gilt auch, was in der Oberfläche eingestellt ist.
Ist die Oberfläche offen, sieht der Mensch dort jedes Ergebnis sofort und kommt mit einem Klick zu seinem Motiv
zurück. Fragt er nach dem, was er gerade sieht, hilft --weiter. Die SVG dazu liegt
dann als logo-weiter.svg im Zielordner.

Nacharbeit: Zerlegt TrueStitch eine Form ungünstig, lässt sich das in der SVG ändern, am besten in einer Kopie. Der
Mensch sieht es in der Oberfläche unter „Aufbau“ und kann es dort ebenso ändern. Beispiel, direkt vor </svg>:
  <metadata><nacharbeit xmlns="urn:truestitch">[
    {{"form": "e", "cut": [[12.5, 4], [14, 9.2]]}},
    {{"form": "e", "at": [13, 6], "stitch": "fill", "angle_deg": 45}},
    {{"form": "e", "at": [20, 5], "corner": "joined"}}]</nacharbeit></metadata>
Alle Punkte in Einheiten der SVG, passende Werte für form und at stehen im JSON unter "parts". Es gilt der Reihe nach:
  cut      schneidet eine Fläche zwischen zwei Punkten an ihrem Rand durch
  stitch   satin, running, fill oder skip (weglassen). Ohne at gilt es für die ganze Form
  corner   joined: Die Naht läuft um die Ecke herum, split: Sie setzt dort neu an

Kalibrieren: Drei kleine Testplatten zeigen, wie sich ein Stoff besticken lässt. Danach rechnet TrueStitch bei diesem
Stoff mit gemessenen statt geschätzten Werten. So führt ein KI-Agent hindurch:
  1. Mit --stand --json beginnen. "next" nennt die Aufgabe, "questions" die Fragen dazu. Jeder weitere Aufruf
     antwortet genauso. Steht etwas unter "notes", zuerst das mit dem Menschen klären. Dann tun, was unter "next"
     steht, bis "action" done ist:
       stitch   die Platte aus "plate" mit --platte schreiben und dem Menschen Datei und Bild zeigen. Er stickt sie,
                "steps" sagt wie, "supplies" womit. Danach die Fragen stellen. Ist sie schon geschrieben oder
                gestickt, nicht noch einmal von vorn, sondern dort weitermachen
       repeat   dasselbe noch einmal, weil die Kontrolle nicht bestanden ist
       read     die Platte ist gestickt, nur die Fragen sind noch offen
       done     fertig, der Stoff ist kalibriert
  2. Die Fragen in verständlichen Häppchen stellen. Alle Antworten zu einer Platte zusammen eintragen, je Antwort
     ein --ablesung. Erst dann die nächste Platte schreiben, denn sie hängt von diesen Werten ab. Ändert sich danach
     noch einer davon, die nächste neu schreiben und neu sticken lassen. Lässt sich etwas nicht ablesen, dieselbe
     Platte noch einmal sticken lassen.
  3. Der Mensch liest ab, der Agent trägt genau das ein, was der Mensch sagt. Aus einem Foto der gestickten Platte
     darf der Agent Werte vorschlagen, eintragen aber erst, wenn der Mensch sie bestätigt hat. Nie schätzen oder
     erfinden und nie am PNG ablesen, denn das ist nur eine Vorschau. Falsche Werte verschlechtern jede spätere
     Stickerei auf diesem Stoff.
Namen für --ablesung:
{readings}
Im JSON dazu: "readings" alles bisher Eingetragene, "summary" der Stand in einem Satz, "notes" was der Mensch noch
wissen muss, zum Beispiel wenn eine Änderung spätere Werte ungültig macht, "files" die mit --platte geschriebenen Dateien.

Im JSON einer Stickerei, alle Stellen in mm ab der linken oberen Ecke der Zeichenfläche. In die Einheiten der SVG
umrechnen: mal Breite der viewBox, geteilt durch page_mm[0].
  ok            false: Es gibt keine Stickerei, "error" nennt den Grund und "fitting_width_mm" die größte
                passende Breite, falls das Motiv zu groß ist
  files         geschriebene Dateien
  in_browser    ob eine laufende Oberfläche das Ergebnis zeigt
  material      Stoff. "calibration" sagt, worauf seine Werte beruhen: none = geschätzt, current = gemessen,
                outdated oder damaged = Messwerte gelten nicht mehr. Ändern lässt es sich nur
                durch Kalibrieren, siehe oben. "measured_on": Tag der Messung
  settings      Feineinstellungen, die gelten. Die Deckung (coverage) steckt schon in fill_spacing_mm
  size_mm       Größe der Stickerei, page_mm: die der Zeichenfläche. --breite meint die Zeichenfläche
  findings      Hinweise, wichtigste zuerst: Nummer wie im PNG, Rat und Stellen als [links, oben, rechts, unten],
                so auch für --ausschnitt. "rule": "skipped" heißt: Dieser Teil der Zeichnung fehlt in der Stickerei.
  shapes        jede gestickte Form in Stickreihenfolge mit ihrer id aus der SVG, ohne id heißt die dritte form3.
                Zerlegt TrueStitch die Form „e“, heißen die Teile e-1, e-2 und so weiter. Ob es das tut, hängt von
                Breite und Einstellungen ab, sonst bleiben die Namen gleich.
                type: running = Laufstich, satin = Satin, fill = Füllstich. box_mm: wo sie liegt.
                width_mm: Breite einer Linie laut Zeichnung, bei Flächen null
  parts         jeder Teil der Zeichnung in Einheiten der SVG, für die Nacharbeit: Form, ein Punkt darin, wie er
                gestickt wird und wo die Naht Ecken hat. Bei Linien fehlt at, sie gelten immer als Ganzes
  edits         die Nacharbeit, die in der SVG steht. "rule": "edit" unter findings heißt: Etwas davon passt nicht

Exitcode: 0 gut, auch mit Hinweisen; 1 nichts entstanden oder eingetragen, der Grund steht unter "error"; 2 falsch
aufgerufen, dann steht die Erklärung nur auf stderr"""

_MATERIALS = materials()
_READINGS = """\
  fill_wedge, satin_field, line_field, fill_field   Platte 1
  wedge1 bis wedge12                                Platte 2, Keile 1 bis 12
  second_wedge1 bis second_wedge12                  Platte 2, ein zweites Mal gestickt
  control1 bis control6                             Platte 3, Keile 1 bis 6
  note                                              womit gestickt wurde, zur Erinnerung"""
_SMALLEST_MM, _FARTHEST_MM = 0.5, 1000  # Grenzen für einen Ausschnitt, der noch etwas zeigt


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="truestitch",
        usage="truestitch [SVG] [Angaben]",
        add_help=False,
        description="Macht aus einer SVG eine geprüfte PES-Datei für die Brother Innov-is 880 E, dazu ein Bild.\n"
        "Ohne Angaben öffnet sich die Oberfläche im Browser.",
        epilog=_GUIDE.format(
            settings="\n".join(["Feineinstellungen für --einstellung:", *_settings().values()]), readings=_READINGS
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    add = result.add_argument_group("Angaben").add_argument
    add("svg", type=Path, nargs="?", help="die Zeichnung")
    names = ", ".join(f"{name} ({label})" for name, label in _MATERIALS.items())
    add(
        "--stoff",
        choices=_MATERIALS,
        metavar="NAME",
        help=f"{names}. Sonst {DEFAULT_MATERIAL}, nur beim Kalibrieren ist die Angabe nötig",
    )
    add("--breite", type=_width, metavar="MM", help="Breite der Zeichenfläche, sonst wie in der SVG")
    add("--ausgabe", type=Path, default=Path("ausgabe"), metavar="ORDNER", help="Zielordner, sonst ausgabe")
    help_text = "Feineinstellung, siehe unten, auch mehrmals. NAME= ohne Wert: wieder wie beim Stoff"
    add("--einstellung", type=_setting, action="append", default=[], metavar="NAME=WERT", help=help_text)
    help_text = "zeigt diese Stelle groß in einem zweiten PNG: links,oben,rechts,unten in mm. Bitte mit = schreiben"
    add("--ausschnitt", type=_section, metavar="L,O,R,U", help=help_text)
    add("--json", action="store_true", help="Ergebnis als JSON auf stdout")
    help_text = "statt einer SVG das Motiv, das die Oberfläche gerade zeigt, mit Stoff, Breite und Feineinstellungen"
    add("--weiter", action="store_true", help=help_text)
    add("--stand", action="store_true", help="Kalibrieren: zeigt den Stand für --stoff und was als Nächstes zu tun ist")
    help_text = "Kalibrieren: schreibt Testplatte 1, 2 oder 3 für --stoff als PES und ein Bild zum Ablesen"
    add("--platte", type=int, choices=(1, 2, 3), metavar="NUMMER", help=help_text)
    help_text = "Kalibrieren: trägt für --stoff ein, was am Stoff abgelesen wurde, auch mehrmals. NAME= löscht den Wert"
    add("--ablesung", type=_reading, action="append", default=[], metavar="NAME=WERT", help=help_text)
    add("-h", "--help", action="help", help="diese Anleitung")
    return result


def _settings() -> dict[str, str]:
    """Je Feineinstellung eine Zeile mit Grenzen und Bedeutung."""
    lines = {}
    for name, schema in Settings.model_json_schema()["properties"].items():
        rule = schema.get("anyOf", [schema])[0]
        limits = f"{rule['minimum']:g} bis {rule['maximum']:g}" if "minimum" in rule else "true oder false"
        limits = "|".join(rule.get("enum", [limits]))
        lines[name] = f"  {name:<18} {limits:<18} {rule['description']}"
    return lines


def _width(text: str) -> float:
    with contextlib.suppress(ValueError):
        if 0 < (width := float(text)) < math.inf:
            return width
    raise argparse.ArgumentTypeError(f"„{text}“ ist keine Breite in mm")


def _section(text: str) -> picture.Section:
    with contextlib.suppress(ValueError):
        left, top, right, bottom = map(float, text.split(","))
        is_near = max(map(abs, (left, top, right, bottom))) <= _FARTHEST_MM
        if is_near and min(right - left, bottom - top) >= _SMALLEST_MM:
            return left, top, right, bottom
    raise argparse.ArgumentTypeError(f"„{text}“ ist kein Ausschnitt. Beispiel: --ausschnitt=10,5,25,15")


def _setting(text: str) -> tuple[str, str]:
    name, _, value = text.partition("=")
    settings = _settings()
    if name not in settings:
        raise argparse.ArgumentTypeError(f"„{name}“ gibt es nicht. Möglich sind: {', '.join(settings)}")
    try:
        Settings.model_validate({name: value} if value else {})
    except ValidationError:
        raise argparse.ArgumentTypeError(f"„{text}“ geht nicht. Erlaubt: {' '.join(settings[name].split())}") from None
    return name, value


def _reading(text: str) -> tuple[str, str]:
    name, sign, value = text.partition("=")
    if not sign:  # sonst löschte ein vergessener Wert, was schon gemessen ist
        raise argparse.ArgumentTypeError(f"„{text}“ hat keinen Wert. Bitte {text}=WERT angeben.")
    if name not in guide.QUESTIONS:
        raise argparse.ArgumentTypeError(f"„{name}“ gibt es nicht. Möglich sind:\n{_READINGS}")
    if name != "note":
        value = value.replace(",", ".")
    try:
        calibration.Readings.from_names({name: value})
    except ValidationError:
        raise argparse.ArgumentTypeError(f"„{text}“ geht nicht. Erlaubt: {guide.QUESTIONS[name]['answers']}") from None
    return name, value


def run(args: argparse.Namespace, usage: argparse.ArgumentParser) -> int:
    """Erledigt den Aufruf und liefert den Exitcode."""
    return calibrate(args, usage) if args.stand or args.platte or args.ablesung else convert(args, usage)


def calibrate(args: argparse.Namespace, usage: argparse.ArgumentParser) -> int:
    """Zeigt den Stand, schreibt eine Testplatte oder trägt Ablesungen ein, und sagt immer, was als Nächstes kommt."""
    if args.stand + bool(args.platte) + bool(args.ablesung) > 1:
        usage.error("Bitte nur eines davon: --stand, --platte oder --ablesung.")
    if args.svg or args.weiter or args.breite or args.einstellung or args.ausschnitt:
        usage.error("Beim Kalibrieren gehen nur --stoff, --ausgabe und --json dazu.")
    if args.stoff is None:  # sonst landeten Messwerte unbemerkt beim falschen Stoff
        usage.error(f"Bitte mit --stoff sagen, um welchen Stoff es geht: {', '.join(_MATERIALS)}")
    names = [name for name, _ in args.ablesung]
    if twice := sorted({name for name in names if names.count(name) > 1}):
        usage.error(f"Bitte jeden Namen nur einmal angeben: {', '.join(twice)}")
    dropped = calibration.change(args.stoff, dict(args.ablesung)) if args.ablesung else ""
    state = calibration.describe(args.stoff)
    readings = calibration.Readings.model_validate(state["readings"])
    result: dict[str, Any] = {
        "ok": True,
        "material": _material(args.stoff, state),
        "summary": state["quality"],
        "readings": {name: value for name, value in readings.by_name().items() if value not in (None, "")},
        "supplies": dict(sheet.supplies(calibration.load(args.stoff))),
    }
    notes = [dropped, *([] if state["is_passed"] else guide.attempt_notes(state))]
    if args.platte:
        notes.append(state["too_early"][args.platte - 1])
        result |= _write_plate(args)
    result |= {"notes": [note for note in notes if note], **guide.next_step(state, args.platte)}
    if args.json:
        _print_json(result)
    else:
        _print_guide(result)
    return 0


def _write_plate(args: argparse.Namespace) -> dict[str, Any]:
    status, answer = _plan_here(server.PlanRequest(job="cli", material=args.stoff, plate=args.platte), b"")
    if status != 200:
        raise ValueError(answer["detail"])
    args.ausgabe.mkdir(parents=True, exist_ok=True)
    stem = args.ausgabe / f"platte{args.platte}-{args.stoff}"  # wie in der Oberfläche
    files = {"pes": f"{stem}.pes", "png": f"{stem}.png"}
    Path(files["pes"]).write_bytes(base64.b64decode(answer["pes"]))
    readings = plate.build(args.platte, calibration.load(args.stoff)).readings
    picture.draw_plate(answer, readings, guide.CAPTIONS[args.platte]).save(files["png"])
    return {"files": files, "minutes": answer["sheet"]["minutes"], "hoop": answer["sheet"]["hoop"]["name"]}


def convert(args: argparse.Namespace, usage: argparse.ArgumentParser) -> int:
    """Schreibt PES und Bild und sagt, was daraus geworden ist."""
    if args.weiter == (args.svg is not None):
        usage.error("Bitte entweder eine SVG angeben oder --weiter.")
    page = _find_page()
    chosen: dict[str, Any] = {"material": DEFAULT_MATERIAL}
    if args.weiter:
        if page is None or page["motif"] is None:
            usage.error("--weiter braucht eine laufende Oberfläche mit einem Motiv. Bitte zuerst truestitch starten.")
        name, svg = Path(page["motif"]["name"]).name, base64.b64decode(page["motif"]["svg"])
        chosen = page["motif"]["options"]
    else:
        try:
            name, svg = args.svg.name, args.svg.read_bytes()
        except OSError as error:
            usage.error(f"{args.svg} lässt sich nicht lesen: {error.strerror}")
    chosen |= {"material": args.stoff or chosen["material"], "width_mm": args.breite or chosen.get("width_mm")}
    chosen = {key: value for key, value in (chosen | dict(args.einstellung)).items() if value not in (None, "")}

    query = server.PlanRequest(job="cli", origin="cli", name=name, **chosen)
    status, answer = (0, {}) if page is None else _ask_page(query, svg)
    if in_browser := status in (200, 422):
        _tell("Das Ergebnis ist auch in der Oberfläche zu sehen.")
    else:
        status, answer = _plan_here(query, svg)

    if status != 200:
        fitting = {key: value for key, value in answer.items() if key == "fitting_width_mm"}
        return fail(args, answer["detail"], fitting | {"in_browser": in_browser})
    stem = args.ausgabe / Path(name).stem
    files = _write(answer, stem, args.ausschnitt)
    if args.weiter:
        files["svg"] = f"{str(stem).removesuffix('-weiter')}-weiter.svg"
        Path(files["svg"]).write_bytes(svg)
    if args.json:
        _print_json(_report(answer, name, files, query.material) | {"in_browser": in_browser})
    else:
        _print_text(answer, files)
    return 0


def fail(args: argparse.Namespace, problem: str, more: dict[str, Any] | None = None) -> int:
    """Sagt, warum nichts entstanden ist, und liefert den Exitcode dafür."""
    if args.json:
        _print_json({"ok": False, "error": problem} | (more or {}))
    else:
        _tell(f"Fehler: {problem}")
    return 1


def _find_page() -> dict[str, Any] | None:
    """Was die laufende Oberfläche gerade zeigt, sofern sie genauso rechnet wie dieses Programm."""
    try:
        status, body = server.ask("GET", "/api/live", timeout=5)
        news = json.loads(body) if status == 200 else {}
    except (OSError, ValueError, http.client.HTTPException):  # da läuft nichts oder etwas ganz anderes
        return None
    if isinstance(news, dict) and news.get("build") == server.BUILD:
        return news
    if server.is_truestitch():
        _tell(
            "Die laufende Oberfläche gehört zu einem anderen Stand von TrueStitch. Dort ist deshalb nichts zu sehen. "
            "Bitte TrueStitch beenden und neu starten."
        )
    return None


def _ask_page(query: server.PlanRequest, svg: bytes) -> tuple[int, dict[str, Any]]:
    """Lässt die Oberfläche rechnen. Status 0: Sie hat nicht geantwortet, zum Beispiel weil sie beendet wurde."""
    path = f"/api/plan?{urlencode(query.model_dump(exclude_defaults=True))}"
    try:
        status, body = server.ask("POST", path, svg)
        if status in (200, 422):
            return status, json.loads(body)
    except (OSError, http.client.HTTPException):
        pass
    _tell("Die Oberfläche hat die Berechnung nicht beendet, deshalb wird hier gerechnet.")
    return 0, {}


def _plan_here(query: server.PlanRequest, svg: bytes) -> tuple[int, dict[str, Any]]:
    with contextlib.redirect_stdout(sys.stderr):  # auf stdout steht nur das Ergebnis
        status, body = server.plan_here(query, svg)
    return status, json.loads(body)


def _write(answer: dict[str, Any], stem: Path, section: picture.Section | None) -> dict[str, str]:
    stem.parent.mkdir(parents=True, exist_ok=True)
    stem = stem.with_name(f"{stem.name}-stickerei")  # neben logo.svg liegt oft schon ein eigenes logo.png
    files = {"pes": f"{stem}.pes", "png": f"{stem}.png"}
    Path(files["pes"]).write_bytes(base64.b64decode(answer["pes"]))
    picture.draw(answer).save(files["png"])
    if section is not None:
        files["section_png"] = f"{stem}-ausschnitt.png"
        picture.draw(answer, section).save(files["section_png"])
    return files


def _report(answer: dict[str, Any], name: str, files: dict[str, str], material: str) -> dict[str, Any]:
    details = answer["sheet"]
    return {
        "ok": True,
        "svg": name,
        "files": files,
        "size_mm": _rounded(answer["size_mm"]),
        "page_mm": _rounded(answer["page_mm"]),
        "stitches": _count(answer),
        "minutes": details["minutes"],
        "colors": details["colors"],
        "hoop": details["hoop"]["name"],
        "material": _material(material, answer["calibration"]),
        "settings": answer["settings"],
        "findings": [
            {
                "number": number,
                **{key: finding[key] for key in ("rule", "text", "advice")},
                "places_mm": [_box(place) for place in finding["places"]],
            }
            for number, finding in enumerate(answer["findings"], 1)
        ],
        "shapes": _shapes(answer),
        "parts": [_part(part) for part in answer["parts"]],
        "edits": answer["edits"],
    }


def _material(name: str, state: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": name,
        "label": _MATERIALS[name],
        "calibration": state["status"],
        "measured_on": state["date"],
    }


def _part(part: dict[str, Any]) -> dict[str, Any]:
    """Mit denselben Namen wie in der Nacharbeit."""
    chosen = {key: part[key] for key in ("form", "at", "stitch", "angle_deg") if part[key] is not None}
    return chosen | {
        "type": part["kind"],
        "corners": [{"at": place, "corner": mode} for place, mode in part["corners"]],
    }


def _shapes(answer: dict[str, Any]) -> list[dict[str, Any]]:
    points: dict[str, list[list[float]]] = {}
    for block in answer["blocks"]:
        for x, y, _command, layer, name in block["stitches"]:
            if layer == "cover":
                points.setdefault(name, []).append([x, y])
    return [
        {
            "id": shape["id"],
            "type": shape["type"],
            "color": shape["color"],
            "width_mm": shape["target_width_mm"] and round(shape["target_width_mm"], 2),
            "box_mm": _rounded([side(axis) for side in (min, max) for axis in zip(*points[shape["id"]], strict=True)]),
        }
        for shape in answer["objects"]
        if shape["id"] in points
    ]


def _print_text(answer: dict[str, Any], files: dict[str, str]) -> None:
    width, height = answer["size_mm"]
    colors = len(answer["sheet"]["colors"])
    print(
        f"{files['pes']}: {width:.1f} × {height:.1f} mm, {_count(answer)} Einstiche, "
        f"{colors} {'Farbe' if colors == 1 else 'Farben'}, Rahmen {answer['sheet']['hoop']['name']}, PES geprüft"
    )
    for kind, file in list(files.items())[1:]:
        print(f"{file}: {'SVG aus der Oberfläche' if kind == 'svg' else 'Bild der Stickerei'}")
    if answer["calibration"]["status"] in ("outdated", "damaged"):
        print("Die gespeicherten Messwerte gelten nicht mehr oder sind beschädigt. Es gelten geschätzte Werte.")
    for number, finding in enumerate(answer["findings"], 1):
        print(f"Hinweis {number}: {finding['text']} {finding['advice']}")


def _print_guide(result: dict[str, Any]) -> None:
    print(f"{result['material']['label']}: {result['summary']}")
    for file in result.get("files", {}).values():
        print(f"Geschrieben: {file}")
    if "files" in result:
        print(f"Stickzeit etwa {result['minutes']} Minuten, Rahmen {result['hoop']}")
    for note in result["notes"]:
        print(f"Achtung: {note}")
    print(f"Als Nächstes: {result['next']['text']}")
    if result["next"]["action"] in ("stitch", "repeat"):
        print(f"Dazu: {'; '.join(f'{name}: {value}' for name, value in result['supplies'].items())}")
    for number, step in enumerate(result["next"]["steps"], 1):
        print(f"  {number}. {step}")
    if result["questions"]:
        print("Eintragen mit --ablesung NAME=WERT:")
    for name, question, answers, place in map(dict.values, result["questions"]):
        print(f"  {name:<16}{question} {f'({place})' if place else ''} {answers}")


def _print_json(value: dict[str, Any]) -> None:
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    sys.stdout.buffer.write(f"{text}\n".encode())  # auch unter Windows UTF-8


def _tell(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def _count(answer: dict[str, Any]) -> int:
    return sum(color["stitches"] for color in answer["sheet"]["colors"])


def _box(place: dict[str, float]) -> list[float]:
    return _rounded([place[side] for side in ("left", "top", "right", "bottom")])


def _rounded(values: list[float]) -> list[float]:
    return [round(value, 1) for value in values]
