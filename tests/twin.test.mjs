import assert from "node:assert/strict";
import test from "node:test";
import { drawFabric, drawThreads, THREAD_MM, threads } from "../truestitch/web/twin.js";

const stitch = (x, y, layer = "cover", id = "a") => [x, y, "stitch", layer, id];
const jump = (x, y) => [x, y, "jump", null, null];
const block = (...stitches) => ({ color: "#ff0000", stitches });

/** Senkrechte Satinspalte ab x = 0: hin gerade, zurück schräg. */
const satin = (width, rows = 10) =>
  Array.from({ length: rows }, (_, i) => [stitch(0, i * 0.4), stitch(width, i * 0.4)]).flat();

/** Endpunkte wie [x, y], in Stickreihenfolge. Nur für Nähte ohne Unterbrechung. */
function points({ length, x0, y0, x1, y1 }) {
  const round = (value) => Math.round(value * 1e4) / 1e4 + 0;
  const ends = Array.from({ length }, (_, i) => [round(x1[i]), round(y1[i])]);
  return [[round(x0[0]), round(y0[0])], ...ends];
}

const moved = (stitches, mm = 0.2, factor = 1) => points(threads([block(...stitches)], { a: mm }, factor));

// ---- Fäden ----

test("Ein Faden verbindet zwei Einstiche, nach jedem anderen Befehl beginnt er neu", () => {
  const blocks = [
    block(jump(5, 5), stitch(0, 0), stitch(1, 0), jump(9, 9), stitch(3, 0), stitch(4, 0), [4, 0, "trim", null, null],
      stitch(6, 0), [6, 0, "color_change", null, null]),
    block(stitch(7, 0), stitch(8, 0, "underlay")),
  ];
  const result = threads(blocks, {}, 1);
  assert.equal(result.length, 3);
  assert.deepEqual([...result.x0.slice(0, 3)], [0, 3, 7]);
  assert.deepEqual([...result.x1.slice(0, 3)], [1, 4, 8]);
});

test("Ein leerer Plan ergibt keine Fäden", () => {
  assert.equal(threads([], {}, 1).length, 0);
  assert.equal(threads([block(jump(1, 1), stitch(0, 0))], { a: 0.2 }, 1).length, 0);
});

// ---- Zusammenziehen ----

test("Eine Satinspalte wird auf jeder Seite um den angegebenen Wert schmaler", () => {
  for (const [factor, expected] of [[0, 3], [1, 2.6], [2, 2.2]]) {
    const xs = moved(satin(3), 0.2, factor).map(([x]) => x);
    assert.ok(Math.abs(Math.max(...xs) - Math.min(...xs) - expected) < 0.03, `Faktor ${factor}`);
  }
});

test("Auch schmaler Satin zieht sich zusammen, aber die Kanten kreuzen sich nie", () => {
  for (const width of [0.5, 0.8, 3]) {
    const result = moved(satin(width), 5);
    result.forEach(([x], i) => assert.ok(i % 2 ? x > width / 2 : x < width / 2, `Breite ${width}, Einstich ${i}`));
    assert.ok(result[5][0] < width);
  }
});

test("Objekte ohne Angabe bleiben unverändert", () => {
  const stitches = satin(2).map(([x, y]) => stitch(x, y, "cover", "b"));
  assert.deepEqual(moved(stitches), stitches.map(([x, y]) => [x, y].map((v) => Math.round(v * 1e4) / 1e4)));
});

test("Im Füllstich wandern nur die Reihenenden", () => {
  const row = (y, xs) => xs.map((x) => stitch(x, y));
  const result = moved([...row(0, [0, 3, 6, 9]), ...row(0.25, [9, 7, 4, 0]), ...row(0.5, [0, 2, 5, 9])]);
  assert.deepEqual(result.map(([x]) => x), [0.2, 3, 6, 8.8, 8.8, 7, 4, 0.2, 0.2, 2, 5, 8.8]);
  assert.deepEqual(result.map(([, y]) => y), [0, 0, 0, 0, 0.25, 0.25, 0.25, 0.25, 0.5, 0.5, 0.5, 0.5]);
});

