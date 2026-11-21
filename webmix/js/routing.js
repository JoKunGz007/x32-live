// Routing tab (engineer only): channel sources, input/output blocks, output patch + tap points, user in/out
// patch, routing library. Values: docs/x32-osc-reference.md 1.2 (channel source), 4.1 (/config/routing,
// /config/userrout), 4.2 (output patch), 5.1 (library: bridge {t:"libs"|"lib", kind:"rout"}).
// Every change is two steps: pick the new value, then hold "Hold to apply". Library load/delete are a hold too.
import * as C from "./core.js";

function css(name) {   // this tab's stylesheet, once
  if (document.querySelector('link[data-wm="' + name + '"]')) return;
  const l = document.createElement("link");
  l.rel = "stylesheet"; l.href = "css/" + name + ".css"; l.dataset.wm = name;
  document.head.appendChild(l);
}
css("routing");

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
const range = (n, f) => Array.from({ length: n }, (_, i) => f(i));
const busName = n => C.S["/bus/" + C.pad(n) + "/config/name"] || "";
const BUS_NAMES = range(16, i => "/bus/" + C.pad(i + 1) + "/config/name");

// ------------------------------------------------------------ value lists
// /ch/NN/config/source 0..64 (reference 1.2)
const CH_SOURCE = ["Off"].concat(range(32, i => "In " + C.pad(i + 1)), range(6, i => "Aux " + (i + 1)),
  ["USB L", "USB R"], range(8, i => "FX " + (Math.floor(i / 2) + 1) + (i % 2 ? "R" : "L")),
  range(16, i => "Bus " + C.pad(i + 1)));
const chSourceLabel = v => (v >= 49 && v <= 64 && busName(v - 48) ? CH_SOURCE[v] + " · " + busName(v - 48) : CH_SOURCE[v]);

// /config/routing (reference 4.1)
const blocks8 = (p, ranges) => ranges.map(r => p + r);
const R8 = ["1-8", "9-16", "17-24", "25-32"], R48 = ["1-8", "9-16", "17-24", "25-32", "33-40", "41-48"];
const IN_LIST = [...blocks8("AN", R8), ...blocks8("A", R8), "A33-40", "A41-48", ...blocks8("B", R8), "B33-40", "B41-48",
  ...blocks8("CARD", R8), ...blocks8("UIN", R8)];
const IN_AUX = ["AUX1-6", "AN1-2", "AN1-4", "AN1-6", "A1-2", "A1-4", "A1-6", "B1-2", "B1-4", "B1-6",
  "CARD1-2", "CARD1-4", "CARD1-6", "UIN1-2", "UIN1-4", "UIN1-6"];
const AES_LIST = [...blocks8("AN", R8), ...blocks8("A", R48), ...blocks8("B", R48), ...blocks8("CARD", R8),
  "OUT1-8", "OUT9-16", "P16 1-8", "P16 9-16", "AUX1-6/Mon", "AuxIN1-6/TB", ...blocks8("UOUT", R48), ...blocks8("UIN", R8)];
function outList(off) {   // OUT/1-4, 9-12 (off 0) and OUT/5-8, 13-16 (off 4): quads
  const q = (p, starts) => starts.map(s => p + (s + off) + "-" + (s + off + 3));
  return [...q("AN", [1, 9, 17, 25]), ...q("A", [1, 9, 17, 25, 33, 41]), ...q("B", [1, 9, 17, 25, 33, 41]),
    ...q("CARD", [1, 9, 17, 25]), ...q("OUT", [1, 9]), ...q("P16 ", [1, 9]), "AUX/CR", "AUX/TB",
    ...q("UOUT", [1, 9, 17, 25, 33, 41]), ...q("UIN", [1, 9, 17, 25])];
}
const OUT_A = outList(0), OUT_B = outList(4);
const RT = "/config/routing/";
const BLOCKS = [
  { title: "Live inputs (routswitch)", rows: [[RT + "routswitch", "Ch 1-32 come from", ["Inputs (REC)", "Playback (PLAY)"]]] },
  { title: "Channel inputs: Ch 1-32 + Aux in", rows: [...R8.map(r => [RT + "IN/" + r, "Ch " + r, IN_LIST]), [RT + "IN/AUX", "Aux in", IN_AUX]] },
  { title: "Playback inputs (card/USB player)", rows: [...R8.map(r => [RT + "PLAY/" + r, "Ch " + r, IN_LIST]), [RT + "PLAY/AUX", "Aux in", IN_AUX]] },
  { title: "Desk XLR outputs", rows: [["1-4", OUT_A], ["5-8", OUT_B], ["9-12", OUT_A], ["13-16", OUT_B]].map(([r, l]) => [RT + "OUT/" + r, "Out " + r, l]) },
  { title: "AES50 A out (to stage box A)", rows: R48.map(r => [RT + "AES50A/" + r, "A " + r, AES_LIST]) },
  { title: "AES50 B out (to stage box B)", rows: R48.map(r => [RT + "AES50B/" + r, "B " + r, AES_LIST]) },
  { title: "Card outputs", rows: R8.map(r => [RT + "CARD/" + r, "Card " + r, AES_LIST]) },
];

