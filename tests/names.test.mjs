import assert from "node:assert/strict";
import { test } from "node:test";
import { colorName } from "../truestitch/web/sheet.js";
import { fileName } from "../truestitch/web/stitches.js";

test("Dateinamen, die die Maschine anzeigen kann", () => {
  assert.equal(fileName("Mein Löwe (groß).svg"), "Mein_Loewe_gross");
  assert.equal(fileName("café-1.SVG"), "cafe-1");
  assert.equal(fileName("★.svg"), "motiv");
});

test("Farbnamen", () => {
  const names = { "#ffffff": "Weiß", "#000000": "Schwarz", "#e4572e": "Orange", "#ff0000": "Rot", "#1a3c8c": "Blau", "#0a5c2a": "Dunkelgrün",
    "#ffe600": "Gelb", "#f5e6c8": "Creme", "#5a3a1a": "Braun", "#808080": "Grau", "#ffc0cb": "Hellrot", "#ff00aa": "Pink" };
  for (const [hex, name] of Object.entries(names)) assert.equal(colorName(hex), name, hex);
});