test("Ein kurzer letzter Stich der Reihe wird nicht überholt", () => {
  const row = [[0, 0], [3, 0], [6, 0], [6.1, 0], [6.1, 0.25], [3, 0.25]].map(([x, y]) => stitch(x, y));
  const result = moved(row, 0.3);
  assert.deepEqual(result.slice(1, 5).map(([x]) => x), [3, 5.8, 5.8, 5.8]);
});

test("Läuft die Naht vom Rand aus schräg unter der Füllung weiter, bleibt dort kein Einstich stehen", () => {
  const rows = [];
  for (let y = 0; y < 3; y += 0.6) rows.push([0, y], [3, y], [6, y], [6, y + 0.3], [3, y + 0.3], [0, y + 0.3]);
  const under = [[0, 2.6], [1.5, 1.5], [1.5, -1], [0, -0.3], [3, -0.3], [6, -0.3]];
  const result = moved([...under, ...rows, [6, 3], [3, 3], [1.5, 1]].map(([x, y]) => stitch(x, y)));
  const xs = result.map(([x]) => x);
  assert.ok(Math.min(...xs) > 0.19 && Math.max(...xs) < 5.81, `${Math.min(...xs)} bis ${Math.max(...xs)}`);
  const turn = moved([...rows, [1.5, 1]].map(([x, y]) => stitch(x, y))).at(-2);
  assert.equal(turn[1], 2.7, "Die letzte Reihe bleibt gerade");
});

test("Eine Naht ohne Umkehr wandert nicht", () => {
  const line = [[0, 0], [2, 0], [4, 1], [5, 3], [5, 5]].map(([x, y]) => stitch(x, y));
  assert.deepEqual(moved(line).slice(1, 4), [[2, 0], [4, 1], [5, 3]]);
});

test("Gemeinsame Einstiche bleiben gemeinsam", () => {
  const twice = [...satin(3), ...satin(3).reverse()];
  const result = moved(twice);
  for (let i = 0; i < 20; i++) assert.deepEqual(result[i], result[39 - i]);
});

test("Verbindungs- und Vernähstiche gehen mit der Kante mit, die Unterlage wandert zur Mitte hin weniger", () => {
  const stitches = [
    stitch(3, 1, "underlay"), stitch(3, 2, "underlay"), ...satin(3), stitch(3, 3.5, "travel"), stitch(1.5, 3.6, "lock"),
  ];
  const result = moved(stitches);
  assert.ok(Math.abs(result[0][0] - 2.8) < 0.01, "Der erste Einstich ragt nicht heraus");
  assert.ok(Math.abs(result[1][0] - 2.8) < 0.01, "Auf der Kante wandert die Unterlage wie die Naht");
  assert.ok(Math.abs(moved([stitch(2.25, 2, "underlay"), ...satin(3)])[0][0] - 2.15) < 0.02, "Auf halbem Weg halb so weit");
  assert.ok(Math.abs(result.at(-2)[0] - 2.8) < 0.01);
  assert.ok(Math.abs(result.at(-1)[0] - 1.5) < 0.01, "In der Mitte bewegt sich nichts");
});

test("Der halbe Stich am Ende einer Spalte bleibt in der Mitte", () => {
  const [x, y] = moved([...satin(3), stitch(1.5, 3.7)]).at(-1);
  assert.ok(Math.hypot(x - 1.5, y - 3.7) < 0.01);
});

// ---- Zeichnen ----

globalThis.OffscreenCanvas = class {
  constructor(width, height) {
    Object.assign(this, { width, height });
  }

  getContext() {
    return {
      createImageData: (width, height) => ({ width, height, data: new Uint8ClampedArray(width * height * 4) }),
      putImageData: (image) => {
        this.pixels = image.data.slice();
      },
    };
  }
};

