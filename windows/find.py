"""Finds the game and its saves on Windows.

Steam writes down where it is installed (registry), in which folders it keeps games
(libraryfolders.vdf), and for each game the name of its folder (appmanifest_<id>.acf).
"""
import os
import re

APP = 1245620
USUAL_NAME = "ELDEN RING"
PAIR = re.compile(r'"((?:\\.|[^"\\])*)"[ \t]+"((?:\\.|[^"\\])*)"')


def values(path, key):
    """All values of a key in one of Steam's text files; none if it cannot be read."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            pairs = PAIR.findall(f.read())
    except OSError:
        return []
    return [re.sub(r"\\(.)", r"\1", value) for name, value in pairs if name.lower() == key]


def steam_folders():
    """Where Steam says it is installed: for this user, then for the whole PC."""
    import winreg
    found = []
    for root, path, name in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                             (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
        try:
            with winreg.OpenKey(root, path) as key:
                found.append(os.path.normpath(winreg.QueryValueEx(key, name)[0]))
        except OSError:
            pass
    return found


def is_game(folder):
    return os.path.isfile(os.path.join(folder, "regulation.bin"))


def game_in(folder):
    """-> the folder with regulation.bin, when given that one or the one above it; else None"""
    return next((f for f in (folder, os.path.join(folder, "Game")) if is_game(f)), None)


def find_game(steams=None):
    """-> the game's folder, or None"""
    for steam in steam_folders() if steams is None else steams:
        libraries = [steam, *values(os.path.join(steam, "steamapps", "libraryfolders.vdf"), "path")]
        for library in dict.fromkeys(map(os.path.normpath, libraries)):
            apps = os.path.join(library, "steamapps")
            names = values(os.path.join(apps, f"appmanifest_{APP}.acf"), "installdir")
            for name in (*names, USUAL_NAME):
                if game := game_in(os.path.join(apps, "common", name)):
                    return game
    return None


def save_folder():
    """-> where the game keeps its saves, or None when there are none yet"""
    base = os.environ.get("APPDATA")
    folder = base and os.path.join(base, "EldenRing")
    return folder if folder and os.path.isdir(folder) else None
