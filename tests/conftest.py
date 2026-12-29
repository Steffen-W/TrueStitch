from pathlib import Path

import pytest

from truestitch import calibration


@pytest.fixture(autouse=True)
def calibration_folder(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Eigene Messwerte auf diesem Rechner dürfen die Tests nicht beeinflussen und nicht verloren gehen."""
    folder = tmp_path_factory.mktemp("kalibrierung") / "neu"
    monkeypatch.setattr(calibration, "folder", lambda: folder)
    return folder