/** Zeichnet auf ein leeres Bild und liefert eine Funktion, die [r, g, b, Deckung] an einer Stelle in mm nennt. */
function draw(plan, view = { left: 0, top: 0, scale: 20 }, until = undefined) {
  let pixels = null;
  const ctx = {
    canvas: { width: 200, height: 100 },
    save() {}, restore() {}, setTransform() {},
    drawImage: (canvas) => {
      pixels = canvas.pixels;
    },
  };
  drawThreads(ctx, view, plan, until);
  const at = (x, y) => {
    const start = (Math.floor((y - view.top) * view.scale) * 200 + Math.floor((x - view.left) * view.scale)) * 4;
    return [...pixels.slice(start, start + 4)];
  };
  return { pixels, at };
}

const line = (color, ...ends) => ({ color, stitches: ends.map(([x, y]) => stitch(x, y)) });
const brightness = ([r, g, b]) => (r + g + b) / 3;

test("Ein Faden ist THREAD_MM breit und deckt den Stoff ab", () => {
  const { at } = draw(threads([line("#ff0000", [1, 2], [8, 2])], {}, 1));
  assert.equal(at(4, 2)[3], 255);
  assert.equal(at(4, 2 + THREAD_MM / 2 - 0.05)[3], 255);
  assert.ok(at(4, 2 + THREAD_MM / 2 + 0.05)[3] < 128, "daneben liegt nur Schatten");
  assert.equal(at(4, 3)[3], 0);
});

test("Spätere Fäden liegen oben, `until` lässt sie weg", () => {
  const plan = threads([line("#ff0000", [1, 2], [8, 2]), line("#0000ff", [4, 1], [4, 4])], {}, 1);
  const [all, first] = [draw(plan).at(4, 2), draw(plan, undefined, 1).at(4, 2)];
  assert.ok(all[2] > all[0]);
  assert.ok(first[0] > first[2]);
  assert.ok(draw(plan, undefined, 0).pixels.every((value) => value === 0));
});

test("Weißes und schwarzes Garn wirken beide rund", () => {
  for (const color of ["#ffffff", "#000000"]) {
    const { at } = draw(threads([line(color, [1, 2], [8, 2])], {}, 1), { left: 3, top: 1.5, scale: 60 });
    const [middle, edge] = [at(4.5, 2), at(4.5, 2.18)].map(brightness);
    assert.ok(middle - edge > 20, `${color}: ${middle} und ${edge}`);
  }
});

test("Ein dicht zurückkehrender Stich hellt den Faden auf, ein Stich auf der Stelle nicht", () => {
  const above = (...ends) => brightness(draw(threads([line("#808080", [1, 2], [8, 2], ...ends)], {}, 1)).at(2.5, 1.9));
  const alone = above();
  for (const x of [8, 7.997]) assert.equal(above([x, 2]), alone);
  assert.ok(above([1, 2.2]) > alone + 5);
});

test("Quer zum Licht liegende Fäden glänzen stärker", () => {
  const plan = threads([line("#808080", [1, 2], [4, 2]), line("#808080", [6, 0.5], [6, 3.5])], {}, 1);
  const { at } = draw(plan);
  assert.ok(brightness(at(2.5, 2)) > brightness(at(6, 2)) + 10);
});

test("Dasselbe Motiv sieht immer gleich aus, außerhalb des Bildes wird nichts gezeichnet", () => {
  const plan = threads([block(...satin(3))], { a: 0.2 }, 1);
  assert.deepEqual(draw(plan).pixels, draw(plan).pixels);
  assert.ok(draw(plan, { left: 100, top: 100, scale: 20 }).pixels.every((value) => value === 0));
});

test("Der Stoff füllt das Bild, beim Herauszoomen ohne Muster", () => {
  for (const isKnit of [true, false]) {
    for (const [scale, patterns] of [[2, 0], [20, 1]]) {
      const calls = [];
      const ctx = {
        canvas: { width: 200, height: 100 },
        save() {}, restore() {}, setTransform() {},
        fillRect: (...area) => calls.push(area),
        createPattern: (tile) => {
          calls.push("Muster");
          return tile;
        },
      };
      drawFabric(ctx, { left: -3, top: 4, scale }, "#ffffff", isKnit);
      assert.deepEqual(calls[0], [0, 0, 200, 100]);
      assert.equal(calls.filter((call) => call === "Muster").length, patterns);
    }
  }
});
