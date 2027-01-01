"""What the tray menu does on Windows: settings, the server, the save folder, phones.

Nothing in here draws anything. The server and the extraction are child processes of the tray;
winapi.adopt() makes sure that they end with it, whatever happens.
"""
import json
import os
import socket
import subprocess
import sys
import time

import find
from extract import NO_WINDOW, PYTHON, ROOT, Problem

sys.path.append(os.path.join(ROOT, "server"))
from saves import ACCOUNT, list_saves       # noqa: E402

DEFAULTS = {"game": None, "saves": None, "port": 8099, "lan": False, "welcomed": False}     # None: look it up
PATIENCE = 20                       # seconds for the server to start


def home():
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "er-tracker")


def save_root(path):
    """The folder to read when given it, the one above it, or one with a Steam id."""
    path = os.path.abspath(path)
    if ACCOUNT.fullmatch(os.path.basename(path)):
        path = os.path.dirname(path)
    inside = os.path.join(path, "EldenRing")
    return inside if os.path.isdir(inside) else path


def addresses():
    """This PC's IPv4 addresses, the one used for the network first. Nothing is sent."""
    found = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            found.append(s.getsockname()[0])
        except OSError:
            pass
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    return [a for a in dict.fromkeys(found) if not a.startswith(("127.", "169.254.", "0."))]


class Control:
    def __init__(self, folder=None, adopt=lambda child: None):
        self.folder, self.adopt = folder or home(), adopt
        self.log = os.path.join(self.folder, "server.log")
        self.server = self.extraction = None
        self.path = os.path.join(self.folder, "settings.json")
        try:
            with open(self.path, encoding="utf-8") as f:
                stored = json.load(f)
        except (OSError, ValueError):
            stored = {}
        self.settings = {**DEFAULTS, **(stored if isinstance(stored, dict) else {})}

    def change(self, **new):
        self.settings.update(new)
        try:
            os.makedirs(self.folder, exist_ok=True)
            with open(self.path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=2)
            os.replace(self.path + ".tmp", self.path)
        except OSError as problem:
            raise Problem(f"The settings could not be stored: {problem}") from None

    def child(self, script, *args, **more):
        child = subprocess.Popen([*PYTHON, os.path.join(ROOT, *script), *args], stdin=subprocess.DEVNULL,
                                 stderr=subprocess.STDOUT, creationflags=NO_WINDOW, **more)
        self.adopt(child)
        return child

    # -- the server ---------------------------------------------------------------------------

    @property
    def state(self):
        if self.server is None:
            return "stopped"
        return "running" if self.server.poll() is None else "failed"

    @property
    def url(self):      # not "localhost": Windows would try IPv6 first and lose time
        return f"http://127.0.0.1:{self.settings['port']}/"

    def last_words(self):
        try:
            with open(self.log, encoding="utf-8", errors="replace") as f:
                return "".join(f.readlines()[-3:]).strip()
        except OSError:
            return ""

    def start(self):
        if self.state == "running":
            return
        saves = self.settings["saves"] or find.save_folder()
        if not saves:
            raise Problem("No Elden Ring saves found on this PC. Play until the game has saved once, or choose the folder in the menu.")
        args = ["--saves", saves, "--state", os.path.join(self.folder, "state"), "--port", str(self.settings["port"])]
        try:
            os.makedirs(self.folder, exist_ok=True)
            with open(self.log, "wb") as log:
                self.server = self.child(("server", "main.py"), *args, *(["--lan"] if self.settings["lan"] else []), stdout=log)
        except OSError as problem:
            raise Problem(f"The server could not be started: {problem}") from None
        end = time.monotonic() + PATIENCE
        while not self.ready():
            if self.server.poll() is not None:
                raise Problem(self.last_words() or "The server ended at once.")
            if time.monotonic() > end:
                self.stop()
                raise Problem("The server did not start in time.")
            time.sleep(0.2)

    def ready(self):
        """Asked of its log, not of the port: there, another program might answer."""
        try:
            with open(self.log, encoding="utf-8", errors="replace") as f:
                return "\nOpen http://" in f.read()
        except OSError:
            return False

    def stop(self):
        server, self.server = self.server, None
        if server and server.poll() is None:
            server.terminate()          # what it stores is written to one file and renamed, so nothing breaks
            server.wait(10)

    def again(self):
        """After a change of the settings, if it is running."""
        if self.state == "running":
            self.stop()
            self.start()

    def close(self):
        if self.extraction and self.extraction.poll() is None:
            self.extraction.kill()
        self.stop()

    # -- settings -----------------------------------------------------------------------------

    def allow_phones(self, on):
        self.change(lan=on)
        self.again()

    def phone_page(self):
        return f"{self.url}phone.html#{','.join(addresses())}"

    def read_saves_in(self, folder):
        """Another save folder, or None for the normal one. -> what to tell"""
        if folder is None:
            self.change(saves=None)
            self.again()
            return "Back to the normal save folder."
        folder = save_root(folder)
        found = list_saves(folder)
        if not found:
            raise Problem(f"No Elden Ring save in {folder}")
        normal = find.save_folder()
        same = normal and os.path.normcase(os.path.realpath(folder)) == os.path.normcase(os.path.realpath(normal))
        self.change(saves=None if same else folder)
        self.again()
        return f"Reading the saves in {folder}: " + ", ".join(save.name for save in found[:5])

    # -- map data -----------------------------------------------------------------------------

    @staticmethod
    def has_map():
        return os.path.isfile(os.path.join(ROOT, "data", "markers.json")) and \
            os.path.isfile(os.path.join(ROOT, "web", "tiles", "manifest.json"))

    def game(self):
        """-> the game's folder, or None: then the user has to say where it is"""
        chosen = self.settings["game"]
        return chosen if chosen and find.is_game(chosen) else find.find_game()

    def choose_game(self, folder):
        game = find.game_in(folder)
        if not game:
            raise Problem(f"Elden Ring is not in {folder}")
        self.change(game=game)

    def extract(self):
        """Reads the map data. Takes minutes."""
        game = self.game()
        if not game:
            raise Problem("Elden Ring was not found.")
        self.extraction = self.child(("windows", "extract.py"), game, stdout=subprocess.PIPE)
        said = self.extraction.communicate()[0].decode("utf-8", "replace").strip()
        if self.extraction.returncode:
            raise Problem(said[-600:])
        self.again()
        return "Map data updated."