// /outputs/*/NN/src 0..76 (reference 4.2)
const OUT_SRC = ["Off", "Main L", "Main R", "M/C"].concat(range(16, i => "Bus " + (i + 1)), range(6, i => "Matrix " + (i + 1)),
  range(32, i => "Ch " + C.pad(i + 1) + " direct"), range(8, i => "Aux " + (i + 1) + " direct"),
  range(8, i => "FX " + (Math.floor(i / 2) + 1) + (i % 2 ? "R" : "L") + " direct"), ["Monitor L", "Monitor R", "Talkback"]);
const outSrcLabel = v => (v >= 4 && v <= 19 && busName(v - 3) ? OUT_SRC[v] + " · " + busName(v - 3) : OUT_SRC[v]);
// /outputs/*/NN/pos 0..8 (reference 4.2): where in the source strip the signal is taken. "+ mute" = follows its mute.
const OUT_POS = ["Input / low cut", "Input / low cut + mute", "Before EQ", "Before EQ + mute", "After EQ",
  "After EQ + mute", "Pre fader", "Pre fader + mute", "Post fader"];

// /config/userrout/in/01..32 0..168, out/01..48 0..208 (reference 4.1, FW 4.0+)
const USER_IN = ["Off"].concat(range(32, i => "Local in " + (i + 1)), range(48, i => "AES50 A " + (i + 1)),
  range(48, i => "AES50 B " + (i + 1)), range(32, i => "Card in " + (i + 1)), range(6, i => "Aux in " + (i + 1)),
  ["Talkback (internal)", "Talkback (external)"]);
const USER_OUT = USER_IN.concat(range(16, i => "Output " + (i + 1)), range(16, i => "P16 " + (i + 1)),
  range(6, i => "Aux out " + (i + 1)), ["Monitor L", "Monitor R"]);
const OUT_FAMS = [
  ["main", 16, "Desk outputs (XLR) 1-16", "Out"], ["aux", 6, "Aux outputs 1-6", "Aux"], ["p16", 16, "P16 (Ultranet) 1-16", "P16"],
  ["aes", 2, "AES/EBU out", "AES"], ["rec", 2, "Rec out (2-track)", "Rec"],
];

