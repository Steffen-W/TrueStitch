// Führt durch die drei Testplatten: anzeigen, ablesen, speichern.

const $ = (id) => document.getElementById(id);
const LAST_MARK = 14;
const WEDGES = 12; // auf Platte 2
const MARKS = "\\s*((\\d|1[0-3])([.,][05])?|14)\\s*"; // 0 bis 14, halbe mit Komma oder Punkt, egal wie der Browser eingestellt ist
const NOT_SAVED = "Nicht gespeichert, TrueStitch antwortet nicht. Bitte TrueStitch neu starten und hier noch einmal auf „Speichern“ klicken. Diese Seite dabei nicht neu laden, sonst sind deine Eingaben weg.";
const SATIN_CHANGED = "Der Satinabstand hat sich geändert, deshalb gelten die Werte von Platte 2 und 3 nicht mehr. Bitte neu sticken.";
const WIDTH_CHANGED = "Platte 2 hat sich geändert, deshalb bitte auch Platte 3 neu sticken.";
const PROGRAM_CHANGED = "Das Programm hat sich geändert, deshalb gelten die alten Messwerte nicht mehr. Bitte neu kalibrieren.";
const TODO = "Platte herunterladen, sticken, ablesen und hier eintragen.";

const reading = (field) => (field.value === "" ? null : Number(field.value.replace(",", ".")));
const german = (value, digits) => value.toFixed(digits).replace(".", ",");
const shown = (value) => `${value ?? ""}`.replace(".", ",");

/**
 * `app` stellt bereit: call, focus, material, startPlate, openPlate, failPlate, openMotif.
 * Zurück kommen showQuality (Stand neben dem Stoff) und leave (Kalibrieren verlassen und etwas anderes zeigen).
 */
