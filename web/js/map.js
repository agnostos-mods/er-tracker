/**
 * A picture too large for one image, cut into tiles, to move and zoom on a canvas.
 *
 * Tiles come in levels. The finest has the full size, each one above it half of that. All
 * positions given and taken here are pixels of the full picture; `scale` is how large one of
 * them is on screen.
 */
const CLOSEST = 24;               // far past the artwork, to part symbols that are close together
const KEPT_TILES = 800;
const CLICK_SLACK = 5;            // px a finger or the mouse may move and still click

const between = (low, value, high) => Math.min(high, Math.max(low, value));

export class TileMap {
  /** on: { draw(ctx), click(x, y), hover(x, y) or hover(null), grab() } */
  constructor(canvas, on) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d', { alpha: false });
    this.on = on;
    this.size = 1;
    this.x = this.y = 0;          // the point in the middle of the screen
    this.scale = 1;
    this.images = new Map();      // address -> image, the one used last at the end
    this.measure();
    // Its own size counts, not that of the window: the sidebar comes and goes.
    new ResizeObserver(() => this.measure()).observe(canvas);
    this.listen();
  }

  /** source: { size, tile, finest, has(level, x, y), url(level, x, y) } */
  show(source) {
    this.source = source;
    this.size = source.size;
    this.fit();
  }

  measure() {
    const { width, height } = this.canvas.getBoundingClientRect();
    this.width = width;
    this.height = height;
    this.dots = Math.min(devicePixelRatio || 1, 2);
    this.canvas.width = Math.max(1, Math.round(width * this.dots));
    this.canvas.height = Math.max(1, Math.round(height * this.dots));
    this.redraw();
  }

  get whole() { return Math.min(this.width, this.height) / this.size; }

  toScreen(x, y) {
    return [this.width / 2 + (x - this.x) * this.scale, this.height / 2 + (y - this.y) * this.scale];
  }

  toMap(x, y) {
    return [this.x + (x - this.width / 2) / this.scale, this.y + (y - this.height / 2) / this.scale];
  }

  /* ---- moving ---- */

  look(x, y, scale = this.scale) {
    this.scale = between(this.whole * 0.85, scale, CLOSEST);
    this.x = between(0, x, this.size);
    this.y = between(0, y, this.size);
    this.redraw();
  }

  /** Moves there at once. */
  center(x, y, scale) {
    this.flight = null;
    this.look(x, y, scale);
  }

  fit() { this.center(this.size / 2, this.size / 2, this.whole * 0.98); }

  /** What is at this point of the screen stays there. */
  zoom(factor, sx = this.width / 2, sy = this.height / 2) {
    const [x, y] = this.toMap(sx, sy);
    const scale = between(this.whole * 0.85, this.scale * factor, CLOSEST), k = this.scale / scale;
    this.center(x + (this.x - x) * k, y + (this.y - y) * k, scale);
  }

  /** Moves there smoothly, unless the map is moved in the meantime. Then `arrived` is not called. */
  glide(x, y, scale, arrived = () => {}) {
    const from = { x: this.x, y: this.y, zoom: Math.log2(this.scale) }, zoom = Math.log2(scale);
    const flight = this.flight = {};
    let start;
    const step = (time) => {
      if (this.flight !== flight) return;
      start ??= time;
      const part = Math.min(1, (time - start) / 400), k = part * part * (3 - 2 * part);
      this.look(from.x + (x - from.x) * k, from.y + (y - from.y) * k, 2 ** (from.zoom + (zoom - from.zoom) * k));
      if (part < 1) requestAnimationFrame(step);
      else arrived();
    };
    requestAnimationFrame(step);
  }

  /* ---- drawing ---- */

  redraw() {
    this.waiting ??= requestAnimationFrame(() => {
      this.waiting = null;
      this.draw();
    });
  }

  draw() {
    const { ctx, canvas, dots } = this;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = '#070705';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    if (!this.source) return;
    ctx.imageSmoothingQuality = 'high';
    this.drawTiles();
    ctx.setTransform(dots, 0, 0, dots, 0, 0);
    this.on.draw(ctx);
  }

  drawTiles() {
    const { ctx, dots } = this, { finest, tile, has } = this.source;
    // The coarsest level that is still sharp; a little blur is not worth four times the tiles.
    const level = between(0, Math.ceil(finest + Math.log2(this.scale * dots) - 0.25), finest);
    const side = tile * 2 ** (finest - level);
    const [left, top] = this.toMap(0, 0), [right, bottom] = this.toMap(this.width, this.height);
    // Rounded to whole dots, so that neighbours meet without a seam.
    const dotX = (column) => Math.round(this.toScreen(column * side, 0)[0] * dots);
    const dotY = (row) => Math.round(this.toScreen(0, row * side)[1] * dots);
    for (let row = Math.floor(top / side); row * side < bottom; row++) {
      for (let column = Math.floor(left / side); column * side < right; column++) {
        if (!has(level, column, row)) continue;
        const [image, x, y, part] = this.image(level, column, row);
        if (!image) continue;
        const at = [dotX(column), dotY(row)];
        ctx.drawImage(image, x, y, part, part, ...at, dotX(column + 1) - at[0], dotY(row + 1) - at[1]);
      }
    }
  }

  /** A tile, or while it loads the matching part of a coarser one -> [image, x, y, side of the part] */
  image(level, column, row) {
    const { tile, has, url } = this.source;
    const wanted = this.load(url(level, column, row));
    if (wanted) return [wanted, 0, 0, tile];
    for (let up = 1; up <= level; up++) {
      const n = 2 ** up, x = Math.floor(column / n), y = Math.floor(row / n);
      const image = has(level - up, x, y) && this.ready(url(level - up, x, y));
      if (image) return [image, (column % n) * tile / n, (row % n) * tile / n, tile / n];
    }
    return [];
  }

  ready(address) {
    const image = this.images.get(address);
    return image?.complete && image.naturalWidth ? image : null;
  }

  load(address) {
    let image = this.images.get(address);
    if (image) {
      this.images.delete(address);
    } else {
      image = new Image();
      image.onload = () => this.redraw();
      image.src = address;
    }
    this.images.set(address, image);
    if (this.images.size > KEPT_TILES) this.images.delete(this.images.keys().next().value);
    return this.ready(address);
  }

  /* ---- mouse and fingers ---- */

  listen() {
    const { canvas, on } = this;
    const fingers = new Map();
    let path = 0;                 // how far they have moved since the first one went down
    const point = (e) => {
      const box = canvas.getBoundingClientRect();
      return [e.clientX - box.left, e.clientY - box.top];
    };
    /** The middle of all fingers, and how far they are from it. */
    const grip = () => {
      const all = [...fingers.values()], n = all.length;
      const x = all.reduce((sum, p) => sum + p[0], 0) / n, y = all.reduce((sum, p) => sum + p[1], 0) / n;
      return { x, y, spread: all.reduce((sum, p) => sum + Math.hypot(p[0] - x, p[1] - y), 0) / n };
    };

    canvas.addEventListener('pointerdown', (e) => {
      if (!fingers.size) path = 0;
      else path = Infinity;       // two fingers never click
      fingers.set(e.pointerId, point(e));
      canvas.setPointerCapture(e.pointerId);
      canvas.classList.add('held');
      this.flight = null;
      on.hover(null);
    });
    canvas.addEventListener('pointermove', (e) => {
      if (!fingers.has(e.pointerId)) {
        if (e.pointerType === 'mouse') on.hover(...point(e));
        return;
      }
      const before = grip();
      fingers.set(e.pointerId, point(e));
      const after = grip();
      const dx = after.x - before.x, dy = after.y - before.y;
      if (path < CLICK_SLACK && path + Math.hypot(dx, dy) >= CLICK_SLACK) on.grab();
      path += Math.hypot(dx, dy);
      this.look(this.x - dx / this.scale, this.y - dy / this.scale);
      if (before.spread && after.spread) this.zoom(after.spread / before.spread, after.x, after.y);
    });
    const lift = (e) => {
      if (!fingers.delete(e.pointerId) || fingers.size) return;
      canvas.classList.remove('held');
      if (e.type === 'pointerup' && path < CLICK_SLACK) on.click(...point(e));
    };
    canvas.addEventListener('pointerup', lift);
    canvas.addEventListener('pointercancel', lift);
    canvas.addEventListener('pointerleave', () => on.hover(null));
    canvas.addEventListener('dblclick', (e) => this.zoom(2, ...point(e)));
    canvas.addEventListener('wheel', (e) => {
      e.preventDefault();
      const pixels = e.deltaMode ? e.deltaY * 33 : e.deltaY;        // some browsers count lines
      this.zoom(2 ** (-pixels / 460), ...point(e));
    }, { passive: false });
  }
}
