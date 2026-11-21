// Scenes tab (engineer only): list of the desk's scenes, recall (hold), save / rename (reference section 5).
// Bridge messages: {t:"scenes"} -> {t:"scenes", list:[{n,name}], complete}; {t:"scene", op:"recall"|"save", n, name, note}
// -> {t:"scene", op, n, ok}; errors arrive as {t:"err", msg} (core toasts them too).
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

let root = null, offs = [], timers = [];
let list = [], complete = true, loaded = false, loading = false, sel = null, cur = null, showEmpty = false;
let slot = null; // save target chosen in the slot menu (null = follow the selection)
let ui = null;   // element refs

const later = (fn, ms) => { const t = setTimeout(fn, ms); timers.push(t); return t; };
const nameOf = n => { const s = list.find(x => x.n === n); return s ? s.name : null; };   // null = empty slot
const filled = n => list.some(x => x.n === n);

function problem() {
  if (!C.wsOk) return "Not connected to webmix.";
  if (!C.desk.online) return "Desk not answering. Nothing can be read or changed.";
  return "";
}

// Recall and save change the desk: they also need --allow-write. The list is a read.
function changeProblem() {
  return problem() || (C.canWrite ? "" : "Read-only: webmix was started without --allow-write, so scenes can be listed but not recalled or saved.");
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
    b.append(el("span", "n", String(n)), el("span", "nm", name === null ? "(empty)" : (name || "(no name)")));
    if (n === cur) b.append(el("span", "tag", "current"));
    b.onclick = () => select(n);
    ui.rows.appendChild(b);
  }
  if (!rows.length) ui.rows.appendChild(el("div", "scn-none", loaded ? "No saved scenes found. Turn on \"Show empty slots\" to save into a slot." : "Tap Refresh to read the scene list."));
  ui.rows.scrollTop = top;
}

function select(n) {
  sel = n;
  ui.saveName.value = (nameOf(n) || "").slice(0, NAME_MAX);
  ui.saveNote.value = "";
  slot = n;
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
  save.appendChild(el("div", "scn-hint", "Saves what the desk is doing right now into a scene slot. To rename a scene, save it again to the same slot with the new name: this also stores the current desk."));
  ui.slot = el("select", "scn-slot"); ui.slot.setAttribute("aria-label", "Scene slot to save to");
  ui.slot.onchange = () => { slot = +ui.slot.value; drawPanel(); };
  ui.saveName = el("input"); ui.saveName.type = "text"; ui.saveName.maxLength = NAME_MAX; ui.saveName.placeholder = "Name (up to 12 characters)";
  ui.saveNote = el("input"); ui.saveNote.type = "text"; ui.saveNote.maxLength = NOTE_MAX; ui.saveNote.placeholder = "Note (optional; replaces the old note)";
  ui.saveAct = el("div", "scn-save-act");
  save.append(ui.slot, ui.saveName, ui.saveNote, ui.saveAct);
  panel.append(ui.recall, save);
  body.append(ui.rows, panel);
  root.append(bar, ui.msg, body);
}

C.registerTab({
  id: "scenes", label: "Scenes", engineerOnly: true,
  mount(e) {
    root = e; showEmpty = C.load("scn.empty", "0") === "1";
    list = []; complete = true; loaded = false; loading = false; sel = null; cur = null; slot = null; timers = [];
    build();
    offs.push(C.bind("/-show/prepos/current", v => { cur = typeof v === "number" ? v : null; if (cur !== null && sel === null) sel = cur; draw(); }));
    C.want(["/-show/prepos/current"]);
    offs.push(C.onMsg("scenes", m => {
      loading = false; loaded = true; complete = !!m.complete;
      list = Array.isArray(m.list) ? m.list.filter(x => x && Number.isInteger(x.n)).map(x => ({ n: x.n, name: String(x.name || "") })) : [];
      if (sel !== null && !showEmpty && !filled(sel) && cur !== sel) sel = null;
      draw();
    }));
    offs.push(C.onMsg("scene", m => {
      if (!m.ok) return;
      if (m.op === "recall") { C.toast("Recalled scene " + m.n + (nameOf(m.n) ? " " + nameOf(m.n) : "") + ". The desk has changed."); later(request, 1200); later(request, 3500); }
      else if (m.op === "save") { C.toast("Saved scene " + m.n + "."); later(request, 900); }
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
