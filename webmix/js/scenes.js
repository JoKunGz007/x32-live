// Scenes tab (engineer only): list of the desk's scenes with their notes, recall (hold), save / rename (keeps or
// edits the note), delete (hold), scene safes of the selected scene and the show-level safes (reference section 5).
// Bridge messages: {t:"scenes"} -> {t:"scenes", list:[{n,name,note}], complete};
// {t:"scene", op:"recall"|"save"|"delete", n, name?, note?} -> {t:"scene", op, n, ok}; errors arrive as
// {t:"err", msg} (core toasts them too). Safes are plain values written with C.set (engineer + --allow-write).
import * as C from "./core.js";

function addCss(href) {
  if ([...document.head.querySelectorAll("link")].some(l => l.getAttribute("href") === href)) return;
  const l = document.createElement("link"); l.rel = "stylesheet"; l.href = href; document.head.appendChild(l);
}
addCss("css/scenes.css");

const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};
const pad3 = n => String(n).padStart(3, "0");
const NAME_MAX = 12, NOTE_MAX = 100;
const SC = n => "/-show/showfile/scene/" + pad3(n) + "/";
// Scene safes bitmask (reference 5): bit n = 2^n, bits 1..8 (bit 0 unused). Lit = kept when this scene is recalled.
const SCENE_SAFES = [[1, "Talkback"], [2, "Effects"], [3, "Mix buses"], [4, "Channel processing"], [5, "Configuration"],
  [6, "Preamp (HA)"], [7, "Output patch"], [8, "Routing I/O"]];
// Show-level safes (reference 5, p.46-47), each a bitmask under /-show/showfile/show/: [bit, label].
const nums = (n, f, from = 0) => Array.from({ length: n }, (_, i) => [i + from, f(i)]);
const SECTS = nums(8, i => ["Preamp", "Config", "EQ", "Gate & comp", "Insert", "Groups", "Faders / pan", "Mute"][i]);
const SHOW_SAFES = [
  ["inputs", "Input channels: these sections", SECTS],
  ["chan16", "Input channels 1-16", nums(16, i => "Ch " + (i + 1))],
  ["chan32", "Input channels 17-32", nums(16, i => "Ch " + (i + 17))],
  ["mxsends", "Sends to these mix buses", nums(16, i => "Mix " + (i + 1))],
  ["mxbuses", "Mix buses: these sections", SECTS],
  ["buses", "Mix buses", nums(16, i => "Mix " + (i + 1))],
  ["return", "Aux inputs and FX returns", [...nums(8, i => "Aux " + (i + 1)),
    ...nums(8, i => "FX " + (Math.floor(i / 2) + 1) + (i % 2 ? "R" : "L"), 8)]],
  ["lrmtxdca", "Matrix, main and DCA", [...nums(6, i => "Mtx " + (i + 1)), [6, "Main L/R"], [7, "M/C"],
    ...nums(8, i => "DCA " + (i + 1), 8)]],
  ["effects", "Effects", nums(8, i => "FX " + (i + 1))],
  ["console", "Console", [[0, "Config"], [1, "Solo"], [2, "Routing"], [3, "Output patch"]]],
];
const SHOW = "/-show/showfile/show/";

let root = null, offs = [], timers = [];
let list = [], complete = true, loaded = false, loading = false, sel = null, cur = null, showEmpty = false;
let slot = null; // save target chosen in the slot menu (null = follow the selection)
let ui = null;   // element refs
let prefilled = { name: "", note: "" };   // what the save fields were last filled with (unchanged = may refill)
let safesFor = null;                      // which scene the safes box shows

const later = (fn, ms) => { const t = setTimeout(fn, ms); timers.push(t); return t; };
const nameOf = n => { const s = list.find(x => x.n === n); return s ? s.name : null; };   // null = empty slot
const noteOf = n => { const s = list.find(x => x.n === n); return s ? s.note : ""; };
const filled = n => list.some(x => x.n === n);

function problem() {
  if (!C.wsOk) return "Not connected to webmix.";
  if (!C.desk.online) return "Desk not answering. Nothing can be read or changed.";
  return "";
}

// Recall, save, delete and safes change the desk: they also need --allow-write. The list is a read.
function changeProblem() {
  return problem() || (C.canWrite ? "" : "Read-only: webmix was started without --allow-write, so scenes can be listed but not recalled, saved, deleted or given safes.");
}

