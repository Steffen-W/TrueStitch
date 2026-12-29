// Rechnet mit Stichen, ohne die Seite anzufassen. Ein Stich ist [x, y, Befehl, Lage, Objekt].

const isNeedle = ([, , command]) => command === "stitch";

export const kindOf = ([, , command, layer]) =>
  command !== "stitch" ? "jumps" : layer === "underlay" || layer === "travel" ? "underlay" : "cover";

export const needlePoints = (blocks) => blocks.flatMap((block) => block.stitches.filter(isNeedle));

/** Fasst die Strecken einer Art zu einem Pfad je Farbe zusammen. Die Art bestimmt das Ziel der Strecke. */
export function paths(blocks, kind) {
  const result = [];
  let last = null;
  for (const { color, stitches } of blocks) {
    const d = [];
    let isOpen = false;
    for (const stitch of stitches) {
      const isWanted = kindOf(stitch) === kind;
      if (isWanted) d.push(`${last === null ? "M" : isOpen ? "L" : `M${last[0]} ${last[1]}L`}${stitch[0]} ${stitch[1]}`);
      last = stitch;
      isOpen = isWanted;
    }
    if (d.length) result.push({ color, d: d.join("") });
  }
  return result;
}

/** Mitte aller Einstiche. */
export function middle(blocks) {
  const [min, max] = [[Infinity, Infinity], [-Infinity, -Infinity]];
  for (const { stitches } of blocks) {
    for (const stitch of stitches) {
      if (!isNeedle(stitch)) continue;
      for (const axis of [0, 1]) {
        min[axis] = Math.min(min[axis], stitch[axis]);
        max[axis] = Math.max(max[axis], stitch[axis]);
      }
    }
  }
  return [0, 1].map((axis) => (min[axis] + max[axis]) / 2);
}

/** Nächster Einstich der sichtbaren Arten, der näher als `limit` liegt, sonst null. */
export function nearest(blocks, kinds, [x, y], limit) {
  let best = null;
  let distance = limit ** 2;
  for (const { stitches } of blocks) {
    for (const stitch of stitches) {
      const d = (stitch[0] - x) ** 2 + (stitch[1] - y) ** 2;
      if (d < distance && isNeedle(stitch) && kinds.has(kindOf(stitch))) [best, distance] = [[stitch[0], stitch[1]], d];
    }
  }
  return best;
}

/** Matrix, die zwei Punkte auf zwei andere legt: schieben, drehen, vergrößern, aber nicht verzerren. */
export function alignment([a, b], [toA, toB]) {
  const [x, y, toX, toY] = [b[0] - a[0], b[1] - a[1], toB[0] - toA[0], toB[1] - toA[1]];
  const length = x * x + y * y;
  const [cos, sin] = [(x * toX + y * toY) / length, (x * toY - y * toX) / length];
  return [cos, sin, -sin, cos, toA[0] - cos * a[0] + sin * a[1], toA[1] - sin * a[0] - cos * a[1]];
}

/** Name ohne Endung, nur mit Zeichen, die die Stickmaschine anzeigen kann. */
export function fileName(name) {
  const spelled = { ä: "ae", ö: "oe", ü: "ue", ß: "ss", Ä: "Ae", Ö: "Oe", Ü: "Ue" };
  const plain = name.replace(/\.svg$/i, "").replace(/[äöüßÄÖÜ]/g, (letter) => spelled[letter]);
  return plain.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/[^A-Za-z0-9_-]+/g, "_").replace(/^_+|_+$/g, "") || "motiv";
}
