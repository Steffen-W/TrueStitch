import assert from "node:assert/strict";
import test from "node:test";
import { alignment, kindOf, middle, nearest, needlePoints, paths } from "../truestitch/web/stitches.js";

const stitch = (x, y, layer = null) => [x, y, "stitch", layer, null];
const jump = (x, y) => [x, y, "jump", null, null];
const block = (...stitches) => ({ color: "#ff0000", stitches });

test("Ein Pfad beginnt auch dann richtig, wenn die Datei mit einem Einstich beginnt", () => {
  assert.deepEqual(paths([block(stitch(1, -1), stitch(3, -3), stitch(6, -6))], "cover").map((p) => p.d), ["M1 -1L3 -3L6 -6"]);
});

test("Jede Strecke gehört zur Art ihres Ziels, auch über Farben hinweg", () => {
  const blocks = [block(jump(0, 0), stitch(1, 0, "underlay"), stitch(2, 0, "cover")), { color: "#0000ff", stitches: [stitch(3, 0)] }];
  assert.deepEqual(paths(blocks, "jumps"), [{ color: "#ff0000", d: "M0 0" }]);
  assert.deepEqual(paths(blocks, "underlay"), [{ color: "#ff0000", d: "M0 0L1 0" }]);
  assert.deepEqual(paths(blocks, "cover"), [{ color: "#ff0000", d: "M1 0L2 0" }, { color: "#0000ff", d: "M2 0L3 0" }]);
});

test("Nach einer Strecke anderer Art setzt der Pfad neu an", () => {
  const blocks = [block(jump(0, 0), stitch(1, 0), stitch(2, 0), jump(5, 0), stitch(6, 0), stitch(7, 0))];
  assert.deepEqual(paths(blocks, "cover").map(({ d }) => d), ["M0 0L1 0L2 0M5 0L6 0L7 0"]);
  assert.deepEqual(paths(blocks, "jumps").map(({ d }) => d), ["M0 0M2 0L5 0"]);
});

test("Sprünge zählen weder als Einstich noch für die Mitte", () => {
  const blocks = [block(jump(100, 100), stitch(0, 0), stitch(4, 2, "travel"))];
  assert.deepEqual(middle(blocks), [2, 1]);
  assert.equal(needlePoints(blocks).length, 2);
  assert.deepEqual(blocks[0].stitches.map(kindOf), ["jumps", "cover", "underlay"]);
});

test("Beim Messen rastet nur ein sichtbarer Einstich in der Nähe ein", () => {
  const blocks = [block(jump(5, 5), stitch(4, 5, "underlay"), stitch(8, 5, "cover"))];
  assert.deepEqual(nearest(blocks, new Set(["cover", "underlay"]), [5, 5], 4), [4, 5]);
  assert.deepEqual(nearest(blocks, new Set(["cover"]), [5, 5], 4), [8, 5]);
  assert.equal(nearest(blocks, new Set(["cover"]), [5, 5], 2), null);
});

test("Ein Foto liegt nach zwei Punkten richtig, auch gedreht und in anderer Größe", () => {
  const [a, b, c, d, e, f] = alignment([[100, 100], [300, 100]], [[10, 10], [10, 30]]); // Vierteldrehung, ein Zehntel
  const at = ([x, y]) => [a * x + c * y + e, b * x + d * y + f].map((side) => Math.round(side * 1e6) / 1e6);
  assert.deepEqual([[100, 100], [300, 100], [100, 200]].map(at), [[10, 10], [10, 30], [0, 10]]);
});
