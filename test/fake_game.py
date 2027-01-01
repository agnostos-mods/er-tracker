"""Builds a small made-up "game folder" in the formats of the real one, to test the readers.

All content is random or invented; the archives are encrypted with keys made on the spot.
"""
import base64
import io
import os
import random
import struct
import zlib

import zstandard
from Crypto.Cipher import AES
from Crypto.PublicKey import RSA
from Crypto.Util.asn1 import DerSequence

from gamefiles import params as tables
from gamefiles.archives import path_hash


def wide(text):
    return text.encode("utf-16-le") + b"\0\0"


def dcx(data, method=b"DFLT"):
    body = {b"DFLT": zlib.compress, b"ZSTD": zstandard.compress, b"KRAK": bytes}[method](data)
    return (struct.pack(">4s5I", b"DCX\0", 0x11000, 0x18, 0x24, 0x44, 0x4C)
            + struct.pack(">4sII", b"DCS\0", len(data), len(body))
            + struct.pack(">4s4sI20x", b"DCP\0", method, 0x20)
            + struct.pack(">4sI", b"DCA\0", 8) + body)


def bundle(files, magic=b"BND4"):
    """-> (bundle, data): a BHF4 keeps the contents of its files in `data`, a BND4 in itself."""
    names_at = 0x40 + 36 * len(files)
    names = [wide("N:\\GR\\data\\" + name) for name in files]
    base = names_at + sum(map(len, names)) if magic == b"BND4" else 0
    base += -base % 16
    heads, data = b"", b""
    for i, (name, content) in enumerate(zip(names, files.values())):
        heads += struct.pack("<B3xiQQIII", 0x40, -1, len(content), len(content), base + len(data), i, names_at)
        names_at += len(name)
        data += content + bytes(-len(content) % 16)
    out = struct.pack("<4sBB3xBBxIQ8sQQBBB5xQ", magic, 0, 0, 0, 1, len(files), 0x40, b"FAKE", 36, 0, 1, 0x74, 0, 0)
    out += heads + b"".join(names)
    return (out + bytes(-len(out) % 16) + data, b"") if magic == b"BND4" else (out, data)


def dds(width, height, blocks):
    """A BC7 picture."""
    return struct.pack("<4s7I44x", b"DDS ", 124, 0x1007, height, width, len(blocks), 0, 1) \
        + struct.pack("<II4s5I", 32, 4, b"DX10", 0, 0, 0, 0, 0) + struct.pack("<5I", 0x1000, 0, 0, 0, 0) \
        + struct.pack("<5I", 98, 3, 0, 1, 0) + blocks


def tpf(pictures):
    at = 0x10 + 20 * len(pictures)
    heads, body = b"", b""
    for name, picture in pictures.items():
        text = wide(name)
        heads += struct.pack("<IIBBBBII", at + len(body) + len(text), len(picture), 102, 0, 1, 0, at + len(body), 0)
        body += text + picture
    return struct.pack("<4sIIBBBB", b"TPF\0", len(body), len(pictures), 0, 3, 1, 0) + heads + body


def fmg(texts):
    ids, runs = sorted(texts), []
    for position, i in enumerate(ids):
        if runs and runs[-1][2] == i - 1:
            runs[-1][2] = i
        else:
            runs.append([position, i, i])
    list_at = 0x28 + 16 * len(runs)
    at, offsets, body = list_at + 8 * len(ids), [], b""
    for i in ids:
        offsets.append(at + len(body) if texts[i] is not None else 0)
        body += wide(texts[i]) if texts[i] is not None else b""
    return (struct.pack("<BBBxIBBxxIIIq8x", 0, 0, 2, at + len(body), 1, 0, len(runs), len(ids), 0xFF, list_at)
            + b"".join(struct.pack("<iii4x", *run) for run in runs)
            + struct.pack(f"<{len(ids)}q", *offsets) + body)


def table(rows, type_name=b"FAKE_PARAM_ST\0"):
    """rows: {id: bytes}, all of the same length."""
    size = len(next(iter(rows.values())))
    first = 0x40 + 24 * len(rows)
    type_at = first + size * len(rows)
    out = struct.pack("<IHHHHIq20xBBBB16x", type_at, 0, 1, 1, len(rows), 0, type_at, 0, 0x85, 7, 203)
    out += b"".join(struct.pack("<i4xqq", id_, first + size * i, 0) for i, id_ in enumerate(rows))
    return out + b"".join(rows.values()) + type_name


def regulation(contents):
    data = dcx(bundle({name + ".param": content for name, content in contents.items()})[0], b"ZSTD")
    start = bytes(range(16))
    return start + AES.new(tables.REGULATION_KEY, AES.MODE_CBC, start).encrypt(data + bytes(-len(data) % 16))


