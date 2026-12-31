"""Files that hold other files: DCX (one, compressed), BND4/BHF4 (many), TPF (textures)."""
import io
import struct
import zlib
from typing import NamedTuple

import zstandard
from PIL import Image

from . import oodle, wide_text


def unpack(data):
    """The content of a DCX file; anything else is returned as it is."""
    if data[:4] != b"DCX\0":
        return data
    start = struct.unpack_from(">I", data, 0x14)[0]
    size, packed = struct.unpack_from(">II", data, 0x1C)
    method, body = data[0x28:0x2C], data[start:start + packed]
    if method == b"KRAK":
        return oodle.decompress(body, size)
    if method == b"ZSTD":
        return zstandard.ZstdDecompressor().decompressobj().decompress(body)
    if method == b"DFLT":
        return zlib.decompress(body)
    raise ValueError(f"unknown DCX compression {method!r}")


class Member(NamedTuple):
    name: str           # last part of the path the file had at the developer's
    offset: int
    size: int


def members(data):
    """The files in a BND4, or in a BHF4, whose contents are in a separate file."""
    if data[:4] not in (b"BND4", b"BHF4"):
        raise ValueError(f"not a bundle: {data[:4]!r}")
    count = struct.unpack_from("<I", data, 0x0C)[0]
    step = struct.unpack_from("<Q", data, 0x20)[0]
    found = []
    for at in range(0x40, 0x40 + count * step, step):
        size, _full, offset, _id, name = struct.unpack_from("<QQIII", data, at + 8)
        found.append(Member(wide_text(data, name).replace("\\", "/").rpartition("/")[2], offset, size))
    return found


def bundle(data):
    """-> {file name: content} of a BND4, which may itself be compressed."""
    data = unpack(data)
    return {m.name: unpack(data[m.offset:m.offset + m.size]) for m in members(data)}


def textures(data):
    """-> {name: DDS file} of a TPF."""
    if data[:4] != b"TPF\0":
        raise ValueError(f"not a TPF: {data[:4]!r}")
    found = {}
    count = struct.unpack_from("<I", data, 8)[0]
    at = 0x30 if data[0x0F] & 1 else 0x10
    for _ in range(count):
        offset, size, _format, name, extras = struct.unpack_from("<5I", data, at)
        found[wide_text(data, name)] = data[offset:offset + size]
        at += 20
        for _ in range(extras):
            at += 8 + struct.unpack_from("<I", data, at + 4)[0]
    return found


def picture(dds):
    return Image.open(io.BytesIO(dds)).convert("RGBA")
