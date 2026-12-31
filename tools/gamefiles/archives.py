"""The game's archives: a small encrypted index (.bhd) next to a huge data file (.bdt).

The index knows files only by a hash of their path, so a file can be read when its path is
known, but the paths cannot be listed.
"""
import glob
import hashlib
import os
import struct
from typing import NamedTuple

from Crypto.Cipher import AES
from Crypto.PublicKey import RSA

from .keys import PUBLIC_KEYS

BUCKET = struct.Struct("<II")               # number of files, where their records start
RECORD = struct.Struct("<QIIQQQ")           # hash, stored size, real size, offset, checksum at, key at
RANGE = struct.Struct("<qq")


class Entry(NamedTuple):
    archive: str
    offset: int
    stored: int         # size in the archive, padded for the encryption
    size: int           # size of the file itself
    key_at: int         # where the index keeps the AES key, 0 = not encrypted


def add_to_hash(value, text):
    """Continue the hash of a path; also lets many similar paths share their beginning."""
    for char in text:
        value = (value * 0x85 + ord(char)) & 0xFFFFFFFFFFFFFFFF
    return value


def path_hash(path):
    path = path.replace("\\", "/").lower()
    return add_to_hash(0, path if path.startswith("/") else "/" + path)


def decrypt_index(data, public_key):
    """Undo the RSA encryption: every block of the key's length holds one byte less."""
    key = RSA.import_key(public_key)
    block = key.size_in_bytes()
    return b"".join(pow(int.from_bytes(data[i:i + block], "big"), key.e, key.n).to_bytes(block - 1, "big")
                    for i in range(0, len(data), block))


def read_index(index, archive):
    """-> {path hash: Entry} of one decrypted index."""
    if index[:4] != b"BHD5":
        raise ValueError(f"{archive}.bhd: unknown index format, or the key has changed")
    buckets, start = struct.unpack_from("<II", index, 0x10)
    found = {}
    for count, first in BUCKET.iter_unpack(index[start:start + buckets * BUCKET.size]):
        for at in range(first, first + count * RECORD.size, RECORD.size):
            name, stored, size, offset, _checksum, key_at = RECORD.unpack_from(index, at)
            found[name] = Entry(archive, offset, stored, size or stored, key_at)
    return found


class Archives:
    """All archives of one installation, addressed by path."""

    def __init__(self, game_dir, cache_dir=None):
        self.game_dir, self.cache_dir = game_dir, cache_dir
        self.files, self._index, self._data = {}, {}, {}
        for name in PUBLIC_KEYS:
            if os.path.isfile(os.path.join(game_dir, name + ".bhd")):
                self._index[name] = self._load_index(name)
                self.files.update(read_index(self._index[name], name))      # the DLC, last, replaces files
        if not self.files:
            raise FileNotFoundError(f"no game archives in {game_dir}")

    def _load_index(self, name):
        """Decrypting takes seconds, so keep the result; its name follows the content of the .bhd."""
        with open(os.path.join(self.game_dir, name + ".bhd"), "rb") as f:
            data = f.read()
        if not self.cache_dir:
            return decrypt_index(data, PUBLIC_KEYS[name])
        cached = os.path.join(self.cache_dir, f"index-{name}-{hashlib.sha256(data).hexdigest()[:16]}")
        if not os.path.exists(cached):
            os.makedirs(self.cache_dir, exist_ok=True)
            for old in glob.glob(os.path.join(glob.escape(self.cache_dir), f"index-{name}-*")):
                os.remove(old)
            with open(cached + ".part", "wb") as f:
                f.write(decrypt_index(data, PUBLIC_KEYS[name]))
            os.replace(cached + ".part", cached)
        with open(cached, "rb") as f:
            return f.read()

    def find(self, path):
        return self.files.get(path_hash(path))

    def has(self, path):
        return self.find(path) is not None

    def data_file(self, archive):
        if archive not in self._data:
            self._data[archive] = open(os.path.join(self.game_dir, archive + ".bdt"), "rb")
        return self._data[archive]

    def read_part(self, entry, start, size):
        """Some bytes of an unencrypted file, for those too large to load."""
        f = self.data_file(entry.archive)
        f.seek(entry.offset + start)
        return f.read(size)

    def read(self, path):
        entry = self.find(path)
        if entry is None:
            raise FileNotFoundError(path)
        data = bytearray(self.read_part(entry, 0, entry.stored))
        if entry.key_at:
            index = self._index[entry.archive]
            key, count = struct.unpack_from("<16sI", index, entry.key_at)
            cipher = AES.new(key, AES.MODE_ECB)
            for i in range(count):
                start, end = RANGE.unpack_from(index, entry.key_at + 20 + i * RANGE.size)
                if 0 <= start < end:
                    data[start:end] = cipher.decrypt(bytes(data[start:end]))
        return bytes(data[:entry.size])

    def close(self):
        while self._data:
            self._data.popitem()[1].close()
