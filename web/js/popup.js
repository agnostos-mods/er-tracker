/** The window about a marker, a cave, or several markers in one spot. */
import { CATS, LAYERS } from './categories.js';
import { $, h, several, toast } from './dom.js';
import { caveOf, counts, data, isFound, now, picked, spotOf, storeView, view, visibleMarkers } from './state.js';
import { map, progressOf, switchLayer } from './world.js';

const EDGE = 8;                   // px kept clear around the window
const narrow = matchMedia('(max-width: 700px)');
const WIKI = 'https://eldenring.wiki.fextralife.com/';
const DIRECTIONS = { N: 'north', NE: 'north-east', E: 'east', SE: 'south-east', S: 'south', SW: 'south-west', W: 'west', NW: 'north-west' };

let changed = () => {};           // called when a check mark or the cave switch changes
export const whenChanged = (callback) => { changed = callback; };

export function closePopup() {
  picked.id = picked.cave = null;
  $('popup').hidden = true;
  map.redraw();
}

/** Opens what was clicked. */
export function openThing(thing) {
  const [{ mk, cave }] = thing.items;
  if (thing.items.length > 1) showSeveral(thing);
  else if (cave) showCave(cave.key);
  else showMarker(mk);
}

function show(at, { id = null, cave = null }, ...content) {
  picked.id = id;
  picked.cave = cave;
  const box = $('popup');
  box.replaceChildren(h('button.close', { title: 'Close', ariaLabel: 'Close', onclick: closePopup }, '×'), ...content.flat().filter(Boolean));
  box.hidden = false;
  box.scrollTop = 0;
  place(at);
  map.redraw();
}

function place(at) {
  const box = $('popup');
  const [x, y] = map.toScreen(at.px, at.py);
  if (narrow.matches) {           // a sheet along the bottom: move the marker into what is left
    if (y > box.offsetTop - 30) map.center(map.x, map.y + (y - box.offsetTop / 2) / map.scale, map.scale);
  } else {
    const w = box.offsetWidth, tall = box.offsetHeight, gap = 20;
    let left = x - w / 2, top = y - tall - gap;
    if (top < EDGE) top = y + gap;
    if (top + tall > map.height - EDGE) {               // neither above nor below: beside it
      top = y - tall / 2;
      left = x + gap + w < map.width - 60 ? x + gap : x - gap - w;
    }
    box.style.left = `${Math.max(EDGE, Math.min(left, map.width - w - EDGE))}px`;
    box.style.top = `${Math.max(EDGE, Math.min(top, map.height - tall - EDGE))}px`;
  }
}

/** Goes to a marker, on another layer if need be, and opens it. */
export function goTo(m) {
  switchLayer(m.master);
  const at = spotOf(m);
  map.center(at.px, at.py, Math.max(map.scale, 1.2));
  showMarker(m);
}

/* ---- lists ---- */

const times = (n) => (n > 1 ? ` ×${n}` : '');
const entry = (m) => h('button.go', { onclick: () => goTo(m) },
  h(isFound(m) ? 'span.done' : 'span', {}, `${isFound(m) ? '✓ ' : ''}${m.name}${times(m.n)}`), ' ', h('small', {}, CATS[m.cat].label));

function showSeveral(thing) {
  show(thing, {},
    h('h2', {}, several(thing.items.length, 'marker', 'markers')),
    h('.list', {}, thing.items.map(({ mk, cave }) => (mk ? entry(mk)
      : h('button.go', { onclick: () => showCave(cave.key) }, cave.d.name, ' ', h('small', {}, progressOf(cave.items)))))),
    h('button.main', { onclick: () => { closePopup(); map.glide(thing.px, thing.py, map.scale * 2); } }, 'Zoom in'));
}

/** What is inside a cave, what is left to find first. */
function showCave(key) {
  const entrance = data.dungeons[key], inside = visibleMarkers().filter((m) => m.dungeon === key);
  inside.sort((a, b) => isFound(a) - isFound(b) || CATS[a.cat].label.localeCompare(CATS[b.cat].label));
  const showExact = () => {
    const at = inside.find((m) => m.cat === 'grace') || inside[0];
    groupCaves(false);
    if (at) map.center(at.px, at.py, Math.max(map.scale, 1.6));
  };
  show(entrance, { cave: key }, h('h2', {}, entrance.name), h('p.about', {}, progressOf(inside)),
    h('.list', {}, inside.map(entry)), h('button.main', { onclick: showExact }, 'Show exact positions inside caves'));
}

export function groupCaves(on) {
  view.groupCaves = on;
  storeView();
  closePopup();
  toast(on ? 'Caves grouped at their entrance' : 'Exact positions inside caves');
  changed();
}

/* ---- one marker ---- */

const part = (title, ...lines) => {
  const shown = lines.flat().filter(Boolean);
  return shown.length > 0 && h('section', {}, h('h3', {}, title), shown.map((line) => h('div', {}, line)));
};

