// Zeichnet die fertige Stickerei auf ein Canvas, ohne die Seite anzufassen. Ein Stich ist [x, y, Befehl, Lage, Objekt].

export const THREAD_MM = 0.25; // Polyester 40, gespannt. Locker im Satin liegt er etwas breiter
const MIN_STITCH_MM = 0.005; // darunter ist es ein Vernähstich auf der Stelle

// ---- Zusammenziehen ----

const LONG_MM = 0.6; // kürzere Strecken verbinden nur zwei Reihen
const STRAIGHT = 0.9; // Kosinus, ab dem zwei Stiche eine gemeinsame Reihe bilden
const TURN = 0.75; // Kosinus, ab dem die Naht umkehrt. Schräger läuft sie nur unter der Füllung weiter
const NEAR_MM = 0.5; // so nah liegt ein Verbindungsstich an der Naht, zu der er gehört
const MAX_SHARE = 0.45; // Anteil der Reihe, um den ein Ende höchstens wandert, damit sich die Kanten nicht kreuzen

/** Schlüssel eines Einstichs, auf 0,1 µm genau. */
const keyOf = (x, y) => Math.round(x * 1e4) * 2 ** 26 + Math.round(y * 1e4);

/** Zusammenhängende Decklagen der Objekte, die sich zusammenziehen, ohne doppelte Punkte. */
function coverLines(blocks, shrink) {
  const lines = [];
  for (const { stitches } of blocks) {
    let line = null;
    for (const [x, y, command, layer, id] of stitches) {
      if (command !== "stitch" || layer !== "cover" || !(shrink[id] > 0)) {
        line = null;
        continue;
      }
      if (line?.id !== id) lines.push(line = { id, points: [] });
      const last = line.points.at(-1);
      if (!last || Math.hypot(x - last[0], y - last[1]) > 1e-3) line.points.push([x, y]);
    }
  }
  return lines;
}

/** Fasst Stiche, die geradeaus weitergehen, zu Reihen zusammen: { first, last, x, y, length }, x/y ist die Richtung. */
function rowsOf(points) {
  const rows = [];
  let previous = null;
  for (let i = 1; i < points.length; i++) {
    const [dx, dy] = [points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]];
    const length = Math.hypot(dx, dy);
    const step = [dx / length, dy / length];
    if (previous && step[0] * previous[0] + step[1] * previous[1] > STRAIGHT) rows.at(-1).last = i;
    else rows.push({ first: i - 1, last: i });
    previous = step;
  }
  for (const row of rows) {
    const [a, b] = [points[row.first], points[row.last]];
    row.length = Math.hypot(b[0] - a[0], b[1] - a[1]);
    [row.x, row.y] = [(b[0] - a[0]) / row.length, (b[1] - a[1]) / row.length];
  }
  return rows;
}

/** Wohin der Punkt zwischen zwei Reihen wandert: { x, y, limit } oder null, wenn die Naht dort nicht umkehrt. */
function inward(before, after) {
  if (!before || !after) {
    const row = before ?? after;
    const sign = before ? -1 : 1;
    return row.length > LONG_MM ? { x: sign * row.x, y: sign * row.y, limit: row.length } : null;
  }
  const cos = -(before.x * after.x + before.y * after.y); // 1: die Naht kehrt um, -1: sie läuft geradeaus
  const counts = (row, other) => row.length > LONG_MM || (cos > 0.5 && row.length > other.length / 2); // schmaler Satin
  const [a, b] = [counts(before, after), counts(after, before)];
  if (a && b) {
    if (cos < TURN) return null;
    const norm = Math.hypot(after.x - before.x, after.y - before.y);
    return {
      x: (after.x - before.x) / norm, y: (after.y - before.y) / norm, limit: Math.min(before.length, after.length),
    };
  }
  return a ? inward(before, null) : b ? inward(null, after) : null;
}