function request() {
  if (problem()) { loading = false; draw(); return; }
  loading = true; draw();
  if (!C.send({ t: "scenes" })) { loading = false; draw(); return; }
  later(() => { if (loading) { loading = false; setStatus("The desk did not answer the scene list. Tap Refresh to try again."); draw(); } }, 8000);
}

function setStatus(t) { if (ui) ui.status.textContent = t || ""; }

function draw() {
  if (!root || !ui) return;
  const p = problem(), pc = changeProblem();
  ui.refresh.disabled = loading;
  ui.refresh.textContent = loading ? "Reading…" : "Refresh";
  ui.msg.textContent = pc;
  ui.msg.hidden = !pc;
  if (p) setStatus("");
  else if (loading) setStatus("Reading the scenes from the desk…");
  else if (!loaded) setStatus("");
  else setStatus((list.length ? list.length + " scenes" : "No scenes saved") + (complete ? "" : " (list may be incomplete: tap Refresh)"));
  drawList(); drawPanel();
}

function drawList() {
  const top = ui.rows.scrollTop;
  C.dispose(ui.rows); ui.rows.innerHTML = "";
  const rows = [];
  if (showEmpty) for (let n = 0; n < 100; n++) rows.push([n, nameOf(n)]);
  else for (const s of list) rows.push([s.n, s.name]);
  for (const [n, name] of rows) {
    const b = el("button", "scn-row" + (name === null ? " empty" : "") + (n === sel ? " sel" : "") + (n === cur ? " cur" : ""));
    b.dataset.n = n;
    const txt = el("span", "txt");
    txt.appendChild(el("span", "nm", name === null ? "(empty)" : (name || "(no name)")));
    const note = name === null ? "" : noteOf(n);
    if (note) txt.appendChild(el("span", "note", note));
    b.append(el("span", "n", String(n)), txt);
    if (n === cur) b.append(el("span", "tag", "current"));
    b.onclick = () => select(n);
    ui.rows.appendChild(b);
  }
  if (!rows.length) ui.rows.appendChild(el("div", "scn-none", loaded ? "No saved scenes found. Turn on \"Show empty slots\" to save into a slot." : "Tap Refresh to read the scene list."));
  ui.rows.scrollTop = top;
}

// Fill the save fields with slot n's name and note. force = false: only if the user hasn't typed over them
// and slot n holds a scene.
function prefill(n, force) {
  const untouched = ui.saveName.value === prefilled.name && ui.saveNote.value === prefilled.note;
  if (!force && (!untouched || !filled(n))) return;
  ui.saveName.value = (nameOf(n) || "").slice(0, NAME_MAX);
  ui.saveNote.value = (noteOf(n) || "").slice(0, NOTE_MAX);
  prefilled = { name: ui.saveName.value, note: ui.saveNote.value };
}

function select(n) {
  sel = n;
  slot = n;
  prefill(n, true);
  draw();
}

function slotLabel(n) { const nm = nameOf(n); return n + " " + (nm === null ? "(empty)" : (nm || "(no name)")); }

