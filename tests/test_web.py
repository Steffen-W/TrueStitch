"""Startet die Tests der Seite, damit sie überall mitlaufen, wo Node.js vorhanden ist."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(shutil.which("node") is None and "CI" not in os.environ, reason="Node.js fehlt")
@pytest.mark.parametrize("name", ["names", "parts", "stitches", "twin"])
def test_page_scripts(name: str) -> None:
    script = Path(__file__).parent / f"{name}.test.mjs"
    command = ["node", "--test", str(script)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
    assert result.returncode == 0, result.stdout + result.stderr
