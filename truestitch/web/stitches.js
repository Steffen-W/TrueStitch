// Rechnet mit Stichen, ohne die Seite anzufassen. Ein Stich ist [x, y, Befehl, Lage, Objekt].

const isNeedle = ([, , command]) => command === "stitch";

export const kindOf = ([, , command, layer]) =>
  command !== "stitch" ? "jumps" : layer === "underlay" || layer === "travel" ? "underlay" : "cover";

export const needlePoints = (blocks) => blocks.flatMap((block) => block.stitches.filter(isNeedle));

/** Fasst die Strecken einer Farbe zu einem Pfad je Art zusammen. Die Art bestimmt das Ziel der Strecke. */
export function paths(blocks) {
  const result = [];
  let last = null;
  for (const { color, stitches } of blocks) {
    const parts = new Map();
    let lastKind = null;
    for (const stitch of stitches) {
      const kind = kindOf(stitch);
      const point = `${stitch[0]} ${stitch[1]}`;
      if (!parts.has(kind)) parts.set(kind, []);
      const start = last === null ? "M" : kind === lastKind ? "L" : `M${last}L`;
      parts.get(kind).push(start + point);
      last = point;
      lastKind = kind;
    }
    for (const [kind, d] of parts) result.push({ color, kind, d: d.join("") });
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