function drawPanel() {
  C.dispose(ui.recall); ui.recall.innerHTML = "";
  C.dispose(ui.saveAct); ui.saveAct.innerHTML = "";
  const p = changeProblem();
  ui.slot.innerHTML = "";
  for (let n = 0; n < 100; n++) {
    const o = el("option", "", slotLabel(n)); o.value = n; ui.slot.appendChild(o);
  }
  ui.slot.value = String(slot ?? (sel ?? firstEmpty()));
  // recall
  if (sel === null) ui.recall.appendChild(el("div", "scn-hint", "Tap a scene in the list to select it."));
  else if (nameOf(sel) === null && loaded) ui.recall.appendChild(el("div", "scn-hint", "Slot " + sel + " is empty: nothing to recall."));
  else {
    const label = "Hold to recall " + sel + " " + (nameOf(sel) || "") + " — changes the whole desk";
    const h = C.holdButton(label, () => recall(sel), { ms: 1500 });
    h.classList.add("scn-recall"); h.disabled = !!p;
    ui.recall.appendChild(h);
  }
  // delete (scene 0 always exists: no button)
  if (sel !== null && sel > 0 && filled(sel)) {
    const h = C.holdButton("Hold to delete scene " + sel + " " + (nameOf(sel) || ""), () => del(sel), { ms: 1500 });
    h.classList.add("scn-delete"); h.disabled = !!p;
    ui.recall.appendChild(h);
  } else if (sel === 0 && filled(0)) ui.recall.appendChild(el("div", "scn-hint", "Scene 0 always exists on the desk, so it can't be deleted."));
  drawSafes();
  // save
  const t = +ui.slot.value, over = filled(t);
  ui.saveName.disabled = ui.saveNote.disabled = ui.slot.disabled = !!p;
  if (over) {
    const h = C.holdButton("Hold to overwrite " + slotLabel(t) + " with the current desk", () => save(t), { ms: 1500 });
    h.classList.add("scn-save", "danger"); h.disabled = !!p; ui.saveAct.appendChild(h);
  } else {
    const b = el("button", "scn-save", "Save current desk to empty slot " + t);
    b.disabled = !!p; b.onclick = () => save(t); ui.saveAct.appendChild(b);
  }
}

function firstEmpty() { for (let n = 0; n < 100; n++) if (!filled(n)) return n; return 0; }

// Safes of the selected scene: rebuilt only when the selection (or whether it holds a scene) changes.
function drawSafes() {
  const key = sel === null ? null : sel + "|" + filled(sel);
  if (key === safesFor) return;
  safesFor = key;
  C.dispose(ui.safes); ui.safes.innerHTML = "";
  ui.safes.hidden = !(sel !== null && sel > 0 && filled(sel));
  if (ui.safes.hidden) return;
  const addr = SC(sel) + "safes";
  ui.safes.appendChild(el("h3", "", "Scene " + sel + " safes"));
  ui.safes.appendChild(el("div", "scn-hint", "Lit = kept as it is when scene " + sel + " is recalled. Tap to change: this changes only the scene's settings, not the sound."));
  ui.safes.appendChild(chips(addr, SCENE_SAFES));
  C.want([addr]);
}

// One toggle button per bit of a bitmask value; a tap writes the value with that bit flipped.
function chips(addr, bits) {
  const box = el("div", "scn-chips");
  const btns = bits.map(([bit, label]) => {
    const b = el("button", "toggle scn-chip", label); b.dataset.a = addr;
    b.onclick = () => {
      const v = C.S[addr];
      if (changeProblem()) { C.toast(changeProblem()); return; }
      if (!Number.isInteger(v)) { C.toast("Not read from the desk yet."); return; }
      C.set(addr, v ^ (1 << bit));
    };
    box.appendChild(b); return [bit, b];
  });
  C.own(box, C.bind(addr, v => {
    for (const [bit, b] of btns) {
      const on = Number.isInteger(v) && ((v >> bit) & 1) === 1;
      b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false");
    }
  }));
  return box;
}

function buildShowSafes(box) {
  const d = el("details", "scn-show");
  d.appendChild(el("summary", "", "Show safes (kept on every scene recall)"));
  d.appendChild(el("div", "scn-hint", "Lit = never changed by any scene recall. Tap to change: this changes only the show's settings, not the sound."));
  const need = [];
  for (const [leaf, title, bits] of SHOW_SAFES) {
    d.appendChild(el("h4", "", title));
    d.appendChild(chips(SHOW + leaf, bits));
    need.push(SHOW + leaf);
  }
  d.addEventListener("toggle", () => { if (d.open) { C.want(need); C.applyEditable(); } });
  box.appendChild(d);
}

function del(n) {
  if (changeProblem()) { C.toast(changeProblem()); return; }
  if (!(n > 0)) return;
  C.send({ t: "scene", op: "delete", n });
}

function recall(n) {
  if (changeProblem()) { C.toast(changeProblem()); return; }
  C.send({ t: "scene", op: "recall", n });
}

function save(n) {
  if (changeProblem()) { C.toast(changeProblem()); return; }
  const name = ui.saveName.value.trim().slice(0, NAME_MAX), note = ui.saveNote.value.slice(0, NOTE_MAX);
  C.send({ t: "scene", op: "save", n, name, note });
}

