import { initCalibration } from "./calibration.js";
import { fillSheet } from "./sheet.js";
import { alignment, fileName, middle, nearest, needlePoints, paths } from "./stitches.js";
import { THREAD_MM, drawFabric, drawThreads, threads } from "./twin.js";

const $ = (id) => document.getElementById(id);
const view = $("view");
const german = (value, digits) => value.toFixed(digits).replace(".", ",");
const mm = (value) => `${german(value, 2)} mm`;

let source = null; // { name, bytes, plate, page_mm }, plate: Nummer der Testplatte oder null
let motif = null; // das eigene Motiv, solange eine Testplatte zu sehen ist: { name, bytes, width }
let plan = null;
// Bild der fertigen Stickerei: { plate, matrix, good, points, targets }. Einheit im Motiv ist die Breite der Zeichenfläche,
// so geht das Foto bei neuer Breite mit. `good`: letzte fertige Ausrichtung.
let photo = null;
let loadingPhoto = null; // zuletzt gewähltes Foto, solange der Browser es noch liest: { plate }
let foreign = null; // andere Stickdatei: { blocks, middle, shift }
let box = [0, 0, 100, 100]; // sichtbarer Ausschnitt in mm: links, oben, Breite, Höhe
let running = null; // bricht die laufende Berechnung ab

// ---- Server ----

async function call(path, params, body, signal, type = "application/octet-stream") {
  const response = await fetch(`/api/${path}?${new URLSearchParams(params)}`, body && {
    method: "POST", body, signal, headers: { "Content-Type": type },
  }).catch((error) => {
    throw signal?.aborted ? error : new Error("TrueStitch läuft nicht mehr. Bitte neu starten und diese Seite neu laden.");
  });
  if (response.status === 413) throw new Error("Die Datei ist zu groß, höchstens 20 MB gehen.");
  if (response.status >= 500) throw new Error("In TrueStitch ist etwas schiefgegangen. Bitte neu starten und diese Seite neu laden.");
  if (!response.ok) {
    const { detail, fitting_width_mm: fittingWidth } = await response.json().catch(() => ({}));
    const text = typeof detail === "string" ? detail : "Bitte die Eingaben prüfen.";
    throw Object.assign(new Error(text), { status: response.status, fittingWidth });
  }
  return response;
}

const settingFields = [...document.querySelectorAll("[data-setting]")];

/** Alles, wovon die Stiche außer der Zeichnung abhängen. */
function options() {
  const material = $("material").value;
  if (source.plate) return { material, plate: source.plate };
  const width = $("width").value;
  const chosen = settingFields.filter((field) => (field.type === "checkbox" ? !field.checked : field.value !== ""))
    .map((field) => [field.dataset.setting, field.type === "checkbox" ? false : field.value]);
  $("settings-changed").hidden = chosen.length === 0;
  return { material, ...(width && { width_mm: width }), ...Object.fromEntries(chosen) };
}

function say(text, isError = false) {
  $("message").textContent = text;
  $("message").classList.toggle("error", isError);
}

/** Sagt mitten im Bild, warum es keine Stickerei gibt, und bietet an, was TrueStitch selbst beheben kann. */
function showNotice({ message, fittingWidth }) {
  $("notice").querySelector("p").textContent = message;
  $("shrink").textContent = `Auf ${fittingWidth} mm Breite verkleinern`;
  $("shrink").onclick = () => {
    $("width").value = fittingWidth;
    $("width").dispatchEvent(new Event("change"));
  };
  $("shrink").hidden = !fittingWidth;
  $("notice").hidden = false;
  $("notice").scrollIntoView({ block: "nearest" }); // auf schmalen Bildschirmen liegt das Bild weiter unten
}

// ---- Arbeitsschritte ----

const STEPS = ["check", "stitches", "pes"];

