import { middle, nearest, needlePoints, paths } from "./stitches.js";

const $ = (id) => document.getElementById(id);
const view = $("view");
const mm = (value) => `${value.toFixed(2).replace(".", ",")} mm`;

let source = null; // { name, bytes, page_mm }
let plan = null;
let foreign = null; // andere Stickdatei: { blocks, middle, shift }
let box = [0, 0, 100, 100]; // sichtbarer Ausschnitt in mm: links, oben, Breite, Höhe
let running = null; // bricht die laufende Berechnung ab

// ---- Server ----

async function call(path, params, body, signal) {
  const response = await fetch(`/api/${path}?${new URLSearchParams(params)}`, body && {
    method: "POST", body, signal, headers: { "Content-Type": "application/octet-stream" },
  }).catch((error) => {
    throw signal?.aborted ? error : new Error("TrueStitch läuft nicht mehr. Bitte neu starten und diese Seite neu laden.");
  });
  if (response.status === 413) throw new Error("Die Datei ist zu groß, höchstens 20 MB gehen.");
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}));
    throw new Error(typeof detail === "string" ? detail : "Bitte die Eingaben prüfen.");
  }
  return response;
}

function settings() {
  const width = $("width").value;
  return { material: $("material").value, ...(width && { width_mm: width }) };
}

function say(text, isError = false) {
  $("message").textContent = text;
  $("message").classList.toggle("error", isError);
}

// ---- Arbeitsschritte ----

const STEPS = ["check", "stitches", "pes"];

/** Schritte vor `current` sind fertig, `state` gilt für `current` selbst. */
function showStep(current, state) {
  for (const item of $("steps").children) {
    const offset = STEPS.indexOf(item.dataset.step) - STEPS.indexOf(current);
    item.className = offset < 0 ? "done" : offset === 0 ? state : "";
  }
  document.body.classList.toggle("busy", state === "active");
}

async function showProgress(job, signal, state = "active") {
  const progress = await (await call("progress", { job })).json().catch(() => null);
  if (signal.aborted) return;
  const [step, done, total] = progress ?? ["check", 0, 0];
  showStep(step, state);
  if (step === "stitches") $("count").textContent = `(Form ${done + 1} von ${total})`;
}

// ---- Vorlage und Stiche ----

async function openSource(name, bytes) {
  running?.abort();
  $("download").disabled = true;
  // Als Bild eingebunden kann eine fremde SVG keine Skripte ausführen.
  const url = URL.createObjectURL(new Blob([bytes], { type: "image/svg+xml" }));
  const opened = source = { name, bytes, page_mm: null };
  opened.page_mm = await drawnSize(url);
  if (source !== opened) return URL.revokeObjectURL(url); // inzwischen wurde eine andere Datei geöffnet
  plan = null;
  $("svg-name").textContent = name;
  $("width").value = $("width").placeholder = "";
  URL.revokeObjectURL($("layer-source").getAttribute("href"));
  for (const id of ["layer-source", "missing-source"]) $(id).setAttribute("href", url);
  draw();
  fit();
  await update();
  fit();
}

/** Größe laut Browser. So ist die Zeichnung sofort zu sehen, und auch dann, wenn sie sich nicht sticken lässt. */
async function drawnSize(url) {
  const image = new Image();
  image.src = url;
  await image.decode().catch(() => {});
  return [image.naturalWidth, image.naturalHeight].map((pixels) => pixels * 25.4 / 96);
}

async function update() {
  if (!source) return;
  running?.abort();
  const mine = running = new AbortController();
  const job = `${Math.random()}`;
  $("download").disabled = true;
  $("count").textContent = "";
  showStep("check", "active");
  say("Wird umgerechnet. Große Flächen brauchen etwas Zeit …");
  const polling = new AbortController(); // eine späte Antwort darf das Ergebnis nicht überschreiben
  const timer = setInterval(() => showProgress(job, polling.signal).catch(() => {}), 200);
  const stopPolling = () => { clearInterval(timer); polling.abort(); };
  try {
    plan = await (await call("plan", { job, ...settings() }, source.bytes, mine.signal)).json();
    plan.middle = middle(plan.blocks);
  } catch (error) {
    if (mine.signal.aborted) return; // inzwischen kam eine neuere Eingabe
    stopPolling();
    await showProgress(job, mine.signal, "failed").catch(() => showStep("check", "failed"));
    if (mine.signal.aborted) return;
    plan = null;
    draw();
    say(error.message, true);
    return;
  } finally {
    stopPolling();
  }
  showStep("pes", "done");
  $("count").textContent = "";
  $("width").placeholder = plan.page_mm[0].toFixed(1).replace(".", ",");
  const stitches = needlePoints(plan.blocks).length;
  const [width, height] = plan.size_mm.map((v) => v.toFixed(1).replace(".", ","));
  say(`Fertig: ${width} × ${height} mm, ${stitches} Stiche, ${plan.blocks.length} ${plan.blocks.length === 1 ? "Farbe" : "Farben"}`);
  $("download").disabled = false;
  draw();
}

