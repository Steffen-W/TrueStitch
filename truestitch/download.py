"""Holt Ink/Stitch und inkex beim ersten Start aus dem Internet, danach nur, wenn etwas fehlt.

Beide lassen sich nicht mit pip installieren, ohne dass Anfänger scheitern: Ink/Stitch ist kein
Paket, und inkex verlangt unter Linux und macOS eine Bibliothek für Fenster, die erst kompiliert
werden müsste. TrueStitch braucht nur den Python-Code, und der läuft überall gleich.
"""

import hashlib
import http.client
import io
import ssl
import sys
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import certifi
import platformdirs

INKSTITCH_VERSION = "3.3.0"
TIMEOUT_S = 60


@dataclass(frozen=True, slots=True)
class _Archive:
    url: str
    strip: int  # so viele Ordner am Anfang jedes Pfads weglassen
    keep: tuple[str, ...]  # nur diese Dateien und Ordner
    sha256: str  # über den Inhalt, denn GitHub packt Archive gelegentlich neu


_ARCHIVES = (
    _Archive(
        "https://github.com/inkstitch/inkstitch/archive/b0edd96311ece82ee48816dc93466274b12c2a9c.zip",
        strip=1,
        keep=("lib", "LICENSE"),
        sha256="0df5868f46c56643f62dce88d5c9e057d4f44f482aa1b24a93012b025528875b",
    ),
    _Archive(
        "https://files.pythonhosted.org/packages/48/de/"
        "bb8fecc38c2925f105b745ddfe35388c921bc3a5e9014325254451ab4af7/inkex-1.4.1-py3-none-any.whl",
        strip=0,
        keep=("inkex", "inkex-1.4.1.dist-info"),  # darin die Lizenz
        sha256="d9c85e6c15b29fdf9e0c21d8e5876be0ef4a200c25ea6b7981a27f6009f69fae",
    ),
)


def engine_dir() -> Path:
    """Ordner mit Ink/Stitch und inkex. Lädt beide herunter, falls sie fehlen oder beschädigt sind."""
    bundled = Path(__file__).parent / f"inkstitch-{INKSTITCH_VERSION}"
    if bundled.is_dir():  # im fertigen Programm schon dabei, siehe truestitch.spec
        return bundled
    target = platformdirs.user_data_path("truestitch", appauthor=False) / f"inkstitch-{INKSTITCH_VERSION}"
    if _is_intact(target):
        return target

    print("Ink/Stitch wird heruntergeladen (etwa 5 MB) ...", file=sys.stderr, flush=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    # Erst vollständig daneben ablegen: Ein abgebrochener Download hinterlässt nichts Halbes.
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        complete = Path(folder) / "fertig"
        for archive in _ARCHIVES:
            _unpack(archive, complete)
        try:
            if target.exists() and not _is_intact(target):
                target.rename(Path(folder) / "beschädigt")
            complete.rename(target)
        except OSError as error:
            if not _is_intact(target):  # sonst war ein zweiter Start schneller
                raise RuntimeError(
                    f"Der Ordner {target} lässt sich nicht erneuern. Bitte jedes TrueStitch schließen und neu starten."
                ) from error
    return target


def engine_files(folder: Path) -> list[Path]:
    """Alle Dateien von Ink/Stitch und inkex."""
    return [path for archive in _ARCHIVES for path in _installed(archive, folder)]


def _installed(archive: _Archive, folder: Path) -> list[Path]:
    paths = [path for name in archive.keep for path in [folder / name, *(folder / name).rglob("*")]]
    # .pyc legt Python selbst an, versteckte Dateien wie .DS_Store das Betriebssystem.
    return [path for path in paths if path.is_file() and path.suffix != ".pyc" and not path.name.startswith(".")]


def _is_intact(folder: Path) -> bool:
    return all(
        _digest({path.relative_to(folder).as_posix(): path.read_bytes() for path in _installed(archive, folder)})
        == archive.sha256
        for archive in _ARCHIVES
    )


def _unpack(archive: _Archive, target: Path) -> None:
    # Python von python.org bringt auf dem Mac keine Zertifikate mit. Die des Systems gelten weiter.
    context = ssl.create_default_context()
    context.load_verify_locations(certifi.where())
    try:
        with urllib.request.urlopen(archive.url, timeout=TIMEOUT_S, context=context) as response:
            files = _select(archive, response.read())
    except (OSError, http.client.HTTPException, zipfile.BadZipFile) as error:  # BadZipFile: Anmeldeseite eines WLANs
        raise RuntimeError(f"Download fehlgeschlagen, bitte Internetverbindung prüfen: {error}") from error
    if _digest(files) != archive.sha256:
        raise RuntimeError(f"Der Download von {archive.url} ist nicht die erwartete Datei.")
    for name, content in files.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def _select(archive: _Archive, data: bytes) -> dict[str, bytes]:
    files = {}
    with zipfile.ZipFile(io.BytesIO(data)) as source:
        for info in source.infolist():
            parts = PurePosixPath(info.filename).parts[archive.strip :]
            if not info.is_dir() and parts and parts[0] in archive.keep:
                files["/".join(parts)] = source.read(info)
    return files


def _digest(files: dict[str, bytes]) -> str:
    digest = hashlib.sha256()
    for name in sorted(files):
        digest.update(f"{name}\0{len(files[name])}\0".encode())
        digest.update(files[name])
    return digest.hexdigest()
