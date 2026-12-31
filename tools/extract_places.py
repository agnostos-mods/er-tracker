"""Sites of Grace, bosses, places and map fragments -> data/markers.json

Four parameter tables say where they are, and each row names the event flag the save sets
once it is found or beaten. That is what lets the map tick things off by itself. Also
written: data/legacy-conv.json, with which the server places the player.

A marker has: id, cat (category), name, flag, master (map layer), px, py, h (height), and
where it applies map, icon, angle, entity, rect, flags (several, any of them counts), dup.
"""
import os
from collections import Counter

import common
from gamefiles import containers, params, scripts, texts
from worldmap import SHADOW, SURFACE, UNDERGROUND, WorldMap, outside

SAME_PLACE = 2.0                # pixels
MERGED = {"grace", "poi", "region", "landmark", "fragment"}


class Places:
    def __init__(self, tables, names, world):
        self.tables, self.world = tables, world
        self.places, self.people = (names.get(table, {}) for table in ("PlaceName", "NpcName"))
        self.markers = []
        self.on_both = set()        # ids of what the game shows on the surface and underground
        self.moved = Counter()

    def rows(self, name, *fields):
        rows, layout = common.table(self.tables, name)
        return ((row.id, layout.read(row.data, *fields)) for row in rows)

    def add(self, id_, category, name, flag, spot, **more):
        self.markers.append({"id": f"{category if category != 'region' else 'poi'}:{id_}", "cat": category,
                             "name": name, "flag": flag or None, **spot.fields(), **more})

    def nearest(self, spot, reach, among=None):
        """The name of the closest marker so far on the same layer, or None."""
        def distance(m):
            return (m["px"] - spot.px) ** 2 + (m["py"] - spot.py) ** 2
        near = [m for m in self.markers if m["master"] == spot.layer and among in (None, m["cat"])
                and distance(m) < reach ** 2]
        return min(near, key=distance)["name"] if near else None

    def shown(self, spot, v, marker_id):
        """The layer the game itself draws a point on. The position cannot tell: a point can
        have open-world coordinates and still belong to the underground."""
        above, below = bool(v["dispMask00"]), bool(v["dispMask01"])
        if above and below:
            self.on_both.add(marker_id)
        if above == below or spot.layer == SHADOW:
            return spot
        layer = UNDERGROUND if below else SURFACE
        if layer != spot.layer:
            self.moved[f"{spot.layer} to {layer}"] += 1
        return spot._replace(layer=layer)

    def graces(self):
        for id_, v in self.rows("BonfireWarpParam", "eventflagId", "bonfireEntityId", "areaNo", "gridXNo", "gridZNo",
                                "posX", "posY", "posZ", "textId1", "iconId", "dispMask00", "dispMask01"):
            where = (v["areaNo"], v["gridXNo"], v["gridZNo"])
            spot = self.world.place(where, v["posX"], v["posY"], v["posZ"])
            name = common.real(self.places.get(v["textId1"]))
            if id_ > 0 and v["eventflagId"] and spot and name:
                self.add(id_, "grace", name, v["eventflagId"], self.shown(spot, v, f"grace:{id_}"),
                         map=map_name(where), entity=v["bonfireEntityId"], icon=v["iconId"])

    def bosses(self, archives):
        rows = []
        for id_, v in self.rows("GameAreaParam", "defeatBossFlagId", "bossChallengeFlagId", "bossPosX", "bossPosY",
                                "bossPosZ", "bossMapAreaNo", "bossMapBlockNo", "bossMapMapNo"):
            rows.append((id_, v, (v["bossMapAreaNo"], v["bossMapBlockNo"], v["bossMapMapNo"])))
        names = self.boss_names(archives, [(v["defeatBossFlagId"], where) for _id, v, where in rows])
        for id_, v, where in rows:
            defeat = v["defeatBossFlagId"]
            if not (defeat or v["bossChallengeFlagId"]) or not where[0] or not (v["bossPosX"] or v["bossPosZ"]):
                continue
            spot = self.world.place(where, v["bossPosX"], v["bossPosY"], v["bossPosZ"])
            if not spot:
                continue
            name = names.get(defeat)
            if not name:            # "near", so that nobody takes the grace's name for the boss's
                near = self.nearest(spot, 170, "grace")
                name = f"Boss arena near {near}" if near else "Boss arena ({:02d}_{:02d})".format(*where)
            self.add(id_, "boss", name, defeat, spot, map=map_name(where))

    def boss_names(self, archives, arenas):
        """[(defeat flag, map)] -> {defeat flag: name}, from the calls that show the health bar.

        A roaming boss has several rows with one flag, and only one of their maps may name it.

        A fight can have several: two bosses at once, or a second phase. In the order of their
        ids the phases come out right. Phases of the same name count once.
        """
        arenas = [(flag, where) for flag, where in arenas if flag]
        known = {i for i, name in self.people.items() if i and common.real(name)}
        found = {flag: set() for flag, _where in arenas}
        for script in sorted({"common", "common_func"} | {map_name(where) + "_00" for _flag, where in arenas}):
            path = f"/event/{script}.emevd.dcx"
            if archives.has(path):
                raw = containers.unpack(archives.read(path))
                for flag, ids in found.items():
                    ids |= scripts.ids_beside(raw, flag, known)
        names = {flag: " / ".join(dict.fromkeys(self.people[i] for i in sorted(ids))) for flag, ids in found.items() if ids}
        print(f"  {len(names)} of {len(found)} bosses named by the event scripts")
        return names

    def points(self):
        """Everything else the game marks: with a name, or with just a symbol."""
        slots = [f"textId{i}" for i in range(1, 9)]
        for id_, v in self.rows("WorldMapPointParam", "eventFlagId", "iconId", "areaNo", "gridXNo", "gridZNo", "posX",
                                "posY", "posZ", "isAreaIcon", "angle", "dispMask00", "dispMask01", *slots):
            where = (v["areaNo"], v["gridXNo"], v["gridZNo"])
            spot = self.world.place(where, v["posX"], v["posY"], v["posZ"])
            if not spot:
                continue
            name = next(filter(None, (common.real(self.places.get(v[slot])) for slot in slots)), None)
            category = "landmark" if not name else "region" if v["isAreaIcon"] else "poi"
            spot = self.shown(spot, v, f"{'poi' if name else 'landmark'}:{id_}")
            if not name:
                near = self.nearest(spot, 400)
                name = f"Landmark near {near}" if near else "Landmark"
            self.add(id_, category, name, v["eventFlagId"], spot, map=map_name(where), icon=v["iconId"],
                     angle=round(v["angle"], 1) or None)        # only arrows and rays point somewhere

    def fragments(self):
        """Map fragments: the row knows the area it uncovers, in pixels, but not where it lies."""
        edges = ["openTravelArea" + side for side in ("Left", "Top", "Right", "Bottom")]
        for id_, v in self.rows("WorldMapPieceParam", "openEventFlagId", "acquisitionEventFlagId", *edges):
            # The second flag only plays the animation of the pickup and goes off again.
            flag = v["openEventFlagId"] or v["acquisitionEventFlagId"]
            if not flag:
                continue
            left, top, right, bottom = area = [v[edge] for edge in edges]
            layer = SURFACE if id_ < 100 else UNDERGROUND if id_ < 1000 else SHADOW
            middle = {"master": layer, "px": round((left + right) / 2, 1), "py": round((top + bottom) / 2, 1)}
            near = self.nearest(Middle(layer, (left + right) / 2, (top + bottom) / 2), 900)
            self.markers.append({"id": f"fragment:{id_}", "cat": "fragment", "flag": flag, **middle,
                                 "name": f"Map: {near}" if near else f"Map fragment {id_}",
                                 "rect": [round(n, 1) for n in area]})

    def second_copies(self):
        """What the game shows on both layers gets a marker on each."""
        other = {SURFACE: UNDERGROUND, UNDERGROUND: SURFACE}
        if len(self.on_both) > len(self.markers) / 4:
            print(f"  {len(self.on_both)} points claim both layers, too many to mean it: ignored")
            return
        self.markers += [dict(m, id=m["id"] + ":2", master=other[m["master"]], dup=True)
                         for m in self.markers if m["id"] in self.on_both and m["master"] in other]