// ---- Zeichnen ----

function element(tag, attributes) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

const pageSize = () => plan?.page_mm ?? source?.page_mm ?? [0, 0];

function draw() {
  for (const name of ["cover", "underlay", "jumps", "points"]) $(`layer-${name}`).replaceChildren();
  $("uncovered-stitches").replaceChildren();
  resetRuler();

  const [width, height] = pageSize();
  for (const id of ["page", "layer-source", "missing-source", "uncovered", "uncovered-page"]) {
    $(id).setAttribute("width", width);
    $(id).setAttribute("height", height);
  }
  if (plan) {
    for (const { color, kind, d } of paths(plan.blocks)) {
      $(`layer-${kind}`).append(element("path", { d, ...(kind === "cover" && { stroke: color }) }));
      if (kind === "cover") $("uncovered-stitches").append(element("path", { d }));
    }
    const dots = needlePoints(plan.blocks).map(([x, y]) => `M${x} ${y}h0`).join("");
    $("layer-points").append(element("path", { d: dots }));
  }
  $("objects").replaceChildren(...(plan?.objects ?? []).map(row));
  drawForeign();
}

function row({ id, type, target_width_mm: target, pull_comp_mm_per_side: comp }) {
  const tr = document.createElement("tr");
  const needle = type === "satin" ? mm(target + 2 * comp) : { running: "Laufstich", fill: "Füllstich" }[type];
  for (const text of [id, target === null ? "–" : mm(target), needle]) tr.insertCell().textContent = text;
  return tr;
}

function drawForeign() {
  const parts = foreign ? paths(foreign.blocks).filter(({ kind }) => kind === "cover") : [];
  $("layer-foreign").replaceChildren(...parts.map(({ d }) => element("path", { d })));
  moveForeign();
}

/** Legt die andere Datei mittig auf das Motiv, verschoben um die Eingaben. */
function moveForeign() {
  if (!foreign) return;
  const to = plan?.middle ?? [0, 0];
  foreign.shift = [0, 1].map((axis) => to[axis] - foreign.middle[axis] + Number($(["shift-x", "shift-y"][axis]).value));
  $("layer-foreign").setAttribute("transform", `translate(${foreign.shift})`);
}

// ---- Ausschnitt ----

function show() {
  view.setAttribute("viewBox", box.join(" "));
}

function fit() {
  const [width, height] = pageSize().map((side) => side || 100);
  const margin = Math.max(width, height) * 0.05;
  box = [-margin, -margin, width + 2 * margin, height + 2 * margin];
  show();
}

/** Bildschirmpunkt in mm */
function toDrawing(event) {
  const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(view.getScreenCTM().inverse());
  return [point.x, point.y];
}

view.addEventListener("wheel", (event) => {
  event.preventDefault();
  const width = Math.min(1000, Math.max(1, box[2] * 1.0015 ** event.deltaY));
  const factor = width / box[2];
  const [x, y] = toDrawing(event);
  box = [x - (x - box[0]) * factor, y - (y - box[1]) * factor, width, box[3] * factor];
  show();
}, { passive: false });

let grip = null;
view.addEventListener("pointerdown", (event) => {
  if (measuring) return measure(toDrawing(event));
  grip = toDrawing(event);
  view.setPointerCapture(event.pointerId);
});
view.addEventListener("pointermove", (event) => {
  if (!grip) return;
  const [x, y] = toDrawing(event);
  box[0] += grip[0] - x;
  box[1] += grip[1] - y;
  show();
});
for (const name of ["pointerup", "pointercancel"]) view.addEventListener(name, () => { grip = null; });

// ---- Messen: rastet auf den nächsten Einstich ein ----

let measuring = false;
let ruler = [];

function resetRuler() {
  ruler = [];
  $("ruler").replaceChildren();
  $("distance").textContent = measuring ? "Ersten Punkt anklicken" : "";
}