/** Verschiebung je Objekt und Einstich: Map(id → Map(Schlüssel → [dx, dy])). */
function shifts(blocks, shrink, factor) {
  const result = new Map();
  if (!(factor > 0)) return result;
  const all = coverLines(blocks, shrink).map((line) => ({ ...line, rows: rowsOf(line.points) }));
  const isLoose = ({ points, rows }) => points.length < 4 && rows.every((row) => row.length <= LONG_MM);
  const lines = all.filter((line) => !isLoose(line));

  // Ein Einstich kann mehrmals vorkommen und wandert trotzdem nur einmal: Richtungen erst sammeln
  const sums = new Map();
  for (const { id, points, rows } of lines) {
    if (!sums.has(id)) sums.set(id, new Map());
    const ofObject = sums.get(id);
    for (let i = 1; i < rows.length; i++) {
      const move = inward(rows[i - 1], rows[i]);
      if (!move) continue;
      const key = keyOf(...points[rows[i].first]);
      const sum = ofObject.get(key);
      if (!sum) ofObject.set(key, { ...move, count: 1 });
      else {
        sum.x += move.x;
        sum.y += move.y;
        sum.limit = Math.min(sum.limit, move.limit);
        sum.count++;
      }
    }
  }
  for (const [id, ofObject] of sums) {
    const moved = new Map();
    for (const [key, { x, y, limit, count }] of ofObject) {
      const norm = Math.hypot(x, y);
      if (norm < count / 2) continue; // Reihen stoßen hier von beiden Seiten an
      const way = Math.min(shrink[id] * factor, limit * MAX_SHARE) / norm;
      moved.set(key, [x * way, y * way]);
    }
    result.set(id, moved);
  }

  // Wo die Naht anfängt, aufhört oder unter der Füllung weiterläuft, zeigen nur die Reihen daneben, wohin es geht
  const settled = [];
  const unsettled = [];
  const open = [];
  for (const { id, points, rows } of lines) {
    for (const { first, last, ...direction } of rows) {
      const row = { id, points: points.slice(first, last + 1), ...direction };
      const ends = [points[first], points[last]];
      const known = ends.filter((point) => result.get(id).has(keyOf(...point))).length;
      (known === 2 ? settled : unsettled).push(row);
      if (known < 2) open.push(...(known ? ends : row.points).map((point) => [...point, id]));
    }
  }
  for (const row of settled) pushAhead(row, result.get(row.id));
  carryAlong(open, settled, result);
  for (const row of unsettled) pushAhead(row, result.get(row.id));

  const loose = all.filter(isLoose).flatMap(({ id, points }) => points.map(([x, y]) => [x, y, id]));
  const between = [];
  for (const { stitches } of blocks) {
    for (const [x, y, command, layer, id] of stitches) {
      if (command === "stitch" && layer !== "cover" && result.has(id)) between.push([x, y, id]);
    }
  }
  carryAlong([...loose, ...between], lines, result);
  return result;
}

/** Einstiche kurz vor dem Reihenende schiebt das Ende vor sich her. */
function pushAhead({ points, x, y, length }, moved) {
  if (points.length < 3) return;
  const along = ([dx, dy]) => dx * x + dy * y;
  const [start, end] = [points[0], points.at(-1)].map((point) => along(moved.get(keyOf(...point))));
  for (const point of points.slice(1, -1)) {
    const key = keyOf(...point);
    if (moved.has(key)) continue;
    const at = along([point[0] - points[0][0], point[1] - points[0][1]]);
    const way = Math.min(Math.max(at, start), length + end) - at;
    if (way) moved.set(key, [way * x, way * y]);
  }
}

/**
 * Stiche ohne eigene Kante gehen mit dem Stoff mit: am Rand so weit wie die Naht daneben, in der Mitte einer Reihe
 * gar nicht. Sonst ragten sie über die Kante.
 */
function carryAlong(stitches, lines, moved) {
  const none = [0, 0];
  const ids = new Set(stitches.map(([, , id]) => id)); // nur Objekte, die etwas mitnehmen
  const grids = new Map([...ids].map((id) => [id, new Map()]));
  for (const { id, points } of lines) if (grids.has(id)) addToGrid(grids.get(id), points);
  for (const [x, y, id] of stitches) {
    const ofObject = moved.get(id);
    if (!ofObject || ofObject.has(keyOf(x, y))) continue;
    let nearest = NEAR_MM;
    let shift = none;
    for (const [a, b] of grids.get(id).get(cellOf(x, y)) ?? []) {
      const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
      const share = clamp(((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy));
      const distance = Math.hypot(a[0] + share * dx - x, a[1] + share * dy - y);
      if (distance >= nearest) continue;
      nearest = distance;
      const [from, to] = [a, b].map((point) => ofObject.get(keyOf(...point)) ?? none);
      shift = [0, 1].map((axis) => from[axis] * (1 - share) + to[axis] * share);
    }
    ofObject.set(keyOf(x, y), shift);
  }
}

const cellOf = (x, y) => Math.floor(x) * 2 ** 20 + Math.floor(y); // Felder von 1 mm

/** Trägt jede Strecke in alle Felder ein, denen sie näher als NEAR_MM kommen kann. */
function addToGrid(grid, points) {
  for (let i = 1; i < points.length; i++) {
    const piece = [points[i - 1], points[i]]; // einmal für alle Felder
    const [a, b] = piece;
    const steps = Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 0.5);
    const cells = new Set();
    for (let step = 0; step <= steps; step++) {
      const [x, y] = [0, 1].map((axis) => a[axis] + ((b[axis] - a[axis]) * step) / steps);
      for (const dx of [-0.75, 0, 0.75]) for (const dy of [-0.75, 0, 0.75]) cells.add(cellOf(x + dx, y + dy));
    }
    for (const cell of cells) {
      if (!grid.has(cell)) grid.set(cell, []);
      grid.get(cell).push(piece);
    }
  }
}

