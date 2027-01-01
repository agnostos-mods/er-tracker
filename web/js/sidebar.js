/** Everything beside the map. */
import { CATS, KEYS, LAYERS } from './categories.js';
import { $, h, toast } from './dom.js';
import { counts, data, isFound, levelOf, now, storeView, view } from './state.js';
import { closePopup, goTo, groupCaves } from './popup.js';
import { iconUrl } from './symbols.js';
import { follow, map, refresh, switchLayer } from './world.js';

const MOST_HITS = 40;
const STATS = { VIG: 'vigor', MND: 'mind', END: 'endurance', STR: 'strength', DEX: 'dexterity', INT: 'intelligence', FTH: 'faith', ARC: 'arcane' };
/** Checkbox in the page -> what it switches in `view`. */
const OPTIONS = { 'hide-found': 'hideFound', 'keep-graces': 'keepGraces', 'show-labels': 'showLabels', 'show-icons': 'showIcons' };

export function buildSidebar() {
  buildPanels();
  buildCategories();
  buildLayers();
  buildOptions();
  buildSearch();
  buildButtons();
  $('save-file').onchange = (e) => pickSave(e.target.value, null);
  $('save-character').onchange = (e) => pickSave(now.save, Number(e.target.value));
}

function buildPanels() {
  for (const panel of document.querySelectorAll('details[id]')) {
    const name = panel.id.replace('panel-', '');
    panel.open = !view.closedPanels.includes(name);
    panel.addEventListener('toggle', () => {
      view.closedPanels = view.closedPanels.filter((other) => other !== name).concat(panel.open ? [] : name);
      storeView();
    });
  }
  const slide = (hidden) => { document.body.classList.toggle('wide', hidden); view.sidebarHidden = hidden; };
  slide(view.sidebarHidden);
  $('hide-sidebar').onclick = () => { slide(true); storeView(); };
  $('show-sidebar').onclick = () => { slide(false); storeView(); };
}

/* ---- categories and layers ---- */

const rows = new Map();           // category -> { row, count, bar, levels }

function buildCategories() {
  for (const key of KEYS) {
    const { label, color, icon, levels } = CATS[key], count = h('span.count'), bar = h('i');
    const row = h('button.category', { type: 'button', onclick: () => { flip(view.on, key); applySwitches(); } },
      icon ? h('img', { src: iconUrl(icon), alt: '' }) : h('span.dot', { style: { background: color } }),
      h('span.name', {}, label, h('span.bar', {}, bar)), count);
    rows.set(key, { row, count, bar, levels: levels ? levelSwitches(key) : [] });
    $('category-list').append(row, ...(levels ? [h('.levels', {}, rows.get(key).levels)] : []));
  }
  $('all-categories').onclick = () => {
    view.on = new Set(view.on.size ? [] : KEYS);
    applySwitches();
  };
  showSwitches();
}

/** One small switch per upgrade level there is. */
function levelSwitches(key) {
  const levels = [...new Set(data.markers.filter((m) => m.cat === key).map(levelOf))].filter(Boolean);
  const order = (level) => (level === 'A' ? Infinity : Number(level));
  return levels.sort((a, b) => order(a) - order(b)).map((level) => h('button', { type: 'button', data: { level },
    onclick: () => { flip(view.levelsOff, `${key}:${level}`); applySwitches(); } }, level));
}

function flip(set, value) {
  if (!set.delete(value)) set.add(value);
}

function showSwitches() {
  const press = (button, on) => button.setAttribute('aria-pressed', on);
  for (const [key, { row, levels }] of rows) {
    press(row, view.on.has(key));
    for (const button of levels) press(button, !view.levelsOff.has(`${key}:${button.dataset.level}`));
  }
  $('all-categories').textContent = view.on.size ? 'none' : 'all';
}

function applySwitches() {
  showSwitches();
  storeView();
  refresh();
}

function buildLayers() {
  for (const [layer, name] of Object.entries(LAYERS)) {
    $('layers').append(h('button', { type: 'button', data: { layer }, disabled: !data.tiles?.masters?.[layer], onclick: () => switchLayer(layer) }, name));
  }
}

/** The numbers beside the categories, for the layer on screen. */
export function showProgress() {
  for (const button of $('layers').children) button.setAttribute('aria-pressed', button.dataset.layer === view.layer);
  const here = new Map(KEYS.map((key) => [key, []]));
  // A second place of the same pickup is not a second thing to find.
  for (const m of data.markers) if (m.master === view.layer && !m.dup) here.get(m.cat)?.push(m);
  const sum = { found: 0, all: 0 };
  for (const [key, { row, count, bar, levels }] of rows) {
    const markers = here.get(key), real = markers.filter(counts), found = real.filter(isFound).length;
    sum.found += found;
    sum.all += real.length;
    row.hidden = !markers.length;
    count.textContent = real.length ? `${found}/${real.length}` : markers.length;
    bar.style.width = `${real.length && 100 * found / real.length}%`;
    for (const button of levels) {
      const { level } = button.dataset, own = real.filter((m) => levelOf(m) === level);
      button.title = `${level === 'A' ? 'Ancient Dragon' : `Level ${level}`}: ${own.filter(isFound).length} / ${own.length}`;
    }
  }
  $('progress-text').textContent = `${sum.found} / ${sum.all}`;
  $('progress-bar').style.width = `${sum.all && 100 * sum.found / sum.all}%`;
}

/* ---- options and buttons ---- */

function buildOptions() {
  for (const [id, name] of Object.entries(OPTIONS)) {
    $(id).checked = view[name];
    $(id).onchange = (e) => { view[name] = e.target.checked; showOptions(); storeView(); refresh(); };
  }
  $('group-caves').onchange = (e) => groupCaves(e.target.checked);
  $('caves').onclick = () => groupCaves(!view.groupCaves);
  showOptions();
}

