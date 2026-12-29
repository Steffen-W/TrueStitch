"""Rechnet in einem eigenen Prozess, damit die Oberfläche immer antwortet.

Threads beschleunigen Ink/Stitch kaum, denn es rechnet überwiegend in Python (Messwerte in
doc/04-technik.md). Ein Prozess lässt sich außerdem mitten in der Berechnung beenden, und ein Absturz
von Ink/Stitch reißt den Server nicht mit.
"""

import asyncio
import logging
import multiprocessing
import signal
import tempfile
import threading
from collections.abc import Awaitable, Callable
from multiprocessing.connection import Connection

from truestitch import inkstitch
from truestitch.digitize import Report
from truestitch.plan import TooLargeError

POLL_S = 0.02

_log = logging.getLogger(__name__)


class Abandoned(Exception):
    """Niemand wartet mehr auf das Ergebnis."""


class Worker:
    """Führt einen Auftrag nach dem anderen aus. Der Prozess startet bei Bedarf neu."""

    def __init__(self) -> None:
        self._process: multiprocessing.process.BaseProcess | None = None
        self._pipe: Connection
        self._folder: tempfile.TemporaryDirectory[str]
        self._lock = asyncio.Lock()

        self.job_id = ""
        self.progress: tuple[str, int, int] | None = None  # zuletzt gemeldeter Stand dieses Auftrags

    def start(self) -> None:
        # "spawn" gibt es auf allen Systemen, so verhält sich TrueStitch überall gleich.
        context = multiprocessing.get_context("spawn")
        self._pipe, theirs = context.Pipe()
        # Der Ordner gehört dem Server, denn ein abgebrochener Prozess räumt nicht mehr auf.
        self._folder = tempfile.TemporaryDirectory(prefix="truestitch-", ignore_cleanup_errors=True)
        self._process = context.Process(target=_serve, args=(theirs, self._folder.name), daemon=True)
        # Der Prozess erbt, dass Strg+C ihn nicht betrifft. Sonst meldete er sich beim Beenden noch während des Ladens.
        in_main_thread = threading.current_thread() is threading.main_thread()  # nur dort erlaubt Python das
        previous = signal.signal(signal.SIGINT, signal.SIG_IGN) if in_main_thread else None
        try:
            self._process.start()
        finally:
            if in_main_thread:
                signal.signal(signal.SIGINT, previous)
        theirs.close()  # sonst bliebe das Ende des Prozesses unbemerkt

    def stop(self) -> None:
        if self._process is not None:
            self._process.kill()
            self._process.join()
            self._pipe.close()
            self._folder.cleanup()
            self._process = None

    async def run[*Args, R](
        self, job_id: str, is_abandoned: Callable[[], Awaitable[bool]], job: Callable[[Report, *Args], R], *args: *Args
    ) -> R:
        """Führt ``job`` aus. Ein ``ValueError`` daraus kommt hier wieder an."""
        async with self._lock:
            if await is_abandoned():  # schon beim Warten auf den vorherigen Auftrag
                raise Abandoned
            if self._process is None:
                self.start()
            self.job_id, self.progress = job_id, None
            finished = False
            try:
                # Große Dateien zu übertragen dauert, im Thread hält es den Server nicht auf.
                await asyncio.to_thread(self._pipe.send, (job, args))
                while not finished:
                    while not self._pipe.poll():
                        if await is_abandoned():
                            raise Abandoned
                        await asyncio.sleep(POLL_S)
                    finished, message = await asyncio.to_thread(self._pipe.recv)
                    if not finished:
                        self.progress = message
                result, problem = message
            except (EOFError, OSError) as error:
                if process := self._process:  # sonst hat ihn der Server selbst beendet
                    await asyncio.to_thread(process.join, 1)  # erst danach steht der Rückgabewert fest
                    _log.error("Der Rechenprozess ist abgebrochen, Rückgabewert %s", process.exitcode)
                raise ValueError("Diese Datei lässt sich nicht verarbeiten, die Berechnung ist abgebrochen.") from error
            finally:
                if not finished:
                    self.stop()
        if problem is not None:
            raise problem
        answer: R = result
        return answer


def _serve(pipe: Connection, folder: str) -> None:
    tempfile.tempdir = folder
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Windows vererbt es nicht
    inkstitch.load()

    def report(step: str, done: int, total: int) -> None:
        pipe.send((False, (step, done, total)))

    while True:
        try:
            job, args = pipe.recv()
        except EOFError:  # der Server ist weg
            return
        answer: tuple[object, ValueError | None]
        try:
            answer = (job(report, *args), None)
        except TooLargeError as error:
            answer = (None, error)
        except ValueError as error:  # auch aus fremden Bibliotheken, die sich nicht immer übertragen lassen
            answer = (None, ValueError(str(error)))
        pipe.send((True, answer))
        del job, args, answer  # sonst blieben sie bis zum nächsten Auftrag im Speicher
