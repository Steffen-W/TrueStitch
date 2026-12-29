import assert from "node:assert/strict";
import { test } from "node:test";
import { hasEdits, onRim, utf8 } from "../truestitch/web/parts.js";

const RING = "M0 0L10 0L10 5L10 10L0 10L0 0M3 3L3 7L7 7L7 3L3 3";

test("Ein Schnitt beginnt an der nächsten Ecke oder am Rand", () => {
  assert.deepEqual(onRim(RING, [0.5, 1], 2), [0, 0]);
  assert.deepEqual(onRim(RING, [2.6, 2.4], 2), [3, 3], "auch an der eines Lochs");
  assert.deepEqual(onRim(RING, [9, 5.2], 2), [10, 5.2], "ein Punkt mitten auf einer Geraden ist keine Ecke");
  assert.deepEqual(onRim(RING, [5, -3], 1), [5, 0]);
});

test("Geänderte Dateien sind immer UTF-8", () => {
  const xml = '<?xml version="1.0" encoding="ISO-8859-1"?>\n<svg id="größe" xmlns:t="urn:truestitch"/>';
  const text = new TextDecoder().decode(utf8(xml));
  assert.equal(text.trim(), '<svg id="größe" xmlns:t="urn:truestitch"/>');
  assert.ok(hasEdits(utf8(xml)));
  assert.ok(hasEdits(Buffer.from(`\ufeff${xml}`, "utf16le")));
  assert.ok(!hasEdits(utf8("<svg/>")));
});
