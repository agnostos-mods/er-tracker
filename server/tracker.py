"""What the browser is told: the markers, and the progress of the characters in the save being
watched. Every change of that save is read again and sent to all open pages."""
import hashlib
import json
import os
import queue
import sys
import threading
import time

from markers import assemble, places_apart
from save import BadSave, read_save
from saves import by_last_use, list_saves

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from worldmap import WorldMap       # noqa: E402  the one place that knows how positions become pixels

WINDOWS = os.name == "nt"
SETTLE = 1.5 if WINDOWS else 0.35   # seconds between noticing a change and reading the file
BACKLOG = 50                        # messages a page may be behind before it has to reconnect


class Refused(ValueError):
    """The browser asked for something that does not exist."""


def load_json(path, fallback):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return fallback
    except (OSError, ValueError) as problem:
        print(f"cannot read {path}: {problem}")
        return fallback


def encode(content):
    return json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode()


class World:
    """Everything made by ./er-tracker extract. Any of the files may be missing."""

    def __init__(self, folder):
        def load(name):
            content = load_json(os.path.join(folder, name), {})
            # Written by an old version, before names were plain text: better an empty map than none.
            return {} if any(not isinstance(m.get("name"), str) for m in content.get("markers", ())) else content

        items = load("items.json")
        self.people = load_json(os.path.join(ROOT, "data", "npc-states.json"), {}).get("characters", [])
        self.markers, self.dungeons, self.no_entrance = assemble(
            load("markers.json").get("markers", []), items.get("markers", []), load("characters.json"), self.people)
        self.map = WorldMap.from_dump(load_json(os.path.join(folder, "legacy-conv.json"), {}))
        self.ids = {m["id"] for m in self.markers}
        # A marker can have several flags: Leyndell exists before and after it burns, and five of
        # its graces twice, in the same place. Any of the flags means the player has been there.
        self.flags = [(m["id"], m.get("flags") or [m["flag"]]) for m in self.markers if m.get("flags") or m.get("flag")]
        self.markers_json = encode({"markers": self.markers, "dungeons": self.dungeons, "apart": places_apart(self.markers)})
        self.texts_json = encode(items.get("texts", {}))

    def found(self, flags):
        return [id_ for id_, own in self.flags if any(flag in flags for flag in own)]

    def stories(self, flags):
        """Where each character's story stands, only when the save is clear about it."""
        out = {}
        for person in self.people:
            active = [text for flag, text in person["states"].items() if int(flag) in flags]
            if person["base"] + 3 in flags:
                out[person["names"][0]] = {"dead": True}
            elif len(active) == 1:
                out[person["names"][0]] = {"text": active[0]}
        return out

    def describe(self, character):
        """A character of the save, as the browser gets it."""
        out = {**{k: character[k] for k in ("slot", "name", "level", "secondsPlayed", "error")},
               "stats": character.get("stats"), "deaths": character.get("deaths"), "place": None, "found": [], "npcs": {}}
        if not character["error"]:
            spot = character["position"] and self.map.place(*character["position"])
            out.update(place=spot and spot.fields(), found=self.found(character["flags"]), npcs=self.stories(character["flags"]))
        return out


class Memory:
    """What has to survive a restart: check marks, the save picked last, and the character that
    was on screen for each save."""

    def __init__(self, folder):
        self.path = os.path.join(folder, "user-state.json")
        content = load_json(self.path, {})
        if not content and os.path.exists(self.path):       # damaged: do not write over it
            os.replace(self.path, self.path + ".unreadable")
        self.checked, self.slots = content.get("checked") or {}, content.get("slots") or {}
        self.picked = content.get("picked") or {}

    def write(self):
        try:
            os.makedirs(os.path.dirname(self.path), mode=0o700, exist_ok=True)
            # Renamed into place, so a crash while writing cannot lose the check marks.
            with open(self.path + ".tmp", "w", encoding="utf-8") as f:
                json.dump({"checked": self.checked, "slots": self.slots, "picked": self.picked}, f, ensure_ascii=False, indent=2)
            os.replace(self.path + ".tmp", self.path)
        except OSError as problem:
            print(f"cannot store the check marks: {problem}")