function build() {
  root.classList.add("scn");
  const bar = el("div", "scn-bar");
  ui = {};
  ui.refresh = el("button", "scn-refresh", "Refresh");
  ui.refresh.onclick = request;
  const lab = el("label", "scn-empty-toggle"), cb = el("input"); cb.type = "checkbox"; cb.checked = showEmpty;
  cb.onchange = () => { showEmpty = cb.checked; C.store("scn.empty", showEmpty ? "1" : "0"); draw(); };
  lab.append(cb, el("span", "", "Show empty slots"));
  ui.status = el("div", "scn-status");
  bar.append(ui.refresh, lab, ui.status);
  ui.msg = el("div", "scn-msg"); ui.msg.hidden = true;
  const body = el("div", "scn-body");
  ui.rows = el("div", "scn-list");
  const panel = el("div", "scn-panel");
  ui.recall = el("div", "scn-recall-box");
  const save = el("div", "scn-save-box");
  save.appendChild(el("h3", "", "Save the current desk"));
  save.appendChild(el("div", "scn-hint", "Saves what the desk is doing right now into a scene slot. To rename a scene, save it again to the same slot with the new name: this also stores the current desk. The note shown is saved with it; edit it to change it."));
  ui.slot = el("select", "scn-slot"); ui.slot.setAttribute("aria-label", "Scene slot to save to");
  ui.slot.onchange = () => { slot = +ui.slot.value; prefill(slot, false); drawPanel(); };
  ui.saveName = el("input"); ui.saveName.type = "text"; ui.saveName.maxLength = NAME_MAX; ui.saveName.placeholder = "Name (up to 12 characters)";
  ui.saveNote = el("input"); ui.saveNote.type = "text"; ui.saveNote.maxLength = NOTE_MAX; ui.saveNote.placeholder = "Note (optional, up to 100 characters)";
  ui.saveAct = el("div", "scn-save-act");
  save.append(ui.slot, ui.saveName, ui.saveNote, ui.saveAct);
  ui.safes = el("div", "scn-safes-box"); ui.safes.hidden = true;
  const show = el("div", "scn-show-box");
  buildShowSafes(show);
  panel.append(ui.recall, ui.safes, save, show);
  body.append(ui.rows, panel);
  root.append(bar, ui.msg, body);
}

C.registerTab({
  id: "scenes", label: "Scenes", engineerOnly: true,
  mount(e) {
    root = e; showEmpty = C.load("scn.empty", "0") === "1";
    list = []; complete = true; loaded = false; loading = false; sel = null; cur = null; slot = null; timers = [];
    prefilled = { name: "", note: "" }; safesFor = null;
    build();
    offs.push(C.bind("/-show/prepos/current", v => { cur = typeof v === "number" ? v : null; if (cur !== null && sel === null) sel = cur; draw(); }));
    C.want(["/-show/prepos/current"]);
    offs.push(C.onMsg("scenes", m => {
      loading = false; loaded = true; complete = !!m.complete;
      list = Array.isArray(m.list) ? m.list.filter(x => x && Number.isInteger(x.n)).map(x => ({ n: x.n, name: String(x.name || ""), note: String(x.note || "") })) : [];
      if (sel !== null && !showEmpty && !filled(sel) && cur !== sel) sel = null;
      if ((slot ?? sel) !== null) prefill(slot ?? sel, false);
      draw();
    }));
    offs.push(C.onMsg("scene", m => {
      if (!m.ok) return;
      if (m.op === "recall") { C.toast("Recalled scene " + m.n + (nameOf(m.n) ? " " + nameOf(m.n) : "") + ". The desk has changed."); later(request, 1200); later(request, 3500); }
      else if (m.op === "save") { C.toast("Saved scene " + m.n + "."); later(request, 900); }
      else if (m.op === "delete") { C.toast("Deleted scene " + m.n + "."); later(request, 900); }
    }));
    offs.push(C.onMsg("err", m => { if (loading) { loading = false; draw(); } }));
    offs.push(C.onMsg("ws", m => { if (m.open) later(request, 600); else draw(); }));
    offs.push(C.onMsg("desk", () => draw()));
    request();
  },
  unmount() {
    for (const f of offs) { try { f(); } catch (e) {} }
    offs = []; for (const t of timers) clearTimeout(t); timers = [];
    root = null; ui = null;
  },
});
