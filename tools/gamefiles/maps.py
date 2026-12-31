"""Map files (MSB): five or six lists of records, each found through a table of offsets."""
import struct

from . import containers, wide_text


class Map:
    """The file's bytes with the offsets of its records; what a record means is up to the caller."""

    def __init__(self, data):
        self.data = containers.unpack(data)
        if self.data[:4] != b"MSB ":
            raise ValueError(f"not a map file: {self.data[:4]!r}")
        self.lists = {}             # list name -> offsets of its records
        at = struct.unpack_from("<I", self.data, 8)[0]
        while at:
            _version, count, name = struct.unpack_from("<IIq", self.data, at)
            *records, at = struct.unpack_from(f"<{count}q", self.data, at + 16)
            self.lists[wide_text(self.data, name)] = records

    def value(self, code, at):
        return struct.unpack_from("<" + code, self.data, at)[0]

    def position(self, at):
        return struct.unpack_from("<3f", self.data, at)

    def follow(self, record, pointer):
        """Records keep their parts elsewhere; the offsets count from the record's start."""
        return record + self.value("q", record + pointer)

    def name(self, record):
        return wide_text(self.data, self.follow(record, 0))

    @property
    def parts(self):
        return self.lists.get("PARTS_PARAM_ST", [])

    @property
    def events(self):
        return self.lists.get("EVENT_PARAM_ST", [])