class Middle:
    """Just enough of a Spot to look for a neighbour."""
    def __init__(self, layer, px, py):
        self.layer, self.px, self.py = layer, px, py


def map_name(where):
    return "m{:02d}_{:02d}_{:02d}".format(*where)


def merge(markers):
    """One marker per place.

    Leyndell exists twice, before and after it burns, and five of its graces have a row and
    a flag in both. As two markers, the later one would hide the earlier as "not found". So
    the same name on the same spot is one marker, found with any of the flags. Not so for
    bosses: Morgott and Godfrey share a spot and are two fights.
    """
    kept, seen, by_name = [], set(), {}
    for m in markers:
        same = (m["cat"], m["flag"], m["master"], m["px"], m["py"])
        if same in seen:
            continue
        seen.add(same)
        if m["cat"] in MERGED and m["flag"]:
            twins = by_name.setdefault((m["cat"], m["master"], m["name"]), [])
            twin = next((t for t in twins if (t["px"] - m["px"]) ** 2 + (t["py"] - m["py"]) ** 2 <= SAME_PLACE ** 2), None)
            if twin:
                twin["flags"] = sorted({*twin.get("flags", [twin["flag"]]), m["flag"]})
                continue
            twins.append(m)
        kept.append(m)
    return kept


def main():
    game, archives = common.open_game()
    tables = params.load_tables(game)
    names = texts.load_texts(archives)
    if not names.get("PlaceName"):
        raise SystemExit("The game's English texts are missing")
    world = WorldMap.from_table(*common.table(tables, "WorldMapLegacyConvParam"))

    found = Places(tables, names, world)
    found.graces()              # first: the others are named after them where they have no name
    found.bosses(archives)
    found.points()
    found.fragments()
    found.second_copies()
    archives.close()
    markers = merge(found.markers)

    print(f"  layer taken from the game's own display: {dict(found.moved)}, on both layers: {len(found.on_both)}")
    print(f"  {len(found.markers) - len(markers)} duplicates merged")
    print(f"{len(markers)} markers: " + ", ".join(f"{n} {cat}" for cat, n in Counter(m["cat"] for m in markers).most_common()))
    outside(markers)
    common.save(os.path.join(common.DATA, "legacy-conv.json"), world.dump())
    common.save(os.path.join(common.DATA, "markers.json"), {"markers": markers})


if __name__ == "__main__":
    main()
