"""Verbindet Kommandozeile und offene Seiten: Diese zeigen, was dort entsteht, und umgekehrt."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any


class Live:
    """Jede Änderung bekommt eine höhere Nummer. So weiß eine Seite, was sie schon gezeigt hat."""

    def __init__(self) -> None:
        self.number = 0
        self.motif: dict[str, Any] | None = None  # zuletzt gezeigtes Motiv, egal von wem
        self._running: list[str] = []  # Motive von der Kommandozeile, das erste ist gerade dran
        self._result: dict[str, Any] | None = None  # letztes Motiv der Kommandozeile samt Antwort
        self._result_number = 0

    @contextmanager
    def work(self, name: str) -> Iterator[None]:
        """Solange rechnet die Kommandozeile."""
        self._running.append(name)
        self._count()
        try:
            yield
        finally:  # auch nach Strg+C oder einem Absturz
            self._running.remove(name)
            self._count()

    def show(self, motif: dict[str, Any], status: int, answer: bytes) -> None:
        self.motif = motif
        self._result = motif | {"status": status, "answer": answer.decode()}
        self._count()
        self._result_number = self.number

    def news(self, since: int | None) -> dict[str, Any]:
        """Motiv oder Ergebnis nur, wenn gefragt, denn beide können groß sein."""
        return {
            "number": self.number,
            "running": self._running[0] if self._running else None,
            "motif": self.motif if since is None else None,
            "result": self._result if since is not None and since < self._result_number else None,
        }

    def _count(self) -> None:
        # Aus der Uhrzeit, damit die Nummern auch nach einem Neustart weiter steigen.
        self.number = max(self.number + 1, time.time_ns() // 1_000_000)
