"""Finds the save files below one folder. They are recognised by content, because a mod loader
may give its separate save any name (me3: `savefile` in the profile)."""
import os
import re
from typing import NamedTuple

from sharing import open_shared

DEPTH = 3                           # <root>/<Steam id>/<folder>/<file>
SMALLEST = 10 * 0x280000            # ten characters
ACCOUNT = re.compile(r"\d{17}")


class SaveFile(NamedTuple):
    path: str
    name: str                       # for the browser, so it never holds the Steam id
    account: str
    mtime: float                    # seconds


def is_save(path, size):
    if size < SMALLEST or path.lower().endswith(".bak"):
        return False
    with open_shared(path) as f:
        return f.read(4) == b"BND4"


def list_saves(root):
    """-> [SaveFile], newest first."""
    found = []

    def scan(folder, below):
        try:
            entries = list(os.scandir(folder))
        except OSError:
            return
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    if len(below) + 1 < DEPTH:
                        scan(entry.path, [*below, entry.name])
                    continue
                about = entry.stat()
                if not entry.is_file() or not is_save(entry.path, about.st_size):
                    continue
            except OSError:         # gone or unreadable
                continue
            name = "/".join([part for part in below if not ACCOUNT.fullmatch(part)] + [entry.name])
            account = next(filter(ACCOUNT.fullmatch, below), "")
            found.append(SaveFile(entry.path, ACCOUNT.sub("account", name), account, about.st_mtime))

    scan(root, [])
    return sorted(found, key=lambda save: -save.mtime)


def by_last_use(saves, picked_at=lambda save: 0):
    """The order to try them in at start: the one played or picked last comes first. A copy in a
    subfolder is probably a backup and may look new, so it has to be picked."""
    return sorted(saves, key=lambda save: -max(0 if "/" in save.name else save.mtime, picked_at(save)))
