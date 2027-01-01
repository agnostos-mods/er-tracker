"""Joins the extracted marker files and works out what each marker is next to."""
import math
import re

DIRECTIONS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
OPEN_WORLD = re.compile(r"m6[01]_")
MINOR_DUNGEON = re.compile(r"m(3[012]|4[0-3])_")
INTERIOR_ID = re.compile(r"\d{8}")
SAME_STOP = 100             # metres; real stops are further apart, variants of one are not
DOOR_REACH = 400
LONELY = 400                # an unnamed landmark with nothing this near marks nothing
FROM_PICKUP = ("name", "master", "px", "py", "h", "map", "text")
PLACES = ("poi", "region", "landmark")

# Places the game keeps off its world map. Their position is only a formality, in the open sea.
APART = {"m11_10_00": "Roundtable Hold"}
# Larger places without map art of their own, and the grace that marks the way in.
WAY_IN = {"m18_00_00": "Stranded Graveyard", "m35_00_00": "Underground Roadside", "m39_20_00": "Ruin-Strewn Precipice"}


def block(m):
    """The map a marker belongs to, as mAA_BB_CC. Some caves have their grace or boss filed
    under the land above, with its coordinates. The id still tells: eight digits, AABBxxxx,
    naming the interior. Ids of the open world have ten."""
    own = str((m["cat"] == "grace" and m.get("entity")) or (m["cat"] == "boss" and m.get("flag")) or "")
    where = m.get("map") or ""
    if OPEN_WORLD.match(where) and INTERIOR_ID.fullmatch(own):
        return f"m{own[:2]}_{own[2:4]}_00"
    return "_".join(where.split("_")[:3])


def in_open_world(m):
    return bool(OPEN_WORLD.match(block(m)))


def in_minor_dungeon(m):
    """Catacombs, caves, tunnels and their DLC kin, plus WAY_IN: drawn nowhere on the map."""
    return bool(MINOR_DUNGEON.match(block(m))) or block(m) in WAY_IN


def distance(a, b):
    return math.hypot(a["px"] - b["px"], a["py"] - b["py"])


def close(a, b):
    return a["master"] == b["master"] and distance(a, b) < SAME_STOP


def names_of(m):
    return m["name"].split(" / ")


def place_fragments(markers, items):
    """A fragment row only knows the area it reveals, so its marker lands in the middle of
    that. The pickup itself is among the items (same flag) and gives the name and position. A
    row without one is a leftover in the game's table, nothing one could find: left out."""
    pickups, used, out = {item["flag"]: item for item in items if item.get("flag")}, set(), []
    for m in markers:
        if m["cat"] == "fragment":
            item = pickups.get(m.get("flag"))
            if not item:
                continue
            used.add(item["id"])
            m = {k: v for k, v in m.items() if k not in FROM_PICKUP} | {k: item[k] for k in FROM_PICKUP if k in item}
        out.append(m)
    return out + [item for item in items if item["id"] not in used]


def without_lonely(markers):
    """Leaves out unnamed landmarks far away from everything, such as one in the clouds."""
    real = [m for m in markers if m["cat"] != "landmark"]
    return [m for m in markers if m["cat"] != "landmark"
            or any(o["master"] == m["master"] and distance(o, m) < LONELY for o in real)]


def places_apart(markers):
    """What is not really on the map, with a circle around all that is in it, for the page to
    draw. -> [{name, master, px, py, r}]"""
    out = []
    for key, name in APART.items():
        inside = [m for m in markers if block(m) == key]
        if not inside:
            continue
        master = max((m["master"] for m in inside), key=[m["master"] for m in inside].count)
        inside = [m for m in inside if m["master"] == master]
        middle = {axis: (min(m[axis] for m in inside) + max(m[axis] for m in inside)) / 2 for axis in ("px", "py")}
        out.append({"name": name, "master": master, **middle, "r": max(distance(m, middle) for m in inside)})
    return out


def is_ray(m):
    """Rays of light at a grace, pointing to the next goal: a direction, not a place."""
    return m["cat"] == "landmark" and 78000 <= (m.get("flag") or 0) <= 78999


def track_place(m):
    """A place is a symbol for a whole area. Its flag says when the game draws the symbol,
    which is only sometimes "discovered" (62100-62999): others are always on or come with the
    map fragment. Those have no found state, and unnamed landmarks never have one."""
    if m["cat"] not in PLACES:
        return m
    flags = [] if m["cat"] == "landmark" else m.get("flags") or [m.get("flag")]
    own = [flag for flag in flags if flag and 62100 <= flag <= 62999]
    rest = {k: v for k, v in m.items() if k not in ("flag", "flags")}
    if not own:
        return {**rest, "flag": None, "untracked": True}
    return {**rest, "flag": own[0], **({"flags": own} if len(own) > 1 else {})}


def whole(n):
    return math.floor(n + 0.5)


def nearest_grace(m, graces):
    pool, inside = [g for g in graces if g["master"] == m["master"]], False
    if m.get("map") and not in_open_world(m):
        # Straight-line distance means nothing through a dungeon wall, so stay in it.
        own = [g for g in pool if block(g) == block(m)]
        if own:
            pool, inside = own, in_minor_dungeon(m)
    if not pool:
        return None
    best = min(pool, key=lambda g: distance(g, m))
    turn = math.atan2(m["px"] - best["px"], best["py"] - m["py"])       # clockwise from north
    heights = m.get("h"), best.get("h")
    return {"id": best["id"], "d": whole(distance(best, m)), "dir": DIRECTIONS[whole(turn / (math.pi / 4)) % 8],
            "dh": None if None in heights else heights[0] - heights[1], "inside": inside}


