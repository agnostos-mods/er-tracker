/** The pictures of the symbols, and drawing one marker, cave or number. */
import { CATS } from './categories.js';
import { counts, data, isDone, isFound, levelOf, picked, view } from './state.js';
import { markersOf } from './arrange.js';

// Pictures are kept by the browser for a day; raise this when one is redrawn under the same name.
const ICON_REV = 6;
const DONE = '#6fcf7a', INK = '#14110c';
export const GOLD = '#d8b45a';
export const FONT = 'system-ui, "Segoe UI", sans-serif';

export const iconUrl = (file) => `icons/${file.includes('/') ? file : `categories/${file}`}?v=${ICON_REV}`;

const pictures = new Map();       // address -> { image, box } once loaded, null before or when missing
let redraw = () => {};
export const whenLoaded = (callback) => { redraw = callback; };

function picture(address) {
  if (!pictures.has(address)) {
    pictures.set(address, null);
    const image = new Image();
    image.onload = () => { pictures.set(address, { image, box: visibleBox(image) }); redraw(); };
    image.src = address;
  }
  return pictures.get(address);
}

/** The part of a picture that is not transparent margin or faint glow. */
function visibleBox(image) {
  const { naturalWidth: w, naturalHeight: h } = image;
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  ctx.drawImage(image, 0, 0);
  const alpha = ctx.getImageData(0, 0, w, h).data;
  const xs = [], ys = [];
  for (let i = 0; i < w * h; i++) {
    if (alpha[i * 4 + 3] >= 100) { xs.push(i % w); ys.push(Math.floor(i / w)); }
  }
  if (!xs.length) return { x: 0, y: 0, w, h };
  const [left, right] = xs.reduce(([a, b], x) => [Math.min(a, x), Math.max(b, x)], [w, 0]);
  return { x: left, y: ys[0], w: right - left + 1, h: ys.at(-1) - ys[0] + 1 };
}

/** A marker's own symbol or that of its category: a PNG, or the number of one of the game's. */
export function pictureOf(m) {
  const icon = m.icon || CATS[m.cat]?.icon;
  if (!view.showIcons || !icon) return null;
  if (String(icon).endsWith('.png')) return picture(iconUrl(icon));
  const symbol = data.symbols[icon];
  return symbol ? picture(`${symbol.file}?v=${ICON_REV}`) : null;
}

/** Draws a picture with its visible part in the middle -> how high that is on screen */
function drawPicture(ctx, { image, box }, x, y, size) {
  const k = Math.min(size / Math.sqrt(box.w * box.h), 1.45 * size / Math.max(box.w, box.h));
  ctx.drawImage(image, x - (box.x + box.w / 2) * k, y - (box.y + box.h / 2) * k, image.naturalWidth * k, image.naturalHeight * k);
  return box.h * k;
}

/** Draws the current path over a dark edge, so that it shows on any ground. */
function outline(ctx, color, width) {
  ctx.lineCap = ctx.lineJoin = 'round';
  for (const [style, w] of [['rgba(10,9,6,.8)', width + 2], [color, width]]) {
    ctx.strokeStyle = style;
    ctx.lineWidth = w;
    ctx.stroke();
  }
}

function circle(ctx, x, y, r) {
  ctx.beginPath();
  ctx.arc(x, y, r, 0, 2 * Math.PI);
}

function tick(ctx, x, y, size) {
  ctx.beginPath();
  ctx.moveTo(x - size, y);
  ctx.lineTo(x - size / 4, y + size * 0.8);
  ctx.lineTo(x + size, y - size * 0.8);
  outline(ctx, DONE, 2);
}

export function write(ctx, text, x, y, { font, color, edge = 0 }) {
  ctx.font = `${font} ${FONT}`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  if (edge) {
    ctx.lineJoin = 'round';
    ctx.lineWidth = edge;
    ctx.strokeStyle = 'rgba(10,9,6,.92)';
    ctx.strokeText(text, x, y);
  }
  ctx.fillStyle = color;
  ctx.fillText(text, x, y);
}

const CARVED = 'Georgia, "Noto Serif", "Times New Roman", serif';

