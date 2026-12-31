"""List the maps of the installed game -> cache/map-list.txt

The archives know a file only by the hash of its path. Map ids have a simple form,
mAA_BB_CC_DD, so all possible ones are tried. Only the last number stays small: 00 to 02
for how coarse a piece of the open world is, 10 and up for variants the map does not need.
"""
import os

import common
from gamefiles.archives import add_to_hash

NUMBERS = [f"{n:02d}" for n in range(100)]
ENDINGS = [f"_{n:02d}" for n in range(4)]


def main():
    _game, archives = common.open_game()
    # hash(a + b) = hash(a) * 0x85 ** len(b) + hash(b), and all endings are equally long
    tails = [(ending, add_to_hash(0, ending + ".msb.dcx")) for ending in ENDINGS]
    shift = pow(0x85, len(ENDINGS[0] + ".msb.dcx"), 1 << 64)
    found = []
    for area in NUMBERS:
        for block in NUMBERS:
            start = f"m{area}_{block}_"
            begun = add_to_hash(0, "/map/mapstudio/" + start)
            for number in NUMBERS:
                front = add_to_hash(begun, number) * shift
                found += [start + number + ending for ending, tail in tails
                          if (front + tail) & 0xFFFFFFFFFFFFFFFF in archives.files]
    archives.close()
    os.makedirs(common.CACHE, exist_ok=True)
    with open(common.MAP_LIST, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(map_id + "\n" for map_id in found)
    areas = sorted({map_id[:3] for map_id in found})
    print(f"{len(found)} maps in {len(areas)} areas: {' '.join(areas)}")


if __name__ == "__main__":
    main()
