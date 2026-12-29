// Ansicht „Aufbau“: zeigt, wie die Formen gestickt werden, und ändert es auf Klick. Alle Punkte in Einheiten der SVG.

const $ = (id) => document.getElementById(id);
const NAMESPACE = "urn:truestitch";
const KINDS = { satin: "Satin", running: "Linie", fill: "Fläche" };

const kindOf = ({ stitch, kind }) => (stitch === "skip" ? stitch : kind); // ein Wunsch kann auch unerfüllt sein

/** Die SVG mit dieser Nacharbeit darin. Eine frühere wird ersetzt. */
export function withEdits(svg, edits) {
  for (const old of [...svg.getElementsByTagNameNS(NAMESPACE, "nacharbeit")]) old.remove();
  if (edits.length) {
    const node = svg.createElementNS(NAMESPACE, "nacharbeit");
    node.textContent = JSON.stringify(edits);
    const metadata = svg.querySelector("metadata") ?? svg.createElementNS("http://www.w3.org/2000/svg", "metadata");
    metadata.append(node);
    svg.documentElement.append(metadata);
  }
  return utf8(new XMLSerializer().serializeToString(svg)).buffer;
}

/** Ohne die Angabe am Anfang, denn sie nennt noch die Kodierung der alten Datei. Ohne sie gilt UTF-8. */
export const utf8 = (xml) => new TextEncoder().encode(xml.replace(/^\s*<\?xml[^>]*\?>/, ""));

/** Ob Nacharbeit in der SVG steht, auch wenn sie sich nicht sticken lässt. */
export function hasEdits(bytes) {
  const mark = new Uint8Array(bytes).subarray(0, 2).join();
  const encoding = { "255,254": "utf-16le", "254,255": "utf-16be" }[mark] ?? "utf-8";
  return new TextDecoder(encoding).decode(bytes).includes(NAMESPACE);
}

/** Punkte je Teilpfad aus einem Pfad, der nur aus Geraden besteht. */
const ringsOf = (d) => d.split("M").slice(1).map((ring) => ring.split("L").map((point) => point.split(" ").map(Number)));

const SHARP = 0.94; // Kosinus, ab dem ein Knick im Umriss als Ecke gilt

/** Nächste Ecke des Umrisses, die näher als `limit` liegt, sonst die nächste Stelle am Rand. */
export function onRim(d, [x, y], limit) {
  let [corner, cornerGap, edge, edgeGap] = [null, limit, null, Infinity];
  for (const closed of ringsOf(d)) {
    const ring = closed.slice(1); // der erste Punkt steht am Ende noch einmal
    ring.forEach((b, i) => {
      const [a, c] = [ring.at(i - 1), ring[(i + 1) % ring.length]];
      const [abx, aby, bcx, bcy] = [b[0] - a[0], b[1] - a[1], c[0] - b[0], c[1] - b[1]];
      const gap = Math.hypot(b[0] - x, b[1] - y);
      const isSharp = (abx * bcx + aby * bcy) / (Math.hypot(abx, aby) * Math.hypot(bcx, bcy)) < SHARP;
      if (isSharp && gap < cornerGap) [corner, cornerGap] = [b, gap];
      const share = Math.min(1, Math.max(0, ((x - a[0]) * abx + (y - a[1]) * aby) / (abx ** 2 + aby ** 2 || 1)));
      const at = [a[0] + share * abx, a[1] + share * aby];
      const way = Math.hypot(at[0] - x, at[1] - y);
      if (way < edgeGap) [edge, edgeGap] = [at, way];
    });
  }
  return corner ?? edge;
}

const rounded = (point) => point.map((value) => Number(value.toFixed(3)));

/**
 * `apply(edits)` übernimmt die Liste und rechnet neu, `setPick` fragt nach einer Stelle im Bild,
 * `pixels()` sagt, wie viele Bildschirmpixel ein mm hat.
 */
