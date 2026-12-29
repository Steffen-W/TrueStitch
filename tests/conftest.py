from pathlib import Path
from typing import Any

import pytest

from truestitch import calibration, server


@pytest.fixture(autouse=True)
def calibration_folder(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Eigene Messwerte auf diesem Rechner dürfen die Tests nicht beeinflussen und nicht verloren gehen."""
    folder = tmp_path_factory.mktemp("kalibrierung") / "neu"
    monkeypatch.setattr(calibration, "folder", lambda: folder)
    return folder


@pytest.fixture(autouse=True)
def no_page(monkeypatch: pytest.MonkeyPatch) -> None:
    """Eine Oberfläche, die gerade auf diesem Rechner läuft, geht die Tests nichts an."""

    def ask(*_args: Any, **_kwargs: Any) -> tuple[int, bytes]:
        raise ConnectionRefusedError

    monkeypatch.setattr(server, "ask", ask)
