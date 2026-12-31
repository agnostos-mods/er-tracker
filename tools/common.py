"""What all extraction scripts need: folders, the opened game, and reading and writing results."""
import json
import os
import sys

from gamefiles import params, require_game_dir
from gamefiles.archives import Archives

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA, CACHE, WEB = (os.path.join(ROOT, name) for name in ("data", "cache", "web"))
MAP_LIST = os.path.join(CACHE, "map-list.txt")

sys.stdout.reconfigure(encoding="utf-8")


def open_game():
    """-> (game folder, archives)"""
    game = require_game_dir()
    return game, Archives(game, CACHE)


def table(tables, name):
    """-> (rows, layout) of a parameter table; says so when they do not fit together."""
    rows, layout = tables[name], params.Layout(name)
    if rows.row_size != layout.row_size:
        print(f"  ! {name}: MISMATCH, rows have {rows.row_size} bytes, expected {layout.row_size}")
    return rows.rows, layout


def real(text):
    """A text of the game, or "" for its placeholder."""
    return "" if not text or text.startswith("%null%") else text


def map_ids():
    """All maps of this installation, as found by find_maps.py."""
    with open(MAP_LIST, encoding="utf-8") as f:
        return f.read().split()


def load(*path):
    with open(os.path.join(DATA, *path), encoding="utf-8") as f:
        return json.load(f)


def save(path, content):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(content, f, ensure_ascii=False)
    print(f"-> {os.path.relpath(path, ROOT)}")
