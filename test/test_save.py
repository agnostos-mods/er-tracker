"""Tests of reading saves:  python -m unittest discover test"""
import os
import random
import tempfile
import unittest

from fake_save import TABLE, build_save, start_of

import save as reader

A = {"slot": 0, "name": "Alpha", "level": 9, "seconds": 3600, "stats": [15, 10, 11, 14, 13, 9, 9, 7], "deaths": 3,
     "position": (-12.5, 90, 4), "map": (42, 36, 0, 0)}
B = {"slot": 7, "name": "Zoë, sixteen ch.", "level": 150, "seconds": 900000, "flags": [62010, 76101, 1045540001],
     "deaths": 512, "position": (1.5, -8, 2), "map": (60, 42, 36, 0)}


class Saves(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "ER0000.sl2")
        pause, reader.PAUSE = reader.PAUSE, 0
        self.addCleanup(setattr, reader, "PAUSE", pause)

    def read(self, content):
        with open(self.path, "wb") as f:
            f.write(content)
        return reader.read_save(self.path, TABLE)

    def test_everything_is_found_however_long_the_parts_before_it_are(self):
        for seed, version in ((1, 252), (2, 82), (3, 81)):
            a, b = self.read(build_save([{**A, "version": version}, {**B, "version": version}], random.Random(seed)))
            self.assertEqual([a[k] for k in ("slot", "name", "level", "secondsPlayed", "deaths", "error")],
                             [0, "Alpha", 9, 3600, 3, None])
            self.assertEqual(list(a["stats"].values()), A["stats"])
            self.assertEqual((b["slot"], b["name"], b["deaths"], b["error"]), (7, B["name"], 512, None))
            self.assertEqual(b["position"], ((60, 42, 36), 1.5, -8, 2))
            self.assertEqual([f in b["flags"] for f in [*B["flags"], 62011, 1045540002, 999999999]], [True] * 3 + [False] * 3)
            self.assertNotIn(B["flags"][0], a["flags"])

    def test_a_damaged_character_is_reported_and_leaves_the_others_alone(self):
        content = bytearray(build_save([A, B]))
        content[start_of(content, 7) + 0x200000] ^= 1
        a, b = self.read(content)
        self.assertIsNone(a["error"])
        self.assertEqual((b["name"], b["error"]), (B["name"], "the checksum is wrong"))

    def test_what_is_not_a_complete_save_is_refused(self):
        whole = build_save([A])
        broken = bytearray(whole)
        broken[start_of(whole, 10) + 100] ^= 1
        with self.assertRaisesRegex(reader.BadSave, "list of characters"):
            self.read(broken)
        for part in (whole[:1000], whole[:20], b"BND4", b""):
            with self.assertRaises(reader.BadSave):
                self.read(part)
        with self.assertRaisesRegex(reader.BadSave, "not an Elden Ring save"):
            self.read(b"something else")


if __name__ == "__main__":
    unittest.main()