export function showOptions() {
  $('keep-graces').disabled = !view.hideFound;
  $('group-caves').checked = view.groupCaves;
  $('caves').classList.toggle('active', !view.groupCaves);
  $('caves').title = view.groupCaves ? 'Show exact positions inside caves' : 'Group caves at their entrance';
}

function buildButtons() {
  $('zoom-in').onclick = () => map.zoom(1.6);
  $('zoom-out').onclick = () => map.zoom(1 / 1.6);
  $('whole-map').onclick = () => map.fit();
  $('to-player').onclick = () => {
    if (!follow()) toast('No position in this save', 'The map goes there as soon as there is one.');
  };
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { closePopup(); showHits([]); }
    if (e.key === '/' && !e.target.closest('input, select')) { e.preventDefault(); $('search').focus(); }
  });
}

/* ---- search ---- */

function buildSearch() {
  const field = $('search');
  field.oninput = () => {
    const wanted = field.value.trim().toLowerCase();
    showHits(wanted.length > 1 ? find(wanted) : [], wanted.length > 1);
  };
  document.addEventListener('pointerdown', (e) => { if (!e.target.closest('#panel-search')) showHits([]); });
  field.onfocus = field.oninput;
}

/** By own name first, then by what comes with it for certain, then by what may drop. */
function find(wanted) {
  const fits = (thing) => thing.name.toLowerCase().includes(wanted);
  const hits = [[], [], []];
  for (const m of data.markers) {
    const sure = [...(m.also || []), ...(m.reward || [])].find(fits), maybe = m.loot?.find(fits);
    if (fits(m)) hits[0].push({ m });
    else if (sure) hits[1].push({ m, via: sure.name });
    else if (maybe) hits[2].push({ m, via: maybe.name });
  }
  return hits.flat().slice(0, MOST_HITS);
}

function showHits(hits, asked = false) {
  $('hits').hidden = !asked;
  $('hits').replaceChildren(...hits.map(({ m, via }) => h('button', { type: 'button', onclick: () => { $('search').value = ''; showHits([]); goTo(m); } },
    h('span.dot', { style: { background: CATS[m.cat].color } }), h('span.name', {}, m.name, via && h('small', {}, ` ${via}`)),
    h('small', {}, isFound(m) && '✓ ', LAYERS[m.master]))));
  if (asked && !hits.length) $('hits').append(h('p', {}, 'Nothing found'));
}

/* ---- the character ---- */

export function showLive(on) {
  $('live').classList.toggle('on', on);
  $('live').textContent = on ? 'connected' : 'offline';
}

export function showCharacter() {
  const c = now.character;
  $('name').textContent = c ? c.name || '—' : 'No character';
  const minutes = c && Math.floor(c.secondsPlayed / 60);
  $('about').textContent = c ? [`Level ${c.level}`, `${Math.floor(minutes / 60)}h ${String(minutes % 60).padStart(2, '0')}m`,
    c.deaths !== null && `${c.deaths} ${c.deaths === 1 ? 'death' : 'deaths'}`].filter(Boolean).join(' · ') : '';
  $('stats').replaceChildren(...(c?.stats ? Object.entries(STATS).map(([short, name]) => h('div', { title: name }, h('b', {}, c.stats[name]), short)) : []));
  $('foot').textContent = !data.markers.length || !data.tiles ? 'No map data for this version yet: choose "Update map data" in the tray menu'
    : `${data.markers.length} markers`;
  showAge();
}

/** The map is only ever as fresh as the last save, so say how old that is. */
export function showAge() {
  const c = now.character, minutes = Math.max(0, Math.floor((Date.now() - now.savedAt) / 60000));
  const time = new Date(now.savedAt).toLocaleString();
  const age = minutes < 1 ? 'just now' : minutes < 60 ? `${minutes} min ago` : time;
  $('place').replaceChildren(...[
    c?.error && h('.error', {}, `This character could not be read: ${c.error}`),
    c?.place && h('div', { title: 'To compare with the heights of markers' }, 'Height ', h('b', {}, c.place.h), ' m'),
    now.savedAt && h('div', { title: time }, `saved ${age}`)].filter(Boolean));
}

/* ---- which save ---- */

export function showSaves() {
  const { saves } = data, twice = (name) => saves.filter((s) => s.name === name).length > 1;
  const fill = (select, options, chosen) => {
    const wanted = options.map(([value, text]) => h('option', { value }, text));
    // Replaced only when different, or an open list would close with every autosave.
    if (wanted.map((o) => o.outerHTML).join() !== [...select.options].map((o) => o.outerHTML).join()) select.replaceChildren(...wanted);
    select.value = chosen ?? '';
  };
  fill($('save-file'), saves.map((s) => [s.id, twice(s.name) ? `${s.name} · Account ${s.account}` : s.name]), now.save);
  fill($('save-character'), now.characters.map((c) => [c.slot, `${c.name} · Level ${c.level}`]), now.character?.slot);
  $('save-file').disabled = saves.length < 2;
  $('save-character').disabled = !now.characters.length;
}

export async function loadSaves() {
  const answer = await fetch('api/saves').then((r) => r.json()).catch(() => null);
  if (!answer) return;
  data.saves = answer.saves;
  showSaves();
}

/** Another save, another character, or both. The new state then comes by itself. */
async function pickSave(id, slot) {
  $('save-file').disabled = $('save-character').disabled = true;
  const answer = await fetch('api/saves', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ id, slot }) }).catch(() => null);
  if (!answer?.ok) {
    const why = await answer?.json().catch(() => null);
    toast('This save could not be opened', why?.error);
  }
  showSaves();
}
