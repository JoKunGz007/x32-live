// Meters tab (engineer only): level meters for channels, mix buses, aux/FX returns and desk in/out.
// Bank layouts: docs/x32-osc-reference.md section 6. Always-on banks come from core (meterValue "in"/"bus"/"main");
// everything else uses the one extra bank a page may subscribe to (meters(bank)).
// Drawing runs in requestAnimationFrame and only touches a cell when its value moved.
import * as C from "./core.js";

function addCss(href) {
  if ([...document.head.querySelectorAll("link")].some(l => l.getAttribute("href") === href)) return;
  const l = document.createElement("link"); l.rel = "stylesheet"; l.href = href; document.head.appendChild(l);
}
addCss("css/meters.css");

const DB_MIN = -60, HOLD_MS = 1500, FALL_DB_PER_MS = 0.03, CLIP_DB = -3, HOT_DB = -12, GR_RANGE = 24;
const range = (n, f) => Array.from({ length: n }, (_, i) => f(i));
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

// A cell: {strip?, label, read(): dB, gr?: [read, ...], grk?: ["gate"|"dyn", ...]}
// gr = gain reduction in dB (0 = none, -90 = no reading); grk = bar kind per gr, default gate then dyn.
const stripCell = (kind, n, read, extra) => {
  const info = C.strip(kind, n);
  return Object.assign({ info, label: info.fallback, read }, extra);
};
const plain = (label, read, extra) => Object.assign({ label, read }, extra);
const comp = i => ({ gr: [() => C.meterValue(2, i)], grk: ["dyn"] });   // one compressor GR bar from bank 2

const VIEWS = [
  {
    id: "ch", label: "Channels", bank: 1,
    sections: () => [{
      title: "Input channels (G = gate, D = compressor gain reduction)",
      cells: range(32, i => stripCell("ch", i + 1, () => C.meterValue("in", i), {
        gr: [() => C.meterValue(1, 32 + i), () => C.meterValue(1, 64 + i)],
      })),
    }],
  },
  {
    id: "mix", label: "Mix buses", bank: 2,
    sections: () => [
      // bank 2 (reference 6): 0-15 bus, 16-21 mtx, 22-23 L/R, 24 M/C, then compressor GR:
      // 25-40 bus 1-16, 41-46 mtx 1-6, 47 L/R (one value for both), 48 M/C
      { title: "Buses (C = compressor gain reduction)", cells: range(16, i => stripCell("bus", i + 1, () => C.meterValue("bus", i), comp(25 + i))) },
      { title: "Matrix (C = compressor gain reduction)", cells: range(6, i => stripCell("mtx", i + 1, () => C.meterValue(2, 16 + i), comp(41 + i))) },
      { title: "Main (C = compressor gain reduction; L and R share one)", cells: [
        plain("Main L", () => C.meterValue("main", 0), comp(47)), plain("Main R", () => C.meterValue("main", 1), comp(47)),
        plain("Mono", () => C.meterValue(2, 24), comp(48)),
      ] },
    ],
  },
  {
    id: "ret", label: "Aux / FX", bank: 0,
    sections: () => [
      { title: "Aux inputs", cells: range(8, i => stripCell("auxin", i + 1, () => C.meterValue(0, 32 + i))) },
      { title: "FX returns", cells: range(8, i => stripCell("fxrtn", i + 1, () => C.meterValue(0, 40 + i))) },
    ],
  },
  {
    id: "io", label: "In / Out", bank: 4,
    sections: () => [
      { title: "Outputs 1-16", cells: range(16, i => plain("Out " + (i + 1), () => C.meterValue(4, 40 + i))) },
      { title: "P16 (ultranet) 1-16", cells: range(16, i => plain("P " + (i + 1), () => C.meterValue(4, 56 + i))) },
      { title: "Aux sends, AES/EBU, monitor", cells: [
        ...range(6, i => plain("Aux " + (i + 1), () => C.meterValue(4, 72 + i))),
        plain("AES 1", () => C.meterValue(4, 78)), plain("AES 2", () => C.meterValue(4, 79)),
        plain("Mon L", () => C.meterValue(4, 80)), plain("Mon R", () => C.meterValue(4, 81)),
      ] },
    ],
  },
];

let root = null, stopBank = null, raf = 0, cells = [], lastT = 0, viewId = "ch", offs = [];

const frac = db => Math.max(0, Math.min(1, (db - DB_MIN) / -DB_MIN));
const grFrac = db => db <= -90 ? 0 : Math.max(0, Math.min(1, -db / GR_RANGE));   // -90 = no value

