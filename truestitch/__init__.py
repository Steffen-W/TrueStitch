"""TrueStitch: SVG zu optimierten Stickdateien für die Brother Innov-is 880 E."""

from pathlib import Path


def data_path(name: str) -> Path:
    """Ordner mit mitgelieferten Dateien: installiert im Paket, beim Entwickeln im Projektordner."""
    package = Path(__file__).parent
    return package / name if (package / name).is_dir() else package.parent / name
