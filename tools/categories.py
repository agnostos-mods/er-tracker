"""Which category an item belongs to.

The rules and the lists in data/mfg come from Map for Goblins (MIT, see NOTICE.txt there).
Different here: stones are split into normal and somber ones, golden runes are one category,
and the map shows their level on the symbol instead. Ids are those of the unmodded game.
"""
import common

GOODS = 1
WHOLE = {3: "armour", 4: "talismans", 5: "ashes_of_war"}      # kinds of item that are one category


def ids(name):
    return frozenset(common.load("mfg", name + ".json"))


GROUPS = {int(item): group for item, group in common.load("mfg", "goods_sort_groups.json").items()}
AMMO = ids("weapon_ammo_ids")


def span(first, last):
    return frozenset(range(first, last + 1))


def group(*groups):
    """Items the inventory sorts into one of these groups."""
    return frozenset(item for item, own in GROUPS.items() if own in groups)


# The first rule that fits counts, so the special ones come before the general ones.
BY_ID = [
    ("celestial_dew", {2130}),
    ("cookbooks", "cookbook"),                              # a text: part of the item's name
    ("crystal_tears", ids("goods_crystal_tear_ids") | {250, 251, 2011010}),
    ("imbued_sword_keys", {8186}),
    ("larval_tears", {8185, 2008033}),
    ("lost_ashes", {10070}),
    ("pots_n_perfumes", {9500, 9501, 9510, 2009500} | group(30, 40)),
    ("seeds_tears", {10010, 10020, 2010100}),
    ("scadutree_fragments", {2010000}),
    ("whetblades", span(8970, 8974)),
    ("deathroot", {2090}),
    ("seedbed_curses", {8193}),
    ("spirits", ids("goods_spirit_ash_ids")),
    ("incantations", ids("goods_incantation_ids")),
    ("sorceries", ids("goods_sorcery_ids")),
    ("memory_stones", {10030}),
    ("prayerbooks", span(8850, 8852) | span(8854, 8859) | span(8864, 8866) | {8862, 2008014}),
    ("stonesword_keys", {8000}),
    ("merchant_bell_bearings", "merchant", "bell bearing"),
    ("bell_bearings", "bell bearing"),
    ("smithing_stones", span(10100, 10107) | {10110, 10111, 10114, 10140, 10150, 10151}),
    ("somber_stones", span(10160, 10168) | span(10170, 10174) | {10200}),
    ("golden_runes", span(2900, 2919) | span(2002951, 2002960)),
    ("rune_arcs", {190}),
    ("dragon_hearts", {10060}),
    ("gloveworts", span(10900, 10908) | span(10910, 10918)),
    ("great_gloveworts", {10909, 10919}),
    ("prattling_pates", span(2200, 2207) | {2002150}),
    ("mp_fingers", span(100, 112) - {102, 107, 109}),
    ("mp_fingers", "furlcalling finger remedy"),
    ("consumables", group(20, 61)),
    ("greases", group(70)),
    ("utilities", group(80)),
    ("stat_boosts", group(10)),
    ("throwables", group(50)),
    ("crafting_materials", ids("goods_crafting_ids")),
    ("reusables", frozenset(item for item in group(60, 81) if item < 4000000) - {2008000}),
]
QUEST = ids("goods_keyitem_ids") | group(90) | {2170, 2190, 2920, 8867, 1000000, 2002120, 2002130}


def categorise(item, name, kind):
    """`kind`: the category number in the game's item lots, 1 = goods, 2 = weapon, ..."""
    if kind == 2:
        return "ammo" if item in AMMO else "armaments"
    if kind != GOODS:
        return WHOLE.get(kind, "misc")
    name = name.lower()
    for category, *tests in BY_ID:
        if all(test in name if isinstance(test, str) else item in test for test in tests):
            return category
    return "progression" if item in QUEST and not name.startswith("map:") else "misc"
