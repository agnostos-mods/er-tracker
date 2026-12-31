"""Cut out the symbols of the game's own map -> web/icons/<number>.png and index.json

Like the map itself they are the game's artwork and stay out of git.
"""
import os
from collections import Counter

from PIL import Image

import common
from gamefiles import params
from gamefiles.atlas import Atlas

SHEETS = ("SB_MapCursor", "SB_MapCursor_02", "SB_MapCursor_03_dlc")
USERS = ("WorldMapPointParam", "BonfireWarpParam")
NAMED = {1: "MENU_MAP_01_Bonfire", 3: "MENU_MAP_Church"}        # the others are called by their number
NONE = (0, 15)                  # no symbol; River Well, which the game has no picture for
TALLEST = 128


def main():
    game, archives = common.open_game()
    tables, uses = params.load_tables(game), Counter()
    for name in USERS:
        rows, layout = common.table(tables, name)
        uses.update(layout.get(row.data, "iconId") for row in rows)

    atlas, folder = Atlas(archives, SHEETS), os.path.join(common.WEB, "icons")
    archives.close()
    os.makedirs(folder, exist_ok=True)
    index, missing = {}, []
    for number in sorted(set(uses) - set(NONE)):
        sprite = NAMED.get(number, f"MENU_MAP_{number:02d}")
        try:
            picture = atlas.picture(sprite)
        except KeyError:
            missing.append(number)
            continue
        if picture.height > TALLEST:
            width = max(1, round(picture.width * (TALLEST / picture.height)))
            picture = picture.resize((width, TALLEST), Image.Resampling.LANCZOS)
        picture.save(os.path.join(folder, f"{number}.png"), optimize=True)
        index[number] = {"file": f"icons/{number}.png", "w": picture.width, "h": picture.height}
    print(f"{len(index)} symbols; none for {', '.join(f'{n} ({uses[n]} uses)' for n in missing) or 'no number'}")
    common.save(os.path.join(folder, "index.json"), {"icons": index})


if __name__ == "__main__":
    main()
