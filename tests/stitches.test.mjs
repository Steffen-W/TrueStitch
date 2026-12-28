import assert from "node:assert/strict";
import test from "node:test";
import { kindOf, middle, nearest, needlePoints, paths } from "../truestitch/web/stitches.js";

const stitch = (x, y, layer = null) => [x, y, "stitch", layer, null];
const jump = (x, y) => [x, y, "jump", null, null];
const block = (...stitches) => ({ color: "#ff0000", stitches });

test("Ein Pfad beginnt auch dann richtig, wenn die Datei mit einem Einstich beginnt", () => {
  assert.deepEqual(paths([block(stitch(1, -1), stitch(3, -3), stitch(6, -6))]).map((p) => p.d), ["M1 -1L3 -3L6 -6"]);
});

test("Jede Strecke gehört zur Art ihres Ziels, auch über Farben hinweg", () => {
  const result = paths([block(jump(0, 0), stitch(1, 0, "underlay"), stitch(2, 0, "cover")), block(stitch(3, 0))]);
  assert.deepEqual(result.map(({ kind, d }) => [kind, d]), [
    ["jumps", "M0 0"], ["underlay", "M0 0L1 0"], ["cover", "M1 0L2 0"], ["cover", "M2 0L3 0"],
  ]);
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