def find_dungeons(markers):
    """Gives every marker inside a small dungeon that dungeon's entrance, so the map can show
    them there. Any content makes a dungeon; the entrance is the game's own symbol for the
    place, else the grace, which stands just inside. -> (dungeons, those without an entrance)"""
    contents, dungeons, lost = {}, {}, []
    for m in markers:
        if in_minor_dungeon(m):
            contents.setdefault(block(m), []).append(m)
    for key, inside in contents.items():
        graces = [m for m in inside if m["cat"] == "grace" and not m.get("dup")]
        grace = next((m for m in graces if m["name"] == WAY_IN.get(key)), None) or next(iter(graces), None) \
            or next((m for m in inside if m["cat"] == "poi"), None)
        if not grace:
            lost.append(key)
            continue
        doors = [m for m in markers if m["cat"] == "poi" and not m.get("dup") and m["master"] == grace["master"]
                 and distance(m, grace) < DOOR_REACH
                 and (block(m) == key or in_open_world(m) and m["name"].lower() == grace["name"].lower())]
        door = min(doors, key=lambda m: distance(m, grace)) if doors else None
        dungeons[key] = {**{k: (door or grace)[k] for k in ("name", "master", "px", "py")},
                         "poi": door and door["id"], "icon": door and door.get("icon")}
        for m in inside:
            m["dungeon"] = key
    return dungeons, lost


def merge_characters(placements, opponents, who_of):
    """Placements -> stops. One stop is often placed several times (standing, sitting,
    hostile), so near ones become one marker. A stop where the character is also a boss or an
    invader is dropped in favour of that marker. `who_of` ties together the names one person
    goes by. -> (markers, {opponent id: what to add to it})"""
    people = {}
    for m in placements:
        people.setdefault(who_of(m["name"]), []).append(m)
    out, links = [], {}
    for who, placed in people.items():
        groups = []
        for m in placed:
            def belongs(group):
                return any(close(o, m) or o["master"] == m["master"] and in_minor_dungeon(o) and block(o) == block(m)
                           for o in group)
            joined = [group for group in groups if belongs(group)]
            groups = [group for group in groups if group not in joined] + [[o for group in joined for o in group] + [m]]
        own = [b for b in opponents if who in map(who_of, names_of(b))]
        stops = [next((b for b in own if any(close(b, o) for o in group)), None) or {**group[0], "who": who}
                 for group in groups]
        elsewhere = next((m["elsewhere"] for m in placed if m.get("elsewhere")), None)
        for stop in stops:
            extra = {"who": who}
            if len(stops) > 1:
                extra["others"] = [o["id"] for o in stops if o is not stop]
            if elsewhere:
                extra["elsewhere"] = elsewhere
            if stop["cat"] == "npc":
                out.append({**stop, **extra})
            else:
                links[stop["id"]] = extra
    return out, links


def merge_invaders(invaders, bosses):
    """An invader placed several times in one spot, or already on the map as a boss, is one
    opponent. One that the save keeps a record of is preferred."""
    kept = []
    for m in sorted(invaders, key=lambda m: not m.get("flag")):
        if not any(close(b, m) and m["name"] in names_of(b) for b in bosses) \
                and not any(close(k, m) and k["name"] == m["name"] for k in kept):
            kept.append(m)
    return kept


def assemble(world, items, characters=None, states=()):
    """`characters`: {markers, bosses} from extract_characters.py; `states` from npc-states.json.
    -> (markers, dungeons, keys of dungeons without an entrance)"""
    fixes, more = ((characters or {}).get(key) or default for key, default in (("bosses", {}), ("markers", [])))
    foes = {id_ for m in [*world, *more] if m["cat"] in ("boss", "invader")
            for id_ in (m.get("flag"), fixes.get(m["id"], {}).get("flag"), *map(int, re.findall(r":(\d+)$", m["id"]))) if id_}
    # A boss or invader is not marked a second time as an enemy that drops something.
    items = [i for i in items if not (i.get("drop") and (i.get("flag") in foes or i.get("entity") in foes))]
    placed = place_fragments([track_place(m) for m in world if not is_ray(m)], items)
    placed = [{**m, **fixes.get(m["id"], {})} for m in placed] + [dict(m) for m in more if m["cat"] == "boss"]
    placed += merge_invaders([dict(m) for m in more if m["cat"] == "invader"], [m for m in placed if m["cat"] == "boss"])

    first_name = {name: state["names"][0] for state in reversed(states) for name in state["names"]}
    people, links = merge_characters([m for m in more if m["cat"] == "npc"],
                                     [m for m in placed if m["cat"] in ("boss", "invader")],
                                     lambda name: first_name.get(name, name))
    markers = without_lonely([{**m, **links.get(m["id"], {})} for m in placed] + people)
    graces = [m for m in markers if m["cat"] == "grace"]
    for m in markers:
        if m["cat"] != "grace" and (near := nearest_grace(m, graces)):
            m["near"] = near
    return markers, *find_dungeons(markers)