/**
 * Fäden in Stickreihenfolge nach dem Zusammenziehen, Faden i läuft von x0[i]/y0[i] nach x1[i]/y1[i] in mm.
 * shrink: { objectId: mm je Seite }, factor: 0 = steifer Stoff, 1 = wie erwartet, 2 = doppelt.
 */
export function threads(blocks, shrink, factor) {
  const moved = shifts(blocks, shrink, factor);
  const most = blocks.reduce((sum, { stitches }) => sum + stitches.length, 0);
  const [x0, y0, x1, y1] = Array.from({ length: 4 }, () => new Float32Array(most));
  const color = new Uint16Array(most);
  let length = 0;
  blocks.forEach(({ stitches }, block) => {
    let last = null; // nach Sprung, Schnitt und Farbwechsel beginnt der Faden neu
    for (const [x, y, command, , id] of stitches) {
      const shift = moved.get(id)?.get(keyOf(x, y));
      if (command !== "stitch") {
        last = null;
        continue;
      }
      const point = shift ? [x + shift[0], y + shift[1]] : [x, y];
      if (last) {
        [x0[length], y0[length]] = last;
        [x1[length], y1[length]] = point;
        color[length++] = block;
      }
      last = point;
    }
  });
  return { length, x0, y0, x1, y1, color, colors: blocks.map((block) => rgb(block.color)) };
}

const rgb = (hex) => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16));

/** Feste Zufallszahl von 0 bis 1, damit dasselbe Motiv immer gleich aussieht. */
function noise(n) {
  let h = Math.imul(n + 1, 0x9e3779b1);
  h = Math.imul(h ^ (h >>> 15), 0x85ebca6b);
  return ((h ^ (h >>> 13)) >>> 0) / 2 ** 32;
}

const clamp = (value) => Math.min(Math.max(value, 0), 1);

// ---- Stoff ----

const REPEATS = 8; // Maschen je Kachel und Richtung, damit sich kleine Unregelmäßigkeiten nicht sofort wiederholen
const MAX_TILE = 768; // Pixel, darüber wird vergrößert
const MIN_REPEAT = 3; // Pixel je Masche, darunter flimmert das Muster nur noch

/** Helligkeit von -1 bis 1 an der Stelle x/y, gezählt in Maschen: eine Säule aus V-Formen. */
function knit(x, y) {
  const side = Math.abs((x - Math.floor(x)) * 2 - 1); // 0 in der Mitte der Masche, 1 zwischen zwei Säulen
  const leg = y + 0.9 * side + 0.12 * Math.sin(side * Math.PI);
  const across = Math.abs((leg - Math.floor(leg)) * 2 - 1); // 0 auf dem Garn, 1 zwischen zwei Garnen
  const yarn = 1 - across ** 2 * 1.3;
  const groove = Math.max(side ** 6, 0.6 * (1 - side) ** 6);
  return yarn * 0.75 - groove * 1.1 + 0.15;
}

/** Leinwandbindung: Kett- und Schussfaden laufen in Wellen übereinander, zu sehen ist jeweils der obere. */
function weave(x, y) {
  const [column, row] = [Math.floor(x), Math.floor(y)];
  const height = (across, wave) => 0.5 * Math.cos(Math.PI * wave) + 0.7 * Math.sqrt(1 - (across * 2 - 1) ** 2);
  const warp = height(x - column, y - 0.5 + column);
  const weft = height(y - row, x + 0.5 + row);
  return (Math.max(warp, weft - 0.08) - 0.85) * 1.7;
}

