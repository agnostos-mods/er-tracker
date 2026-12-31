"""Items that can be picked up or won once -> data/items.json

The game hands out items in "lots": rows with up to eight items and the flag that the save
sets when the lot is taken. Three things lead to a lot:

  a pickup       the map file connects an object (chest, corpse, glow) with a lot
  a sure drop    an event script gives a lot for killing an enemy that never returns, such
                 as the scarabs. The enemy becomes the marker, the drop is listed with it.
  a reward       the same for bosses and invaders; written by defeat flag, and
                 extract_characters.py adds it to the opponent

What an opponent only may drop is written too, by kind of enemy.

    markers   as in extract_places.py, and: text (key into texts), n, also (further items),
              others (ids of the other possible places), reward, loot, drop, entity
    rewards   {defeat flag: [item]}         killed   {enemy: flag of its death}
    loot      {NpcParam id: [item]}         leftOut  items the save keeps no record of
    texts     {key: {info, caption}}
"""
import os
import re
from collections import Counter, defaultdict
from typing import NamedTuple

import common
from categories import categorise
from gamefiles import containers, maps, params, scripts, texts
from worldmap import WorldMap, outside, split

# Offsets in the records of a map file, from SoulsFormats
PART_KIND, PART_POSITION, PART_ENTITY, PART_DETAILS = 0x0C, 0x20, 0x60, 0x68
ENEMY, ENEMY_NPC = 2, 0x0C
EVENT_KIND, EVENT_DETAILS = 0x0C, 0x20
TREASURE, TREASURE_PART, TREASURE_LOT = 4, 0x08, 0x10

SCARABS = {"4190", "4191", "4192", "6201"}

# Common events that hand out a lot. Layouts from Map for Goblins (MIT).
ONE_TIME_ENEMY = (90005300, 90005301)       # (flag, enemy, lot)
REWARD_LOT = {90005860: 4, 90005861: 4, 90005880: 4, 90005792: 4, 90005774: 1}  # (flag, ..., lot)
REWARD_BY_FLAG = {1100: (1, 2), 1200: (1,)}  # in the common script: (flag, lot[, lot])

TEXTS = {1: "Goods", 2: "Weapon", 3: "Protector", 4: "Accessory", 5: "Gem"}     # by kind of item
MARKUP = re.compile(r"<\?.*?\?>")
CERTAIN = 0.995


class Item(NamedTuple):
    id: int
    kind: int
    name: str
    n: int
    chance: float           # that this slot of the lot is drawn


class Found(NamedTuple):
    """Where a map file puts something."""
    coarse: int             # 0 = the detailed map of a place; its data wins over coarser ones
    map_id: str
    position: tuple


class Lots:
    """The lots of one table, and which of them are handed out together."""

    def __init__(self, rows, layout, names):
        self.rows, self.layout, self.names = {row.id: row.data for row in rows}, layout, names
        self.taken = set()          # lots that something else hands out

    def __contains__(self, lot):
        return lot in self.rows

    def flag(self, lot):
        return self.layout.get(self.rows[lot], "getItemFlagId")

    def items(self, lot):
        def column(name):
            return [self.layout.get(self.rows[lot], f"{name}{slot:02d}") for slot in range(1, 9)]
        weights = column("lotItemBasePoint")
        total = sum(weights) or 1
        return [Item(id_, kind, name, n or 1, weight / total)
                for id_, kind, n, weight in zip(column("lotItemId"), column("lotItemCategory"), column("lotItemNum"), weights)
                if id_ and (name := common.real(self.names.get(TEXTS.get(kind, "") + "Name", {}).get(id_)))]

    def together(self, lot):
        """The items of this lot and of those that come with it: an armour set is four lots in
        a row, with the flag on the first or on all."""
        flag, out = self.flag(lot), self.items(lot)
        while (lot := lot + 1) in self.rows and lot not in self.taken and self.flag(lot) in (0, flag):
            out += self.items(lot)
        return out

    def possible(self, first, ends):
        """What a kill may leave behind: lots in a row, up to the next enemy's."""
        out, lot = [], first
        while lot in self.rows and (lot == first or lot not in ends):
            out += self.items(lot)
            lot += 1
        return out


def listed(items):
    """For a popup: every item once, with p where it is not certain."""
    out = []
    for item in items:
        entry = {"name": item.name, "n": item.n}
        if item.chance < CERTAIN:
            entry["p"] = round(item.chance, 3)
        if item.chance and entry not in out:
            out.append(entry)
    return out


