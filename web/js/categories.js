/**
 * What the sidebar lists, in this order. `icon` is a PNG: 'items/...' is made from the game
 * by tools/extract_item_icons.py, where the item shown is chosen; a bare name is drawn by
 * icons-src/make_icons.py. Places and graces use the game's own map symbols instead.
 *
 * `size` is the visible part of the symbol on the map in px, the mean of width and height,
 * so that a broad castle and a slim flame carry the same weight.
 */
const SIZE = 26;

const WORLD = {
  grace: { label: 'Sites of Grace', color: '#ffd766', size: 25 },
  boss: { label: 'Bosses', color: '#e05a5a', size: 28, icon: 'boss_mark.png' },
  invader: { label: 'Invaders', color: '#e05a5a', icon: 'invader.png' },
  scarab: { label: 'Scarabs', color: '#9fe0f0', icon: 'scarab.png' },
  elite: { label: 'One-time enemies', color: '#e8a05a', icon: 'elite.png' },
  poi: { label: 'Points of interest', color: '#6fb7e8', size: 36 },
  region: { label: 'Regions', color: '#a4a9b0', size: 36 },
  fragment: { label: 'Map fragments', color: '#c58bea', size: 30, icon: 'items/map_fragment.png' },
  landmark: { label: 'Unnamed landmarks', color: '#8fa3b8', size: 30 },
  npc: { label: 'Characters', color: '#8fd6be', size: 24, icon: 'npc.png' },
};

const ITEMS = {
  // equipment
  armaments: 'Weapons, shields, bows, staves',
  armour: 'Armour',
  ashes_of_war: 'Ashes of War',
  spirits: 'Spirit Ashes',
  talismans: 'Talismans',
  // for good
  celestial_dew: 'Celestial Dew',
  cookbooks: 'Cookbooks',
  crystal_tears: 'Crystal Tears',
  imbued_sword_keys: 'Imbued Sword Keys',
  larval_tears: 'Larval Tears',
  lost_ashes: 'Lost Ashes of War',
  pots_n_perfumes: 'Pots & Perfumes',
  seeds_tears: 'Golden Seeds & Sacred Tears',
  scadutree_fragments: 'Scadutree Fragments',
  whetblades: 'Whetblades',
  // to use up
  ammo: 'Ammunition',
  bell_bearings: 'Bell Bearings',
  merchant_bell_bearings: 'Merchant Bell Bearings',
  consumables: 'Consumables',
  greases: 'Greases',
  utilities: 'Utility items',
  stat_boosts: 'Stat boosts',
  crafting_materials: 'Crafting materials',
  gloveworts: 'Gloveworts',
  great_gloveworts: 'Great Gloveworts',
  golden_runes: 'Golden Runes',
  mp_fingers: 'Multiplayer fingers',
  prattling_pates: 'Prattling Pates',
  reusables: 'Reusable tools',
  smithing_stones: 'Smithing Stones',
  somber_stones: 'Somber Smithing Stones',
  stonesword_keys: 'Stonesword Keys',
  throwables: 'Throwables',
  rune_arcs: 'Rune Arcs',
  dragon_hearts: 'Dragon Hearts',
  // magic
  incantations: 'Incantations',
  memory_stones: 'Memory Stones',
  prayerbooks: 'Prayerbooks',
  sorceries: 'Sorceries',
  // quests
  deathroot: 'Deathroot',
  progression: 'Quest items',
  seedbed_curses: 'Seedbed Curses',
  misc: 'Other items',
};

/** Symbols that are not simply items/<category>.png. */
const OWN_ICON = { golden_runes: { icon: 'rune.png' }, misc: { icon: 'misc.png', size: 22 } };
/** With a small switch for every upgrade level. */
const WITH_LEVELS = ['smithing_stones', 'somber_stones'];
/** So many that they would bury the map: off until switched on. */
const OFF_AT_FIRST = ['misc', 'consumables', 'crafting_materials', 'ammo'];

export const CATS = {};
for (const [key, about] of Object.entries(WORLD)) CATS[key] = { size: SIZE, dot: 6, ...about };
Object.entries(ITEMS).forEach(([key, label], i) => {
  // Turning the colour by the golden angle keeps neighbours in the list far apart.
  CATS[key] = { label, size: SIZE, dot: 4.5, color: `hsl(${Math.round(40 + i * 137.5) % 360} 50% 70%)`,
    icon: `items/${key}.png`, levels: WITH_LEVELS.includes(key), ...OWN_ICON[key] };
});
export const KEYS = Object.keys(CATS);
export const onAtFirst = (key) => !OFF_AT_FIRST.includes(key);

export const LAYERS = {
  M00: 'The Lands Between',
  M01: 'Underground',
  M10: 'Realm of Shadow',
  M11: 'Realm of Shadow, underground',
};