const FABRICS = {
  knit: { pitch: [0.64, 0.48], light: knit },
  woven: { pitch: [0.36, 0.36], light: weave },
};

let tile = null; // { name, canvas }: zuletzt gezeichnete Kachel

function fabricTile(ctx, scale, color, isKnit) {
  const name = `${scale} ${color} ${isKnit}`;
  if (tile?.name === name) return tile.canvas;
  const { pitch, light } = FABRICS[isKnit ? "knit" : "woven"];
  const [width, height] = pitch.map((mm) => Math.min(Math.max(Math.round(mm * scale * REPEATS), 1), MAX_TILE));
  const canvas = new OffscreenCanvas(width, height);
  const tileCtx = canvas.getContext("2d");
  const image = tileCtx.createImageData(width, height);
  const samples = Math.min(Math.max(Math.ceil((12 * REPEATS) / width), 1), 4); // Überabtastung glättet kleine Maschen
  const strength = clamp((pitch[1] * scale - MIN_REPEAT) / 6);
  const base = rgb(color).map((value) => value - Math.max(value - 243, 0) * strength); // Luft für helle Maschen
  for (let row = 0, at = 0; row < height; row++) {
    for (let column = 0; column < width; column++, at += 4) {
      let sum = 0;
      for (let i = 0; i < samples * samples; i++) {
        const x = ((column + ((i % samples) + 0.5) / samples) * REPEATS) / width;
        const y = ((row + (Math.floor(i / samples) + 0.5) / samples) * REPEATS) / height;
        sum += light(x, y) + (noise(Math.floor(x) * 97 + 31) - 0.5) * 0.3;
      }
      const shade = (sum / samples ** 2) * strength;
      // Anteilig für hellen, fest für dunklen Stoff
      for (let i = 0; i < 3; i++) image.data[at + i] = base[i] * (1 + 0.07 * shade) + 6 * shade;
      image.data[at + 3] = 255;
    }
  }
  tileCtx.putImageData(image, 0, 0);
  tile = { name, canvas };
  return canvas;
}

/** Füllt das ganze Canvas mit Stoff. view: { left, top, scale }, linke obere Ecke in mm und Gerätepixel je mm. */
export function drawFabric(ctx, { left, top, scale }, color, isKnit) {
  const { width, height } = ctx.canvas;
  const { pitch } = FABRICS[isKnit ? "knit" : "woven"];
  ctx.save();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, width, height);
  if (pitch[1] * scale > MIN_REPEAT) {
    const canvas = fabricTile(ctx, scale, color, isKnit);
    const [sx, sy] = [(pitch[0] * scale * REPEATS) / canvas.width, (pitch[1] * scale * REPEATS) / canvas.height];
    ctx.setTransform(sx, 0, 0, sy, -left * scale, -top * scale);
    ctx.fillStyle = ctx.createPattern(canvas, "repeat");
    ctx.fillRect((left * scale) / sx, (top * scale) / sy, width / sx, height / sy);
  }
  ctx.restore();
}

// ---- Fäden ----

// Das Licht kommt von oben, leicht links. Quer dazu liegende Fäden glänzen, längs liegende bleiben matt.
const LIGHT = [-0.24, -0.6, 0.763];
const HALF = [-0.16, -0.42, 0.893]; // Mitte zwischen Licht und Blick
const ARCH = 0.55; // Steigung des Fadens am Einstich, dazwischen liegt er flacher
// Von einem Satinfaden bleibt hier nur eine Seite frei, in echt liegen die Fäden nebeneinander. Mit stark seitlichem
// Licht wäre dieselbe Fläche deshalb je nach Stickrichtung hell oder dunkel.
const SLANT = 0.12;
const FULL = 252; // Deckung, ab der darunter nichts mehr zu sehen ist
const TWIST_MM = 0.9; // Länge einer Garndrehung

/** Helligkeit rund um das Garn: zwei verdrehte Stränge aus feinen Fasern. */
const YARN = Float32Array.from({ length: 256 }, (_, i) => {
  const strand = Math.abs(Math.sin((i / 256) * 2 * Math.PI)); // 0 in der Kerbe zwischen den Strängen
  return 0.5 - (1 - strand) ** 3 * 1.5 + (noise(i >> 2) - 0.5) * 0.5;
});