class Tracker:
    def __init__(self, world, memory, table, folder):
        self.world, self.memory, self.table, self.folder = world, memory, table, folder
        self.lock = threading.RLock()       # held for every look at or change of what follows
        self.path = None                    # the save being watched
        self.seen = None                    # its time stamp when it was last looked at
        self.saved_at = None
        self.characters = []
        self.slot = None                    # on screen: picked in the sidebar, or being played
        self.played = None                  # the slot whose playtime went up last
        self.pages = set()
        self.known = {}                     # path -> (time stamp, characters), for the list of saves
        try:
            self.folder_id = os.stat(folder).st_ino
        except OSError:
            self.folder_id = 0

    def id_of(self, path):
        """What the browser and the state file call a save: stable, but says nothing about the
        path or the Steam account. The container always sees the saves under the same path, so
        the folder's inode tells two folders apart."""
        return hashlib.sha256(f"{self.folder_id}:{path}".encode("utf-8", "surrogateescape")).hexdigest()[:16]

    # -- reading ------------------------------------------------------------------------------

    def read(self, path):
        """-> (time stamp, characters)"""
        stamp = os.stat(path).st_mtime
        return stamp, [self.world.describe(c) for c in read_save(path, self.table)]

    def open_first(self, preferred=None):
        """Opens the save used last. -> False when there is none that can be read."""
        def picked_at(save):
            return self.memory.picked.get("at", 0) / 1000 if self.memory.picked.get("save") == self.id_of(save.path) else 0
        for path in [preferred] if preferred else [save.path for save in by_last_use(list_saves(self.folder), picked_at)]:
            try:
                self.show(path, *self.read(path))
                return True
            except (BadSave, OSError) as problem:
                print(f"cannot read {path}: {problem}")
        return False

    def show(self, path, stamp, characters):
        self.path, self.seen, self.saved_at, self.characters = path, stamp, stamp, characters
        self.slot, self.played = self.remembered(path, characters), None

    def remembered(self, path, characters):
        slot = self.memory.slots.get(self.id_of(path))
        return slot if any(c["slot"] == slot for c in characters) else None

    def shown(self):
        return next((c for c in self.characters if c["slot"] == self.slot), None) or next(iter(self.characters), None)

    def choose(self, slot):
        """Shows this slot, and again the next time this save is opened."""
        self.slot = slot
        if slot is None:
            self.memory.slots.pop(self.id_of(self.path), None)
        else:
            self.memory.slots[self.id_of(self.path)] = slot
        self.memory.write()

    # -- following the save -------------------------------------------------------------------

    def watch(self, pause):
        """Looks at the time stamp again and again. Never returns."""
        while True:
            time.sleep(pause)
            try:
                self.look()
            except Exception as problem:    # nothing that goes wrong with one save may end the watch
                print(f"[watch] {type(problem).__name__}: {problem}")
                self.send("trouble", {"message": "the save could not be read"})

    def look(self):
        path = self.path
        try:
            stamp = os.stat(path).st_mtime
        except OSError:                     # being replaced, or gone
            return
        if stamp == self.seen:
            return
        self.seen = stamp
        time.sleep(SETTLE)
        if WINDOWS and os.stat(path).st_mtime != stamp:
            return                          # still being written: the next look waits again, see sharing.py
        stamp, characters = self.read(path)
        with self.lock:
            if path == self.path:           # else another save was picked in the meantime
                self.update(stamp, characters)

    def update(self, stamp, characters):
        before = {c["slot"]: c for c in self.characters}
        self.characters, self.seen, self.saved_at = characters, stamp, stamp
        if self.slot is not None and all(c["slot"] != self.slot for c in characters):
            self.choose(None)               # deleted in the game
        known = [(before[c["slot"]], c) for c in characters if c["slot"] in before]
        # A save does not say which character is loaded, but only that one's playtime moves. Acts
        # only when it is another one than before, so the next autosave does not undo a pick.
        played = [new["slot"] for old, new in known if new["secondsPlayed"] > old["secondsPlayed"]]
        if len(played) == 1 and played[0] != self.played:
            self.played = played[0]
            if self.slot != self.played:
                self.choose(self.played)
        news = []
        for old, new in known:
            had = set(old["found"])
            ids = [id_ for id_ in new["found"] if id_ not in had]
            if ids:
                news.append({"slot": new["slot"], "ids": ids})
        self.send("state", {**self.state(), "newlyFound": news})
        print(f"[watch] {self.summary()}, {sum(len(n['ids']) for n in news)} new")

    def summary(self):
        c = self.shown()
        return f"{c['name']}, level {c['level']}, {len(c['found'])} of {len(self.world.flags)} found" if c else "no character"

    # -- what the pages ask for ---------------------------------------------------------------

    def state(self):
        return {"save": self.id_of(self.path), "savedAt": round(self.saved_at * 1000), "slot": self.slot,
                "characters": self.characters, "checked": self.memory.checked}

    def saves(self):
        found = list_saves(self.folder)
        accounts = sorted({save.account for save in found})
        return {"current": self.id_of(self.path), "slot": self.slot, "saves": [
            {"id": self.id_of(save.path), "account": accounts.index(save.account) + 1, "name": save.name,
             "characters": self.names_in(save)} for save in found]}

    def names_in(self, save):
        """Who is in a save. Kept until the file changes, because reading one takes a moment."""
        stamp, names = self.known.get(save.path, (None, []))
        if stamp != save.mtime:
            try:
                names = [{k: c[k] for k in ("slot", "name", "level")} for c in read_save(save.path, self.table)]
            except (BadSave, OSError):
                names = []
            self.known[save.path] = save.mtime, names
        return names

    def pick(self, save_id, slot):
        """Another save, another character, or both. The browser only knows ids, and one has to
        belong to a file that list_saves() finds. Without a slot, the one shown last."""
        path = next((save.path for save in list_saves(self.folder) if self.id_of(save.path) == save_id), None)
        if not path:
            raise Refused("unknown save")
        try:
            new = self.read(path) if path != self.path else None
        except (BadSave, OSError) as problem:
            print(f"cannot read {path}: {problem}")
            raise Refused(str(problem) if isinstance(problem, BadSave) else "the save could not be read") from None
        with self.lock:
            characters = new[1] if new else self.characters
            if slot is None:
                slot = self.remembered(path, characters)
            elif all(c["slot"] != slot for c in characters):
                raise Refused(f"no character in slot {slot}")
            if new:
                self.show(path, *new)
                self.memory.picked = {"save": save_id, "at": round(time.time() * 1000)}
            self.choose(slot)
            self.send("state", self.state())

    def check(self, marker_id, on):
        if marker_id not in self.world.ids:
            raise Refused("unknown marker")
        with self.lock:
            if on:
                self.memory.checked[marker_id] = True
            else:
                self.memory.checked.pop(marker_id, None)
            self.memory.write()
            self.send("checked", {"id": marker_id, "on": on})

    # -- live connections ---------------------------------------------------------------------

    def join(self):
        """-> a queue of messages for one page, beginning with the current state"""
        page = queue.Queue(BACKLOG)
        with self.lock:
            page.put(self.message("state", self.state()))
            self.pages.add(page)
        return page

    def leave(self, page):
        with self.lock:
            self.pages.discard(page)

    @staticmethod
    def message(event, content):
        return b"event: %s\ndata: %s\n\n" % (event.encode(), encode(content))

    def send(self, event, content):
        with self.lock:
            message = self.message(event, content)
            for page in list(self.pages):
                try:
                    page.put_nowait(message)
                except queue.Full:
                    self.pages.discard(page)
                    page.queue.clear()      # makes room for the word that it is over
                    page.put_nowait(None)
