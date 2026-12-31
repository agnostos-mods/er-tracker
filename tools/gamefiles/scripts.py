"""Find calls of common events in the game's event scripts, without decompiling them.

Arguments are stored as plain 32-bit words right after the event's number.
"""
import struct


def calls(raw, event, count):
    """-> the first `count` arguments of every call of `event` in one script file."""
    packed, out = struct.pack("<I", event), []
    i = raw.find(packed)
    while i != -1:
        if i + 4 + 4 * count <= len(raw):
            out.append(struct.unpack_from(f"<{count}I", raw, i + 4))
        i = raw.find(packed, i + 1)
    return out


def switched_on(raw, flag):
    """-> offsets where the script itself sets this flag: SetEventFlag(0, flag, ON)."""
    packed, out = struct.pack("<3I", 0, flag, 1), []
    i = raw.find(packed)
    while i != -1:
        out.append(i)
        i = raw.find(packed, i + 1)
    return out


def ids_beside(raw, value, wanted, reach=16):
    """Those of the `wanted` ids that stand within `reach` bytes of `value`.

    The call for a health bar holds the character and the id of its name close together, so
    this finds the name without knowing the call. A chance hit is next to impossible: only a
    few hundred of the four billion possible numbers are names.
    """
    packed, found = struct.pack("<I", value), set()
    at = raw.find(packed)
    while at >= 0:
        first = max(at - reach, at % 4 if at < reach else 0)
        for near in range(first, min(at + reach, len(raw) - 4) + 1, 4):
            found.add(struct.unpack_from("<I", raw, near)[0])
        at = raw.find(packed, at + 1)
    return found & wanted