function measure(at) {
  if (ruler.length === 2) ruler = [];
  ruler.push(snap(at));
  const [a, b = a] = ruler;
  $("ruler").replaceChildren(element("path", { d: `M${a} L${b}` }));
  $("distance").textContent = ruler.length === 2 ? mm(Math.hypot(b[0] - a[0], b[1] - a[1])) : "Zweiten Punkt anklicken";
}

/** Nächster sichtbarer Einstich, sonst die angeklickte Stelle. */
function snap(at) {
  const shown = (name) => document.querySelector(`[data-layer=${name}]`).checked;
  const kinds = new Set(["cover", "underlay"].filter(
    (kind) => shown("points") || (kind === "cover" ? $("blend").value > 0 : shown(kind)),
  ));
  const limit = 12 / view.getScreenCTM().a; // 12 Bildschirmpixel
  const candidates = [plan && nearest(plan.blocks, kinds, at, limit)];
  if (foreign && shown("foreign")) {
    const [dx, dy] = foreign.shift;
    const found = nearest(foreign.blocks, new Set(["cover"]), [at[0] - dx, at[1] - dy], limit);
    candidates.push(found && [found[0] + dx, found[1] + dy]);
  }
  const distance = ([x, y]) => Math.hypot(x - at[0], y - at[1]);
  return candidates.filter(Boolean).sort((a, b) => distance(a) - distance(b))[0] ?? at;
}

$("measure").addEventListener("click", () => {
  measuring = !measuring;
  resetRuler();
  $("measure").setAttribute("aria-pressed", measuring);
  view.classList.toggle("measuring", measuring);
});

// ---- Bedienung ----

async function openForeign(file) {
  try {
    const { blocks } = await (await call("read", { name: file.name }, await file.arrayBuffer())).json();
    foreign = { blocks, middle: middle(blocks), shift: [0, 0] };
  } catch (error) {
    return say(error.message, true);
  }
  $("foreign-name").textContent = file.name;
  document.querySelector("[data-layer=foreign]").parentElement.hidden = false;
  drawForeign();
}

async function open(file) {
  if (!file) return;
  if (file.name.toLowerCase().endsWith(".svg")) await openSource(file.name, await file.arrayBuffer());
  else await openForeign(file);
}

for (const id of ["svg-file", "foreign-file"]) {
  $(id).addEventListener("change", async (event) => {
    await open(event.target.files[0]);
    event.target.value = ""; // sonst ließe sich dieselbe Datei nach einer Änderung nicht erneut wählen
  });
}
addEventListener("dragover", (event) => { event.preventDefault(); document.body.classList.add("dropping"); });
addEventListener("dragleave", (event) => { if (!event.relatedTarget) document.body.classList.remove("dropping"); });
addEventListener("drop", async (event) => {
  event.preventDefault();
  document.body.classList.remove("dropping");
  for (const file of [...event.dataTransfer.files]) await open(file);
});

$("width").addEventListener("change", async () => { await update(); fit(); });
$("material").addEventListener("change", update);
$("fit").addEventListener("click", fit);
$("cancel").addEventListener("click", () => {
  running?.abort();
  plan = null;
  draw();
  showStep("check", "");
  $("count").textContent = "";
  say("Abgebrochen. Zum Fortsetzen Breite oder Stoff ändern oder die SVG neu öffnen.");
});
for (const id of ["shift-x", "shift-y"]) $(id).addEventListener("input", moveForeign);
$("blend").addEventListener("input", showLayers);
for (const box of document.querySelectorAll("[data-layer]")) box.addEventListener("change", showLayers);

function showLayers() {
  for (const { dataset, checked } of document.querySelectorAll("[data-layer]")) {
    $(`layer-${dataset.layer}`).style.display = checked ? "" : "none";
  }
  // In der Mitte ist beides voll zu sehen, zu den Enden hin blendet jeweils eines aus.
  const blend = $("blend").value / 50;
  $("layer-source").style.opacity = 2 - blend;
  $("layer-cover").style.opacity = blend;
}

$("download").addEventListener("click", () => {
  const link = document.createElement("a");
  link.href = `data:application/octet-stream;base64,${plan.pes}`;
  link.download = source.name.replace(/\.svg$/i, "") + ".pes";
  link.click();
});

// ---- Start mit dem Testmotiv ----

showLayers();
const materials = await (await call("materials", {})).json();
for (const [id, label] of Object.entries(materials.labels)) {
  $("material").add(new Option(label, id, false, id === materials.default));
}
const example = await (await call("example", {})).arrayBuffer();
if (!source) await openSource("truestitch.svg", example); // eine schon hineingezogene Datei geht vor
