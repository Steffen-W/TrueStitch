"""Startet die Tests der Seite, damit sie überall mitlaufen, wo Node.js vorhanden ist."""

import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js fehlt")
def test_page_scripts() -> None:
    script = Path(__file__).parent / "stitches.test.mjs"
    command = ["node", "--test", str(script)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
    assert result.returncode == 0, result.stdout + result.stderr
