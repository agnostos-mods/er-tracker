"""Reads the map data from the game on Windows, as ./er-tracker extract does on Linux.

    python windows/extract.py [game folder]     without one, the game is looked up through Steam

The game's files are only read. Everything goes into this folder; the log is cache/extract.log.
"""
import os
import subprocess
import sys
import time

import find

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OODLE = "oo2core_6_win64.dll"       # comes with the game
# The same steps as in ./er-tracker; a test compares them. With a text, the map works without the step.
STEPS = (("extract_tiles.py", None), ("extract_places.py", None), ("find_maps.py", None), ("extract_items.py", None),
         ("extract_map_symbols.py", None),
         ("extract_item_icons.py", "Item symbols skipped; everything else is fine."),
         ("extract_characters.py", "Characters skipped; everything else is fine."))
# Said with options: the Python in the ZIP does not listen to environment variables.
PYTHON = (sys.executable, "-X", "utf8", "-B")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Problem(Exception):
    """Something to tell the user."""


def extract(game, say, root=ROOT):
    """Runs all steps and passes on what to show, line by line. Raises Problem when it cannot go on."""
    if not find.is_game(game):
        raise Problem(f"Elden Ring is not in {game}")
    oodle = os.path.join(game, OODLE)
    if not os.path.isfile(oodle):
        raise Problem(f"{OODLE} is missing in {game}. In Steam, have the game files verified.")
    log = os.path.join(root, "cache", "extract.log")
    try:
        for folder in (("cache",), ("web", "tiles")):
            os.makedirs(os.path.join(root, *folder), exist_ok=True)
        open(log, "w").close()
    except OSError as problem:
        raise Problem(f"Cannot write to {root}: {problem.strerror}. Move the tracker to a folder of your own.") from None
    env = {**os.environ, "ER_GAME_DIR": game, "ER_LINOODLE": oodle}

    def run(name, out, *more):
        return subprocess.run([*PYTHON, *(more or [os.path.join(root, "tools", name)])], env=env, stdin=subprocess.DEVNULL,
                              stdout=out, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)

    test = run("", subprocess.PIPE, "-c", "import PIL._imaging, PIL._webp")
    if test.returncode:
        reason = test.stdout.decode("utf-8", "replace").strip().splitlines()[-1:]
        raise Problem("Windows did not load Pillow, the part that makes the pictures. It has no signature, so Smart App "
                      "Control may have blocked it: Windows Security > App & browser control.\n\n" + "".join(reason))
    for name, without in STEPS:
        start = time.monotonic()
        with open(log, "ab") as f:
            f.write(f"\n== {name}\n".encode())
            f.flush()
            failed = run(name, f).returncode
        say(f"  {name:<24}{'FAILED' if failed else 'ok'}  {time.monotonic() - start:.0f} s")
        if failed and not without:
            with open(log, encoding="utf-8", errors="replace") as f:
                raise Problem("The end of the log:\n" + "".join(f.readlines()[-15:]) + f"\nFull log: {log}")
        if failed:
            say(without)
    for line in run("report.py", subprocess.PIPE).stdout.decode("utf-8", "replace").splitlines():
        say(line)
    say(f"\nFull log: {log}")


def main():
    sys.stdout.reconfigure(errors="replace", line_buffering=True)
    given = sys.argv[1] if len(sys.argv) > 1 else None
    game = find.game_in(given) if given else find.find_game()
    if not game:
        sys.exit(f"Elden Ring is not in {given}" if given else
                 "Elden Ring was not found through Steam. Give its folder: python windows/extract.py <folder>")
    print(f"Reading {game}")
    try:
        extract(game, print)
    except Problem as problem:
        sys.exit(str(problem))


if __name__ == "__main__":
    main()
