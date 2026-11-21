// Routing tab (engineer only): channel sources, input/output blocks, output patch.
// Values: docs/x32-osc-reference.md 1.2 (channel source), 4.1 (/config/routing), 4.2 (output patch).
// Every change is two steps: pick the new value, then hold "Hold to apply".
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
  box.appendChild(el("div", "rhint", "What each output socket sends (/outputs/…/src)."));
  const need = [];
  for (const [fam, count, title, short] of OUT_FAMS) {
    box.appendChild(el("h3", "rsub", title));
    const grid = el("div", "rgrid");
    for (let n = 1; n <= count; n++) {
      const addr = "/outputs/" + fam + "/" + C.pad(n) + "/src";
      grid.appendChild(confirmRow(addr, short + " " + n, OUT_SRC.length, v => outSrcLabel(v) ?? String(v), BUS_NAMES));
      need.push(addr);
    }
    box.appendChild(grid);
  }
  C.want(need);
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