// ------------------------------------------------------------ the confirm row
// label, current value, select for the new one, and a hold button shown only while they differ.
// labelOf(v) may use live names: `watch` lists addresses that should redraw the labels.
function confirmRow(addr, title, count, labelOf, watch = []) {
  const row = el("div", "rrow");
  const head = el("div", "rhead");
  const t = el("div", "rtitle", title), now = el("div", "rnow", "…");
  head.append(t, now);
  const sel = el("select", "rsel"); sel.dataset.a = addr; sel.setAttribute("aria-label", title + ": new value");
  const opts = range(count, i => { const o = el("option", "", ""); o.value = i; sel.appendChild(o); return o; });
  let cur;
  const known = () => Number.isInteger(cur);
  const hold = C.holdButton("Hold to apply", () => {
    const v = +sel.value;
    if (!C.set(addr, v)) { if (known()) sel.value = cur; }
    sync();
  });
  hold.classList.add("rhold");
  const cancel = el("button", "rcancel", "Cancel");
  cancel.onclick = () => { if (known()) sel.value = cur; sync(); };
  function sync() {
    const pend = known() && +sel.value !== cur;
    hold.hidden = cancel.hidden = !pend; row.classList.toggle("pend", pend);
  }
  const draw = () => {
    opts.forEach((o, i) => { o.textContent = labelOf(i); });
    now.textContent = known() ? labelOf(cur) : "…";
  };
  C.own(row, C.bind(addr, v => {
    const pend = known() && +sel.value !== cur;
    cur = v; if (!pend) sel.value = v;
    draw(); sync();
  }));
  let queued = false;   // name changes: redraw once per batch, not once per name
  const later = () => { if (!queued) { queued = true; queueMicrotask(() => { queued = false; draw(); }); } };
  for (const w of watch) C.own(row, C.bind(w, later));
  sel.onchange = () => {
    if (!C.editable(addr)) { C.toast(C.whyNot()); if (known()) sel.value = cur; }
    sync();
  };
  const act = el("div", "ract");
  act.append(hold, cancel);
  row.append(head, sel, act);
  draw(); sync();
  return row;
}

// ------------------------------------------------------------ sections
const SECTIONS = [
  { id: "src", label: "Ch sources", build: sources },
  { id: "blocks", label: "Input blocks", build: blocks },
  { id: "out", label: "Output patch", build: outputs },
  { id: "user", label: "User patch", build: userPatch },
  { id: "lib", label: "Library", build: library },
];
let root = null;

function sources(box) {
  box.appendChild(el("div", "rhint", "Which input each channel strip listens to (/ch/NN/config/source)."));
  const grid = el("div", "rgrid"), need = [];
  for (let n = 1; n <= C.NUM_CH; n++) {
    const info = C.strip("ch", n), addr = "/ch/" + C.pad(n) + "/config/source";
    const row = confirmRow(addr, "Ch " + C.pad(n), CH_SOURCE.length, chSourceLabel, BUS_NAMES);
    const t = row.querySelector(".rtitle");
    C.own(row, C.bind(info.nameAddr, v => { t.textContent = "Ch " + C.pad(n) + (v ? " · " + v : ""); }));
    grid.appendChild(row); need.push(addr);
  }
  box.appendChild(grid);
  C.want(need);
}

function blocks(box) {
  box.appendChild(el("div", "rhint", "Blocks of 8 (or 4) signals: where the desk takes them from (/config/routing)."));
  const need = [];
  for (const b of BLOCKS) {
    box.appendChild(el("h3", "rsub", b.title));
    const grid = el("div", "rgrid");
    for (const [addr, title, list] of b.rows) {
      grid.appendChild(confirmRow(addr, title, list.length, v => list[v] ?? String(v)));
      need.push(addr);
    }
    box.appendChild(grid);
  }
  C.want(need);
}

function outputs(box) {
  box.appendChild(el("div", "rhint", "What each output socket sends (/outputs/…/src), and where in that strip it is taken (tap point, /outputs/…/pos)."));
  const need = [];
  for (const [fam, count, title, short] of OUT_FAMS) {
    box.appendChild(el("h3", "rsub", title));
    const grid = el("div", "rgrid");
    for (let n = 1; n <= count; n++) {
      const base = "/outputs/" + fam + "/" + C.pad(n) + "/";
      const pair = el("div", "rpair");
      pair.append(confirmRow(base + "src", short + " " + n, OUT_SRC.length, v => outSrcLabel(v) ?? String(v), BUS_NAMES),
        confirmRow(base + "pos", short + " " + n + " tap point", OUT_POS.length, v => OUT_POS[v] ?? String(v)));
      grid.appendChild(pair);
      need.push(base + "src", base + "pos");
    }
    box.appendChild(grid);
  }
  C.want(need);
}

