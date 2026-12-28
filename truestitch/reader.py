"""Liest Stickdateien. Sie enthalten nur Bewegungen, daher fehlen Lage und Objekt."""

from pathlib import Path

from truestitch import inkstitch
from truestitch.plan import ColorBlock, Command, Stitch

UNITS_PER_MM = 10


def read(path: Path) -> tuple[ColorBlock, ...]:
    pystitch = inkstitch.load().pystitch
    commands: dict[int, Command] = {
        pystitch.STITCH: "stitch",
        pystitch.JUMP: "jump",
        pystitch.TRIM: "trim",
        pystitch.COLOR_CHANGE: "color_change",
        pystitch.STOP: "stop",
    }
    try:
        pattern = pystitch.read(str(path))
    except Exception as error:  # pystitch meldet beschädigte Dateien mit ganz verschiedenen Fehlern
        raise ValueError("Die Stickdatei ist beschädigt oder hat ein anderes Format.") from error

    blocks: list[list[Stitch]] = [[]]
    for x, y, raw_command in pattern.stitches if pattern else []:
        command = commands.get(raw_command & pystitch.COMMAND_MASK)
        if command is None:  # zum Beispiel das Dateiende
            continue
        blocks[-1].append(Stitch(x / UNITS_PER_MM, y / UNITS_PER_MM, command, None, None))
        if command == "color_change":
            blocks.append([])
    if not any(stitch.command == "stitch" for block in blocks for stitch in block):
        raise ValueError("Die Datei enthält keine Stiche oder ist keine Stickdatei.")
    threads = [thread.hex_color() for thread in pattern.threadlist]
    return tuple(
        ColorBlock(threads[i] if i < len(threads) else "#000000", tuple(block))
        for i, block in enumerate(blocks)
        if block
    )