/** Schritte vor `current` sind fertig, `state` gilt für `current` selbst. */
function showStep(current, state) {
  for (const item of $("steps").children) {
    const offset = STEPS.indexOf(item.dataset.step) - STEPS.indexOf(current);
    item.className = offset < 0 ? "done" : offset === 0 ? state : "";
  }
  $("notice").hidden = true;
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

async function openSource(name, bytes, { plate = null, width = "" } = {}) {
  running?.abort();
  setReady(false);
  // Als Bild eingebunden kann eine fremde SVG keine Skripte ausführen.
  const url = URL.createObjectURL(new Blob([bytes], { type: "image/svg+xml" }));
  const opened = source = { name, bytes, plate, page_mm: null };
  if (!plate) removePhoto(); // bei Testplatten entscheidet startPlate
  $("width").value = width;
  $("width").placeholder = "";
  opened.page_mm = await drawnSize(url);
  if (source !== opened) return URL.revokeObjectURL(url); // inzwischen wurde eine andere Datei geöffnet
  plan = null;
  if (!plate) $("svg-name").textContent = name;
  URL.revokeObjectURL($("layer-source").getAttribute("href"));
  for (const id of ["layer-source", "missing-source"]) $(id).setAttribute("href", url);
  draw();
  fit();
  await update();
  if (!$("pointer").childElementCount) fit(); // sonst sieht sich inzwischen jemand eine Stelle an
}

/** Ohne gültiges Ergebnis darf auch das alte nicht mehr herunterladbar sein. */
function clearPlan(text, isError = false) {
  plan = null;
  setReady(false);
  draw();
  showStep("check", "");
  $("count").textContent = "";
  say(text, isError);
}

function setReady(isReady) {
  for (const id of ["download", "print"]) $(id).disabled = !isReady;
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
  const wrong = source.plate ? null : [$("width"), ...settingFields].find((field) => !field.checkValidity());
  if (wrong) {
    clearPlan("Bitte die markierte Eingabe korrigieren.", true);
    if (settingFields.includes(wrong)) $("settings").open = true;
    wrong.reportValidity();
    return;
  }
  const mine = running = new AbortController();
  const job = `${Math.random()}`;
  setReady(false);
  $("count").textContent = "";
  showStep("check", "active");
  say("Wird umgerechnet. Große Flächen brauchen etwas Zeit …");
  const polling = new AbortController(); // eine späte Antwort darf das Ergebnis nicht überschreiben
  const timer = setInterval(() => showProgress(job, polling.signal).catch(() => {}), 200);
  const stopPolling = () => { clearInterval(timer); polling.abort(); };
  try {
    const answer = await (await call("plan", { job, ...options() }, source.bytes, mine.signal)).json();
    if (mine.signal.aborted) return;
    plan = answer;
    plan.middle = middle(plan.blocks);
  } catch (error) {
    if (mine.signal.aborted) return; // inzwischen kam eine neuere Eingabe
    stopPolling();
    await showProgress(job, mine.signal, "failed").catch(() => showStep("check", "failed"));
    if (mine.signal.aborted) return;
    plan = null;
    draw();
    say("");
    showNotice(error);
    return;
  } finally {
    stopPolling();
  }
  showStep("pes", "done");
  $("count").textContent = "";
  $("width").placeholder = german(plan.page_mm[0], 1);
  for (const field of settingFields) field.placeholder = `${plan.settings[field.dataset.setting]}`.replace(".", ",");
  const [width, height] = plan.size_mm.map((side) => german(side, 1));
  const colors = plan.blocks.length === 1 ? "1 Farbe" : `${plan.blocks.length} Farben`;
  const count = plan.sheet.colors.reduce((sum, { stitches }) => sum + stitches, 0);
  say(`Fertig: ${width} × ${height} mm, ${count} Stiche, ${colors}, Rahmen ${plan.sheet.hoop.name}`);
  setReady(true);
  draw();
}

// ---- Zeichnen ----

function element(tag, attributes) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

const pageSize = () => plan?.page_mm ?? source?.page_mm ?? [0, 0];

const filled = new Set(); // Ebenen, die den aktuellen Plan schon zeigen

/** Füllt eine Ebene erst, wenn sie zu sehen ist, das spart bei großen Motiven Zeit. Je nach Ansicht blendet style.css sie aus. */
function fillLayer(name) {
  const layer = $(`layer-${name}`);
  if (!plan || filled.has(name) || getComputedStyle(layer).display === "none") return;
  filled.add(name);
  const lines = name === "points" ? [{ d: needlePoints(plan.blocks).map(([x, y]) => `M${x} ${y}h0`).join("") }] : paths(plan.blocks, name);
  layer.append(...lines.map(({ color, d }) => element("path", { d, ...(name === "cover" && { stroke: color }) })));
}

function draw() {
  filled.clear();
  for (const name of ["cover", "underlay", "jumps", "points", "hoop"]) $(`layer-${name}`).replaceChildren();
  resetRuler();

  const [width, height] = pageSize();
  for (const id of ["page", "layer-source", "missing-source", "uncovered", "uncovered-page"]) {
    $(id).setAttribute("width", width);
    $(id).setAttribute("height", height);
  }
  if (plan) {
    const { center_mm: [x, y], field_mm: [across, down] } = plan.sheet.hoop;
    $("layer-hoop").append(element("rect", { x: x - across / 2, y: y - down / 2, width: across, height: down, rx: 4 }));
  }
  placePhoto();
  showLayers();
  $("objects").replaceChildren(...(plan?.objects ?? []).map(row));
  showFindings(plan ? [...(plan.sheet.hoop.is_tight ? [TIGHT] : []), ...plan.findings] : []);
  sewTwin();
  drawForeign();
}

function row({ id, type, target_width_mm: target, pull_comp_mm_per_side: comp, pull_comp_source: origin }) {
  const tr = document.createElement("tr");
  const needle = type === "satin" ? mm(target + 2 * comp) : { running: "Laufstich", fill: "Füllstich" }[type];
  const extra = type === "running" ? "–" : `${origin === "calibration" ? "" : "≈ "}${mm(2 * comp)}`;
  for (const text of [id, target === null ? "–" : mm(target), needle, extra]) tr.insertCell().textContent = text;
  return tr;
}

const SHOWN_FINDINGS = 3; // mehr auf einmal liest niemand

const TIGHT = {
  text: "Das Motiv reicht bis dicht an den Rand des Rahmens.",
  advice: "Bitte etwas kleiner sticken, sonst passt es vielleicht nicht.",
  places: [],
};

function showFindings(findings, limit = SHOWN_FINDINGS) {
  const items = findings.slice(0, limit).map(({ text, advice, places }) => {
    const item = document.createElement("li");
    item.append(Object.assign(document.createElement("strong"), { textContent: text }), ` ${advice}`);
    if (places.length) {
      let next = 0;
      const button = Object.assign(document.createElement("button"), {
        textContent: places.length === 1 ? "Stelle zeigen" : `${places.length} Stellen zeigen`,
      });
      button.addEventListener("click", () => {
        const { left, top, right, bottom } = places[next];
        next = (next + 1) % places.length;
        focus([left, top, right, bottom]);
      });
      item.append(button);
    }
    return item;
  });
  if (findings.length > limit) {
    const more = Object.assign(document.createElement("button"), { textContent: `${findings.length - limit} weitere Hinweise` });
    more.addEventListener("click", () => showFindings(findings, Infinity));
    items.push(Object.assign(document.createElement("li"), {}));
    items.at(-1).append(more);
  }
  $("findings").replaceChildren(...items);
}

function drawForeign() {
  const parts = foreign ? paths(foreign.blocks, "cover") : [];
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
  moveTwin();
}

function fit() {
  const [width, height] = pageSize().map((side) => side || 100);
  const margin = Math.max(width, height) * 0.05;
  box = [-margin, -margin, width + 2 * margin, height + 2 * margin];
  if (plan && isShown("hoop")) {
    const { center_mm: [x, y], field_mm: [across, down] } = plan.sheet.hoop;
    box = [x - across / 2 - 5, y - down / 2 - 5, across + 10, down + 10];
  }
  $("pointer").replaceChildren();
  show();
}

/** Zeigt eine Stelle groß und umrandet sie. `line`: zusätzliche Linie, zum Beispiel ein Strich der Skala. */
function focus([left, top, right, bottom], line = null) {
  const size = Math.max(right - left, bottom - top, 4);
  const margin = size * 0.4;
  box = [(left + right - size) / 2 - margin, (top + bottom - size) / 2 - margin, size + 2 * margin, size + 2 * margin];
  const frame = element("rect", { x: left - 0.5, y: top - 0.5, width: right - left + 1, height: bottom - top + 1, rx: 0.5 });
  $("pointer").replaceChildren(frame, ...(line ? [element("path", { d: `M${line[0]} L${line[1]}` })] : []));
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

const CLICK_PIXELS = 4; // so weit darf die Hand beim Klicken zittern
let grip = null;
let pressed = null; // Bildschirmpunkt, solange es noch ein Klick werden kann
let pick = null; // bekommt angeklickte Stellen: measure, align oder niemand

function setPick(handler) {
  pick = handler;
  $("measure").setAttribute("aria-pressed", pick === measure);
  view.classList.toggle("picking", pick !== null);
  resetRuler();
}

view.addEventListener("pointerdown", (event) => {
  grip = toDrawing(event);
  pressed = pick && [event.clientX, event.clientY];
  view.setPointerCapture(event.pointerId);
});
view.addEventListener("pointermove", (event) => {
  if (!grip) return;
  if (pressed && Math.hypot(event.clientX - pressed[0], event.clientY - pressed[1]) <= CLICK_PIXELS) return;
  pressed = null;
  const [x, y] = toDrawing(event);
  box[0] += grip[0] - x;
  box[1] += grip[1] - y;
  show();
});
view.addEventListener("pointerup", () => { if (pressed) pick?.(grip); });
for (const name of ["pointerup", "pointercancel"]) view.addEventListener(name, () => { grip = pressed = null; });

// ---- Garnbild: der digitale Zwilling ----

const canvas = $("twin");
let look = "thread"; // "thread": Garnbild, "stitches": Stiche als Linien
let sewn = null; // Fäden nach dem Zusammenziehen
let painted = null; // Ausschnitt, den das Bild gerade zeigt
let repaint = 0;

/** Berechnet die Fäden neu, nötig bei anderen Stichen oder anderem Stoffzug. */
function sewTwin() {
  sewn = plan && threads(plan.blocks, shrinkOf(plan.objects), $("pull").value / 100);
  paintTwin();
  showUncovered();
}

/** Was die Fäden nach dem Zusammenziehen bedecken, ist keine fehlende Stelle. */
function showUncovered() {
  if (!isShown("missing")) return;
  let d = "";
  for (let i = 0; i < (sewn?.length ?? 0); i++) d += `M${sewn.x0[i]} ${sewn.y0[i]}L${sewn.x1[i]} ${sewn.y1[i]}`;
  $("uncovered-stitches").replaceChildren(element("path", { d }));
}

/** Weg jeder Kante nach innen. Ohne Stoffzug stünde das Garn um seine eigene Dicke über. */
function shrinkOf(objects) {
  const pulled = objects.filter(({ type }) => type !== "running");
  return Object.fromEntries(pulled.map(({ id, deviation_mm: deviation }) => [id, Math.max(0, (THREAD_MM - deviation) / 2)]));
}

/** Der gewählte Stoff in der gewählten Farbe. */
function drawGround(context, at) {
  drawFabric(context, at, $("fabric").value, !$("material").value.startsWith("webstoff"));
}

function paintTwin() {
  clearTimeout(repaint);
  const size = view.getBoundingClientRect();
  if (look !== "thread" || !size.width) return;
  const density = devicePixelRatio;
  const matrix = view.getScreenCTM();
  painted = { left: (size.left - matrix.e) / matrix.a, top: (size.top - matrix.f) / matrix.d, scale: matrix.a };
  const [width, height] = [size.width, size.height].map((side) => Math.round(side * density));
  if (canvas.width !== width) canvas.width = width; // auch derselbe Wert legte das Bild neu an
  if (canvas.height !== height) canvas.height = height;
  canvas.style.transform = "";
  const context = canvas.getContext("2d");
  const at = { ...painted, scale: painted.scale * density };
  drawGround(context, at);
  if (sewn) drawThreads(context, at, sewn, Math.round(sewn.length * $("progress").value / 1000));
}

/** Beim Schieben und Zoomen wandert erst das fertige Bild mit, gezeichnet wird kurz danach. */
function moveTwin() {
  if (look !== "thread" || !painted) return;
  const size = view.getBoundingClientRect();
  const matrix = view.getScreenCTM();
  const zoom = matrix.a / painted.scale;
  const x = painted.left * matrix.a + matrix.e - size.left;
  const y = painted.top * matrix.d + matrix.f - size.top;
  canvas.style.transform = `translate(${x}px, ${y}px) scale(${zoom})`;
  clearTimeout(repaint);
  repaint = setTimeout(paintTwin, 60);
}

new ResizeObserver(paintTwin).observe(view);

/** Höchstens einmal je Bild, auch wenn ein Regler viel öfter meldet. */
function oncePerFrame(work) {
  let isWaiting = false;
  return () => {
    if (isWaiting) return;
    isWaiting = true;
    requestAnimationFrame(() => { isWaiting = false; work(); });
  };
}
const sewSoon = oncePerFrame(sewTwin);
const paintSoon = oncePerFrame(paintTwin);
$("pull").addEventListener("input", () => { $("pull-value").textContent = `${$("pull").value} %`; sewSoon(); });
for (const id of ["progress", "fabric"]) $(id).addEventListener("input", paintSoon);

function setLook(name) {
  look = name;
  for (const button of document.querySelectorAll("[data-view]")) button.setAttribute("aria-pressed", button.dataset.view === name);
  for (const part of document.querySelectorAll("[data-in-view]")) part.hidden = part.dataset.inView !== name;
  document.body.classList.toggle("thread", name === "thread");
  $("blend").value = name === "thread" ? 100 : 50;
  showLayers();
  resetRuler();
  paintTwin();
}
for (const button of document.querySelectorAll("[data-view]")) button.addEventListener("click", () => setLook(button.dataset.view));

// ---- Messen ----

let ruler = [];

function resetRuler() {
  ruler = [];
  $("ruler").replaceChildren();
  $("distance").textContent = pick === measure ? "Ersten Punkt anklicken" : "";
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
  if (look === "thread") return at; // dort sieht man Garnkanten, und die liegen neben den Einstichen
  const kinds = new Set(["cover", "underlay"].filter(
    (kind) => isShown("points") || (kind === "cover" ? $("blend").value > 0 : isShown(kind)),
  ));
  const limit = 12 / view.getScreenCTM().a; // 12 Bildschirmpixel
  const candidates = [plan && nearest(plan.blocks, kinds, at, limit)];
  if (foreign && isShown("foreign") && !source?.plate) {
    const [dx, dy] = foreign.shift;
    const found = nearest(foreign.blocks, new Set(["cover"]), [at[0] - dx, at[1] - dy], limit);
    candidates.push(found && [found[0] + dx, found[1] + dy]);
  }
  const distance = ([x, y]) => Math.hypot(x - at[0], y - at[1]);
  return candidates.filter(Boolean).sort((a, b) => distance(a) - distance(b))[0] ?? at;
}

$("measure").addEventListener("click", () => {
  if (pick === align) stopAligning();
  setPick(pick === measure ? null : measure);
});

// ---- Foto ----

const ALIGN_STEPS = [
  "1 von 4: Klick im Foto auf eine gut erkennbare Stelle, zum Beispiel eine Ecke.",
  "2 von 4: Klick jetzt in der Stickerei auf dieselbe Stelle.",
  "3 von 4: Klick im Foto auf eine zweite Stelle, möglichst weit weg von der ersten.",
  "4 von 4: Und dieselbe Stelle in der Stickerei.",
];
const CLOSEST_MM = 2; // näher beieinander legen zwei Punkte die Richtung nicht mehr fest

/** Nummer der gewählten Testplatte, auch solange sie noch lädt. */
const chosenPlate = () => document.querySelector(".calibrating [data-plate][aria-pressed=true]")?.dataset.plate;

async function openPhoto(file) {
  const url = URL.createObjectURL(file);
  const opened = loadingPhoto = { plate: chosenPlate() };
  const image = new Image();
  image.src = url;
  const isReadable = await image.decode().then(() => true, () => false);
  if (loadingPhoto !== opened) return URL.revokeObjectURL(url); // inzwischen gilt ein anderes Foto oder Motiv
  if (!isReadable) {
    loadingPhoto = null;
    URL.revokeObjectURL(url);
    return say(`„${file.name}“ kann der Browser nicht anzeigen. Es gehen Motive als SVG, Fotos als JPG oder PNG und Stickdateien als PES, DST, EXP, JEF oder VP3.`, true);
  }
  removePhoto();
  const size = [image.naturalWidth, image.naturalHeight];
  const page = [1, (pageSize()[1] || pageWidth()) / pageWidth()];
  const scale = Math.min(page[0] / size[0], page[1] / size[1]);
  photo = { plate: opened.plate, good: [scale, 0, 0, scale, ...page.map((side, axis) => (side - scale * size[axis]) / 2)] };
  for (const [name, value] of [["width", size[0]], ["height", size[1]], ["href", url]]) $("photo").setAttribute(name, value);
  $("photo-name").textContent = file.name;
  $("photo-blend").parentElement.hidden = $("photo-actions").hidden = false;
  $("photo-tools").open = true; // nach dem Hineinziehen sollen die Knöpfe dazu zu sehen sein
  startAligning();
}

function removePhoto() {
  loadingPhoto = null;
  if (!photo) return;
  if (pick === align) stopAligning();
  photo = null;
  URL.revokeObjectURL($("photo").getAttribute("href"));
  $("photo").removeAttribute("href");
  $("photo-name").textContent = "JPG oder PNG, gerade von oben";
  $("photo-blend").parentElement.hidden = $("photo-actions").hidden = true;
}

function startAligning() {
  Object.assign(photo, { matrix: photo.good, points: [], targets: [] });
  $("guide").hidden = false;
  setPick(align);
  fit();
  showAlignStep();
}

function stopAligning() {
  $("guide").hidden = true;
  document.body.classList.remove("only-photo");
  setPick(null);
  photo.matrix = photo.good;
  showPhoto(50);
}

/** Zeigt abwechselnd nur das Foto und nur die Stickerei, damit klar ist, worauf man klickt. */
function showAlignStep(problem = "") {
  const step = photo.points.length + photo.targets.length;
  $("guide").querySelector("p").textContent = problem + ALIGN_STEPS[step];
  document.body.classList.toggle("only-photo", step % 2 === 0);
  showPhoto(step % 2 ? 0 : 100);
}

const pageWidth = () => pageSize()[0] || 100;

function placePhoto() {
  if (photo) $("photo").setAttribute("transform", `scale(${pageWidth()}) matrix(${photo.matrix})`);
}

function showPhoto(percent) {
  placePhoto();
  $("photo-blend").value = percent;
  $("photo").style.opacity = percent / 100;
}

function align(clicked) {
  const { points, targets } = photo;
  const isPhoto = points.length === targets.length;
  const at = clicked.map((side) => side / pageWidth());
  if (targets.length && Math.hypot(at[0] - targets[0][0], at[1] - targets[0][1]) * pageWidth() < CLOSEST_MM) {
    return showAlignStep("Das ist zu nah an der ersten Stelle. "); // die erste liegt in Foto und Motiv schon gleich
  }
  if (isPhoto) {
    const { x, y } = new DOMPoint(...at).matrixTransform(new DOMMatrix(photo.matrix).inverse());
    points.push([x, y]);
  } else {
    targets.push(at);
    if (targets.length === 2) {
      photo.good = alignment(points, targets);
      return stopAligning();
    }
    const [a, b, c, d] = photo.matrix;
    const [x, y] = points[0];
    photo.matrix = [a, b, c, d, at[0] - a * x - c * y, at[1] - b * x - d * y];
  }
  showAlignStep();
}

$("align").addEventListener("click", startAligning);
$("remove-photo").addEventListener("click", removePhoto);
$("stop-aligning").addEventListener("click", stopAligning);
$("photo-blend").addEventListener("input", () => showPhoto(Number($("photo-blend").value)));

// ---- Bedienung ----

async function openForeign(file) {
  try {
    const { blocks } = await (await call("read", { name: file.name }, await file.arrayBuffer())).json();
    foreign = { blocks, middle: middle(blocks), shift: [0, 0] };
  } catch (error) {
    return say(error.message, true);
  }
  $("foreign-name").textContent = file.name;
  say(`„${file.name}“ liegt jetzt zum Vergleich blau über dem Motiv. Ausblenden mit „Andere Datei“ unten. Zum Sticken bitte eine SVG öffnen.`);
  showForeignControls();
  drawForeign();
}

function showForeignControls() {
  document.querySelector("[data-layer=foreign]").parentElement.hidden = $("remove-foreign").hidden = !foreign;
}

$("remove-foreign").addEventListener("click", () => {
  foreign = null;
  $("foreign-name").textContent = "PES, DST, EXP, JEF oder VP3";
  showForeignControls();
  drawForeign();
});

async function open(file) {
  // Die Endung entscheidet, denn die Dateiart kennt nicht jedes System. Nur Stickdateien gehen zum Lesen an den Server.
  if (/\.(pes|dst|exp|jef|vp3)$/i.test(file.name)) {
    return calibration.leave(async () => { await openMotif(); await openForeign(file); });
  }
  if (!/\.svg$/i.test(file.name)) return openPhoto(file); // passt auch zu Testplatten
  const bytes = await file.arrayBuffer();
  await calibration.leave(() => { motif = null; return openSource(file.name, bytes); });
}

/** Zurück von der Testplatte zum eigenen Motiv. */
async function openMotif() {
  if (!motif) return; // es ist schon zu sehen
  const { name, bytes, width } = motif;
  motif = null;
  await openSource(name, bytes, { width });
}

for (const [id, openChosen] of [["svg-file", open], ["foreign-file", open], ["photo-file", openPhoto]]) {
  $(id).addEventListener("change", async (event) => {
    if (event.target.files.length) await openChosen(event.target.files[0]);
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
$("material").addEventListener("change", () => {
  try { localStorage.setItem("material", $("material").value); } catch { /* gesperrt: dann eben nicht gemerkt */ }
  return Promise.all([update(), calibration.showQuality()]);
});
for (const field of settingFields) field.addEventListener("change", update);
for (const field of [$("width"), ...settingFields]) {
  let wasBad = false;
  field.addEventListener("blur", () => { // Unlesbares wie „5e“ meldet der Browser nicht als Änderung
    const isBad = field.validity.badInput;
    const isCleared = wasBad && field.value === "";
    if (isBad ? !wasBad : isCleared) update();
    wasBad = isBad;
  });
}
$("reset-settings").addEventListener("click", async () => {
  for (const field of settingFields) field.type === "checkbox" ? field.checked = true : field.value = "";
  await update();
});
$("print").addEventListener("click", () => print());
// Erst beim Drucken gefüllt, so passt der Zettel immer zum Bild, auch mit Strg+P.
addEventListener("beforeprint", () => {
  if ($("print").disabled) $("sheet").textContent = "Noch kein Stickzettel, denn gerade ist keine Stickerei fertig.";
  else fillSheet($("sheet"), source, plan, pictureOf());
});

/** Garnbild des ganzen Motivs für den Stickzettel, wie erwartet und auf dem Stoff: Auf Weiß wäre helles Garn unsichtbar. */
function pictureOf() {
  const margin = 2;
  const [width, height] = plan.size_mm.map((side) => side + 2 * margin);
  const scale = 1400 / Math.max(width, height);
  const picture = Object.assign(document.createElement("canvas"), { width: width * scale, height: height * scale });
  const context = picture.getContext("2d");
  const at = { left: plan.middle[0] - width / 2, top: plan.middle[1] - height / 2, scale };
  drawGround(context, at);
  drawThreads(context, at, threads(plan.blocks, shrinkOf(plan.objects), 1));
  return picture;
}
$("fit").addEventListener("click", fit);
$("cancel").addEventListener("click", () => {
  running?.abort();
  clearPlan(source?.plate ? "Abgebrochen. Zum Fortsetzen oben die Platte noch einmal anklicken."
    : "Abgebrochen. Zum Fortsetzen Breite oder Stoff ändern oder die SVG neu öffnen.");
});
for (const id of ["shift-x", "shift-y"]) $(id).addEventListener("input", moveForeign);
$("blend").addEventListener("input", showLayers);
for (const box of document.querySelectorAll("[data-layer]")) box.addEventListener("change", showLayers);

function isShown(name) {
  return document.querySelector(`[data-layer=${name}]`).checked;
}

function showLayers() {
  for (const { dataset, checked } of document.querySelectorAll("[data-layer]")) {
    $(`layer-${dataset.layer}`).style.display = checked ? "" : "none";
  }
  for (const name of ["underlay", "cover", "jumps", "points"]) fillLayer(name);
  const blend = plan ? $("blend").value / 100 : 0; // ohne Stickerei bleibt die Vorlage voll zu sehen
  if (look === "thread") { // das Garnbild liegt unter der Vorlage
    $("layer-source").style.opacity = 1 - blend;
    return;
  }
  // In der Mitte ist beides voll zu sehen, zu den Enden hin blendet jeweils eines aus.
  $("layer-source").style.opacity = 2 - 2 * blend;
  $("layer-cover").style.opacity = 2 * blend;
}
document.querySelector("[data-layer=hoop]").addEventListener("change", fit);
document.querySelector("[data-layer=missing]").addEventListener("change", showUncovered);

$("download").addEventListener("click", () => {
  const link = document.createElement("a");
  link.href = `data:application/octet-stream;base64,${plan.pes}`;
  link.download = `${source.plate ? `platte${source.plate}-${$("material").value}` : fileName(source.name)}.pes`;
  link.click();
});

// ---- Kalibrieren ----

const calibration = initCalibration({
  call,
  focus,
  material: () => ({ id: $("material").value, label: $("material").selectedOptions[0].textContent }),
  /** Räumt das vorige Bild weg. Schlägt das Laden fehl, bleibt so nichts Falsches stehen. */
  startPlate() {
    if (source && !source.plate) motif = { name: source.name, bytes: source.bytes, width: $("width").value };
    if ((loadingPhoto ?? photo)?.plate !== chosenPlate()) removePhoto(); // Speichern zeichnet dieselbe Platte neu
    running?.abort();
    source = null;
    clearPlan("Testplatte wird geladen …");
  },
  async openPlate(number, svg) {
    await openSource(`platte${number}.svg`, svg, { plate: number });
  },
  failPlate(error) {
    clearPlan(`${error.message} Zum Wiederholen oben die Platte anklicken.`, true);
  },
  openMotif,
});

// ---- Start mit dem Testmotiv ----

setLook("thread");
const materials = await (await call("materials", {})).json();
for (const [id, label] of Object.entries(materials.labels)) {
  $("material").add(new Option(label, id, false, id === materials.default));
}
try { // sonst landeten Messwerte nach dem Neuladen beim falschen Stoff
  const last = localStorage.getItem("material");
  if (last in materials.labels) $("material").value = last;
} catch { /* der Browser sperrt den Speicher */ }
await calibration.showQuality();
const example = await (await call("example", {})).arrayBuffer();
$("show-calibration").disabled = false; // erst jetzt gibt es einen Stoff und ein Motiv, zu dem es zurückgeht
if (!source) await openSource("truestitch.svg", example); // eine schon hineingezogene Datei geht vor
