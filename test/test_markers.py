"""Tests of joining the markers:  python -m unittest discover test"""
import os
import re
import unittest

from fake_save import ROOT

from markers import assemble, places_apart


def at(id_, cat, px, py=0, h=0, where="m60_42_36", **more):
    return {"id": id_, "cat": cat, "px": px, "py": py, "h": h, "map": where, "master": "M00", "name": id_, "flag": None, **more}


def ids(markers):
    return [m["id"] for m in markers]


class Markers(unittest.TestCase):
    def test_directions_are_relative_to_the_nearest_grace(self):
        def near(px, py, h=50):
            return assemble([at("g", "grace", 100, 100, 50)], [at("i", "misc", px, py, h)])[0][1]["near"]
        self.assertEqual([near(*p)["dir"] for p in ((100, 40), (160, 40), (160, 100), (100, 160), (40, 40))],
                         ["N", "NE", "E", "S", "NW"])               # y grows downwards
        self.assertEqual((near(100, 40, 80)["d"], near(100, 40, 80)["dh"]), (60, 30))

    def test_inside_a_dungeon_only_its_own_grace_counts(self):
        graces = [at("outside", "grace", 100, 100), at("Catacombs", "grace", 300, 100, where="m30_02_00")]
        near = assemble(graces, [at("i", "misc", 110, 100, where="m30_02_00_00")])[0][2]["near"]
        self.assertEqual((near["id"], near["inside"]), ("Catacombs", True))

    def test_a_map_fragment_moves_to_its_pickup_and_is_left_out_without_one(self):
        (a,) = assemble([at("f1", "fragment", 5000, flag=62010), at("f2", "fragment", 5000, flag=62011)],
                        [at("map", "misc", 10, 20, 3, flag=62010)])[0]      # the pickup is not listed twice
        self.assertEqual((a["id"], a["px"], a["py"], a["name"]), ("f1", 10, 20, "map"))

    def test_an_unnamed_landmark_far_from_everything_is_left_out(self):
        markers = assemble([at("g", "grace", 1000, 1000), at("near", "landmark", 1300, 1000), at("church", "poi", 50, 5000),
                            at("far", "landmark", 50, 9000), at("also far", "landmark", 60, 9000),
                            {**at("below", "landmark", 1000, 1000), "master": "M01"}], [])[0]
        self.assertEqual(ids(markers), ["g", "near", "church"])      # a named place may be alone

    def test_the_roundtable_hold_gets_a_circle_around_all_that_is_in_it(self):
        inside = [at("g", "grace", 100, 100, where="m11_10_00"), at("i", "misc", 160, 180, where="m11_10_00_00")]
        circle, = places_apart([*inside, at("else", "misc", 900, 900)])
        self.assertEqual((circle["name"], circle["px"], circle["py"], circle["r"]), ("Roundtable Hold", 130, 140, 50))
        self.assertEqual(places_apart([at("else", "misc", 900, 900)]), [])

    def test_dungeon_contents_know_their_entrance(self):
        markers, dungeons, _ = assemble([
            at("door", "poi", 500, 500, where="m60_43_37", name="Some Cave", icon=7),
            at("g", "grace", 520, 480, where="m31_00_00", name="Some Cave"),
            at("g2", "grace", 900, 900, where="m31_01_00", name="No Door"),
            at("castle", "grace", 100, 100, where="m10_00_00")],
            [at("i", "misc", 560, 300, where="m31_00_00_00")], {"markers": [at("npc", "npc", 1, 1, where="m10_00_00_00")]})
        self.assertEqual([m.get("dungeon") for m in markers], [None, "m31_00_00", "m31_01_00", None, "m31_00_00", None])
        self.assertEqual([(d["px"], d["poi"]) for d in dungeons.values()], [(500, "door"), (900, None)])

    def test_a_cave_whose_grace_and_boss_are_filed_under_the_land_above_is_still_one_cave(self):
        markers, dungeons, lost = assemble([
            at("door", "poi", 500, 500, name="Limgrave Tunnels", icon=7),
            at("g", "grace", 520, 480, name="Limgrave Tunnels", entity=32011950),
            at("out", "grace", 530, 470, entity=1043361950),
            at("boss", "boss", 600, 400, -30, flag=32010800), at("field", "boss", 610, 400, flag=1043360800)],
            [at("i", "misc", 640, 300, -30, "m32_01_00_00"), at("lost", "misc", 1, 1, 0, "m32_99_00_00")])
        self.assertEqual(ids(m for m in markers if "dungeon" in m), ["g", "boss", "i"])
        self.assertEqual((dungeons["m32_01_00"]["poi"], dungeons["m32_01_00"]["px"]), ("door", 500))
        near = {m["id"]: m["near"]["id"] for m in markers if "near" in m}
        self.assertEqual((near["i"], near["field"], lost), ("g", "out", ["m32_99_00"]))

    def test_placements_of_one_stop_become_one_marker_and_real_stops_know_each_other(self):
        def who(id_, px, where, name="Rya"):
            return at(id_, "npc", px, where=where, name=name)
        markers = assemble([at("b", "boss", 9999, where="m31_00_00", name="Patches")], [], {
            "bosses": {"b": {"flag": 31000800, "px": 5000, "py": 0, "master": "M00", "h": 7}},
            "markers": [who("1", 0, "m60_1_1_00"), who("2", 160, "m60_1_1_00"), who("3", 80, "m60_1_1_00"),
                        who("4", 900, "m60_2_1_00", "Zorayas"),
                        who("p1", 5010, "m31_00_00_00", "Patches"), who("p2", 7000, "m60_9_9_00", "Patches")]},
            [{"names": ["Rya", "Zorayas"], "base": 1, "states": {}}])[0]
        by = {m["id"]: m for m in markers}
        self.assertEqual(ids(markers), ["b", "1", "4", "p2"])               # 1-3-2 is one stop
        self.assertEqual((by["1"]["others"], by["4"]["others"]), (["4"], ["1"]))        # one person, two names
        self.assertEqual((by["b"]["px"], by["b"]["h"], by["b"]["others"], by["p2"]["others"]), (5000, 7, ["p2"], ["b"]))
        self.assertEqual(by["b"]["flag"], 31000800)                         # the corrected defeat flag wins

    def test_one_marker_per_invader_never_doubled_by_a_boss_or_the_same_character(self):
        def m(id_, cat, px, name, **more):
            return at(id_, cat, px, where="m60_1_1_00", name=name, **more)
        markers = assemble([m("b", "boss", 0, "Alberich", flag=5)], [], {"bosses": {"b": {"name": "Alberich / Friend"}}, "markers": [
            m("i1", "invader", 40, "Alberich"), m("i2", "invader", 900, "Nerijus"), m("i3", "invader", 910, "Nerijus", flag=9),
            m("n", "npc", 930, "Nerijus"), m("n2", "npc", 3000, "Nerijus"), m("late", "boss", 5000, "Ancestor", flag=7)]})[0]
        self.assertEqual(ids(markers), ["b", "late", "i3", "n2"])           # the one the save knows wins
        self.assertEqual((markers[0]["name"], markers[2]["others"]), ("Alberich / Friend", ["n2"]))

    def test_a_place_is_discovered_only_by_its_own_flag_and_light_rays_are_no_places(self):
        markers = assemble([at("own", "poi", 0, flag=62101), at("always", "poi", 0, flag=6001), at("bare", "landmark", 0, flag=62102),
                            at("two", "region", 0, flag=6001, flags=[6001, 62103]), at("ray", "landmark", 0, flag=78010)], [])[0]
        self.assertEqual([(m["id"], m["flag"], "untracked" in m) for m in markers],
                         [("own", 62101, False), ("always", None, True), ("bare", None, True), ("two", 62103, False)])
        self.assertNotIn("flags", markers[3])

    def test_what_a_boss_drops_is_not_a_second_symbol_on_top_of_it(self):
        def drop(id_, flag, **more):
            return at(id_, "misc", 0, flag=flag, drop=True, **more)
        markers = assemble([at("b", "boss", 0, flag=7)],
                           [drop("scarab", 5), drop("loot", 8), drop("old", 7), drop("same", 5, entity=77)],
                           {"bosses": {"b": {"flag": 8}}, "markers": [at("invader:77", "invader", 900)]})[0]
        self.assertEqual(ids(markers), ["b", "scarab", "invader:77"])

    def test_every_category_symbol_is_drawn_for_this_project_or_made_from_the_game(self):
        def matches(pattern, *path):
            with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
                return re.findall(pattern, f.read(), re.M)
        made = {f"items/{name}.png" for name in matches(r'^    "(\w+)": \[', "tools", "extract_item_icons.py")}
        used = set(matches(r"icon: '([\w/]+\.png)'", "web", "js", "categories.js"))
        items = matches(r"const ITEMS = \{([^}]*)\}", "web", "js", "categories.js")[0]
        used |= {f"items/{key}.png" for key in re.findall(r"^  (\w+):", items, re.M) if key not in ("golden_runes", "misc")}
        self.assertGreater(len(used), 40)
        drawn = {icon for icon in used if os.path.exists(os.path.join(ROOT, "web", "icons", "categories", icon))}
        self.assertEqual(used - drawn - made, set())
        self.assertEqual(made - used, set())


if __name__ == "__main__":
    unittest.main()
