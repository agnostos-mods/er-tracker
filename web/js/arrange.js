/**
 * Decides which symbols share one spot. Everything here works in map pixels, at a zoom
 * rounded to steps, so moving the map never regroups anything.
 *
 * A thing on the map: { px, py, items: [...] }, each item being { mk: marker } or
 * { cave: { key, d: entrance, items: markers } }.
 */
import { caveOf, isKeptGrace, isPlace } from './state.js';

const STEPS = 4;                  // per doubling of the scale
const OVERLAP = 17;               // screen px between symbols that would cover each other
const FAR = 0.28;                 // below this scale the map is an overview
const FAR_OVERLAP = 34;

/** Map px per screen px. */
const unitAt = (scale) => 2 ** (-Math.floor(Math.log2(scale) * STEPS) / STEPS);

/** Finds what is near a point without looking at everything. */
class Grid {
  constructor(cell) { this.cell = cell; this.cells = new Map(); }

  key(x, y) { return `${Math.floor(x / this.cell)}:${Math.floor(y / this.cell)}`; }

  add(thing) {
    const key = this.key(thing.px, thing.py);
    if (this.cells.has(key)) this.cells.get(key).push(thing);
    else this.cells.set(key, [thing]);
  }

  /** All within one cell's size, and some a little further away. */
  around(x, y) {
    const found = [], { cell } = this;
    for (let dx = -cell; dx <= cell; dx += cell) {
      for (let dy = -cell; dy <= cell; dy += cell) {
        const here = this.cells.get(this.key(x + dx, y + dy));
        if (here) found.push(...here);
      }
    }
    return found;
  }
}

/** The same for all scales with the same result, so that it need not be worked out again. */
export const stepOf = (scale) => `${scale < FAR}:${unitAt(scale)}`;

export function arrange(markers, scale) {
  const unit = unitAt(scale), far = scale < FAR;
  const { open, caves } = splitCaves(markers);
  if (far) return stack(open, caves, FAR_OVERLAP * unit).map((thing) => ({ ...thing, far }));
  const things = stack(open.filter((m) => !isPlace(m)), caves, OVERLAP * unit);
  return [...things, ...settle(open.filter(isPlace), things, unit)];
}

function splitCaves(markers) {
  const caves = new Map(), open = [];
  for (const m of markers) {
    const d = caveOf(m);
    if (!d) open.push(m);
    else if (caves.has(m.dungeon)) caves.get(m.dungeon).items.push(m);
    else caves.set(m.dungeon, { key: m.dungeon, d, items: [m] });
  }
  // A finished cave would be hidden but for its grace: show that, not the cave.
  for (const cave of caves.values()) {
    if (!cave.items.every(isKeptGrace)) continue;
    caves.delete(cave.key);
    open.push(...(cave.items.length === 1 ? [{ ...cave.items[0], px: cave.d.px, py: cave.d.py }] : cave.items));
  }
  // The cave takes the place of the entrance symbol it would otherwise cover.
  const doors = new Set([...caves.values()].map((cave) => cave.d.poi));
  return { open: open.filter((m) => !doors.has(m.id)), caves: [...caves.values()] };
}

/** Symbols closer than `reach` share one number, exactly where the first of them is. */
function stack(open, caves, reach) {
  const grid = new Grid(reach), things = [];
  const put = ({ px, py }, item) => {
    for (const thing of grid.around(px, py)) {
      if (Math.hypot(thing.px - px, thing.py - py) < reach) { thing.items.push(item); return; }
    }
    const thing = { px, py, items: [item] };
    things.push(thing);
    grid.add(thing);
  };
  for (const cave of caves) put(cave.d, { cave });
  for (const mk of open) put(mk, { mk });
  return things;
}

// Where the symbol of a place may go, in screen px from its own spot: nearest first.
const PLACE_SPOTS = [[0, 0], [0, -34], [34, -16], [-34, -16], [34, 18], [-34, 18], [0, 36],
  [30, -46], [-30, -46], [58, 0], [-58, 0], [0, -64], [50, 44], [-50, 44], [0, 66]];
const PLACE_CLEAR = 29;           // to an object
const PLACE_APART = 36;           // to another place

/**
 * A place stands for a whole area, so its symbol makes room for a merchant or an item in the
 * middle of it instead of sharing a number with them.
 */
function settle(places, things, unit) {
  const grid = new Grid(70 * unit), out = [];
  for (const { px, py } of things) grid.add({ px, py, clear: PLACE_CLEAR * unit });
  /** Distance to the closest neighbour beyond what it needs; negative means too close. */
  const room = (x, y) => {
    let least = Infinity;
    for (const o of grid.around(x, y)) least = Math.min(least, Math.hypot(o.px - x, o.py - y) - o.clear);
    return least;
  };
  for (const mk of places) {
    let best, most = -Infinity;
    for (const [dx, dy] of PLACE_SPOTS) {
      const px = mk.px + dx * unit, py = mk.py + dy * unit, free = room(px, py);
      if (free > most) { best = { px, py }; most = free; }
      if (free >= 0) break;
    }
    grid.add({ ...best, clear: PLACE_APART * unit });
    out.push({ ...best, items: [{ mk }] });
  }
  return out;
}

/** The markers behind a thing, those inside its caves included. */
export const markersOf = (thing) => thing.items.flatMap((item) => (item.cave ? item.cave.items : [item.mk]));
