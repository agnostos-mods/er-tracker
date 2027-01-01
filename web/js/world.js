/** The map with everything on it: drawing, the player, and what the mouse points at. */
import { arrange, markersOf, stepOf } from './arrange.js';
import { CATS } from './categories.js';
import { $, h, several } from './dom.js';
import { TileMap } from './map.js';
import { counts, data, isFound, isPlace, now, picked, storeView, view, visibleMarkers } from './state.js';
import { drawCave, drawMarker, drawNumber, FONT, GOLD, pictureOf, sizeOf, whenLoaded, write, writeRound } from './symbols.js';

const LABELS_FROM = 0.85;         // scale
const ISLAND = 46;                // screen px around the outermost symbol of a place apart
const SMALLEST = 60;              // screen px, its least radius while it has its full size
// Zoomed out further than this, it shrinks with the map. In times the scale that shows the whole
// map; a phone shows that so small that it needs another one. Both were found by trying, which
// is easy: open the page with ?ring to see the zoom, and with ?ring=2 to use another limit.
const ring = new URLSearchParams(location.search).get('ring');
const PHONE = 600;                // screen px, the shorter side of the map
const ringFrom = () => Number(ring) || (Math.min(map.width, map.height) < PHONE ? 6 : 3);
const BAND = 26;                  // around that, for the name
const NAME = { font: '600 15px', color: '#ecd08a', spacing: 2.5 };
const REMARK = { font: 'italic 13px', color: '#d9c594', spacing: 0.8, below: true };
const HIT = 19;                   // screen px from the middle of a symbol
const JUMP = 400;                 // map px; further than this the player has been carried, not walked
const WALK_TIME = 700;            // ms

export let map = null;
let things = [];                  // what is on the map, lowest first
let arranged = null;              // the step of the scale they are arranged for
let hovered = null;
let open = () => {}, close = () => {}, layerChanged = () => {};

/** opens: { open(thing), close(), layerChanged() } */
export function startMap(opens) {
  ({ open, close, layerChanged } = opens);
  map = new TileMap($('map'), { draw, click, hover, grab: () => follow(false) });
  whenLoaded(() => map.redraw());
  showLayer();
}

/** To be called when markers appear or vanish; map.redraw() is enough for all else. */
export function refresh() {
  arranged = null;
  map.redraw();
}

function showLayer() {
  arranged = null;
  const { tileSize, format, masters } = data.tiles || {}, about = masters?.[view.layer];
  const layer = view.layer;
  const there = new Set(Object.entries(about?.tiles || {}).flatMap(([z, all]) => all.map(([x, y]) => `${z}/${x}/${y}`)));
  map.show({ size: about?.width || 10496, tile: tileSize || 256, finest: about?.nativeZoom ?? 6,
    has: (z, x, y) => there.has(`${z}/${x}/${y}`), url: (z, x, y) => `tiles/${layer}/${z}/${x}/${y}.${format}` });
}

export function switchLayer(layer) {
  if (layer === view.layer || !data.tiles?.masters?.[layer]) return;
  view.layer = layer;
  close();
  showLayer();
  layerChanged();
  storeView();
}

/* ---- drawing ---- */

const RANK = { landmark: -1, region: -1, poi: -1, npc: 0, scarab: 2, elite: 2, grace: 4, invader: 5, boss: 6 };
/** The highest is drawn last, so that nothing covers it. */
const rank = ({ items: [first, second] }) => (second || first.cave ? 3 : RANK[first.mk.cat] ?? 1);

function draw(ctx) {
  const { scale, width, height } = map;
  if (arranged !== stepOf(scale)) {
    things = arrange(visibleMarkers(), scale).sort((a, b) => rank(a) - rank(b));
    arranged = stepOf(scale);
  }
  drawApart(ctx);
  const labels = [];
  for (const thing of things) {
    const [x, y] = map.toScreen(thing.px, thing.py), [{ mk, cave }] = thing.items;
    if (x < -40 || y < -40 || x > width + 40 || y > height + 40) continue;
    if (thing.items.length > 1) { drawNumber(ctx, thing, x, y); continue; }
    if (cave) drawCave(ctx, cave, x, y);
    else drawMarker(ctx, mk, x, y, scale, hovered === mk.id);
    if (cave) labels.push({ text: cave.d.name, x, y: y + 20 });
    else if (mk.cat === 'boss' || mk.cat === 'grace') {
      labels.push({ text: mk.name, x, y: y + (pictureOf(mk) ? sizeOf(mk, scale) * 0.55 : 9) + 6, found: isFound(mk) });
    }
  }
  if (view.showLabels && scale > LABELS_FROM) drawLabels(ctx, labels.reverse());
  drawRevealed(ctx);
  drawPlayer(ctx);
}