/** Writes along a circle around 0, 0: over the top, or `below`, along the bottom and still upright. */
export function writeRound(ctx, text, radius, { font, color, spacing, below = false }) {
  const turn = below ? -1 : 1, letters = [...text];
  ctx.font = `${font} ${CARVED}`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillStyle = color;
  const widths = letters.map((letter) => ctx.measureText(letter).width + spacing);
  let at = -widths.reduce((sum, width) => sum + width, 0) / 2;
  letters.forEach((letter, i) => {
    ctx.save();
    ctx.rotate(turn * (at + widths[i] / 2) / radius);
    ctx.fillText(letter, 0, -turn * radius);
    ctx.restore();
    at += widths[i];
  });
}

export const sizeOf = (m, scale) => CATS[m.cat].size * (scale > 1.6 ? 1.3 : 1);

export function drawMarker(ctx, m, x, y, scale, hovered) {
  const about = CATS[m.cat], found = isFound(m), chosen = picked.id === m.id;
  const larger = hovered || chosen ? 1.25 : 1, pic = pictureOf(m);
  let radius;
  ctx.save();
  if (pic) {
    // The same size at any zoom, as on the game's own map. Found ones fade, below their tick.
    const size = sizeOf(m, scale) * larger;
    ctx.save();
    ctx.globalAlpha = found ? 0.4 : 1;
    ctx.translate(x, y);
    ctx.rotate((m.angle || 0) * Math.PI / 180);         // the light of a grace, for one, has a direction
    const height = Math.max(size, drawPicture(ctx, pic, 0, 0, size));
    ctx.restore();
    // In the corner, like a count in the game's menus.
    if (levelOf(m)) write(ctx, levelOf(m), x + size * 0.44, y + size * 0.42, { font: '700 12px', color: found ? '#a9b8a8' : '#fff', edge: 3.5 });
    if (found) tick(ctx, x, y, height * 0.17);
    radius = height * 0.62;
  } else {
    radius = about.dot * larger * (scale > 1.6 ? 1.25 : 1);
    circle(ctx, x, y, radius);
    ctx.fillStyle = found ? INK : about.color;
    ctx.fill();
    outline(ctx, found ? DONE : INK, 1.5);
    if (found) tick(ctx, x, y, radius * 0.5);
    radius += 5;
  }
  if (chosen) {
    circle(ctx, x, y, radius);
    outline(ctx, about.color, 2);
  }
  ctx.restore();
}

/** The number that stands for several symbols; green once all of them are done. */
export function drawNumber(ctx, thing, x, y) {
  const all = markersOf(thing), done = all.every(isDone);
  const n = thing.far ? all.length : thing.items.length;
  ctx.save();
  circle(ctx, x, y, Math.min(16, 7 + 2.1 * Math.log2(n)));
  ctx.fillStyle = 'rgba(16,14,10,.86)';
  ctx.fill();
  ctx.lineWidth = 1.5;
  ctx.strokeStyle = picked.id && all.some((m) => m.id === picked.id) ? '#fff' : done ? DONE : GOLD;
  ctx.stroke();
  write(ctx, n, x, y, { font: '600 10px', color: done ? '#bfe6c4' : '#e6dfcd' });
  ctx.restore();
}

/** A cave entrance: its symbol, and how much is left inside. */
export function drawCave(ctx, cave, x, y) {
  const left = cave.items.filter((m) => counts(m) && !isFound(m)).length, chosen = picked.cave === cave.key;
  const pic = cave.d.icon && pictureOf({ icon: cave.d.icon });
  ctx.save();
  if (pic) {
    drawPicture(ctx, pic, x, y, CATS.poi.size * (chosen ? 1.15 : 1));
  } else {                        // an arch
    ctx.beginPath();
    ctx.moveTo(x - 9, y + 9);
    ctx.arc(x, y - 1, 9, Math.PI, 0);
    ctx.lineTo(x + 9, y + 9);
    ctx.closePath();
    ctx.fillStyle = INK;
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = chosen ? '#fff' : GOLD;
    ctx.stroke();
  }
  const text = left || '✓', width = 9 + 6 * String(text).length;
  ctx.beginPath();
  ctx.roundRect(x + 5, y - 18, width, 15, 7.5);
  ctx.fillStyle = left ? GOLD : DONE;
  ctx.fill();
  write(ctx, text, x + 5 + width / 2, y - 10, { font: '700 10px', color: INK });
  ctx.restore();
}
