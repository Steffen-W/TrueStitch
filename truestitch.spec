# Baut das fertige Programm für Anwender: uv run --group programm pyinstaller truestitch.spec
#
# Eine einzige Datei statt eines Ordners: Sie startet etwas langsamer, weil sie sich jedes Mal
# entpackt. Dafür kann beim Kopieren nichts fehlen, und macOS fragt nur einmal statt für jede
# mitgelieferte Bibliothek.

import sys
from importlib.metadata import PathDistribution
from pathlib import Path

from PyInstaller.utils.hooks import copy_metadata

from truestitch.download import engine_dir, engine_files

ENGINE = engine_dir()
BUNDLED = Path("truestitch") / ENGINE.name  # dort sucht truestitch/download.py

# Ink/Stitch und inkex liegen als lesbarer Quellcode bei, wie es die GPL verlangt.
engine_data = [
    (str(file), str(BUNDLED / file.parent.relative_to(ENGINE)))
    for file in engine_files(ENGINE)
]


def write_licenses(target: Path) -> None:
    """Die Lizenzen aller mitgelieferten Pakete müssen beim Programm liegen."""
    texts = [("TrueStitch und Ink/Stitch", Path(SPECPATH) / "LICENSE")]
    texts += [("inkex", file) for file in ENGINE.glob("inkex-*.dist-info/LICENSE*")]
    python = Path(sys.base_prefix)
    texts += [("Python", file) for file in [*python.glob("LICENSE*"), *python.glob("lib/python3*/LICENSE*")]]
    for folder, _ in copy_metadata("truestitch", recursive=True):
        name = PathDistribution(Path(folder)).metadata["Name"]
        files = sorted(file for file in Path(folder).rglob("*") if file.is_file())
        words = ("licen", "copying", "notice", "authors")
        texts += [(name, file) for file in files if any(word in file.name.lower() for word in words)]
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as output:
        for name, file in texts:
            output.write(f"{'=' * 80}\n{name}: {file.name}\n{'=' * 80}\n\n{file.read_text('utf-8', 'replace')}\n\n")


write_licenses(Path(DISTPATH) / "LIZENZEN.txt")

analysis = Analysis(
    ["truestitch/__main__.py"],
    pathex=[str(ENGINE)],
    datas=[
        ("truestitch/web", "truestitch/web"),
        ("profile", "truestitch/profile"),
        ("beispiele", "truestitch/beispiele"),
        *engine_data,
    ],
    # Wie in truestitch/inkstitch.py. Darüber findet PyInstaller, was Ink/Stitch selbst importiert.
    hiddenimports=[
        "inkex",
        "lib.elements",
        "lib.exceptions",
        "lib.metadata",
        "lib.output",
        "lib.stitch_plan",
        "lib.svg",
        "lib.threads",
        "lib.utils.clamp_path",
    ],
)
# Geladen werden beide aus dem beiliegenden Quellcode, sonst wären sie doppelt enthalten.
pure = [entry for entry in analysis.pure if entry[0].split(".")[0] not in ("inkex", "lib")]

EXE(
    PYZ(pure),
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    name="TrueStitch",
    console=True,  # zeigt Fehler, und Schließen des Fensters beendet das Programm
    bootloader_ignore_signals=True,  # sonst kommt Strg+C doppelt an und endet mit einer langen Fehlermeldung
    upx=False,  # gepackte Programme halten Virenscanner öfter für schädlich
)
