"""Aufruf: ``truestitch`` öffnet die Oberfläche, ``truestitch logo.svg`` erzeugt direkt eine PES."""

import argparse
import hashlib
import json
import multiprocessing
import os
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

from truestitch import calibration, inkstitch, rules, server
from truestitch.digitize import digitize
from truestitch.profiles import DEFAULT_MATERIAL, DIGITIZING, materials
from truestitch.settings import Settings


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="truestitch", description="Macht aus einer SVG eine geprüfte PES-Datei für die Brother Innov-is 880 E."
    )
    parser.add_argument("svg", type=Path, nargs="?", help="ohne Angabe öffnet sich die Oberfläche im Browser")
    parser.add_argument("--stoff", choices=materials(), default=DEFAULT_MATERIAL)
    parser.add_argument("--breite", type=float, metavar="MM", help="Breite der Zeichenfläche, sonst wie in der SVG")
    parser.add_argument("--ausgabe", type=Path, default=Path("ausgabe"), metavar="ORDNER")
    args = parser.parse_args()

    try:
        if args.svg is None:
            server.run()
            return 0
        return convert(args.svg, args.stoff, args.breite, args.ausgabe)
    except KeyboardInterrupt:  # Strg+C ist der normale Weg, TrueStitch zu beenden
        print("\nTrueStitch beendet.")
        return 0
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Fehler: {error}", file=sys.stderr)
        if sys.platform == "win32" and args.svg is None:  # nach einem Doppelklick schließt sich das Fenster sofort
            input("Zum Schließen Enter drücken.")
        return 1


def convert(svg: Path, material: str, width_mm: float | None, folder: Path) -> int:
    pes = folder / f"{svg.stem}.pes"
    profiles, state = calibration.load_with_state(material)
    if state["status"] in ("outdated", "damaged"):
        print("Die gespeicherten Messwerte gelten nicht mehr oder sind beschädigt. Es gelten geschätzte Werte.")
    result = digitize(svg, profiles, width_mm)
    findings = rules.check(result.plan, profiles)
    record = {
        "source": {"file": svg.name, "sha256": hashlib.sha256(svg.read_bytes()).hexdigest()},
        "engine": {"name": "inkstitch", "version": inkstitch.VERSION},
        "profiles": {"material": material, "digitizing": DIGITIZING},
        "settings": Settings.of(profiles).model_dump(),
        "calibration": {name: state[name] for name in ("status", "date", "revision")},
        "findings": [asdict(finding) for finding in findings],
        **result.plan.to_json(),
    }
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".truestitch-", dir=folder) as drafts:
        draft = Path(drafts) / "plan.json"
        draft.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")
        result.write(pes)
        draft.replace(pes.with_suffix(".json"))  # erst jetzt, damit beide Dateien zusammenpassen

    width, height = result.plan.size_mm()
    print(f"{pes}: {width:.1f} × {height:.1f} mm, {result.plan.stitch_count()} Einstiche, PES geprüft")
    for finding in findings:
        print(f"Hinweis: {finding.text} {finding.advice}")
    return 0


def prepare_bundle() -> None:
    """Nur im fertigen Programm nötig, sonst ohne Wirkung. Siehe truestitch.spec."""
    multiprocessing.freeze_support()  # es startet sich für die Berechnung selbst noch einmal
    if sys.platform == "linux" and getattr(sys, "frozen", False):
        # Sonst lädt der Browser die mitgelieferten Bibliotheken statt seiner eigenen.
        os.environ.pop("LD_LIBRARY_PATH", None)
        if original := os.environ.pop("LD_LIBRARY_PATH_ORIG", None):
            os.environ["LD_LIBRARY_PATH"] = original


if __name__ == "__main__":
    prepare_bundle()
    sys.exit(main())
