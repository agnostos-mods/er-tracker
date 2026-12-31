"""Make the symbols of the item categories from the game's own inventory pictures.

Each category shows one typical item in a ring:

    English name -> item id (texts) -> icon number (regulation.bin)
                 -> MENU_ItemIcon_<number> on a menu sheet

    python tools/extract_item_icons.py    -> web/icons/items/<category>.png
                                             cache/item-icons.png, all of them to look at

These are FromSoftware assets: made locally, never committed.
"""
import os
import struct

from PIL import Image, ImageChops, ImageDraw, ImageFilter

import common
from gamefiles import params as tables, texts as gametexts
from gamefiles.atlas import Atlas

LANCZOS = Image.Resampling.LANCZOS
FALLBACK = os.path.join(common.ROOT, "web", "icons", "categories", "misc.png")

# Name table -> (param, offset of its u16 icon number), offsets from Paramdex.
TABLES = {
    "GoodsName": ("EquipParamGoods", 0x30),
    "WeaponName": ("EquipParamWeapon", 0xBE),
    "ProtectorName": ("EquipParamProtector", 0xA6),
    "AccessoryName": ("EquipParamAccessory", 0x26),
    "GemName": ("EquipParamGem", 0x04),
}

# Category -> items to show, the first one found wins. Change a symbol here.
ITEMS = {
    "map_fragment": ["Map: Limgrave, West"],
    # equipment
    "armaments": ["Longsword", "Claymore"],
    "armour": ["Knight Armor", "Vagabond Knight Armor"],
    "ashes_of_war": ["Ash of War: Lion's Claw", "Ash of War: Determination"],
    "spirits": ["Lone Wolf Ashes"],
    "talismans": ["Erdtree's Favor", "Crimson Amber Medallion"],
    # key items
    "celestial_dew": ["Celestial Dew"],
    "cookbooks": ["Nomadic Warrior's Cookbook [1]"],
    "crystal_tears": ["Crimson Crystal Tear"],
    "imbued_sword_keys": ["Imbued Sword Key"],
    "larval_tears": ["Larval Tear"],
    "lost_ashes": ["Lost Ashes of War"],
    "pots_n_perfumes": ["Cracked Pot", "Perfume Bottle"],
    "seeds_tears": ["Golden Seed"],
    "scadutree_fragments": ["Scadutree Fragment"],
    "whetblades": ["Iron Whetblade", "Whetstone Knife"],
    # loot
    "ammo": ["Arrow"],
    "bell_bearings": ["Smithing-Stone Miner's Bell Bearing [1]"],
    "merchant_bell_bearings": ["Kalé's Bell Bearing", "Patches' Bell Bearing"],
    "consumables": ["Boiled Crab", "Boiled Prawn"],
    "greases": ["Fire Grease"],
    "utilities": ["Rainbow Stone"],
    "stat_boosts": ["Starlight Shards"],
    "crafting_materials": ["Thin Beast Bones"],
    "gloveworts": ["Grave Glovewort [1]"],
    "great_gloveworts": ["Great Grave Glovewort"],
    "mp_fingers": ["Tarnished's Furled Finger", "Furlcalling Finger Remedy"],
    "prattling_pates": ['Prattling Pate "Hello"'],
    "reusables": ["Telescope"],
    "smithing_stones": ["Smithing Stone [1]"],
    "somber_stones": ["Somber Smithing Stone [1]"],
    "stonesword_keys": ["Stonesword Key"],
    "throwables": ["Throwing Dagger"],
    "rune_arcs": ["Rune Arc"],
    "dragon_hearts": ["Dragon Heart"],
    # magic
    "incantations": ["Lightning Spear"],
    "memory_stones": ["Memory Stone"],
    "prayerbooks": ["Two Fingers' Prayerbook", "Academy Scroll"],
    "sorceries": ["Glintstone Pebble"],
    # quest
    "deathroot": ["Deathroot"],
    "progression": ["Dectus Medallion (Left)", "Rold Medallion"],
    "seedbed_curses": ["Seedbed Curse"],
}
# Everyday things get a silver ring, the rest a gold one.
# Merchants' bell bearings too, whose picture is the same as that of the others.
PLAIN = {"ammo", "consumables", "greases", "utilities", "throwables", "crafting_materials", "gloveworts",
         "merchant_bell_bearings"}

SIZE, SCALE = 128, 4            # drawn larger, then reduced


def disc(radius):
    big = SIZE * SCALE
    mask = Image.new("L", (big, big), 0)
    c, r = big / 2, radius * SCALE
    ImageDraw.Draw(mask).ellipse((c - r, c - r, c + r, c + r), fill=255)
    return mask


