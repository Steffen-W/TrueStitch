"""Aufruf: ``truestitch`` öffnet die Oberfläche, mit Angaben übernimmt die Kommandozeile."""

import io
import multiprocessing
import os
import sys

from truestitch import command, server


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):  # umgeleitet kennt Windows sonst kein „→“ und bricht ab
            stream.reconfigure(encoding="utf-8", errors=stream.errors)
    usage = command.parser()
    args = usage.parse_args()
    opens_page = len(sys.argv) == 1
    try:
        if not opens_page:
            return command.run(args, usage)
        server.run()
    except KeyboardInterrupt:  # Strg+C ist der normale Weg, die Oberfläche zu beenden
        print("\nTrueStitch beendet." if opens_page else "\nAbgebrochen.", file=sys.stderr)
        return 0 if opens_page else 1
    except (OSError, RuntimeError, ValueError) as error:
        code = command.fail(args, str(error))
        if sys.platform == "win32" and opens_page:  # nach einem Doppelklick schließt sich das Fenster sofort
            input("Zum Schließen Enter drücken.")
        return code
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
