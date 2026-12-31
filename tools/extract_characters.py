"""Extract where characters stand: merchants, quest characters, Patches.

A character who moves during their story is not one object that moves. The map
files hold a separate placement for every stop, and the event scripts switch
them on and off. All of them are written out here.

    python tools/extract_characters.py       -> data/characters.json

Invaders and other hostile characters (Bloody Finger Nerijus) are found the same
way, by the team they fight for.

It also completes the boss markers. Those come from a parameter table that is
sometimes wrong about the position and says nothing about the name. Usually the
boss character has the same id as its defeat flag; where it does not (most of the
roaming bosses), the event scripts connect the two.
"""
import json
import math
import os
import sys
from collections import Counter, defaultdict

import common
from gamefiles import containers, maps, params as tables, scripts, texts
from worldmap import WorldMap

# MSB part layout, from SoulsFormats' MSBE reader.
PART_TYPE, TYPE_ENEMY = 0x0C, 2
PART_POSITION = 0x20
PART_ENTITY_PTR, PART_TYPEDATA_PTR = 0x60, 0x68
TD_NPC_PARAM, TD_TALK = 0x0C, 0x10
PART_EDITION_DISABLE = 0x44

# Common events, called with (defeat flag, ...); the number is which argument
# holds the character. Layouts from Map for Goblins (MIT).
BOSS_DEFEATED = {90005860: 2, 90005861: 2, 90005880: 3}
DUNGEON_BOSS_DEFEATED = 90005646
INVADER_DEFEATED = {90005792: 3}
INVADER_TEAMS = (24, 27)

# Names for the bosses the scripts leave open: roaming ones whose character differs
# from the flag, and evergaols, whose health bar is set up indirectly.
KNOWN_BOSSES = {
    12030390: "Crucible Knight Siluria", 21000850: "Golden Hippopotamus",
    21010800: "Base Serpent Messmer / Messmer the Impaler", 30200800: "Stray Mimic Tear",
    1033420800: "Alecto, Black Knife Ringleader", 1033450800: "Bols, Carian Knight",
    1036450800: "Death Rite Bird", 1036480800: "Night's Cavalry", 1036500800: "Onyx Lord",
    1037420800: "Deathbird", 1038410800: "Adan, Thief of Fire", 1038520800: "Tibia Mariner",
    1039430800: "Night's Cavalry", 1039500800: "Godefroy the Grafted",
    1042330800: "Ancient Hero of Zamor", 1042370800: "Crucible Knight", 1043370800: "Night's Cavalry",
    1044320800: "Deathbird", 1044320850: "Night's Cavalry", 1044350800: "Bloodhound Knight Darriwil",
    1049390850: "Battlemage Hugues", 1252380800: "Starscourge Radahn",
    1254560800: "Borealis the Freezing Fog", 2047450800: "Black Knight Garrew",
    2048380850: "Ghostflame Dragon",
}

# Wrong defeat flags in the boss table -> the real one, if the scripts leave it open.
KNOWN_FLAGS = {
    12020390: 12030390, 30200810: 30200800, 1036450340: 1036450800, 1036480340: 1036480800,
    1037420340: 1037420800, 1039430340: 1039430800,
}

# Arenas the game draws nowhere on the map, and the place they are entered from:
# (flag, name, map, kind and name of the way in, which one by height).
OFF_MAP_BOSSES = [
    (12080800, "Ancestor Spirit", "m12_08_00", "poi", "Hallowhorn Grounds", min),
    (12090800, "Regal Ancestor Spirit", "m12_09_00", "poi", "Hallowhorn Grounds", max),
    (12080800, "Ancestor Spirit", "m12_08_00", "grace", "Worshippers' Woods", min),
    (12090800, "Regal Ancestor Spirit", "m12_09_00", "grace", "Ancestral Woods", min),
    (19000800, "Elden Beast", "m19_00_00", "grace", "Elden Throne", min),
    (10010800, "Grafted Scion", "m10_01_00", "grace", "The Four Belfries", min),
]

BOSS_TOLERANCE = 60.0
ROUNDTABLE = "m11_10"       # a place of its own, not on the world map


def event_calls(raws, layouts):
    """-> [(first argument, character)] for every call of the given common events."""
    return [(words[0], words[index]) for raw in raws for event, index in layouts.items()
            for words in scripts.calls(raw, event, index + 1) if words[0] and words[index]]


