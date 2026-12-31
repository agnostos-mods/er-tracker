"""From a place in one of the game's maps to a pixel of the big map picture.

The open world is a grid of cells, 256 m wide, with the origin of each in its middle. One
metre is one pixel. Dungeons have coordinates of their own; WorldMapLegacyConvParam says
where they lie, sometimes only relative to another dungeon.

Formula and conversion follow EROverlay and Map for Goblins (both MIT).
"""
from typing import NamedTuple

CELL = 256
SIZE = 41 * CELL                    # pixels, both ways
FIRST_COLUMN, LAST_ROW = 28, 64     # cells at the left and the upper edge of the picture

SURFACE, UNDERGROUND, SHADOW, SHADOW_BELOW = "M00", "M01", "M10", "M11"
LAYERS = {SURFACE: "The Lands Between", UNDERGROUND: "Underground",
          SHADOW: "Realm of Shadow (SOTE)", SHADOW_BELOW: "Realm of Shadow - Underground"}
OPEN_WORLD = (60, 61)               # 61: the Realm of Shadow
UNDERGROUND_AREA = 12               # all of it: Siofra, Ainsel, Deeproot, Mohgwyn, both Ancestor Spirits
MOST_HOPS = 5


class Spot(NamedTuple):
    px: float
    py: float
    layer: str
    height: float

    def fields(self):
        """As written to a marker."""
        return {"master": self.layer, "px": round(self.px, 1), "py": round(self.py, 1), "h": round(self.height)}


class Link(NamedTuple):
    """One row of the conversion table: point `start` of map `src` is point `end` of map `dst`."""
    src: tuple
    start: tuple
    dst: tuple
    end: tuple
    base: bool

    def rank(self):
        """Lowest first. The rows of a map nearly always agree. For three (Farum Azula, the
        Haligtree, the Finger Birthing Grounds) they do not, because the picture shows them
        far from where one enters. Then the game's own base point counts, and before that
        only that the row leads to the open world; a row with real points beats an empty one.
        """
        return (self.dst[0] not in OPEN_WORLD, not self.base,
                not (self.start[0] or self.start[2]), not (self.end[0] or self.end[2]))


def split(map_id):
    """'m60_41_38_02' -> ((60, 41, 38), 2). The last number tells how coarse an open-world map is."""
    area, block, number, last = (int(n) for n in map_id[1:].split("_"))
    return (area, block, number), last if area in OPEN_WORLD else 0


class WorldMap:
    def __init__(self, links):
        self.links = list(links)
        self._best = {}
        for link in self.links:
            if link.src not in self._best or link.rank() < self._best[link.src].rank():
                self._best[link.src] = link

    @classmethod
    def from_table(cls, rows, layout):
        def link(row):
            v = layout.read(row.data)
            def three(start, *names):
                return tuple(v[start + name] for name in names)
            return Link(three("src", "AreaNo", "GridXNo", "GridZNo"), three("srcPos", "X", "Y", "Z"),
                        three("dst", "AreaNo", "GridXNo", "GridZNo"), three("dstPos", "X", "Y", "Z"),
                        bool(v["isBasePoint"]))
        return cls(map(link, rows))

    @classmethod
    def from_dump(cls, content):
        return cls(Link(tuple(row["src"]), tuple(row["srcPos"]), tuple(row["dst"]), tuple(row["dstPos"]), bool(row["base"]))
                   for row in content.get("rows", ()))

    def place(self, where, x, y, z, coarse=0):
        """-> Spot, or None for a map that lies nowhere. `where`: the first three numbers of its id."""
        area = where[0]
        for _ in range(MOST_HOPS + 1):
            if where[0] in OPEN_WORLD:
                break
            link = self._best.get(where) or self._best.get((*where[:2], 0))
            if not link:
                return None
            x, y, z = (value - a + b for value, a, b in zip((x, y, z), link.start, link.end))
            where, coarse = link.dst, 0
        else:
            return None
        cell = CELL << coarse           # coarser maps cover 2 x 2 or 4 x 4 cells
        layer = SHADOW if where[0] == 61 else UNDERGROUND if area == UNDERGROUND_AREA else SURFACE
        return Spot(where[1] * cell + cell / 2 - FIRST_COLUMN * CELL + x,
                    (LAST_ROW + 1) * CELL - where[2] * cell - cell / 2 - z, layer, y)

    def place_in(self, map_id, x, y, z):
        where, coarse = split(map_id)
        return self.place(where, x, y, z, coarse)

    def dump(self):
        """For the server, which has to place the player the same way."""
        return {"undergroundArea": UNDERGROUND_AREA, "rows": [
            {"src": k.src, "srcPos": [round(n, 2) for n in k.start],
             "dst": k.dst, "dstPos": [round(n, 2) for n in k.end], "base": int(k.base)} for k in self.links]}


def outside(markers):
    """Markers off the picture: always a mistake in the calculation, so worth a warning."""
    lost = [m for m in markers if not (0 <= m["px"] <= SIZE and 0 <= m["py"] <= SIZE)]
    for m in lost[:5]:
        print(f"  ! outside the map: {m['name']} ({m['id']}) at {m['px']:.0f}, {m['py']:.0f}")
    return lost
