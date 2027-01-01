"""Reads what the map needs from an Elden Ring save, and never writes to it: the characters,
their event flags, attributes, deaths and position.

The layout follows ER-Save-Editor (MIT or Apache-2.0), EldenRing-SaveForge (GPL-3.0) and
EldenRingSaveCopier (MIT); links in NOTICE.txt next to this file.
"""
import hashlib
import math
import os
import struct
import time

from sharing import open_shared

SLOTS = 10                          # entries 0-9 are the characters, entry 10 lists them
FLAG_BYTES = 0x1BF99F
# The game takes a moment to write the file. On Windows reading can disturb it, so try less often.
TRIES, PAUSE = 12, 0.25 if os.name == "nt" else 0.1
ATTRIBUTES = ("vigor", "mind", "endurance", "strength", "dexterity", "intelligence", "faith", "arcane")


class BadSave(ValueError):
    """Not a save, damaged, or in a layout this version does not know."""


class Cursor:
    """Walks through bytes field by field. Going past the end is an error."""

    def __init__(self, data, at=0):
        self.data, self.at = data, at

    def skip(self, count):
        self.at += count
        if self.at > len(self.data):
            raise BadSave("the data ends too early")

    def bytes(self, count):
        self.skip(count)
        return self.data[self.at - count:self.at]

    def numbers(self, code):
        return struct.unpack("<" + code, self.bytes(struct.calcsize("<" + code)))

    def u32(self):
        return self.numbers("I")[0]

    def text(self, units):
        return self.bytes(units * 2).decode("utf-16-le", "replace").partition("\0")[0]

    def length(self, what, most):
        """The length of a list, refused where it cannot be right: then something before it was misread."""
        count = self.u32()
        if count > most:
            raise BadSave(f"unexpected layout: {what} has length {count}")
        return count


def inventory(items, key_items):
    """A counter and a fixed number of places, twice, then two counters."""
    return 4 + items * 12 + 4 + key_items * 12 + 8


def read_slot(data):
    """One character. Several parts vary in length, so nothing after the first of them has a
    fixed place: everything in between has to be stepped over in order."""
    c = Cursor(data)
    version = c.u32()
    if not version:
        raise BadSave("the slot is empty")
    c.skip(4 + 0x18)                                    # map, unknown
    for _ in range(5120 if version > 81 else 5118):     # items owned: weapons and armour carry more
        _handle, item = c.numbers("II")
        if item and item >> 28 == 0:
            c.skip(13)
        elif item >> 28 == 1:
            c.skip(8)

    player = c.at
    c.skip(0x1B0 + 0xD0)                                # attributes and name, active effects
    c.skip(0x58 + 0x1C + 0x58 + 0x58)                   # equipment, in several forms
    c.skip(inventory(0xA80, 0x180))
    c.skip(0x74 + 0x8C + 0x18)                          # spells, quick items and pouch, gestures
    c.skip(8 * c.length("list of projectiles", 0x1000))
    c.skip(0x9C + 0x0C)                                 # equipment again, physick
    if c.bytes(0x12F)[4:8] != b"FACE":
        raise BadSave("unexpected layout: no face data where it should be")
    c.skip(inventory(0x780, 0x80) + 0x100)              # storage box, gestures known
    c.skip(4 * c.length("list of regions", 0x1000))
    c.skip(0x28 + 1 + 0x44 + 8)                         # horse, unknown, bloodstain, unknown
    c.skip(4)
    c.skip(c.length("menu data", 0x10000))
    c.skip(0x34 + 8 + 7000 * 16)                        # trophies, items ever owned
    c.skip(4)
    c.skip(c.length("tutorial data", 0x10000))
    c.skip(3)
    deaths = c.u32()
    c.skip(22)                                          # online state, last grace, timers
    flags = c.bytes(FLAG_BYTES)
    if c.bytes(1) != b"\0":
        raise BadSave("unexpected layout: the event flags do not end where they should")
    position = read_position(c)
    values = struct.unpack_from("<8I", data, player + 0x34)
    return {"flags": flags, "deaths": deaths, "position": position, "stats": dict(zip(ATTRIBUTES, values))}


def read_position(c):
    """-> ((area, block, number), x, y, z) or None. It follows the flags, so a surprise
    here must not cost those."""
    try:
        for _ in range(5):
            c.skip(c.length("world data", len(c.data)))
        x, y, z = c.numbers("3f")
        _last, number, block, area = c.bytes(4)
    except BadSave:
        return None
    return ((area, block, number), x, y, z) if all(map(math.isfinite, (x, y, z))) and 10 <= area < 100 else None


def read_profiles(data):
    """The list on the game's own load screen."""
    c = Cursor(data)
    c.skip(4 + 8 + 0x140 + 4)                           # unknown, Steam id, settings
    c.skip(c.length("menu settings", 0x10000))
    used, found = c.bytes(SLOTS), []
    for slot, on in enumerate(used):
        after = c.at + 0x24C
        name = c.text(17)
        level, seconds = c.numbers("II")
        c.at = after
        if on == 1:
            found.append({"slot": slot, "name": name, "level": level, "secondsPlayed": seconds})
    return found


def read_parts(data):
    """The parts of the file, each behind its own checksum -> [(content, intact)]"""
    if data[:4] != b"BND4":
        raise BadSave("not an Elden Ring save")
    if len(data) < 0x40 + (SLOTS + 1) * 0x20 or struct.unpack_from("<I", data, 0x0C)[0] <= SLOTS:
        raise BadSave("the save has too few parts")
    parts, view = [], memoryview(data)
    for i in range(SLOTS + 1):
        size, start = struct.unpack_from("<8xQI", data, 0x40 + i * 0x20)
        content = view[start + 16:start + size]
        intact = start + size <= len(data) and hashlib.md5(content, usedforsecurity=False).digest() == view[start:start + 16]
        parts.append((bytes(content) if intact else b"", intact))
    return parts


class EventFlags:
    """Event flags by number. `table` says which thousand of them is stored where."""

    def __init__(self, data, table):
        self.data, self.table = data, table

    def __contains__(self, flag):
        thousand, number = divmod(flag, 1000)
        place = self.table.get(thousand)
        return place is not None and bool(self.data[place * 125 + (number >> 3)] & 0x80 >> (number & 7))


def load_flag_table(path):
    """data/eventflag_bst.txt -> {flag // 1000: place}"""
    with open(path, encoding="ascii") as f:
        return {int(thousand): int(place) for thousand, place in (line.split(",") for line in f if line.strip())}


def read_save(path, table):
    """-> [{slot, name, level, secondsPlayed, error, ...}]: every character in the file.

    The file may be caught half written. The checksums tell, so then it is read again. A
    character that stays damaged is listed with the reason, the others are not affected.
    """
    for left in reversed(range(TRIES)):
        try:
            with open_shared(path) as f:
                content = f.read()
            parts = read_parts(content)
            if not parts[SLOTS][1]:
                raise BadSave("the list of characters is damaged")
            profiles = read_profiles(parts[SLOTS][0])
            if all(parts[p["slot"]][1] for p in profiles):
                break
        except (BadSave, OSError):
            if not left:
                raise
        if left:
            time.sleep(PAUSE)
    characters = []
    for profile in profiles:
        content, intact = parts[profile["slot"]]
        try:
            if not intact:
                raise BadSave("the checksum is wrong")
            slot = read_slot(content)
            characters.append({**profile, **slot, "flags": EventFlags(slot["flags"], table), "error": None})
        except BadSave as problem:
            characters.append({**profile, "error": str(problem)})
    return characters
