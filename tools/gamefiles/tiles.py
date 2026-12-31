"""Map tiles. Each cell exists in several pictures, named after what the player has discovered:

    MENU_MapTile_<map>_L<zoom level>_<column>_<row>_<code>.tpf.dcx

The code is a set of bits, and a table of the game lists which bits a cell can have at all.
The picture with exactly those bits is the fully discovered one.
"""
import re
import xml.etree.ElementTree as ET

from . import containers

PICTURES = "/menu/71_maptile.tpfbdt"
DIRECTORY = "/menu/71_maptile.tpfbhd"
MASKS = "/menu/71_maptile.mtmskbnd.dcx"

PICTURE_NAME = re.compile(r"MENU_MapTile_(M\d\d)_L(\d)_(\d+)_(\d+)_([0-9a-f]{8})\b", re.I)
MASK_NAME = re.compile(r"MENU_MapTile_(M\d\d)\.mtmsk", re.I)


def read_masks(data):
    """-> {map: {(zoom level, column, row): bits}}"""
    masks = {}
    for name, content in containers.bundle(data).items():
        if of_map := MASK_NAME.fullmatch(name):
            table = masks[of_map[1]] = {}
            for cell in ET.fromstring(content.rstrip(b"\0")):
                if cell.get("exists") == "1":
                    level, place = divmod(int(cell.get("id")), 10000)
                    table[(level, *divmod(place, 100))] = int(cell.get("mask"))
    return masks


def discovered_tiles(archives, level=0):
    """-> {map: {(column, row): Member}}: the fully discovered picture of every cell."""
    masks = read_masks(archives.read(MASKS))
    choice = {}                 # map -> cell -> {bits: picture}
    for member in containers.members(archives.read(DIRECTORY)):
        if (part := PICTURE_NAME.match(member.name)) and int(part[2]) == level:
            cell = choice.setdefault(part[1], {}).setdefault((int(part[3]), int(part[4])), {})
            cell[int(part[5], 16)] = member
    return {name: {cell: pictures.get(masks.get(name, {}).get((level, *cell)), pictures[min(pictures)])
                   for cell, pictures in sorted(cells.items())}
            for name, cells in choice.items()}


def read_tile(archives, member):
    """-> RGBA image of one cell. The pictures lie unencrypted in a file of several GB."""
    data = archives.read_part(archives.find(PICTURES), member.offset, member.size)
    return containers.picture(next(iter(containers.textures(containers.unpack(data)).values())))