def defeat_flags(bosses, events):
    """-> {marker id: flag} where the boss table names a flag that no defeat ever sets.

    Some rows hold the id of the character, others one from a different place. Such
    a boss would never tick off. What counts is the flag its death event sets.
    """
    raws = list(events.values())
    calls = event_calls(raws, BOSS_DEFEATED)
    by_template, of_character = {flag for flag, _ in calls}, {}
    for flag, who in calls:
        of_character.setdefault(who, flag)

    def set_directly(flag):
        return any(scripts.switched_on(raw, flag) for raw in raws)

    out, taken = {}, {b["flag"] for b in bosses}
    for b in bosses:
        flag, row = b["flag"], int(b["id"].split(":")[1])
        dungeon = {f for f, _ in event_calls([events.get(b["map"] + "_00", b"")], {DUNGEON_BOSS_DEFEATED: 0})}
        if flag in by_template or flag in dungeon:
            continue
        real = of_character.get(row) or of_character.get(flag)
        if not real and len(dungeon) == 1:
            real = next(iter(dungeon))
        if not real and row != flag and not set_directly(flag) and set_directly(row):
            real = row
        real = real or KNOWN_FLAGS.get(flag)
        # The neighbouring blocks hold follow-up flags, not the defeat itself, and a
        # flag that belongs to another boss would tick off both at once.
        if real and real != flag and real not in taken and (real // 1000 == flag // 1000 or real == row):
            out[b["id"]] = real
    return out


REWARD_REACH = 400          # bytes: roughly one event's worth of script


def rewards_by_opponent(rewards, opponents, events):
    """-> ({defeat flag: [reward, ...]}, number of rewards with no opponent).

    Most rewards are filed under the defeat flag. The others wait for a flag of their
    own, which the boss's death event sets next to the defeat flag.
    """
    out, lost = {}, 0
    flags = {o["flag"] for o in opponents}
    for flag, items in rewards.items():
        owner = flag if flag in flags else None
        for mid, raw in () if owner else events.items():
            here = scripts.switched_on(raw, flag) if mid not in ("common", "common_func") else []
            if not here:
                continue
            near = [(abs(a - b), o["flag"]) for o in opponents
                    for a in scripts.switched_on(raw, o["flag"]) for b in here]
            local = {o["flag"] for o in opponents if (o.get("map") or "")[:9] == mid[:9]}
            if near and min(near)[0] <= REWARD_REACH:
                owner = min(near)[1]
            elif len(local) == 1:
                owner = next(iter(local))
            if owner:
                break
        if owner:
            have = out.setdefault(owner, [])
            have += [i for i in items if i not in have]
        else:
            lost += 1
    return out, lost


def main():
    game, dvd = common.open_game()
    params = tables.load_tables(game)
    npc_def = tables.Layout("NpcParam")
    name_of = {r.id: npc_def.get(r.data, "nameId") for r in params["NpcParam"].rows}
    team_of = {r.id: npc_def.get(r.data, "teamType") for r in params["NpcParam"].rows}
    world = WorldMap.from_table(*common.table(params, "WorldMapLegacyConvParam"))

    names = texts.load_texts(dvd).get("NpcName", {})

    def text(i):
        name = names.get(i) or ""
        return "" if name.startswith("%null%") else name.strip()

    live = {i for i in names if i > 0 and text(i) and "dummy" not in text(i).lower()}

    stats, dropped = Counter(), Counter()
    stops = defaultdict(list)       # name -> placed stops
    elsewhere = defaultdict(set)    # name -> places off the map
    entities, npc_of, hostile = {}, {}, []
    map_ids = common.map_ids()
    for map_id in map_ids:
        path = f"/map/mapstudio/{map_id}.msb.dcx"
        if not dvd.has(path):
            continue
        try:
            m = maps.Map(dvd.read(path))
        except Exception:
            stats["unreadable maps"] += 1
            continue
        for off in m.parts:
            if m.value("i", off + PART_TYPE) != TYPE_ENEMY:
                continue
            stats["placements"] += 1
            td = m.follow(off, PART_TYPEDATA_PTR)
            npc, talk = m.value("i", td + TD_NPC_PARAM), m.value("i", td + TD_TALK)
            stats["known"] += npc in name_of
            pos = world.place_in(map_id, *m.position(off + PART_POSITION))
            entity = m.value("I", m.follow(off, PART_ENTITY_PTR))
            if entity and pos:
                entities.setdefault(entity, pos)
                npc_of.setdefault(entity, npc)
                if team_of.get(npc) in INVADER_TEAMS and name_of[npc] in live and \
                        m.value("i", off + PART_EDITION_DISABLE) != 1:
                    hostile.append((entity, npc, map_id, pos))
            name = text(name_of.get(npc, -1))
            # Name 0 is the "DLC dummy" placeholder that unnamed talkers carry.
            if not name or talk <= 0 or name_of[npc] <= 0 or "dummy" in name.lower():
                continue
            if pos is None:
                if map_id.startswith(ROUNDTABLE):
                    elsewhere[name].add("Roundtable Hold")
                else:
                    dropped[map_id[:6]] += 1
                continue
            stops[name].append({
                "id": f"npc:{map_id}:{m.name(off)}", "cat": "npc", "icon": "npc.png",
                "name": name,
                **pos.fields(), "map": map_id,
            })
    events = {}
    for mid in ["common", "common_func"] + map_ids:
        path = f"/event/{mid}.emevd.dcx"
        if dvd.has(path):
            try:
                events[mid] = containers.unpack(dvd.read(path))
            except Exception:
                stats["unreadable events"] += 1
    dvd.close()
    raws = list(events.values())

    # The offsets above are only worth trusting if the ids they yield are real.
    if stats["known"] < 0.9 * stats["placements"]:
        sys.exit(f"character records do not match this game version "
                 f"({stats['known']} of {stats['placements']} ids known) - not written")

    # Every placement goes out as it is; server/markers.py merges the ones
    # that belong to the same stop, so that can be tuned without a new extraction.
    markers = [dict(m, **({"elsewhere": sorted(elsewhere[name])} if elsewhere[name] else {}))
               for name, places in stops.items() for m in places]
    print(f"characters: {len(stops)}, {len(markers)} placements")
    print("  only off the map: " + (", ".join(sorted(n for n in elsewhere if not stops.get(n))) or "none"))
    if dropped:
        print("  not placeable: " + ", ".join(f"{k}={v}" for k, v in dropped.most_common(6)))

    with open(os.path.join(common.ROOT, "data", "markers.json"), encoding="utf-8") as f:
        known = json.load(f)["markers"]
    bosses = [b for b in known if b["cat"] == "boss" and b.get("flag")]
    settled = defeat_flags(bosses, events)
    for b in bosses:
        b["flag"] = settled.get(b["id"], b["flag"])
    flags = {b["flag"] for b in bosses}

    # ---- bosses: where the character stands counts, not the parameter table ----
    character = {flag: who for flag, who in event_calls(raws, BOSS_DEFEATED) if flag in flags and who in entities}
    fixes, far, named, nameless = {}, [], [], []
    for b in bosses:
        fix = fixes[b["id"]] = {"flag": b["flag"]} if b["id"] in settled else {}
        who = b["flag"] if b["flag"] in entities else character.get(b["flag"])
        if who:
            e = entities[who]
            fix.update(px=round(e[0], 1), py=round(e[1], 1), master=e[2], h=round(e[3]))
            d = math.hypot(e[0] - b["px"], e[1] - b["py"])
            if d > BOSS_TOLERANCE:
                far.append(f"{b['name']} {d:.0f} m")
        parts = b["name"].split(" / ")
        if parts[0].startswith("Boss arena"):
            parts = [text(i) for i in sorted(set().union(*(scripts.ids_beside(raw, who, live) for raw in raws)))] if who else []
            if not parts and who and name_of.get(npc_of[who]) in live:
                parts = [text(name_of[npc_of[who]])]
            if not parts:
                parts = KNOWN_BOSSES.get(b["flag"], "").split(" / ")
            parts = [p for p in parts if p]
            (named if parts else nameless).append(f"{b['id']} {' / '.join(parts) or b['name']}")
        # A character one can talk to near the arena is not part of the fight.
        fighters = [p for p in parts if p not in stops]
        parts = list(dict.fromkeys(fighters or parts))
        if parts and " / ".join(parts) != b["name"]:
            fix["name"] = " / ".join(parts)

    for flag, name, where, cat, door, pick in OFF_MAP_BOSSES:
        doors = [m for m in known if m["cat"] == cat and m["name"] == door and not m.get("dup")]
        if flag in flags or not doors or (cat == "poi" and len(doors) < 2):
            continue
        flags.add(flag)
        at = pick(doors, key=lambda m: m.get("h") or 0)
        markers.append({"id": f"boss:{flag}", "cat": "boss", "name": name, "flag": flag, "map": where,
                        "gate": True, **{k: at.get(k) for k in ("master", "px", "py", "h")}})
        named.append(f"boss:{flag} {name} (added)")

    print(f"bosses: {sum('px' in f for f in fixes.values())} of {len(bosses)} positions from the map files; "
          f"moved more than {BOSS_TOLERANCE:.0f} m: {', '.join(far) or 'none'}")
    print("  defeat flags corrected: " + ("; ".join(
        f"{b['id']} -> {b['flag']} {fixes[b['id']].get('name', b['name'])}"
        for b in bosses if b["id"] in settled) or "none"))
    print(f"  names found: {'; '.join(named) or 'none needed'}")
    print(f"  still without a name: {'; '.join(nameless) or 'none'}")

    # What extract_items.py read from the scripts.
    try:
        with open(os.path.join(common.ROOT, "data", "items.json"), encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        doc = {}
    rewards, loot = ({int(k): v for k, v in doc.get(key, {}).items()} for key in ("rewards", "loot"))

    # ---- invaders ----
    # Fights that belong to a quest record their end elsewhere; those flags are listed.
    with open(os.path.join(common.ROOT, "data", "mfg", "quest_invaders.json"), encoding="utf-8") as f:
        killed = {int(k): v for k, v in json.load(f)["flags"].items()}
    killed.update({who: flag for flag, who in event_calls(raws, INVADER_DEFEATED)})
    for who, flag in doc.get("killed", {}).items():
        killed.setdefault(int(who), flag)
    seen, invaders = set(), []
    for entity, npc, map_id, (px, py, master, h) in hostile:
        if entity in seen or entity in flags or entity in character.values():
            continue
        seen.add(entity)
        invaders.append({
            "id": f"invader:{entity}", "cat": "invader", "icon": "invader.png",
            "name": text(name_of[npc]), "flag": killed.get(entity),
            "master": master, "px": round(px, 1), "py": round(py, 1), "h": round(h), "map": map_id,
        })
    markers += invaders
    print(f"invaders: {len(invaders)}, {sum(bool(i['flag']) for i in invaders)} of them tracked by the save: "
          + ", ".join(sorted({i["name"] for i in invaders})))
    print("  not tracked: " + ("; ".join(sorted(f"{i['id']} {i['name']}" for i in invaders if not i["flag"])) or "none"))

    # ---- what beating them gives ----
    opponents = bosses + [m for m in markers if m["cat"] != "npc" and m.get("flag")]
    given, lost = rewards_by_opponent(rewards, opponents, events)

    def gains(target, flag, entity):
        """Certain things go under "reward", the rest under "loot"."""
        may = loot.get(npc_of.get(entity), [])
        sure = given.get(flag, []) + [e for e in may if "p" not in e]
        for key, items in (("reward", sure), ("loot", [e for e in may if "p" in e])):
            if items:
                target[key] = [e for i, e in enumerate(items) if e not in items[:i]]

    for b in bosses:
        gains(fixes[b["id"]], b["flag"], b["flag"] if b["flag"] in entities else character.get(b["flag"]))
    for m in markers:
        if m["cat"] == "boss":
            gains(m, m["flag"], m["flag"])
        elif m["cat"] == "invader":
            gains(m, m.get("flag"), int(m["id"].split(":")[1]))
    print(f"rewards: known for {len(given)} of {len({o['flag'] for o in opponents})} bosses and invaders; "
          f"{lost} rewards belong to neither")

    out = os.path.join(common.ROOT, "data", "characters.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"markers": markers, "bosses": fixes}, f, ensure_ascii=False)
    print(f"-> {out}")


if __name__ == "__main__":
    main()
