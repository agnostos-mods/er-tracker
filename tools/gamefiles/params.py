"""Parameter tables: rows of plain bytes in regulation.bin, whose fields
layouts.py names."""
import os
import struct
from typing import NamedTuple

from Crypto.Cipher import AES

from . import containers
from .layouts import LAYOUTS

REGULATION_KEY = bytes.fromhex("99bffc366a6bc8c6f5827d093602d676c42892a01c207fb024d3af4e493fef99")

CODES = {"u8": "<B", "s16": "<h", "u16": "<H", "s32": "<i", "u32": "<I", "f32": "<f"}


class Row(NamedTuple):
    id: int
    data: bytes


class Table:
    def __init__(self, data):
        if not data[0x2D] & 4:
            raise ValueError("parameter table with 32-bit offsets: not from Elden Ring")
        count = struct.unpack_from("<H", data, 0x0A)[0]
        heads = [struct.unpack_from("<i4xqq", data, 0x40 + 24 * i) for i in range(count)]
        # The header does not tell the size of a row: it is the distance to the next one, or,
        # with a single row, to the name of the table's type.
        starts = [start for _id, start, _name in heads[:2]]
        if count == 1:
            starts.append(struct.unpack_from("<q", data, 0x10)[0])
        self.row_size = starts[1] - starts[0] if starts else 0
        self.rows = [Row(id_, data[start:start + self.row_size]) for id_, start, _name in heads]


def load_tables(game_dir):
    """-> {name: Table} for everything in regulation.bin."""
    with open(os.path.join(game_dir, "regulation.bin"), "rb") as f:
        start = f.read(16)
        data = f.read()
    plain = AES.new(REGULATION_KEY, AES.MODE_CBC, start).decrypt(data[:len(data) // 16 * 16])
    return Tables({name[:-len(".param")]: content for name, content in containers.bundle(plain).items()
                   if name.endswith(".param")})


class Tables(dict):
    """Tables by name, taken apart when first used: only a few of the ~200 are needed."""

    def __init__(self, contents):
        super().__init__()
        self._contents = contents

    def __missing__(self, name):
        self[name] = Table(self._contents[name])
        return self[name]


class Layout:
    """Reads the fields of one table's rows."""

    def __init__(self, name):
        self.row_size, kinds = LAYOUTS[name]
        self.fields = {field: (CODES[kind], at) for kind, fields in kinds.items() if kind != "bits"
                       for field, at in fields.items()}
        self.bits = kinds.get("bits", {})

    def get(self, row, name):
        if name in self.bits:
            at, bit = self.bits[name]
            return row[at] >> bit & 1
        code, at = self.fields[name]
        return struct.unpack_from(code, row, at)[0]

    def read(self, row, *names):
        return {name: self.get(row, name) for name in names or (*self.fields, *self.bits)}