function userPatch(box) {
  box.appendChild(el("div", "rhint", "The user patch picks single signals for the \"User in\" (UIN) and \"User out\" (UOUT) blocks. " +
    "It only matters where Input blocks or an output block use UIN / UOUT (/config/userrout)."));
  const need = [];
  const part = (dir, count, list, title, short) => {
    box.appendChild(el("h3", "rsub", title));
    const grid = el("div", "rgrid");
    for (let n = 1; n <= count; n++) {
      const addr = "/config/userrout/" + dir + "/" + C.pad(n);
      grid.appendChild(confirmRow(addr, short + " " + n, list.length, v => list[v] ?? String(v)));
      need.push(addr);
    }
    box.appendChild(grid);
  };
  part("in", 32, USER_IN, "User in 1-32", "User in");
  part("out", 48, USER_OUT, "User out 1-48", "User out");
  C.want(need);
}

// ------------------------------------------------------------ routing library (reference 5.1)
// Wire slot 0..99, shown as #001-#100 like the desk's /-libs list (same as the channel and FX libraries).
const pad3 = n => String(n).padStart(3, "0");
let libList = null, libComplete = true, libPick = null, libSlot = null, libName = "";

function libProblem() {
  if (!C.wsOk) return "Not connected to webmix.";
  if (!C.desk.online) return "Desk not answering.";
  return C.canWrite ? "" : "Read-only: webmix was started without --allow-write, so presets can be listed but not loaded, saved or deleted.";
}
const libAsk = () => C.send({ t: "libs", kind: "rout" });