let layer = null; // { canvas, ctx, image }: Zwischenbild in der Größe des Ziels

function layerFor(width, height) {
  if (layer?.canvas.width !== width || layer.canvas.height !== height) {
    const canvas = new OffscreenCanvas(width, height);
    const ctx = canvas.getContext("2d");
    layer = { canvas, ctx, image: ctx.createImageData(width, height) };
  } else layer.image.data.fill(0);
  return layer;
}

/**
 * Zeichnet die ersten `until` Fäden über das vorhandene Bild.
 *
 * Gerechnet wird vom obersten Faden nach unten. Was schon verdeckt ist, kostet so fast nichts.
 */
export function drawThreads(ctx, view, threads, until = threads.length) {
  const { width, height } = ctx.canvas;
  if (!width || !height) return;
  const { canvas, ctx: layerCtx, image } = layerFor(width, height);
  const { x0, y0, x1, y1, color, colors } = threads;
  const paints = colors.map(paintOf);
  const { left, top, scale } = view;
  const reach = THREAD_MM * scale + 1; // Faden samt Schatten
  for (let i = Math.min(until, threads.length) - 1; i >= 0; i--) {
    const [ax, ay, bx, by] = [
      (x0[i] - left) * scale, (y0[i] - top) * scale, (x1[i] - left) * scale, (y1[i] - top) * scale,
    ];
    if (Math.max(ax, bx) < -reach || Math.min(ax, bx) > width + reach) continue;
    if (Math.max(ay, by) < -reach || Math.min(ay, by) > height + reach) continue;
    drawThread(image, ax, ay, bx, by, scale, paints[color[i]], i, i + 1 < until ? squeeze(threads, i) : 0);
  }
  unmultiply(image.data);
  layerCtx.putImageData(image, 0, 0);
  ctx.save();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.drawImage(canvas, 0, 0);
  ctx.restore();
}

/** Weißes Garn braucht Luft für das Glanzlicht, schwarzes etwas Grundhelligkeit. */
function paintOf(color) {
  const base = color.map((value) => 20 + value * 0.79);
  return { base, gloss: base.map((value) => 40 + 0.35 * value * (1 - value / 255)) };
}

/** Wie stark der nächste Stich einer dichten Satinspalte den Faden i zusammendrückt: 0 gar nicht, 1 ganz. */
function squeeze({ length, x0, y0, x1, y1 }, i) {
  const next = i + 1;
  if (next >= length || x1[i] !== x0[next] || y1[i] !== y0[next]) return 0;
  const [ax, ay, bx, by] = [x1[i] - x0[i], y1[i] - y0[i], x1[next] - x0[next], y1[next] - y0[next]];
  const [own, other] = [Math.hypot(ax, ay), Math.hypot(bx, by)];
  if (Math.min(own, other) < MIN_STITCH_MM) return 0;
  if (ax * bx + ay * by > -0.8 * own * other) return 0; // keine Umkehr
  const gap = Math.abs(ax * by - ay * bx) / own / 2; // Abstand in der Mitte der Spalte
  return clamp(1 - gap / (THREAD_MM * 0.75));
}

