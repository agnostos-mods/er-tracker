"""Readers for the files of an installed Elden Ring. Nothing here writes to the game.

    archives.py    DataN.bhd/.bdt: find a file by its path and read it
    containers.py  DCX (compression), BND4/BHF4 (bundles), TPF (textures)
    params.py      regulation.bin: parameter tables; layouts.py: their fields
    texts.py       FMG: the game's own texts
    maps.py        MSB: what is placed where in a map
    tiles.py       which picture of a map tile shows it fully discovered
    scripts.py     EMEVD: calls of common events
    oodle.py       Oodle decompression through the game's own library

The formats were worked out by others; NOTICE.txt lists the projects this follows.
"""
import os


def require_game_dir(explicit=None):
    """The game folder: an explicit argument, else the ER_GAME_DIR environment variable."""
    folder = explicit or os.environ.get("ER_GAME_DIR") or ""
    if not os.path.isfile(os.path.join(folder, "regulation.bin")):
        raise SystemExit(f"No Elden Ring installation in {folder or '(no folder given)'}: set ER_GAME_DIR to the "
                         "folder that contains eldenring.exe and regulation.bin")
    return folder


def wide_text(data, start):
    """The UTF-16 text at `start`, up to its terminating zero."""
    end = start
    while data[end:end + 2] not in (b"\0\0", b""):
        end += 2
    return bytes(data[start:end]).decode("utf-16-le", "replace")