export function initCalibration(app) {
  let plate = 0; // 0: Kalibrieren ist nicht offen
  let material = null; // { id, label }: welcher Stoff gerade kalibriert wird
  let turn = 0; // zählt jeden gewünschten Wechsel, nur der letzte gilt
  let shows = 0; // zählt jede geladene Platte, nur die letzte wird gezeigt
  let places = {}; // wo die Ablesungen auf der Platte liegen
  let state = null; // Stand auf dem Server
  let saving = null; // laufendes Speichern
  let loss = ""; // Warnung, dass beim letzten Speichern Werte späterer Platten weggefallen sind
  let conflict = ""; // Hinweis, solange eigene Eingaben neben neuen Werten aus einem anderen Fenster stehen

  // ---- Felder anlegen ----

  const single = [...document.querySelectorAll("[data-reading]")];
  for (const field of single) {
    if (field.tagName !== "SELECT") continue;
    const nothing = field.dataset.reading === "line_field" ? "keine ist sauber" : "keins, überall scheint Stoff durch";
    field.add(new Option("noch nicht abgelesen", ""));
    for (let number = 1; number <= 5; number++) field.add(new Option(`${number}. von links`, number));
    field.add(new Option(nothing, 0));
  }
  const markInput = (label) => {
    const input = Object.assign(document.createElement("input"), { type: "text", inputMode: "decimal", pattern: MARKS });
    input.setAttribute("aria-label", label);
    return input;
  };
  const attempts = [[], []];
  for (let number = 1; number <= WEDGES; number++) {
    const row = $("wedges").insertRow();
    row.insertCell().textContent = number;
    for (const [index, inputs] of attempts.entries()) {
      inputs.push(markInput(`Keil ${number}, ${index + 1}. Mal`));
      row.insertCell().append(inputs.at(-1));
    }
  }
  const controls = [];
  for (let number = 1; number <= 6; number++) {
    const row = $("controls").insertRow();
    row.insertCell().textContent = number;
    controls.push(markInput(`Kontrolle, Keil ${number}`));
    row.insertCell().append(controls.at(-1));
    row.insertCell();
  }
  const marks = [document.querySelector("[data-reading=fill_wedge]"), ...attempts.flat(), ...controls];
  marks[0].pattern = MARKS;
  const fields = [...single, $("note"), ...attempts.flat(), ...controls];
  const stored = new Map(); // je Feld, was auf dem Server steht
  const typed = (field) => (marks.includes(field) ? field.value.replace(".", ",") : field.value); // 7.5 ist dasselbe wie 7,5
  const isChanged = (field) => stored.has(field) && typed(field) !== stored.get(field);
  const isDirty = () => fields.some(isChanged);
  const nameOf = (field) => field.getAttribute("aria-label") ?? field.parentElement.textContent.split(":")[0].trim();

  /** Zeigt beim Ausfüllen den passenden Keil samt Strich, damit man ihn mit dem Stoff vergleichen kann. */
  function pointTo(field, name) {
    const place = places[name];
    if (!place) return;
    const value = field.checkValidity() ? reading(field) : null; // mitten im Tippen
    if (!place.marks) return app.focus(value ? place.boxes[value - 1] : around(place.boxes));
    const [first, last] = place.marks;
    const share = value / LAST_MARK;
    const line = [0, 1].map((end) => [0, 1].map((axis) => first[end][axis] + (last[end][axis] - first[end][axis]) * share));
    app.focus(place.boxes[0], value === null ? null : line);
  }
  const names = new Map([
    ...single.map((field) => [field, field.dataset.reading]),
    ...attempts.flatMap((inputs) => inputs.map((input, index) => [input, `keil${index + 1}`])),
    ...controls.map((input, index) => [input, `keil${index + 1}`]),
  ]);
  for (const [field, name] of names) {
    for (const event of ["focus", "input"]) field.addEventListener(event, () => pointTo(field, name));
  }

  // ---- Stand ----

  function say(text, isError = false) {
    $("calibration-message").textContent = text;
    $("calibration-message").classList.toggle("error", isError);
    if (isError) $("calibration-message").scrollIntoView({ block: "center" });
  }

  const fetchState = async (id) => (await app.call("calibration", { material: id })).json();

  /** Sagt neben dem Stoff, worauf seine Werte beruhen. */
  async function showQuality() {
    const { id } = app.material();
    const [text, isError] = await fetchState(id).then(qualityOf, (error) => [error.message, true]);
    if (id !== app.material().id) return; // inzwischen wurde ein anderer Stoff gewählt
    $("quality").textContent = text;
    $("quality").classList.toggle("error", isError);
  }

  function qualityOf({ status, date, readings, missing_wedges: missing }) {
    if (status === "outdated") return ["Die Messwerte gelten nicht mehr, weil sich das Programm geändert hat. Bitte neu kalibrieren.", true];
    if (status === "damaged") return ["Die gespeicherten Messwerte sind beschädigt, deshalb gelten geschätzte. Bitte neu kalibrieren.", true];
    if (status === "none") return ["Geschätzte Werte. Genauer wird es mit „Stoff kalibrieren“.", false];
    const day = new Date(date).toLocaleDateString("de-DE");
    return [missing.length || readings.fill_wedge === null ? `Zum Teil gemessen, zuletzt am ${day}. Der Rest ist geschätzt.` : `Mit Messwerten vom ${day}.`, false];
  }

  /** Zeigt den Stand vom Server. Felder, für die `isKept` gilt, behalten ihre Eingabe. */
  function fill(isKept = () => false) {
    const { readings, errors_mm: errors } = state;
    const put = (field, value) => {
      if (!isKept(field)) field.value = value;
      stored.set(field, value);
    };
    for (const field of single) put(field, shown(readings[field.dataset.reading]));
    put($("note"), readings.note);
    attempts.forEach((inputs, i) => inputs.forEach((input, j) => put(input, shown(readings.wedges[i]?.[j]))));
    controls.forEach((input, i) => {
      put(input, shown(readings.control[i]));
      const cell = $("controls").rows[i].cells[2];
      cell.textContent = errors[i] === null ? "–" : `${errors[i] > 0 ? "+" : ""}${german(errors[i], 2)} mm`;
      cell.classList.toggle("error", errors[i] !== null && Math.abs(errors[i]) > state.tolerance_mm);
    });
    $("too-early").textContent = tooEarly();
  }

  /** Warnung, bevor jemand eine Platte umsonst stickt. */
  function tooEarly() {
    if (plate === 2 && state.readings.satin_field === null) {
      return "Bitte zuerst Platte 1 sticken und „2 Satin“ eintragen. Sonst musst du Platte 2 vielleicht noch einmal sticken.";
    }
    const missing = state.missing_wedges;
    if (plate !== 3 || !missing.length) return "";
    if (missing.length === WEDGES) return "Bitte zuerst Platte 2 sticken und eintragen. Vorher gibt es hier nichts zu prüfen.";
    return `Bitte zuerst Platte 2 vervollständigen, es ${listOf(missing)}. Sonst prüft diese Platte zum Teil nur geschätzte Werte.`;
  }

  /** Was als Nächstes zu tun ist. */
  function advise() {
    const { readings, errors_mm: errors, missing_wedges: missing, missing_controls: unread } = state;
    if (plate === 1) {
      const open = single.filter((field) => field.value === "");
      if (open.length === single.length) return $("note").value ? `Notiz gespeichert. ${TODO}` : TODO;
      if (!open.length) return "Gespeichert und vollständig. Weiter mit „2 Breite“.";
      return `Gespeichert. Es fehlt noch: ${open.map(nameOf).join(", ")}.`;
    }
    if (plate === 2) {
      if (missing.length === WEDGES) return TODO;
      const [first, second] = readings.wedges;
      const apart = first.map((mark, i) => (second?.[i] != null && mark !== null && Math.abs(mark - second[i]) > 2 ? i + 1 : null)).filter(Boolean);
      if (apart.length) return `Keil ${apart.join(", ")}: Die beiden Male liegen weit auseinander. Bitte noch einmal ablesen. Vielleicht war der Stoff verschieden fest eingespannt.`;
      if (missing.length) return `Gespeichert, es ${listOf(missing)}. Bis dahin gelten für diese Linienbreiten geschätzte Werte.`;
      return "Gespeichert. Weiter mit „3 Kontrolle“.";
    }
    const known = errors.filter((error) => error !== null);
    if (missing.length) return known.length ? "Gespeichert." : ""; // was fehlt, steht schon oben
    if (!known.length) return TODO;
    const worst = Math.max(...known.map(Math.abs));
    if (state.is_passed) {
      const areas = readings.fill_wedge === null ? " Für Flächen fehlt noch „1 Keil“ auf Platte 1." : "";
      return `Bestanden: höchstens ${german(worst, 2)} mm daneben. Linien sind für diesen Stoff kalibriert.${areas}`;
    }
    if (worst <= state.tolerance_mm) return `Bisher gut, es ${listOf(unread)}. Bestanden ist erst, wenn alle Keile stimmen.`;
    const mean = known.reduce((sum, error) => sum + error, 0) / known.length;
    const advice = readings.wedges.length < 2
      ? "Am besten Platte 2 noch einmal sticken und als „2. Mal“ eintragen."
      : "Waren Vlies, Garn, Nadel und Einspannen immer gleich? Dann Platte 2 neu sticken und damit den Versuch ersetzen, der schlechter passt.";
    return `Bis zu ${german(worst, 2)} mm daneben, im Mittel ${mean > 0 ? "zu breit" : "zu schmal"}. ${advice}`;
  }

  // ---- Speichern ----

  /** Speichert nacheinander, nie gleichzeitig. false: Es steht noch etwas Ungespeichertes da. */
  function save() {
    saving ??= send().finally(() => { saving = null; });
    return saving;
  }

  /** Vor jedem Wechsel: Auch was während des Speicherns eingetippt wurde, darf nicht verloren gehen. */
  async function saveAll() {
    if (!saving) {
      if (conflict && isDirty()) { // erst ansehen, dann selbst speichern
        say(conflict, true);
        return false;
      }
      conflict = "";
      if (isDirty()) loss = "";
    }
    while (saving || isDirty()) if (!(await save())) return false;
    return true;
  }

  async function send() {
    const wrong = marks.find((field) => !field.checkValidity());
    if (wrong) {
      say(`Bitte Striche von 0 bis ${LAST_MARK} eintragen, halbe sind erlaubt.`, true);
      wrong.focus({ preventScroll: true });
      return false;
    }
    const isSome = (marks) => marks.some((mark) => mark !== null);
    const control = controls.map(reading);
    const body = {
      ...Object.fromEntries(single.map((field) => [field.dataset.reading, reading(field)])),
      wedges: attempts.map((inputs) => inputs.map(reading)).filter(isSome),
      control: isSome(control) ? control : [],
      note: $("note").value.trim(),
    };
    const before = state;
    const sent = new Map(fields.map((field) => [field, field.value]));
    try {
      const params = { material: material.id, revision: state.revision };
      state = await (await app.call("calibration", params, JSON.stringify(body), undefined, "application/json")).json();
    } catch (error) {
      if (error.status === 409) await merge(error);
      else say(error.status ? error.message : NOT_SAVED, true);
      return false;
    }
    conflict = ""; // erst jetzt: Nach einem Fehlschlag soll der nächste Wechsel nicht von selbst speichern
    if (["wedges", "control"].some((part) => before.readings[part].length && body[part].length && !state.readings[part].length)) {
      loss = `Gespeichert. ${isOutdated("wedges", before.basis) ? SATIN_CHANGED : WIDTH_CHANGED}`;
    }
    fill((field) => field.value !== sent.get(field)); // seither eingetippt
    say(loss || advise(), loss !== "");
    return true;
  }

  /** Ob Platte 2 (`wedges`), Platte 3 (`control`) oder nach einer Aktualisierung alle (`conditions`) neu zu sticken sind. */
  const isOutdated = (part, basis) => JSON.stringify(state.basis[part]) !== JSON.stringify(basis[part]);

  /**
   * Ein anderes Fenster war schneller, oder das Programm ist neu: übernimmt den Stand vom Server samt Platte.
   * Eigene Eingaben bleiben stehen, außer sie wurden von einer Platte abgelesen, die jetzt anders gestickt würde.
   */
  async function merge(error) {
    const { basis } = state;
    try {
      state = await fetchState(material.id);
    } catch {
      return say(NOT_SAVED, true);
    }
    const isUpdated = isOutdated("conditions", basis);
    const outdated = isUpdated
      ? fields.filter((field) => field !== $("note"))
      : [...(isOutdated("wedges", basis) ? attempts.flat() : []), ...(isOutdated("control", basis) ? controls : [])];
    const own = fields.filter(isChanged);
    const kept = own.filter((field) => !outdated.includes(field));
    const previous = new Map(stored);
    fill((field) => kept.includes(field));
    const twice = kept.filter((field) => isChanged(field) && stored.get(field) !== previous.get(field));

    const text = isUpdated ? [PROGRAM_CHANGED] : [error.message, "Sie stehen jetzt mit hier."];
    if (kept.length < own.length && !isUpdated) text.push(isOutdated("wedges", basis) ? SATIN_CHANGED : WIDTH_CHANGED);
    if (kept.length < own.length) text.push(`Deine neuen Eingaben für Platte ${plate} sind gelöscht.`);
    if (twice.length) text.push(`Dort anders als bei dir: ${twice.map((field) => `${nameOf(field)} (${savedIn(field)})`).join(", ")}.`);
    if (isDirty()) text.push(`${isUpdated ? "Deine Notiz ist" : "Deine Eingaben sind"} noch da, aber nicht gespeichert. Bitte prüfen und auf „Speichern“ klicken.`);
    conflict = isDirty() ? text.join(" ") : "";
    say(text.join(" "), true);
    show();
  }

  /** Der gespeicherte Wert so, wie er im Feld stünde. */
  function savedIn(field) {
    const value = stored.get(field);
    return (field.tagName === "SELECT" ? [...field.options].find((option) => option.value === value).text : value) || "leer";
  }

  // ---- Ablauf ----

  async function open(number) {
    const mine = ++turn;
    if (!(await saveAll()) || mine !== turn) return;
    const chosen = plate === 0 ? app.material() : material;
    const answer = await fetchState(chosen.id).catch((error) => error); // immer frisch, ein anderes Fenster kann gespeichert haben
    if (mine !== turn) return;
    if (isDirty()) return open(number); // inzwischen eingetippt, also erst speichern
    if (plate === 0 && chosen.id !== app.material().id) return open(number); // Stoff inzwischen gewechselt
    if (!(answer instanceof Error)) {
      const { basis } = material?.id === chosen.id ? state : answer;
      [material, state] = [chosen, answer];
      if (isOutdated("conditions", basis)) loss = PROGRAM_CHANGED;
    }
    else if (plate === 0) {
      $("quality").textContent = answer.message;
      $("quality").classList.add("error");
      return;
    }
    plate = number;
    document.body.classList.add("calibrating");
    setTabs(true);
    $("calibrated-material").textContent = material.label;
    for (const part of document.querySelectorAll("[data-only-plate]")) part.hidden = part.dataset.onlyPlate !== `${number}`;
    for (const button of document.querySelectorAll("[data-plate]")) button.setAttribute("aria-pressed", button.dataset.plate === `${number}`);
    fill();
    say(loss || advise(), loss !== "");
    await show();
  }

  /** Zeichnet die gewählte Platte. Bis dahin ist nichts herunterzuladen, sonst wäre es noch die vorige. */
  async function show() {
    const mine = ++shows;
    const isCurrent = () => mine === shows && plate !== 0;
    places = {};
    app.startPlate();
    try {
      const { svg, readings } = await (await app.call("plate", { material: material.id, number: plate })).json();
      if (!isCurrent()) return; // inzwischen wurde etwas anderes gewählt
      places = readings;
      await app.openPlate(plate, new TextEncoder().encode(svg));
    } catch (error) {
      if (isCurrent()) app.failPlate(error);
    }
  }

  /** Verlässt das Kalibrieren und zeigt `next`. Bleibt, solange sich Eingaben nicht speichern lassen. */
  async function leave(next = app.openMotif) {
    const mine = ++turn;
    if (plate === 0) return next();
    if (!(await saveAll()) || mine !== turn) return;
    plate = 0;
    stored.clear();
    document.body.classList.remove("calibrating");
    setTabs(false);
    const lost = loss;
    loss = "";
    await Promise.all([next(), showQuality().then(() => {
      if (!lost) return;
      $("quality").textContent += ` ${lost}`;
      $("quality").classList.add("error");
    })]);
  }

  function setTabs(isCalibrating) {
    $("show-calibration").setAttribute("aria-pressed", isCalibrating);
    $("show-motif").setAttribute("aria-pressed", !isCalibrating);
  }

  $("show-calibration").addEventListener("click", () => plate === 0 && open(1));
  $("show-motif").addEventListener("click", () => leave());
  for (const button of document.querySelectorAll("[data-plate]")) {
    button.addEventListener("click", () => open(Number(button.dataset.plate)));
  }
  $("save-readings").addEventListener("click", async (event) => {
    if (event.detail > 1) return; // ein Doppelklick soll keinen Hinweis übergehen
    loss = "";
    if ((await save()) && (await saveAll()) && plate !== 0) await show(); // die Platte kann von den neuen Werten abhängen
  });
  addEventListener("beforeunload", (event) => { if (saving || isDirty()) event.preventDefault(); });

  return { showQuality, leave };
}

const listOf = (numbers) => (numbers.length === 1 ? `fehlt noch Keil ${numbers}` : `fehlen noch die Keile ${numbers.join(", ")}`);

const around = (boxes) => [
  Math.min(...boxes.map(([left]) => left)), Math.min(...boxes.map(([, top]) => top)),
  Math.max(...boxes.map(([, , right]) => right)), Math.max(...boxes.map(([, , , bottom]) => bottom)),
];