def brightened(picture):
    """Inventory pictures are dark; lift their light parts so they survive at 26 px."""
    alpha = picture.getchannel("A")
    solid = alpha.point(lambda a: 255 if a > 100 else 0)
    rgb = picture.convert("RGB")
    counts = rgb.convert("L").histogram(solid)
    total, seen, light = sum(counts), 0, 255
    for light, n in enumerate(counts):          # nine tenths of the picture are darker than this
        seen += n
        if seen >= total * 0.9:
            break
    gain = min(2.4, max(1, 200 / max(light, 1)))
    rgb = rgb.point(lambda v: round(255 * min(1, v * gain / 255) ** 0.9))
    return Image.merge("RGBA", (*rgb.split(), alpha))


def framed(picture, plain):
    """The picture in a glowing ring. The field is dark and without colour of its own, so every item stands out."""
    big = SIZE * SCALE
    ring = (214, 214, 208) if plain else (232, 214, 136)
    out = Image.new("RGBA", (big, big), ring + (0,))
    glow = disc(50).filter(ImageFilter.GaussianBlur(4 * SCALE)).point(lambda a: a * 8 // 10)
    out.putalpha(glow)
    out.paste((11, 9, 6, 255), mask=disc(50))
    out.paste(ring + (255,), mask=disc(48))
    out.paste((11, 9, 6, 255), mask=disc(43.5))
    field = disc(42)
    out.paste((30, 29, 30, 255), mask=field)

    box = picture.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox()
    if box:
        picture = brightened(picture.crop(box))
    factor = 78 * SCALE / max(picture.size)
    picture = picture.resize([max(1, round(s * factor)) for s in picture.size], LANCZOS)
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    layer.paste(picture, ((big - picture.width) // 2, (big - picture.height) // 2))
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), field))
    return Image.alpha_composite(out, layer).resize((SIZE, SIZE), LANCZOS)


def overview(made, path):
    """One sheet with every symbol, its category and the item it shows."""
    columns, w, h = 7, 190, 175
    sheet = Image.new("RGB", (columns * w, -(-len(made) // columns) * h), (40, 38, 34))
    draw = ImageDraw.Draw(sheet)
    for i, (category, item, icon) in enumerate(made):
        x, y = i % columns * w, i // columns * h
        sheet.paste(icon, (x + (w - SIZE) // 2, y), icon)
        # Pillow's built-in font may lack letters outside Latin-1.
        for line, text in enumerate((category, item[:30])):
            draw.text((x + 6, y + SIZE + 4 + line * 16), text.encode("latin-1", "replace").decode("latin-1"),
                      fill=("white", (200, 190, 150))[line])
    sheet.save(path)


def main():
    game, dvd = common.open_game()

    texts = gametexts.load_texts(dvd)
    params = tables.load_tables(game)
    atlas = Atlas(dvd)

    numbers = {}                    # item name -> icon numbers, lowest item id first
    for table, (name, offset) in TABLES.items():
        rows = {r.id: r.data for r in params[name].rows}
        for item_id, text in sorted(texts.get(table, {}).items()):
            if item_id in rows and text:
                numbers.setdefault(text, []).append(struct.unpack_from("<H", rows[item_id], offset)[0])

    chosen, problems = {}, []
    for category, names in ITEMS.items():
        chosen[category] = next(((item, sprite) for item in names for n in numbers.get(item, [])
                                 if (sprite := f"MENU_ItemIcon_{n:05d}") in atlas), None)

    folder = os.path.join(common.ROOT, "web", "icons", "items")
    os.makedirs(folder, exist_ok=True)
    made = []
    for category, found in chosen.items():
        item, icon = "(none)", None
        if found:
            item = found[0]
            try:
                icon = framed(atlas.picture(found[1]), category in PLAIN)
            except (KeyError, ValueError) as exc:
                problems.append(f"{category}: {found[1]}: {exc!r}")
        else:
            problems.append(f"{category}: no picture for {' / '.join(ITEMS[category])}")
        if icon is None:            # the map still needs a symbol for it
            icon = Image.open(FALLBACK).convert("RGBA")
        icon.save(os.path.join(folder, f"{category}.png"), optimize=True)
        made.append((category, item, icon))
        print(f"  {category:<24}{item:<44}{found[1] if found else '-'}")

    overview(made, os.path.join(common.ROOT, "cache", "item-icons.png"))
    print(f"{len(made)} symbols, {len(problems)} without a picture")
    for line in problems:
        print("  !", line)
    dvd.close()


if __name__ == "__main__":
    main()