export function initParts({ element, apply, setPick, pixels }) {
  let plan = null;
  let chosen = null; // Index des gewählten Teils
  let isCutting = false;
  let current = []; // geltende Liste, auch wenn sich damit gerade nichts sticken lässt
  let past = []; // frühere Listen, für „Rückgängig“

  const toUnits = ([x, y]) => [plan.units[0] + x / plan.units[2], plan.units[1] + y / plan.units[2]];
  const near = (pixelCount) => pixelCount / pixels() / plan.units[2];
  const shapeOf = (index) => $("layer-parts").querySelector(`[data-part="${index}"]`);

  function change(edits) {
    if (plan || current.length) past.push(current);
    use(edits);
  }

  function use(edits) {
    current = edits;
    if (plan) plan.edits = edits; // schon vor der Antwort, sonst ginge beim schnellen Klicken etwas verloren
    apply(edits);
  }

  function show(newPlan) {
    if (isCutting) setPick(null);
    const last = plan?.parts[chosen];
    plan = newPlan;
    if (plan) current = plan.edits;
    // Nach einer Änderung bleibt derselbe Teil gewählt, auch wenn er jetzt anders zählt.
    draw();
    const index = last && plan ? plan.parts.findIndex(({ form }, i) => form === last.form && (!last.at || contains(i, last.at))) : -1;
    choose(index < 0 ? null : index);
  }

  function reset() { past = current = []; chosen = null; }

  function draw() {
    const group = $("layer-parts");
    group.replaceChildren();
    if (!plan) return;
    const [left, top, scale] = plan.units;
    group.setAttribute("transform", `scale(${scale}) translate(${-left} ${-top})`);
    for (const [index, part] of plan.parts.entries()) {
      const kind = kindOf(part);
      group.append(element("path", { d: part.outline, "data-part": index, class: `shape ${kind}` }));
      for (const d of part.columns) group.append(element("path", { d, class: "column" }));
      if (part.center) group.append(element("path", { d: part.center, class: "center" }));
      if (kind === "fill") group.append(rowsOf(part, index));
    }
    for (const [index, { corners }] of plan.parts.entries()) {
      for (const [at, mode] of corners) {
        const dot = element("path", { d: `M${at}h0`, class: `corner ${mode}` });
        dot.append(Object.assign(element("title", {}), {
          textContent: mode === "joined" ? "Naht läuft durch. Klick: teilen" : "Naht ist geteilt. Klick: durchlaufen lassen",
        }));
        group.append(element("path", { d: `M${at}h0`, class: "corner-edge" }), dot);
      }
    }
  }

  /** Ein paar Linien in Richtung der Reihen, auf die Form beschnitten. */
  function rowsOf({ outline, angle_deg: angle }, index) {
    const box = shapeOf(index).getBBox();
    const [x, y, size] = [box.x + box.width / 2, box.y + box.height / 2, Math.hypot(box.width, box.height) / 2];
    const step = 1.5 / plan.units[2];
    let d = "";
    for (let at = -size; at <= size; at += step) d += `M${x - size} ${y + at}h${2 * size}`;
    const clip = element("clipPath", { id: `rows-${index}` });
    clip.append(element("path", { d: outline, "clip-rule": "evenodd" }));
    const group = element("g", { "clip-path": `url(#rows-${index})` });
    group.append(clip, element("path", {
      d, class: "rows", transform: `rotate(${-(angle ?? plan.settings.fill_angle_deg)} ${x} ${y})`,
    }));
    return group;
  }

  const contains = (index, at) => shapeOf(index).isPointInFill(new DOMPoint(...at));

  const partAt = (at) => {
    const index = plan.parts.findLastIndex((_, i) => contains(i, at));
    return index < 0 ? null : index;
  };

  /** Klick im Bild: eine Ecke schaltet um, eine Form wird gewählt. */
  function pick(at) {
    if (!plan) return;
    const point = toUnits(at);
    const gap = ([x, y]) => Math.hypot(x - point[0], y - point[1]);
    const corners = plan.parts.flatMap(({ form, corners: own }) => own.map(([place, mode]) => ({ form, place, mode })))
      .sort((a, b) => gap(a.place) - gap(b.place));
    if (corners.length && gap(corners[0].place) < near(10)) toggle(corners[0]);
    else choose(partAt(point));
  }

  function toggle({ form, place, mode }) {
    const isHere = (edit) => edit.corner && edit.form === form && Math.hypot(edit.at[0] - place[0], edit.at[1] - place[1]) < near(10);
    const others = plan.edits.filter((edit) => !isHere(edit));
    const isManual = others.length < plan.edits.length; // dann gilt wieder die Automatik
    change(isManual ? others : [...others, { form, at: place, corner: mode === "joined" ? "split" : "joined" }]);
  }

  function choose(index) {
    chosen = index;
    for (const shape of $("layer-parts").querySelectorAll("[data-part]")) {
      shape.classList.toggle("chosen", Number(shape.dataset.part) === index);
    }
    $("cut-line").replaceChildren();
    const part = plan?.parts[index];
    $("undo").disabled = !past.length;
    for (const tool of ["part-kinds", "part-rows", "cut"]) $(tool).hidden = !part;
    $("part-name").textContent = part ? `Form „${part.form}“:` : "Form anklicken, um sie zu ändern.";
    if (!part) return;
    const isLine = !part.at;
    for (const button of $("part-kinds").children) {
      const { kind } = button.dataset;
      button.hidden = isLine && kind === "fill";
      button.setAttribute("aria-pressed", kind === (part.stitch ?? ""));
      if (!kind) button.textContent = part.stitch ? "Automatisch" : `Automatisch (${KINDS[part.kind]})`;
    }
    $("part-rows").hidden = kindOf(part) !== "fill";
    $("part-angle").value = part.angle_deg ?? "";
    $("part-angle").placeholder = plan.settings.fill_angle_deg;
    $("cut").hidden = isLine;
  }

  function setPart(values) {
    const { form, at } = plan.parts[chosen];
    const isStitching = (edit) => edit.form === form && !edit.cut && !edit.corner;
    // Was vor einem Schnitt oder für die ganze Form festgelegt ist, gilt auch für andere Teile und bleibt.
    const lastCut = plan.edits.findLastIndex((edit) => edit.form === form && edit.cut);
    const isHere = (edit, i) => i > lastCut && isStitching(edit)
      && (!at || (edit.at && contains(chosen, edit.at)));
    const others = plan.edits.filter((edit, i) => !isHere(edit, i));
    const isNeeded = Object.keys(values).length || others.some(isStitching);
    change(isNeeded ? [...others, { form, ...(at && { at }), ...values }] : others);
  }

  function startCut() {
    const { form, outline } = plan.parts[chosen];
    let first = null;
    const snapped = (at) => onRim(outline, toUnits(at), near(14));
    const hint = (text) => { $("part-name").textContent = text; };
    $("part-kinds").hidden = $("part-rows").hidden = true;
    const end = () => {
      isCutting = false;
      choose(chosen);
      $("cut").textContent = "Aufschneiden";
      $("cut").onclick = startCut;
    };
    const hover = (at) => {
      const point = snapped(at);
      $("cut-line").setAttribute("transform", $("layer-parts").getAttribute("transform"));
      $("cut-line").replaceChildren(element("path", { d: `M${first ?? point}L${point}` }), element("path", { d: `M${point}h0`, class: "end" }));
    };
    $("cut").textContent = "Nicht schneiden";
    $("cut").onclick = () => setPick(null);
    setPick((at) => {
      const point = rounded(snapped(at));
      if (!first) {
        first = point;
        return hint("Und jetzt auf die Stelle gegenüber.");
      }
      const line = [first, point];
      setPick(null);
      if (Math.hypot(line[0][0] - point[0], line[0][1] - point[1]) > 0) change([...plan.edits, { form, cut: line }]);
    }, { hover, end });
    isCutting = true;
    hint("Klick auf die erste Stelle am Rand. Ecken rasten ein.");
  }

  $("cut").onclick = startCut;
  for (const button of $("part-kinds").children) {
    button.addEventListener("click", () => setPart(button.dataset.kind ? { stitch: button.dataset.kind } : {}));
  }
  $("part-angle").addEventListener("change", () => {
    const { stitch } = plan.parts[chosen];
    const angle = $("part-angle").value;
    setPart({ ...(stitch && { stitch }), ...(angle !== "" && { angle_deg: Number(angle) }) });
  });
  const undo = () => { if (past.length) use(past.pop()); };
  $("undo").addEventListener("click", undo);
  addEventListener("keydown", (event) => {
    if (event.key === "z" && (event.ctrlKey || event.metaKey) && event.target.tagName !== "INPUT") undo();
  });
  $("reset-parts").addEventListener("click", () => change([]));

  return { show, reset, pick };
}