def map_file(lists):
    """lists: {name: [record]}; the offsets inside a record count from its own start."""
    out = bytearray(struct.pack("<4sIIBBBB", b"MSB ", 1, 0x10, 0, 0, 1, 0xFF))
    link = None
    for name, records in lists.items():
        if link:
            struct.pack_into("<q", out, link, len(out))
        head = len(out)
        out += struct.pack("<IIq", 78, len(records) + 1, 0) + bytes(8 * (len(records) + 1))
        link = head + 16 + 8 * len(records)
        struct.pack_into("<q", out, head + 8, len(out))
        out += wide(name)
        out += bytes(-len(out) % 8)
        for i, record in enumerate(records):
            struct.pack_into("<q", out, head + 16 + 8 * i, len(out))
            out += record + bytes(-len(record) % 8)
    return bytes(out)


def part(name, kind, position, entity=0, npc=0, talk=0, edition=0):
    text = wide(name)
    text += bytes(-len(text) % 8)
    entity_at = 0xB8 + len(text)
    out = bytearray(entity_at)
    struct.pack_into("<qii", out, 0, 0xB8, 0, kind)
    struct.pack_into("<3f", out, 0x20, *position)
    struct.pack_into("<i", out, 0x44, edition)
    struct.pack_into("<qq", out, 0x60, entity_at, entity_at + 0x10)
    out[0xB8:entity_at] = text
    return bytes(out) + struct.pack("<I12x", entity) + struct.pack("<12xii12x", npc, talk)


def treasure(part_index, lot):
    text = wide("treasure") + bytes(6)
    out = struct.pack("<qiiIIqqq", 0x30, 0, 4, 0, 0, 0, 0x30 + len(text), 0) + text
    return out + struct.pack("<8xi4xi12x", part_index, lot)


def write_archive(folder, name, files, key, rng, encrypted=()):
    """files: {path: content}. Files named in `encrypted` get two encrypted stretches."""
    records, data, extra = [], bytearray(), bytearray()
    buckets = 7
    first = 0x20 + 8 * buckets
    extra_at = first + 40 * len(files)
    for path, content in files.items():
        stored = bytearray(content + bytes(-len(content) % 16))
        key_at = 0
        if path in encrypted:
            key_at = extra_at + len(extra)
            aes = rng.randbytes(16)
            stretches = [(0, min(64, len(stored))), (-1, -1)] + ([(96, 160)] if len(stored) >= 160 else [])
            for a, b in stretches:
                if a >= 0:
                    stored[a:b] = AES.new(aes, AES.MODE_ECB).encrypt(bytes(stored[a:b]))
            extra += aes + struct.pack("<I", len(stretches)) + b"".join(struct.pack("<qq", *s) for s in stretches)
        hashed = path_hash(path)
        # like the game: compressed files do not say their real size
        size = 0 if content[:4] == b"DCX\0" else len(content)
        records.append((hashed % buckets, struct.pack("<QIIQQQ", hashed, len(stored), size, len(data), 0, key_at)))
        data += stored
    index = bytearray(struct.pack("<4sbBBBIIIII4s", b"BHD5", -1, 0, 0, 0, 1, 0, buckets, 0x20, 4, b"SALT"))
    index += bytes(0x20 - len(index))
    at = first
    for bucket in range(buckets):
        count = sum(b == bucket for b, _ in records)
        index += struct.pack("<II", count, at)
        at += 40 * count
    index += b"".join(record for _, record in sorted(records, key=lambda r: r[0])) + extra
    struct.pack_into("<I", index, 12, len(index))
    index += bytes(-len(index) % 255)
    with open(os.path.join(folder, name + ".bhd"), "wb") as f:
        for i in range(0, len(index), 255):
            f.write(pow(int.from_bytes(index[i:i + 255], "big"), key.d, key.n).to_bytes(256, "big"))
    with open(os.path.join(folder, name + ".bdt"), "wb") as f:
        f.write(data)


def make_key():
    return RSA.generate(2048)


def public(key):
    """In the form of the real ones (PKCS #1)."""
    text = base64.encodebytes(DerSequence([key.n, key.e]).encode()).decode()
    return f"-----BEGIN RSA PUBLIC KEY-----\n{text}-----END RSA PUBLIC KEY-----"


def random_rows(layout, ids, rng, **fixed):
    """Rows of random bytes; `fixed` sets fields, to a value or by calling it with the row's id."""
    rows = {}
    for id_ in ids:
        row = bytearray(rng.randbytes(layout.row_size))
        for name, value in fixed.items():
            value = value(id_) if callable(value) else value
            if name in layout.bits:
                at, bit = layout.bits[name]
                row[at] = row[at] & ~(1 << bit) | value << bit
            else:
                code, at = layout.fields[name]
                struct.pack_into(code, row, at, value)
        rows[id_] = bytes(row)
    return rows


def new_rng(seed=1):
    return random.Random(seed)