class Descriptions:
    """The game's own texts about an item, written once however many markers use them."""

    def __init__(self, names):
        self.names, self.used = names, {}

    def key(self, item):
        key = f"{item.kind}:{item.id}"
        if key not in self.used:
            found = {}
            for part in ("Info", "Caption"):        # one line, and the full text
                text = common.real(MARKUP.sub("", self.names.get(TEXTS[item.kind] + part, {}).get(item.id, "")).strip())
                if text:
                    found[part.lower()] = text
            self.used[key] = found
        return key if self.used[key] else None


def read_maps(archives, lots, counts):
    """-> (lot -> [Found], enemy -> Found, enemy -> (model, NpcParam id))"""
    pickups, enemies, kinds = {}, {}, {}
    for map_id in common.map_ids():
        try:
            m = maps.Map(archives.read(f"/map/mapstudio/{map_id}.msb.dcx"))
        except Exception:
            counts["unreadable map files"] += 1
            continue
        coarse = split(map_id)[1]

        def at(part):
            return Found(coarse, map_id, m.position(part + PART_POSITION))

        for part in m.parts:
            if m.value("i", part + PART_KIND) == ENEMY and (entity := m.value("I", m.follow(part, PART_ENTITY))):
                if entity not in enemies or coarse < enemies[entity].coarse:
                    enemies[entity] = at(part)
                    npc = m.value("i", m.follow(part, PART_DETAILS) + ENEMY_NPC)
                    kinds[entity] = (m.name(part)[1:5], npc)
        for event in m.events:
            if m.value("i", event + EVENT_KIND) != TREASURE:
                continue
            details = m.follow(event, EVENT_DETAILS)
            lot, part = m.value("i", details + TREASURE_LOT), m.value("i", details + TREASURE_PART)
            if lot not in lots or not 0 <= part < len(m.parts):
                counts["treasures without a lot or an object"] += 1
                continue
            place = at(m.parts[part])
            known = pickups.setdefault(lot, [place])
            if place.coarse < known[0].coarse:
                pickups[lot] = [place]
            elif place.coarse == known[0].coarse and place is not known[0]:
                known.append(place)             # one item, several possible places
    return pickups, enemies, kinds


def read_scripts(archives, enemies, lots, pickups, counts):
    """-> (enemy -> [(lot, flag)], defeat flag -> lots, enemy -> flag of its death)"""
    drops, rewards, killed = defaultdict(dict), defaultdict(set), {}
    for name in ["common", "common_func", *common.map_ids()]:
        path = f"/event/{name}.emevd.dcx"
        if not archives.has(path):
            continue
        try:
            raw = containers.unpack(archives.read(path))
        except Exception:
            counts["unreadable event scripts"] += 1
            continue
        for event in ONE_TIME_ENEMY:
            for flag, enemy, lot in scripts.calls(raw, event, 3):
                if flag and enemy in enemies:
                    killed.setdefault(enemy, flag)
                    if lot in lots and lot not in pickups:
                        drops[enemy].setdefault(lot, flag)
                elif flag and lot in lots and lot not in pickups:
                    counts["drops of enemies on no map"] += 1
        for event, last in REWARD_LOT.items():
            for call in scripts.calls(raw, event, last + 1):
                rewards[call[0]].add(call[last])
        if name == "common":
            for event, places in REWARD_BY_FLAG.items():
                for call in scripts.calls(raw, event, max(places) + 1):
                    if call[0] >= 100:
                        rewards[call[0]].update(call[i] for i in places)
    return {enemy: sorted(own.items()) for enemy, own in drops.items()}, rewards, killed


def pickup_markers(pickups, lots, world, descriptions, counts):
    """-> (markers, names of what the save keeps no record of)"""
    markers, left_out = [], []
    for lot, places in sorted(pickups.items()):
        flag, first = lots.flag(lot), places[0]
        if not flag:
            left_out += [f"{item.name} ({first.map_id[:9]})" for item in lots.items(lot)[:1]]
            continue
        spot, items = world.place_in(first.map_id, *first.position), lots.together(lot)
        if not spot or not items:
            counts["pickups without a place on the map" if not spot else "pickups without an item name"] += 1
            continue
        item, *further = items
        shared = {"cat": categorise(item.id, item.name, item.kind), "name": item.name, "flag": flag,
                  "text": descriptions.key(item), "n": item.n,
                  **({"also": [{"name": i.name, "n": i.n} for i in further]} if further else {})}
        same = [{"id": f"item:{lot}", **shared, **spot.fields(), "map": first.map_id}]
        for place in places[1:]:
            other = world.place_in(place.map_id, *place.position)
            if other and not any(m["master"] == other.layer and abs(m["px"] - other.px) + abs(m["py"] - other.py) < 10
                                 for m in same):
                same.append({"id": f"item:{lot}:{len(same) + 1}", **shared, **other.fields(), "map": place.map_id, "dup": True})
        if len(same) > 1:
            for m in same:
                m["others"] = [o["id"] for o in same if o is not m]
        markers += same
    return markers, left_out