function drawThread({ data, width, height }, ax, ay, bx, by, scale, { base, gloss }, index, squeezed) {
  const length = Math.hypot(bx - ax, by - ay);
  if (length < MIN_STITCH_MM * scale) return;
  const [tx, ty] = [(bx - ax) / length, (by - ay) / length];
  const radius = (THREAD_MM / 2) * scale;
  const thin = Math.min(1, 2 * radius); // schmaler als ein Pixel: blasser statt schmaler
  const edge = Math.max(radius, 0.5) + 0.5;

  // Form nur zeigen, wenn genug Pixel dafür da sind, sonst flimmert sie
  const detail = clamp((radius - 0.5) / 1.5);
  const fibers = clamp((radius - 4) / 8) * 0.13;
  const tilt = ty * LIGHT[0] - tx * LIGHT[1]; // Licht quer zum Faden, positiv auf der Seite mit across < 0
  const shine = tx * HALF[0] + ty * HALF[1];
  // Zusammengedrückt zeigt der Faden trotzdem seine Farbe, zu sehen wäre sonst nur sein dunkler Rand
  const tone = 1 + (noise(index) - 0.5) * 0.07 + 0.35 * squeezed;
  const phase = noise(index + 7919) * 256;
  const twist = 256 / (TWIST_MM * scale);

  const dive = 0.22 * (0.4 + 0.6 * detail) * Math.min(1, length / (6 * radius)); // kurze Stiche tauchen kaum ab

  // Der Schatten fällt vom Licht weg
  const shadow = [0.7 - SLANT * tilt, 0.7 + SLANT * tilt].map((share) => Math.max(share * radius, 0.3));
  const reach = edge + Math.max(...shadow);

  const [red, green, blue] = base;
  const [glossRed, glossGreen, glossBlue] = gloss;
  const fromY = Math.max(0, Math.floor(Math.min(ay, by) - reach));
  const toY = Math.min(height - 1, Math.ceil(Math.max(ay, by) + reach));
  for (let y = fromY; y <= toY; y++) {
    const dy = y + 0.5 - ay;
    // Abschnitt der Zeile, der im Rechteck um den Faden liegt
    let from = -Infinity;
    let to = Infinity;
    if (Math.abs(ty) > 1e-6) {
      const [p, q] = [(dy * tx - reach) / ty, (dy * tx + reach) / ty];
      from = Math.min(p, q);
      to = Math.max(p, q);
    } else if (Math.abs(dy * tx) > reach) continue;
    if (Math.abs(tx) > 1e-6) {
      const [p, q] = [(-reach - dy * ty) / tx, (length + reach - dy * ty) / tx];
      from = Math.max(from, Math.min(p, q));
      to = Math.min(to, Math.max(p, q));
    }
    const fromX = Math.max(0, Math.ceil(from + ax - 0.5));
    const toX = Math.min(width - 1, Math.floor(to + ax - 0.5));
    for (let x = fromX, at = (y * width + fromX) * 4; x <= toX; x++, at += 4) {
      const behind = data[at + 3];
      if (behind >= FULL) continue;
      const dx = x + 0.5 - ax;
      const along = dx * tx + dy * ty;
      const across = dy * tx - dx * ty;
      const beyond = along < 0 ? -along : along > length ? along - length : 0;
      const distance = beyond ? Math.sqrt(beyond * beyond * 2.2 + across * across) : Math.abs(across);
      const free = 1 - behind / 255;

      const depth = 1 - (distance - radius) / shadow[across < 0 ? 0 : 1];
      const dark = depth <= 0 ? 0 : depth >= 1 ? 0.38 : 0.38 * depth * depth;
      const cover = distance >= edge ? 0 : Math.min(edge - distance, 1) * thin;
      data[at + 3] = behind + free * 255 * (cover + (1 - cover) * dark * thin);
      if (!cover) continue;

      const v = Math.max(-1, Math.min(1, across / edge));
      const round = Math.sqrt(1 - v * v);
      let body = 0.39 + 0.66 * (round * LIGHT[2] - v * tilt * SLANT) + 0.16 * round;
      body = 0.84 + (body - 0.84) * detail;
      // Am Einstich taucht der Faden ab
      const end = Math.min(along, length - along) / radius;
      if (end < 1.2) body *= 1 - (1.2 - Math.max(end, -0.3)) * dive;
      const u = Math.max(-1, Math.min(1, (2 * along) / length - 1));
      const slope = shine - ARCH * HALF[2] * u * (0.3 + 0.7 * u * u);
      let glow = 1 - slope * slope;
      glow *= glow;
      glow *= glow;
      glow *= glow; // hoch 8
      glow *= 0.35 + 0.65 * detail * Math.max(0, 1 - 2.6 * v * v);
      if (fibers) {
        const yarn = YARN[(along * twist + v * 60 + phase) & 255];
        body += yarn * fibers;
        glow *= 1 + yarn * fibers * 3;
      }
      body *= tone;
      const share = free * cover;
      data[at] += share * Math.min(255, red * body + glossRed * glow);
      data[at + 1] += share * Math.min(255, green * body + glossGreen * glow);
      data[at + 2] += share * Math.min(255, blue * body + glossBlue * glow);
    }
  }
}

/** putImageData erwartet Farben, die noch nicht mit der Deckung malgenommen sind. */
function unmultiply(data) {
  for (let at = 3; at < data.length; at += 4) {
    const alpha = data[at];
    if (!alpha || alpha === 255) continue;
    const factor = 255 / alpha;
    data[at - 3] *= factor;
    data[at - 2] *= factor;
    data[at - 1] *= factor;
    if (alpha >= FULL) data[at] = 255;
  }
}
