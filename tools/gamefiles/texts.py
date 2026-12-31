"""The game's own English texts (FMG): item and place names, descriptions."""
import struct

from . import containers, wide_text

BUNDLES = ("/msg/engus/item.msgbnd.dcx", "/msg/engus/item_dlc02.msgbnd.dcx")


def read_table(data):
    """-> {id: text}. Runs of consecutive ids point into one list of text offsets."""
    if data[2] != 2:
        raise ValueError(f"text table version {data[2]}: not from Elden Ring")
    runs, count = struct.unpack_from("<II", data, 0x0C)
    offsets = struct.unpack_from(f"<{count}q", data, struct.unpack_from("<q", data, 0x18)[0])
    found = {}
    for i in range(runs):
        position, first, last = struct.unpack_from("<iii", data, 0x28 + 16 * i)
        for text_id in range(first, last + 1):
            offset = offsets[position + text_id - first]
            if offset:
                found[text_id] = wide_text(data, offset)
    return found


def load_texts(archives):
    """-> {table: {id: text}}, with the tables of the DLC merged into the normal ones."""
    tables = {}
    for path in BUNDLES:
        if archives.has(path):
            for name, content in containers.bundle(archives.read(path)).items():
                if name.endswith(".fmg"):
                    tables.setdefault(name[:-len(".fmg")].split("_dlc")[0], {}).update(read_table(content))
    return tables
