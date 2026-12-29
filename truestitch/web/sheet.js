// Stickzettel zum Ausdrucken: alles, was man an der Maschine braucht.

function make(tag, text = "", ...children) {
  const node = document.createElement(tag);
  node.append(text, ...children);
  return node;
}

const german = (value) => value.toFixed(1).replace(".", ",");

/** Grober Name einer Farbe, damit man das passende Garn findet. */
export function colorName(hex) {
  const [r, g, b] = [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16) / 255);
  const [max, min] = [Math.max(r, g, b), Math.min(r, g, b)];
  const spread = max - min;
  const light = (max + min) / 2;
  if (spread < 0.1) return light > 0.9 ? "Weiß" : light > 0.65 ? "Hellgrau" : light > 0.35 ? "Grau" : light > 0.12 ? "Dunkelgrau" : "Schwarz";
  const hue = 60 * (max === r ? ((g - b) / spread + 6) % 6 : max === g ? (b - r) / spread + 2 : (r - g) / spread + 4);
  const warm = hue >= 12 && hue < 48;
  if (warm && light > 0.85) return "Creme";
  if (warm && light < 0.35) return "Braun";
  const names = [[12, "Rot"], [42, "Orange"], [68, "Gelb"], [165, "Grün"], [195, "Türkis"], [255, "Blau"], [290, "Violett"], [340, "Pink"], [361, "Rot"]];
  const name = names.find(([limit]) => hue < limit)[1];
  return light > 0.72 ? `Hell${name.toLowerCase()}` : light < 0.3 ? `Dunkel${name.toLowerCase()}` : name;
}

/** Füllt den Zettel. `picture` ist ein fertiges Canvas, ein Bild müsste der Browser vor dem Drucken erst noch laden. */
export function fillSheet(target, { name, plate }, plan, picture) {
  const { hoop, minutes, settings, colors, jumps } = plan.sheet;
  const [width, height] = plan.size_mm.map(german);

  const facts = make("table");
  const rows = [["Größe", `${width} × ${height} mm`], ["Rahmen", hoop.name], ["Stickzeit", `etwa ${minutes} min, ohne Garnwechsel`], ...settings];
  for (const [label, value] of rows) facts.append(make("tr", "", make("th", label), make("td", value)));

  const order = make("ol");
  for (const { color, stitches } of colors) {
    const swatch = make("span");
    swatch.className = "swatch";
    swatch.style.background = color;
    order.append(make("li", "", swatch, ` ${colorName(color)}, ${stitches} Stiche`));
  }

  const checks = make("ul");
  for (const text of [
    `Zeigt die Maschine ${width} × ${height} mm an? Dort nicht vergrößern oder verkleinern.`,
    "Stoff glatt eingespannt, nicht gedehnt, Maschen von oben nach unten?",
    "Muss das Motiv an der Maschine gedreht werden? Dann auch den Stoff gedreht einspannen.",
    ...(jumps ? [`Das Motiv hat ${jumps} Sprungfäden. Abschneiden an der Maschine einschalten, sonst später von Hand schneiden. `
      + "Bei kurzen Sprüngen, zum Beispiel zwischen Buchstaben, verlangt Brother dafür die goldfarbene Nadel 75/11."] : []),
    ...(plate ? [] : ["Zuerst auf einem Reststück gestickt?"]),
  ]) checks.append(make("li", text));

  target.replaceChildren(
    make("h1", plate ? `Testplatte ${plate}` : name.replace(/\.svg$/i, "")), picture, facts,
    ...(plate ? [make("p", "Garnfarbe frei wählbar, mit starkem Kontrast zum Stoff.")] : [make("h2", "Garnfolge"), order]), make("h2", "Vor dem Start"), checks,
    make("h2", "Notizen"), make("p", plate ? "Alle Ablesungen, dazu Stoff, Vlies, Garn und Nadel" : "Stoff, Vlies, Garn, was ist aufgefallen?"),
  );
}