function library(box) {
  box.appendChild(el("div", "rhint", "Routing presets stored on the desk. A preset holds all routing: input blocks, output patch and user patch."));
  const inner = el("div", "rlib");
  box.appendChild(inner);
  const draw = () => {
    C.dispose(inner); inner.innerHTML = "";
    const have = libList || [], byN = new Map(have.map(x => [x.n, x.name])), p = libProblem();
    if (p) inner.appendChild(el("div", "rmsg", p));
    // pick + refresh
    const r1 = el("div", "rlrow");
    const ps = el("select", "rsel"); ps.setAttribute("aria-label", "Routing preset");
    if (!have.length) { const o = el("option", "", libList ? "(no presets)" : "(reading…)"); o.value = ""; ps.appendChild(o); }
    for (const x of have) { const o = el("option", "", "#" + pad3(x.n + 1) + " " + (x.name || "(no name)")); o.value = x.n; ps.appendChild(o); }
    if (libPick === null || !byN.has(libPick)) libPick = have.length ? have[0].n : null;
    if (libPick !== null) ps.value = libPick;
    ps.onchange = () => { libPick = ps.value === "" ? null : +ps.value; draw(); };
    const rb = el("button", "rlrefresh", "Refresh");
    rb.onclick = () => { if (!libAsk()) C.toast("Not connected to webmix."); else { libList = null; draw(); } };
    r1.append(ps, rb);
    inner.appendChild(r1);
    if (libList && !libComplete) inner.appendChild(el("div", "rhint", "The desk didn't answer for every slot; the list may be short."));
    // load + delete
    inner.appendChild(el("div", "rwarn rlwarn", "Loading a preset replaces ALL routing at once (inputs, outputs, user patch). It can silence the PA or in-ears."));
    const r2 = el("div", "rlrow");
    const lb = C.holdButton(libPick === null ? "Load (pick a preset)" : "Hold to load #" + pad3(libPick + 1) + " " + (byN.get(libPick) || "") + ": changes all routing", () => {
      if (libProblem()) { C.toast(libProblem()); return; }
      if (libPick === null) { C.toast("Pick a preset first."); return; }
      C.send({ t: "lib", op: "load", kind: "rout", n: libPick });
    }, { ms: 2000 });
    lb.classList.add("rhold", "rlload"); lb.disabled = !!p || libPick === null;
    const db = C.holdButton("Hold to delete", () => {
      if (libProblem()) { C.toast(libProblem()); return; }
      if (libPick === null) { C.toast("Pick a preset first."); return; }
      C.send({ t: "lib", op: "delete", kind: "rout", n: libPick });
    }, { ms: 1500 });
    db.classList.add("rldel"); db.disabled = !!p || libPick === null;
    r2.append(lb, db);
    inner.appendChild(r2);
    // save
    inner.appendChild(el("h3", "rsub", "Save the current routing as a preset"));
    const r3 = el("div", "rlrow");
    const ss = el("select", "rsel"); ss.setAttribute("aria-label", "Preset slot to save to");
    for (let n = 0; n < 100; n++) { const o = el("option", "", "#" + pad3(n + 1) + " " + (byN.has(n) ? byN.get(n) || "(no name)" : "(empty)")); o.value = n; ss.appendChild(o); }
    if (libSlot === null) { libSlot = 0; while (libSlot < 99 && byN.has(libSlot)) libSlot++; }
    ss.value = libSlot;
    ss.onchange = () => { libSlot = +ss.value; if (byN.has(libSlot) && !libName) libName = byN.get(libSlot) || ""; draw(); };
    const nm = el("input", "rlname"); nm.type = "text"; nm.maxLength = 12; nm.placeholder = "Preset name (up to 12)";
    nm.autocomplete = "off"; nm.spellcheck = false; nm.setAttribute("aria-label", "Preset name"); nm.value = libName;
    nm.oninput = () => { libName = nm.value; };
    nm.onkeydown = e => { if (e.key === "Enter") nm.blur(); };
    const doSave = () => {
      if (libProblem()) { C.toast(libProblem()); return; }
      const name = nm.value.replace(/[\x00-\x1f]/g, "").trim().slice(0, 12);
      if (!name) { C.toast("Give the preset a name."); return; }
      C.send({ t: "lib", op: "save", kind: "rout", n: libSlot, name });
    };
    let sb;
    if (byN.has(libSlot)) { sb = C.holdButton("Hold to overwrite #" + pad3(libSlot + 1), doSave, { ms: 1500 }); sb.classList.add("rldel"); }
    else { sb = el("button", "rlsave", "Save to #" + pad3(libSlot + 1)); sb.onclick = doSave; }
    sb.disabled = !!p;
    r3.append(ss, nm, sb);
    inner.appendChild(r3);
    inner.appendChild(el("div", "rhint", libList ? "Slot numbers as the desk lists them (#001-#100)." : "Reading the library from the desk…"));
  };
  C.own(box, C.onMsg("libs", m => { if (m.kind === "rout") { libList = Array.isArray(m.list) ? m.list : []; libComplete = !!m.complete; draw(); } }));
  C.own(box, C.onMsg("lib", m => {
    if (m.kind !== "rout" || !m.ok) return;
    C.toast({ load: "Routing preset loaded: the routing has changed.", save: "Routing preset saved.", delete: "Routing preset deleted." }[m.op] || "Done.");
    if (m.op !== "load") setTimeout(() => { if (root && libAsk()) { libList = null; draw(); } }, 700);
  }));
  C.own(box, C.onMsg("ws", m => { if (m.open) setTimeout(() => { if (root) libAsk(); }, 600); else draw(); }));
  let lastOn = C.desk.online;
  C.own(box, C.onMsg("desk", m => { if (!!m.online !== lastOn) { lastOn = !!m.online; draw(); } }));
  libList = null; libPick = null; libSlot = null;
  draw();
  libAsk();
}

function render() {
  C.dispose(root); root.innerHTML = "";
  const cur = SECTIONS.find(s => s.id === C.load("rsec", "src")) || SECTIONS[0];
  root.appendChild(el("div", "rwarn", "Routing changes can silence the PA or in-ears."));
  const bar = el("div", "hbar rbar"), layers = el("div", "layers");
  for (const s of SECTIONS) {
    const b = el("button", s === cur ? "sel" : "", s.label);
    b.onclick = () => { C.store("rsec", s.id); render(); };
    layers.appendChild(b);
  }
  bar.appendChild(layers);
  root.appendChild(bar);
  const box = el("div", "rwrap");
  root.appendChild(box);
  cur.build(box);
  C.applyEditable();
}

C.registerTab({
  id: "routing", label: "Routing", engineerOnly: true,
  mount(e) { root = e; root.classList.add("routing"); render(); },
  unmount() { root = null; },
});