/** The most important first; one that would run into another is left out until there is room. */
function drawLabels(ctx, labels) {
  const taken = [];
  ctx.save();
  ctx.font = `11px ${FONT}`;
  for (const { text, x, y, found } of labels) {
    const half = ctx.measureText(text).width / 2;
    if (taken.some((o) => Math.abs(o.y - y) < 12 && Math.abs(o.x - x) < o.half + half)) continue;
    taken.push({ x, y, half });
    write(ctx, text, x, y, { font: '11px', color: found ? '#a0c8a5' : '#e6dfcd', edge: 3 });
  }
  ctx.restore();
}

/**
 * An island in the sea for a place that the world map does not show, so that its symbols do not
 * float there: a dark disc, and around it a band with the name, like the edge of a coin.
 */
function drawApart(ctx) {
  const scale = Math.max(map.scale, map.whole * ringFrom()), shrunk = map.scale / scale;
  for (const { name, master, px, py, r } of data.apart) {
    const disc = Math.max(r * scale + ISLAND, SMALLEST), middle = disc + BAND / 2;
    if (master !== view.layer || !things.some((t) => Math.hypot(t.px - px, t.py - py) <= disc / scale)) continue;
    const circle = (radius, width, style) => {
      ctx.beginPath();
      ctx.arc(0, 0, radius, 0, 2 * Math.PI);
      ctx.lineWidth = width;
      ctx.strokeStyle = style;
      ctx.stroke();
    };
    ctx.save();
    ctx.translate(...map.toScreen(px, py));
    ctx.scale(shrunk, shrunk);
    ctx.beginPath();
    ctx.arc(0, 0, disc, 0, 2 * Math.PI);
    ctx.fillStyle = 'rgba(14,12,8,.62)';
    ctx.fill();
    circle(middle, BAND, 'rgba(20,17,11,.93)');
    circle(disc, 1.5, GOLD);
    circle(disc + BAND, 1.5, GOLD);
    writeRound(ctx, name.toUpperCase(), middle, NAME);
    writeRound(ctx, 'not on the world map', middle, REMARK);
    ctx.restore();
  }
  if (ring !== null) {
    write(ctx, `zoom ${(map.scale / map.whole).toFixed(2)}, ring ${ringFrom()}`, map.width / 2, 20, { font: '600 15px', color: '#ecd08a', edge: 5 });
  }
}

/** The chosen map fragment shows the area it uncovers. */
function drawRevealed(ctx) {
  const m = data.byId.get(picked.id);
  if (!m?.rect || m.master !== view.layer) return;
  const [x, y] = map.toScreen(m.rect[0], m.rect[1]), [right, bottom] = map.toScreen(m.rect[2], m.rect[3]);
  ctx.save();
  ctx.strokeStyle = ctx.fillStyle = isFound(m) ? '#6fcf7a' : CATS.fragment.color;
  ctx.globalAlpha = 0.08;
  ctx.fillRect(x, y, right - x, bottom - y);
  ctx.globalAlpha = 0.85;
  ctx.lineWidth = 2;
  ctx.setLineDash([8, 5]);
  ctx.strokeRect(x, y, right - x, bottom - y);
  ctx.restore();
}

/* ---- the player ---- */

let walk = null;                  // { from, to, start }
let following = false;

const playerNow = () => {
  const { from, to, start } = walk, k = Math.min(1, (performance.now() - start) / WALK_TIME);
  return { px: from.px + (to.px - from.px) * k, py: from.py + (to.py - from.py) * k, there: k === 1 };
};