function makeCell(c) {
  const e = el("div", "mcell");
  const lbl = el("span", "mlbl", c.label);
  const bar = el("div", "mbar"), fill = el("i", "mfill"), peak = el("b", "mpeak");
  bar.append(fill, peak);
  e.append(lbl, bar);
  const x = { c, e, fill, peak, p: DB_MIN - 1, pt: 0, v: -1, pp: -1, cls: "", gr: [], grv: [] };
  if (c.info) {
    const info = c.info;
    const upd = () => { const nm = C.S[info.nameAddr]; lbl.textContent = nm ? info.num + " " + nm : info.fallback; };
    C.own(e, C.bind(info.nameAddr, upd));
    C.own(e, C.bind(info.colorAddr, v => { e.style.setProperty("--cc", C.colorStyle(v).bar); }));
  }
  if (c.gr) {
    const g = el("div", "mgr" + (c.gr.length === 1 ? " one" : ""));
    c.gr.forEach((_, k) => {
      const kind = (c.grk && c.grk[k]) || (k ? "dyn" : "gate");
      const b = el("div", "mg " + kind), f = el("i"), t = el("span", "", kind === "gate" ? "G" : c.grk ? "C" : "D");
      b.append(f, t); g.appendChild(b); x.gr.push(f); x.grv.push(-1);
    });
    e.appendChild(g);
  }
  return x;
}

function render() {
  stopDraw();
  if (stopBank) { stopBank(); stopBank = null; }
  C.dispose(root); root.innerHTML = ""; cells = [];
  const view = VIEWS.find(v => v.id === viewId) || VIEWS[0];
  const bar = el("div", "mtabs");
  for (const v of VIEWS) {
    const b = el("button", v.id === view.id ? "sel" : "", v.label);
    b.onclick = () => { viewId = v.id; C.store("mview", v.id); render(); };
    bar.appendChild(b);
  }
  const body = el("div", "mscroll");
  const names = [];
  for (const s of view.sections()) {
    const sec = el("section", "msec");
    sec.appendChild(el("h3", "", s.title));
    const grid = el("div", "mgrid");
    for (const c of s.cells) {
      const x = makeCell(c); cells.push(x); grid.appendChild(x.e);
      if (c.info) names.push(c.info.nameAddr, c.info.colorAddr);
    }
    sec.appendChild(grid); body.appendChild(sec);
  }
  body.appendChild(el("div", "mnote", "Scale -60 to 0 dB. Thin line = peak, held 1.5 s. Red = above -3 dB." +
    (view.id === "ch" || view.id === "mix" ? " Gain reduction bars: 0 to " + GR_RANGE + " dB; empty when the desk sends no reading." : "")));
  root.append(bar, body);
  C.want(names);
  stopBank = C.meters(view.bank);
  lastT = performance.now();
  raf = requestAnimationFrame(frame);
}

function stopDraw() { if (raf) cancelAnimationFrame(raf); raf = 0; }

function frame(now) {
  raf = requestAnimationFrame(frame);
  const dt = Math.min(200, now - lastT); lastT = now;
  for (const x of cells) {
    const db = x.c.read();
    if (db >= x.p) { x.p = db; x.pt = now; }
    else if (now - x.pt > HOLD_MS) x.p = Math.max(db, x.p - dt * FALL_DB_PER_MS);
    const v = Math.round(frac(db) * 500) / 500, pp = Math.round(frac(x.p) * 500) / 500;
    if (v !== x.v) { x.v = v; x.fill.style.setProperty("--v", v); }
    if (pp !== x.pp) { x.pp = pp; x.peak.style.setProperty("--p", pp); x.peak.hidden = x.p <= DB_MIN; }
    const cls = db > CLIP_DB ? "clip" : db > HOT_DB ? "hot" : "";
    if (cls !== x.cls) { x.cls = cls; x.e.classList.toggle("clip", cls === "clip"); x.e.classList.toggle("hot", cls === "hot"); }
    if (x.gr.length) {
      for (let k = 0; k < x.gr.length; k++) {
        const g = Math.round(grFrac(x.c.gr[k]()) * 100) / 100;
        if (g !== x.grv[k]) { x.grv[k] = g; x.gr[k].style.setProperty("--v", g); }
      }
    }
  }
}

C.registerTab({
  id: "meters", label: "Meters", engineerOnly: true,
  mount(e) {
    root = e; root.classList.add("meters");
    viewId = C.load("mview", "ch");
    render();
    // the page was hidden or the socket reconnected: ask for the bank again (core also re-asks on hello)
    const vis = () => { if (!document.hidden && root && !raf) { lastT = performance.now(); raf = requestAnimationFrame(frame); } };
    document.addEventListener("visibilitychange", vis);
    offs.push(() => document.removeEventListener("visibilitychange", vis));
  },
  unmount() {
    stopDraw();
    if (stopBank) { stopBank(); stopBank = null; }
    for (const f of offs) { try { f(); } catch (e) {} }
    offs = []; cells = []; root = null;
  },
});
