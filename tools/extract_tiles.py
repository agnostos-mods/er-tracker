"""Make the map pictures for the web page -> web/tiles

The game stores each layer of its map as cells of 256 x 256 pixels. They are put together
and cut again for every zoom level: at level 0 the whole map fits into one tile, and each
level doubles the size. Empty tiles are left out; the manifest lists the others.

The pictures are the game's artwork: they stay on this PC and out of git.
"""
import os

from PIL import Image

import common
from gamefiles import tiles
from worldmap import CELL, LAYERS, SIZE

LEVELS = 7                      # 256 << 6 is the first size that holds the whole picture
ROWS = SIZE // CELL


def assemble(archives, cells):
    """The game counts the rows from the south."""
    picture, broken = Image.new("RGBA", (SIZE, SIZE)), 0
    for (column, row), member in cells.items():
        try:
            picture.paste(tiles.read_tile(archives, member), (column * CELL, (ROWS - 1 - row) * CELL))
        except Exception as exc:        # one broken cell is a hole in the map, not the end of it
            broken += 1
            print(f"  ! {member.name}: {exc}")
    return picture, broken


def cut(picture, folder):
    """-> [[column, row], ...] of the tiles written."""
    written = []
    for column in range(-(-picture.width // CELL)):
        for row in range(-(-picture.height // CELL)):
            left, top = column * CELL, row * CELL
            tile = picture.crop((left, top, left + CELL, top + CELL))       # transparent past the edge
            if tile.getbbox():
                os.makedirs(os.path.join(folder, str(column)), exist_ok=True)
                tile.save(os.path.join(folder, str(column), f"{row}.webp"), quality=82, method=4)
                written.append([column, row])
    return written


def main():
    _game, archives = common.open_game()
    folder = os.path.join(common.WEB, "tiles")
    layers = {}
    for name, cells in sorted(tiles.discovered_tiles(archives).items()):
        if name not in LAYERS:
            continue
        picture, broken = assemble(archives, cells)
        written = {}
        for level in range(LEVELS):
            side = SIZE >> LEVELS - 1 - level
            scaled = picture if side == SIZE else picture.resize((side, side), Image.Resampling.LANCZOS)
            written[str(level)] = cut(scaled, os.path.join(folder, name, str(level)))
        layers[name] = {"label": LAYERS[name], "nativeZoom": LEVELS - 1, "width": SIZE, "height": SIZE,
                        "tiles": written}
        print(f"{LAYERS[name]}: {len(cells)} cells, {broken} broken, {sum(map(len, written.values()))} tiles")
    archives.close()
    common.save(os.path.join(folder, "manifest.json"), {"tileSize": CELL, "format": "webp", "masters": layers})


if __name__ == "__main__":
    main()