/** After every new state: walk to the new place, or appear there. */
export function movePlayer() {
  const to = now.character?.place;
  if (!to) {
    walk = null;
  } else if (!walk || walk.to.px !== to.px || walk.to.py !== to.py || walk.to.master !== to.master) {
    const at = walk?.to.master === to.master ? playerNow() : to;
    walk = { from: Math.hypot(at.px - to.px, at.py - to.py) < JUMP ? at : to, to, start: performance.now() };
  }
  if (following) goToPlayer();
  map.redraw();
}

function goToPlayer() {
  if (!walk) return;
  switchLayer(walk.to.master);
  map.center(walk.to.px, walk.to.py, Math.max(map.scale, 1.2));
}

/** Keeps the player in the middle until the map is dragged or this is switched off. */
export function follow(on = !following) {
  following = on;
  $('to-player').classList.toggle('active', on);
  $('to-player').title = on ? 'Stop following your character' : 'Follow your character, as of the last save';
  if (on) goToPlayer();
  return !on || !!walk;
}

function drawPlayer(ctx) {
  if (walk?.to.master !== view.layer) return;
  const at = playerNow(), [x, y] = map.toScreen(at.px, at.py);
  ctx.save();
  for (const [r, fill, line] of [[11, 'rgba(143,227,255,.15)', 'rgba(143,227,255,.7)'], [5, '#8fe3ff', '#12181c']]) {
    ctx.beginPath();
    ctx.arc(x, y, r, 0, 2 * Math.PI);
    ctx.fillStyle = fill;
    ctx.fill();
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = line;
    ctx.stroke();
  }
  ctx.restore();
  if (!at.there) map.redraw();
}

/* ---- pointing ---- */

function thingAt(x, y) {
  let best = null, least = HIT;
  for (const thing of things) {
    const [tx, ty] = map.toScreen(thing.px, thing.py), { mk } = thing.items[0];
    const d = Math.hypot(tx - x, ty - y) * (mk && isPlace(mk) ? 0.8 : 1);       // places are larger
    if (d < least) { best = thing; least = d; }
  }
  return best;
}

function click(x, y) {
  const thing = thingAt(x, y);
  if (!thing) close();
  else if (thing.far && thing.items.length > 1) map.glide(thing.px, thing.py, map.scale * 2.5);
  else open(thing);
}

export const progressOf = (markers) => {
  const real = markers.filter(counts);
  return `${real.filter(isFound).length} / ${real.length} found`;
};

function hover(x, y) {
  const thing = x === null ? null : thingAt(x, y), tip = $('tooltip');
  const id = thing?.items.length === 1 ? thing.items[0].mk?.id ?? null : null;
  if (id !== hovered) { hovered = id; map.redraw(); }
  map.canvas.classList.toggle('over', !!thing);
  tip.hidden = !thing;
  if (!thing) return;
  const [{ mk, cave }] = thing.items;
  if (thing.items.length > 1) {
    const names = [...new Set(thing.items.map((i) => (i.cave ? i.cave.d : i.mk).name))], n = markersOf(thing).length;
    tip.replaceChildren(...(thing.far ? [h('div', {}, several(n, 'marker', 'markers')), h('small', {}, 'click to zoom in')]
      : [...names.slice(0, 5).map((name) => h('div', {}, name)), names.length > 5 && h('small', {}, `+${names.length - 5} more`)].filter(Boolean)));
  } else if (cave) {
    tip.replaceChildren(h('div', {}, cave.d.name), h('small', {}, progressOf(cave.items)));
  } else {
    const about = [CATS[mk.cat].label, mk.h != null && `${mk.h} m`, isFound(mk) && 'found'].filter(Boolean).join(' · ');
    tip.replaceChildren(h('div', {}, mk.name), h('small', {}, about));
  }
  const [tx, ty] = map.toScreen(thing.px, thing.py);
  tip.style.left = `${Math.max(tip.offsetWidth / 2 + 4, Math.min(map.width - tip.offsetWidth / 2 - 4, tx))}px`;
  tip.style.top = `${ty < tip.offsetHeight + 28 ? ty + 24 + tip.offsetHeight : ty - 20}px`;
}