export function showMarker(m) {
  const cave = caveOf(m), bySave = now.found.has(m.id), found = isFound(m);
  show(spotOf(m), { id: m.id },
    h('h2', {}, m.name),
    h('p.about', {}, CATS[m.cat].label, m.n > 1 && ` · ×${m.n}`),
    (counts(m) || found) && h(found ? 'p.done' : 'p', {}, status(m, found, bySave)),
    description(m),
    part('Also here', (m.also || []).map((item) => item.name + times(item.n))),
    part(m.drop ? 'Drops' : 'Reward', (m.reward || []).map(withChance)),
    part('Possible loot', (m.loot || []).map(withChance)),
    part('Story now', story(m)),
    part('Where', where(m)),
    elsewhere(m),
    wikiPages(m).map(wikiLink),
    !bySave && m.cat !== 'npc' && h('button.main', { onclick: () => check(m, !found) }, found ? 'Remove the check mark' : 'Mark as found'),
    // For reporting a marker that is in the wrong place.
    h('p.tech', {}, [m.id, m.map, m.h != null && `${m.h} m`].filter(Boolean).join(' · ')),
    cave && h('button.main', { onclick: () => showCave(m.dungeon) }, `← All in ${cave.name}`));
}

function status(m, found, bySave) {
  if (m.cat === 'boss' || m.cat === 'invader' || m.drop) {
    return !found ? 'Not defeated yet' : bySave ? '✓ Defeated, says your save' : '✓ Checked off by you';
  }
  return !found ? 'Not found yet' : bySave ? '✓ Found, says your save' : '✓ Checked off by you';
}

let texts = null;                 // descriptions of items, fetched when the first is needed
function description(m) {
  if (!m.text) return null;
  texts ??= fetch('api/texts').then((r) => r.json()).catch(() => { texts = null; return {}; });
  const box = h('.description');
  texts.then((all) => {
    const { info, caption } = all[m.text] || {};
    box.replaceChildren(...[info && h('p', {}, info), caption && h('blockquote', {}, caption)].filter(Boolean));
    if (box.isConnected) place(spotOf(m));              // it is taller now
  });
  return box;
}

const withChance = ({ name, n, p }) => h('span', {}, name + times(n),
  p && h('small', {}, p < 0.01 ? ' <1 %' : ` ${Math.round(p * 100)} %`));

function story(m) {
  const at = m.who && now.character?.npcs?.[m.who];
  return at && (at.dead ? 'Dead in this save' : at.text);
}

/** From the nearest grace. The height matters most: the map is flat, the world is not. */
function where(m) {
  const { near } = m, grace = near && data.byId.get(near.id), lines = [];
  if (grace) {
    const name = h('b', {}, grace.name, isFound(grace) && ' ✓');
    lines.push(h('span', {}, near.inside ? 'Inside ' : near.d < 5 ? 'At ' : `${near.d} m ${DIRECTIONS[near.dir]} of `, name));
    if (Math.abs(near.dh) >= 5) lines.push(`${Math.abs(near.dh)} m ${near.dh > 0 ? 'higher' : 'lower'} than the grace`);
  }
  return [...lines, m.drop && 'Does not come back once beaten.',
    m.gate && 'The arena itself is not on the map. This is where you enter it.',
    m.centre && 'This is the centre of the area it reveals. The pickup itself is elsewhere in that area.'];
}

/**
 * The other places something can be. A character has one for every stop of their story, and the
 * save does not say plainly which one is current, so all are shown and none is preferred.
 */
function elsewhere(m) {
  const others = (m.others || []).map((id) => data.byId.get(id)).filter(Boolean);
  const nearby = (o) => data.byId.get(o.near?.id)?.name || o.map || '';
  const list = [
    ...others.map((o) => h('button.go', { onclick: () => goTo(o) }, nearby(o), o.master !== m.master && h('small', {}, ` ${LAYERS[o.master]}`))),
    ...(m.elsewhere || []).map((place) => h('div.away', {}, place, h('small', {}, ' not on the map')))];
  return list.length > 0 && part(m.who ? 'Also appears near' : 'Other possible places', h('p.hint', {}, m.who
    ? 'Characters move as their story goes on. Which place applies depends on your progress.'
    : 'It is one pickup. Taking it ticks off all of its places.'), list);
}

function wikiPages(m) {
  if (m.cat === 'grace') return ['Sites of Grace'];
  if (m.cat === 'scarab') return ['Teardrop Scarab'];
  if (m.cat === 'landmark' || m.centre || m.name === 'Strong enemy' || m.name.startsWith('Boss arena')) return [];
  return m.cat === 'boss' ? m.name.split(' / ') : [m.name];
}

/** A plain link by English name. Nothing is fetched, and the wiki does not learn where it came from. */
function wikiLink(page) {
  const address = page.replace(/\[(.+?)\]/g, '($1)').trim().replace(/\s+/g, '_');       // Smithing_Stone_(1)
  return h('a.wiki', { href: WIKI + encodeURIComponent(address).replaceAll('%3A', ':'), target: '_blank', rel: 'noopener noreferrer',
    title: 'Opens eldenring.wiki.fextralife.com in a new tab' }, `Wiki: ${page} ↗`);
}

async function check(m, on) {
  if (on) now.checked[m.id] = true;
  else delete now.checked[m.id];
  changed();
  showMarker(m);
  const answer = await fetch('api/check', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ id: m.id, on }) }).catch(() => null);
  if (!answer?.ok) toast('The check mark could not be stored', 'Is the tracker still running?');
}
