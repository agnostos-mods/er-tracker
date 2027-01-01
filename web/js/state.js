/** What the page knows, what is switched on, and simple questions about markers. */
import { CATS, KEYS, onAtFirst } from './categories.js';

export const data = {
  markers: [],
  byId: new Map(),
  dungeons: {},             // key -> entrance
  apart: [],                // places that are not really on the map: { name, master, px, py, r }
  symbols: {},              // number of a map symbol of the game -> { file }
  tiles: null,              // tiles/manifest.json
  saves: [],                // every save file the server found
};

/** The progress, as last sent by the server. */
export const now = {
  save: null,
  savedAt: null,
  character: null,
  characters: [],
  found: new Set(),
  checked: {},
};

/** The choices in the sidebar, kept in this browser. */
export const view = {
  layer: 'M00',
  on: new Set(KEYS.filter(onAtFirst)),
  levelsOff: new Set(),     // 'category:level'
  hideFound: false,
  keepGraces: true,         // found graces stay as landmarks while the rest is hidden
  groupCaves: true,         // contents of a cave at its entrance, not where they really are
  showLabels: true,
  showIcons: true,
  closedPanels: [],
  sidebarHidden: matchMedia('(max-width: 700px)').matches,
};

/** What is marked on the map: { id } of a marker or { cave } key. Nothing is remembered. */
export const picked = { id: null, cave: null };

const STORE = 'er-map-prefs-v1';
const SWITCHES = ['hideFound', 'keepGraces', 'groupCaves', 'showLabels', 'showIcons'];

/** localStorage may be switched off or full. The map works without it. */
export function loadView() {
  let old;
  try { old = JSON.parse(localStorage.getItem(STORE)); } catch { /* as if there were none */ }
  if (!old) return;
  // A category that did not exist when this was stored keeps its default.
  const known = old.known || [], on = old.enabled || [];
  view.on = new Set(KEYS.filter((key) => (known.includes(key) ? on.includes(key) : onAtFirst(key))));
  view.levelsOff = new Set(old.levelsOff);
  for (const name of SWITCHES) if (typeof old[name] === 'boolean') view[name] = old[name];
  if (data.tiles?.masters?.[old.master]) view.layer = old.master;
  view.closedPanels = old.collapsedPanels || [];
  view.sidebarHidden = !!old.sidebarCollapsed;
}

export function storeView() {
  const { layer, on, levelsOff, closedPanels, sidebarHidden } = view;
  const content = { enabled: [...on], known: KEYS, levelsOff: [...levelsOff], master: layer,
    collapsedPanels: closedPanels, sidebarCollapsed: sidebarHidden };
  for (const name of SWITCHES) content[name] = view[name];
  try { localStorage.setItem(STORE, JSON.stringify(content)); } catch { /* see above */ }
}

export const isFound = (m) => now.found.has(m.id) || m.id in now.checked;
/** Something to tick off. Characters and plain signposts are not. */
export const counts = (m) => m.cat !== 'npc' && !m.untracked;
/** Nothing left to do here. */
export const isDone = (m) => !counts(m) || isFound(m);
/** Stands for an area rather than an object. */
export const isPlace = (m) => m.cat === 'poi' || m.cat === 'region' || m.cat === 'landmark';

/** Upgrade level from the item's own name: "Smithing Stone [3]" -> '3', the last ones -> 'A'. */
export function levelOf(m) {
  if (m.level === undefined) {
    const number = /^(?:Somber )?(?:Smithing Stone|Golden Rune) \[(\d+)\]$/.exec(m.name);
    m.level = number ? number[1] : /^(Somber )?Ancient Dragon Smithing Stone$/.test(m.name) ? 'A' : null;
  }
  return m.level;
}

/** A found grace that is only still shown to find one's way by. */
export const isKeptGrace = (m) => view.hideFound && view.keepGraces && m.cat === 'grace' && isFound(m);

export const visibleMarkers = () => data.markers.filter((m) => m.master === view.layer && view.on.has(m.cat)
  && !(CATS[m.cat].levels && view.levelsOff.has(`${m.cat}:${levelOf(m)}`))
  && !(view.hideFound && isFound(m) && !isKeptGrace(m)));

/** The entrance a marker is shown at, or null when it stands where it is. */
export const caveOf = (m) => (view.groupCaves && data.dungeons[m.dungeon]) || null;
/** Where a marker is shown. */
export const spotOf = (m) => caveOf(m) || m;
