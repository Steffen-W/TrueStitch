"""Der Download beim ersten Start, ohne Internet geprüft."""

import http.client
import io
import shutil
import urllib.request
from pathlib import Path
from typing import Any

import platformdirs
import pytest

from truestitch import download


@pytest.mark.parametrize("problem", ["Anmeldeseite", "abgebrochen", "kein Internet"])
def test_failed_download_is_explained(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, problem: str) -> None:
    def urlopen(*_args: Any, **_kwargs: Any) -> io.BytesIO:
        if problem == "abgebrochen":
            raise http.client.IncompleteRead(b"")
        if problem == "kein Internet":
            raise OSError
        return io.BytesIO(b"<html>Bitte anmelden</html>")

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(platformdirs, "user_data_path", lambda *_args, **_kwargs: tmp_path)
    with pytest.raises(RuntimeError, match="Internetverbindung"):
        download.engine_dir()
    assert list(tmp_path.iterdir()) == []


def test_damaged_engine_is_noticed(tmp_path: Path) -> None:
    engine = tmp_path / "engine"
    shutil.copytree(download.engine_dir(), engine)
    assert download._is_intact(engine)
    (engine / "lib" / ".DS_Store").write_text("")
    assert download._is_intact(engine)
    (engine / "lib" / "fremd.py").write_text("")
    assert not download._is_intact(engine)
    (engine / "lib" / "fremd.py").unlink()
    (engine / "inkex" / "__init__.py").unlink()
    assert not download._is_intact(engine)
