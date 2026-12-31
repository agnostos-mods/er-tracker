'use strict';
/**
 * Small QR encoder: byte mode, error correction M, versions 1-6 (106 bytes).
 * That covers a sign-in link, and staying below version 7 avoids the version
 * information blocks. qrMatrix('text') -> rows of booleans, true = dark.
 */
const QR_VERSIONS = [null, [1, 16, 10], [1, 28, 16], [1, 44, 26], [2, 32, 18], [2, 43, 24], [4, 27, 16]];   // blocks, data, ecc

const [QR_EXP, QR_LOG] = (() => {
  const exp = [], log = [];
  for (let i = 0, x = 1; i < 255; i++) { exp[i] = x; log[x] = i; x <<= 1; if (x > 255) x ^= 0x11d; }
  return [exp, log];
})();
const qrMul = (a, b) => (a && b ? QR_EXP[(QR_LOG[a] + QR_LOG[b]) % 255] : 0);

function qrEcc(data, n) {
  let gen = [1];
  for (let i = 0; i < n; i++) {
    const next = new Array(gen.length + 1).fill(0);
    gen.forEach((c, j) => { next[j] ^= c; next[j + 1] ^= qrMul(c, QR_EXP[i]); });
    gen = next;
  }
  const rest = [...data, ...new Array(n).fill(0)];
  for (let i = 0; i < data.length; i++) {
    const f = rest[i];
    if (f) gen.forEach((c, j) => { rest[i + j] ^= qrMul(c, f); });
  }
  return rest.slice(data.length);
}

function qrMatrix(text) {
  const bytes = [...new TextEncoder().encode(text)];
  const version = QR_VERSIONS.findIndex((v) => v && v[0] * v[1] >= bytes.length + 2);
  if (version < 0) throw new Error('text too long for this QR encoder');
  const [blocks, dataLen, eccLen] = QR_VERSIONS[version];
  const total = blocks * dataLen;

  let bits = '0100' + bytes.length.toString(2).padStart(8, '0') + bytes.map((b) => b.toString(2).padStart(8, '0')).join('');
  bits += '0'.repeat(Math.min(4, total * 8 - bits.length));
  bits += '0'.repeat((8 - (bits.length % 8)) % 8);
  const data = bits.match(/.{8}/g).map((b) => parseInt(b, 2));
  for (let i = 0; data.length < total; i++) data.push(i % 2 ? 0x11 : 0xec);

  const parts = Array.from({ length: blocks }, (_, i) => data.slice(i * dataLen, (i + 1) * dataLen));
  const eccs = parts.map((p) => qrEcc(p, eccLen));
  const stream = [];
  for (let i = 0; i < dataLen; i++) for (const p of parts) stream.push(p[i]);
  for (let i = 0; i < eccLen; i++) for (const e of eccs) stream.push(e[i]);

  const size = 17 + 4 * version;
  const m = Array.from({ length: size }, () => new Array(size).fill(null));
  const square = (r0, c0, n, dark) => {
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) {
      if (m[r0 + r] && r0 + r >= 0 && c0 + c >= 0 && c0 + c < size) m[r0 + r][c0 + c] = dark(r, c);
    }
  };
  const rings = (n, light) => (r, c) => !light.includes(Math.min(r, c, n - 1 - r, n - 1 - c));
  for (const [r, c] of [[0, 0], [0, size - 7], [size - 7, 0]]) square(r - 1, c - 1, 9, rings(9, [0, 2]));
  if (version > 1) square(size - 9, size - 9, 5, rings(5, [1]));
  for (let i = 8; i < size - 8; i++) { m[6][i] = i % 2 === 0; m[i][6] = i % 2 === 0; }
  // Format information goes here once the mask is known.
  const format = [[], []];
  for (let i = 0; i < 6; i++) format[0].push([8, i]);
  format[0].push([8, 7], [8, 8], [7, 8]);
  for (let i = 5; i >= 0; i--) format[0].push([i, 8]);
  for (let i = 0; i < 7; i++) format[1].push([size - 1 - i, 8]);
  for (let i = 0; i < 8; i++) format[1].push([8, size - 8 + i]);
  for (const list of format) for (const [r, c] of list) m[r][c] = false;
  m[size - 8][8] = true;

  const order = [];
  for (let col = size - 1, up = true; col > 0; col -= 2, up = !up) {
    if (col === 6) col--;
    for (let i = 0; i < size; i++) for (const c of [col, col - 1]) {
      const r = up ? size - 1 - i : i;
      if (m[r][c] === null) order.push([r, c]);
    }
  }
  const all = stream.map((b) => b.toString(2).padStart(8, '0')).join('');
  const MASKS = [(r, c) => (r + c) % 2, (r) => r % 2, (r, c) => c % 3, (r, c) => (r + c) % 3,
    (r, c) => ((r >> 1) + Math.floor(c / 3)) % 2, (r, c) => ((r * c) % 2) + ((r * c) % 3),
    (r, c) => (((r * c) % 2) + ((r * c) % 3)) % 2, (r, c) => (((r + c) % 2) + ((r * c) % 3)) % 2];

  let best = null;
  MASKS.forEach((mask, id) => {
    const g = m.map((row) => [...row]);
    order.forEach(([r, c], i) => { g[r][c] = (all[i] === '1') !== (mask(r, c) === 0); });
    let rem = id << 10;                                  // level M = 00
    for (let i = 14; i >= 10; i--) if (rem >> i & 1) rem ^= 0x537 << (i - 10);
    const code = ((id << 10) | rem) ^ 0x5412;
    for (const list of format) list.forEach(([r, c], i) => { g[r][c] = !!(code >> (14 - i) & 1); });
    const score = qrPenalty(g);
    if (!best || score < best.score) best = { g, score };
  });
  return best.g;
}

function qrPenalty(g) {
  const n = g.length;
  let score = 0, dark = 0;
  for (const at of [(i, j) => g[i][j], (i, j) => g[j][i]]) {
    for (let i = 0; i < n; i++) {
      let line = '';
      for (let j = 0; j < n; j++) line += at(i, j) ? '1' : '0';
      for (const run of line.match(/0{5,}|1{5,}/g) || []) score += run.length - 2;
      for (let j = 0; j + 11 <= n; j++) if (/^(00001011101|10111010000)$/.test(line.substr(j, 11))) score += 40;
    }
  }
  for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) {
    dark += g[r][c];
    if (r && c && g[r][c] === g[r - 1][c] && g[r][c] === g[r][c - 1] && g[r][c] === g[r - 1][c - 1]) score += 3;
  }
  return score + Math.floor(Math.abs(dark / (n * n) * 100 - 50) / 5) * 10;
}

/** One path on a white card: scanners need the quiet zone even on a dark page. */
function qrSvg(text) {
  const g = qrMatrix(text), n = g.length + 8;
  const d = g.flatMap((row, r) => row.map((v, c) => (v ? `M${c + 4} ${r + 4}h1v1h-1z` : ''))).join('');
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${n} ${n}" shape-rendering="crispEdges">` +
    `<rect width="${n}" height="${n}" fill="#fff"/><path d="${d}" fill="#000"/></svg>`;
}
