/** Starts the page and passes on what the server sends: a new state after every save. */
import { CATS } from './categories.js';
import { $, toast } from './dom.js';
import { data, loadView, now } from './state.js';
import { closePopup, openThing, whenChanged } from './popup.js';
import { buildSidebar, loadSaves, showAge, showCharacter, showLive, showOptions, showProgress, showSaves } from './sidebar.js';
import { movePlayer, refresh, startMap } from './world.js';

const MOST_NEWS = 4;

async function start() {
  const load = (address) => fetch(address).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const [tiles, world, symbols] = await Promise.all(['tiles/manifest.json', 'api/markers', 'icons/index.json'].map(load));
  data.tiles = tiles;
  data.symbols = symbols?.icons || {};
  data.dungeons = world?.dungeons || {};
  data.apart = world?.apart || [];
  data.markers = (world?.markers || []).filter((m) => m.px != null && m.cat in CATS);
  for (const m of data.markers) data.byId.set(m.id, m);
  loadView();
  startMap({ open: openThing, close: closePopup, layerChanged: showProgress });
  buildSidebar();
  whenChanged(() => { showProgress(); showOptions(); refresh(); });
  showProgress();
  loadSaves();
  listen();
  setInterval(showAge, 30000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) loadSaves(); });
}

function listen() {
  const events = new EventSource('api/events');
  events.onopen = () => showLive(true);
  events.onerror = () => showLive(false);       // the browser tries again by itself
  events.addEventListener('trouble', (e) => toast('The new save could not be read', JSON.parse(e.data).message));
  events.addEventListener('state', (e) => apply(JSON.parse(e.data)));
  events.addEventListener('checked', (e) => {
    const { id, on } = JSON.parse(e.data);
    if (on) now.checked[id] = true;
    else delete now.checked[id];
    showProgress();
    refresh();
  });
}

function apply({ save, savedAt, slot, characters, checked, newlyFound = [] }) {
  const character = characters.find((c) => c.slot === slot) || characters[0] || null;
  Object.assign(now, { save, savedAt, characters, checked, character, found: new Set(character?.found) });
  if (data.saves.length && !data.saves.some((s) => s.id === save)) loadSaves();
  showCharacter();
  showSaves();
  showProgress();
  refresh();
  movePlayer();
  for (const { slot: whose, ids } of newlyFound) {
    if (whose !== character?.slot) continue;
    for (const m of ids.slice(0, MOST_NEWS).map((id) => data.byId.get(id))) if (m) toast(m.name, CATS[m.cat].label);
    if (ids.length > MOST_NEWS) toast(`${ids.length - MOST_NEWS} more discovered`);
  }
}

start().catch((problem) => {
  console.error(problem);
  $('foot').textContent = `The page could not start: ${problem.message}`;
});