class Enemies:
    """Names of enemies and what they may drop."""

    def __init__(self, tables, names, enemy_lots, lots, pickups):
        rows, layout = common.table(tables, "NpcParam")
        self.rows, self.layout = {row.id: row.data for row in rows}, layout
        self.names, self.enemy_lots, self.lots, self.pickups = names.get("NpcName", {}), enemy_lots, lots, pickups
        self.bases = {layout.get(row.data, "itemLotId_enemy") for row in rows}
        self.models = common.load("mfg", "enemy_names.json")

    def name(self, model, npc):
        """Its own name if it has one, else what this kind of enemy is called."""
        id_ = self.layout.get(self.rows[npc], "nameId") if npc in self.rows else 0
        own = common.real(self.names.get(id_)) if id_ > 0 else ""
        if own and "dummy" not in own.lower():
            return own
        names = self.models["names"]
        variants = names.get(model) or names.get(self.models["same_as"].get(model), {})
        return variants.get(str(npc // 1000 % 10)) or variants.get("0")

    def loot(self, npc):
        if npc not in self.rows:
            return []
        own, shared = (self.layout.get(self.rows[npc], "itemLotId_" + table) for table in ("enemy", "map"))
        items = self.enemy_lots.possible(own, self.bases)
        if shared not in self.pickups:
            items += self.lots.possible(shared, self.lots.taken)
        return listed(items)


def drop_markers(drops, enemies, kinds, lots, world, people, counts):
    """The enemies with at least one certain drop. The flag is that of the kill, because these
    events never set the lot's own."""
    markers = []
    for enemy, own in sorted(drops.items()):
        place, (model, npc) = enemies[enemy], kinds[enemy]
        spot = world.place_in(place.map_id, *place.position)
        items = listed(item for lot, _flag in own for item in lots.together(lot))
        sure = [item for item in items if "p" not in item]
        if not spot or not sure:
            counts["one-time enemies without a certain drop or a place"] += 1
            continue
        name = people.name(model, npc)
        counts[f"one-time enemies without a name (c{model})"] += not name
        category = "scarab" if model in SCARABS else "elite"
        loot = [item for item in items if "p" in item] + people.loot(npc)
        markers.append({"id": f"drop:{enemy}", "cat": category, "icon": f"{category}.png", "drop": True, "entity": enemy,
                        "name": name or "Strong enemy", "flag": own[0][1], **spot.fields(),
                        "map": place.map_id, "reward": sure, **({"loot": loot} if loot else {})})
    return markers


def main():
    game, archives = common.open_game()
    tables = params.load_tables(game)
    names = texts.load_texts(archives)
    world = WorldMap.from_table(*common.table(tables, "WorldMapLegacyConvParam"))
    layout = params.Layout("ItemLotParam")
    lots, enemy_lots = (Lots(tables[name].rows, layout, names) for name in ("ItemLotParam_map", "ItemLotParam_enemy"))

    counts = Counter()
    pickups, enemies, kinds = read_maps(archives, lots, counts)
    drops, reward_lots, killed = read_scripts(archives, enemies, lots, pickups, counts)
    archives.close()
    lots.taken = pickups.keys() | {lot for own in drops.values() for lot, _ in own} | set().union(*reward_lots.values())

    descriptions, people = Descriptions(names), Enemies(tables, names, enemy_lots, lots, pickups)
    markers, left_out = pickup_markers(pickups, lots, world, descriptions, counts)
    markers += drop_markers(drops, enemies, kinds, lots, world, people, counts)
    loot = {npc: people.loot(npc) for npc in {npc for _model, npc in kinds.values()}}
    rewards = {flag: [{"name": item.name, "n": item.n} for lot in sorted(own) if lot in lots and lot not in pickups
                      for item in lots.together(lot)] for flag, own in sorted(reward_lots.items()) if flag}

    for what, n in counts.most_common():
        if n:
            print(f"  {n} {what}")
    print(f"{len(markers)} markers: " + ", ".join(f"{n} {cat}" for cat, n in Counter(m["cat"] for m in markers).most_common()))
    outside(markers)
    common.save(os.path.join(common.DATA, "items.json"), {
        "markers": markers, "killed": killed, "leftOut": left_out,
        "rewards": {flag: items for flag, items in rewards.items() if items},
        "loot": {npc: items for npc, items in loot.items() if items},
        "texts": {key: text for key, text in descriptions.used.items() if text}})


if __name__ == "__main__":
    main()
