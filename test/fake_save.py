"""Builds made-up saves in the layout of the real ones. Lengths that vary in the game vary here."""
import hashlib
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "server"))

from save import FLAG_BYTES, load_flag_table

SLOT = 0x280000
TABLE = load_flag_table(os.path.join(ROOT, "data", "eventflag_bst.txt"))


def u32(*values):
    return struct.pack(f"<{len(values)}I", *values)


def listed(content):
    return u32(len(content)) + content


def build_slot(c, rnd=None):
    """`rnd`: a random.Random for lengths and contents. Without it all is as short and empty as possible."""
    below = rnd.randrange if rnd else lambda n: 0
    noise = rnd.randbytes if rnd else bytes
    version = c.get("version", 200)

    def item():
        kind, a, b = below(5), below(9999), below(9999)
        return (u32(0, 0),
                u32(0x80800000 + a, 1000000 + b) + noise(13),       # weapon
                u32(0x90800000 + a, 0x10000000 + b) + noise(8),     # armour
                u32(0xA0000000 + a, 0x20000000 + b),
                u32(0xC0800000 + a, 0x80000000 + b))[kind]

    def world():
        return listed(noise(12) + listed(bytes(below(3000))) + noise(8))

    player = bytearray(noise(0x1B0))
    struct.pack_into("<8I", player, 0x34, *c.get("stats", [0] * 8))
    flags = bytearray(FLAG_BYTES)
    for flag in c.get("flags", ()):
        flags[TABLE[flag // 1000] * 125 + flag % 1000 // 8] |= 0x80 >> flag % 1000 % 8
    projectiles, regions = below(40), below(400)
    out = b"".join([
        u32(version), noise(4 + 0x18), *(item() for _ in range(5120 if version > 81 else 5118)),
        player, noise(0xD0 + 0x58 + 0x1C + 0x58 + 0x58), noise(4 + 0xA80 * 12 + 4 + 0x180 * 12 + 8), noise(0x74 + 0x8C + 0x18),
        u32(projectiles), noise(8 * projectiles), noise(0x9C + 0x0C),
        u32(0xFFFFFFFF), b"FACE", u32(4, 0x120), noise(0x12F - 16), noise(4 + 0x780 * 12 + 4 + 0x80 * 12 + 8 + 0x100),
        u32(regions), noise(4 * regions), bytes(0x28 + 1 + 0x44 + 8), u32(0), listed(noise(0x1000)),
        noise(0x34 + 8 + 7000 * 16), u32(0), listed(u32(3) + noise(0x3FC)), bytes(3), u32(c.get("deaths", 0)), bytes(22),
        flags, bytes(1),
        listed(noise(below(3000))), listed(noise(below(3000))), world(), world(), listed(noise(below(3000))),
        struct.pack("<3f", *c.get("position", (0, 0, 0))), bytes(reversed(c.get("map", (0, 0, 0, 0)))), bytes(16 + 1 + 28)])
    return out.ljust(SLOT, b"\0")


def build_save(characters, rnd=None):
    """characters: [{slot, name, level, seconds, ...see build_slot}]"""
    profiles = bytearray(0x60000)
    struct.pack_into("<I", profiles, 0x150, 0x1800)
    for c in characters:
        at = 0x195E + c["slot"] * 0x24C
        profiles[0x1954 + c["slot"]] = 1
        name = c["name"].encode("utf-16-le")
        profiles[at:at + len(name)] = name
        struct.pack_into("<2I", profiles, at + 0x22, c["level"], c["seconds"])
    by_slot = {c["slot"]: c for c in characters}
    parts = [build_slot(by_slot[i], rnd) if i in by_slot else bytes(SLOT) for i in range(10)] + [bytes(profiles), bytes(0x240000)]
    names = [f"USER_DATA{i:03}".encode("utf-16-le") + b"\0\0" for i in range(len(parts))]
    first_name = 0x40 + len(parts) * 0x20
    at = first_name + sum(map(len, names))
    head = bytearray(struct.pack("<4s8xI2Q", b"BND4", len(parts), 0x40, 0).ljust(0x40, b"\0"))
    for i, part in enumerate(parts):
        head += struct.pack("<2IQ2I8x", 0x40, 0xFFFFFFFF, len(part) + 16, at, first_name + i * len(names[0]))
        at += len(part) + 16
    return bytes(head) + b"".join(names) + b"".join(hashlib.md5(part).digest() + part for part in parts)


def start_of(save, part):
    """Where the content of a part begins, to damage it."""
    return struct.unpack_from("<I", save, 0x40 + part * 0x20 + 0x10)[0] + 16
