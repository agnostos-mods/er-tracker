"""Tests of places, merging and categories:  python -m unittest discover test"""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

from categories import categorise
from extract_places import Places, merge
from worldmap import Link, WorldMap, split

ORIGIN = (0.0, 0.0, 0.0)


class Coordinates(unittest.TestCase):
    def test_open_world(self):
        spot = WorldMap([]).place_in("m60_42_36_00", 10, 5, 20)
        self.assertEqual(spot, ((42 - 28) * 256 + 128 + 10, (64 - 36) * 256 + 128 - 20, "M00", 5))
        self.assertEqual(WorldMap([]).place_in("m61_42_36_00", 0, 0, 0).layer, "M10")
        # four cells of the detailed map are one of the next coarser: their common corner is its middle
        self.assertEqual(WorldMap([]).place_in("m60_21_18_01", 0, 0, 0), WorldMap([]).place_in("m60_42_36_00", 128, 0, 128))

    def test_dungeon_reached_through_another(self):
        world = WorldMap([Link((12, 3, 0), (1, 0, 0), (35, 0, 0), (0, 10, 0), True),
                          Link((35, 0, 0), ORIGIN, (60, 45, 52), (5, 0, 0), True)])
        spot = world.place((12, 3, 7), 11, 0, 0)            # no row for block 7: that of block 0 counts
        self.assertEqual(spot, ((45 - 28) * 256 + 128 + 15, (64 - 52) * 256 + 128, "M01", 10))
        self.assertIsNone(world.place((99, 0, 0), 0, 0, 0))

    def test_base_point_wins_and_circles_end(self):
        world = WorldMap([Link((13, 0, 0), (1, 0, 1), (60, 40, 40), (1, 0, 1), False),
                          Link((13, 0, 0), (1, 0, 1), (60, 50, 40), (1, 0, 1), True),
                          Link((10, 0, 0), ORIGIN, (11, 0, 0), ORIGIN, True), Link((11, 0, 0), ORIGIN, (10, 0, 0), ORIGIN, True)])
        self.assertEqual(world.place((13, 0, 0), 0, 0, 0).px, (50 - 28) * 256 + 128)
        self.assertIsNone(world.place((10, 0, 0), 0, 0, 0))

    def test_split(self):
        self.assertEqual(split("m60_10_11_02"), ((60, 10, 11), 2))
        self.assertEqual(split("m30_02_00_01"), ((30, 2, 0), 0))


class Markers(unittest.TestCase):
    def test_merge(self):
        def marker(cat, flag, px=0, name="Leyndell"):
            return {"cat": cat, "name": name, "flag": flag, "master": "M00", "px": px, "py": 0}
        merged = merge([marker("grace", 1), marker("grace", 1), marker("grace", 2, 1.5), marker("grace", 3, 9),
                        marker("boss", 4), marker("boss", 5)])
        self.assertEqual([(m["cat"], m["flag"], m.get("flags")) for m in merged],
                         [("grace", 1, [1, 2]), ("grace", 3, None), ("boss", 4, None), ("boss", 5, None)])


class BossNames(unittest.TestCase):
    def test_every_map_of_a_shared_flag_is_read(self):
        scripts = {"/event/m60_43_53_00.emevd.dcx": struct.pack("<3I", 7, 1043530800, 900100), "/event/m60_39_51_00.emevd.dcx": b""}

        class Archives:
            has, read = scripts.__contains__, scripts.__getitem__
        places = Places({}, {"NpcName": {900100: "Bell Bearing Hunter"}}, None)
        rows = [(1043530800, (60, 43, 53)), (1043530800, (60, 39, 51)), (0, (0, 0, 0))]
        self.assertEqual(places.boss_names(Archives, rows), {1043530800: "Bell Bearing Hunter"})


class Categories(unittest.TestCase):
    def test_examples(self):
        for wanted, *item in [("rune_arcs", 190, "Rune Arc", 1), ("somber_stones", 10168, "Somber Ancient Dragon Smithing Stone", 1),
                              ("merchant_bell_bearings", 1, "Nomadic Merchant's Bell Bearing [1]", 1),
                              ("bell_bearings", 1, "Bone Peddler's Bell Bearing", 1), ("misc", 8600, "Map: Limgrave, West", 1),
                              ("armaments", 2000000, "Longsword", 2), ("ashes_of_war", 1, "", 5), ("misc", 1, "", 6)]:
            self.assertEqual(categorise(*item), wanted, item)


if __name__ == "__main__":
    unittest.main()
