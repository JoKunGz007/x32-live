// Detail tab (engineer only): one strip in depth. Sub-tabs per strip type (reference 1.1):
// Preamp/Config, Gate, Dynamics, EQ, Sends. Values and scales: docs/x32-osc-reference.md sections 0, 1, 6.
import * as C from "./core.js";

const NS = "http://www.w3.org/2000/svg";
const FS = 48000;   // sample rate for the EQ drawing (biquad maths)

// ------------------------------------------------------------ stylesheet (once)
if (!document.querySelector('link[href="css/detail.css"]')) {
  const l = document.createElement("link"); l.rel = "stylesheet"; l.href = "css/detail.css"; document.head.appendChild(l);
}

// ------------------------------------------------------------ scales (wire 0..1 <-> real units, reference section 0)
const lin = (min, max) => ({ r: f => C.linScale(f, min, max), f: v => C.linScaleInv(v, min, max), min, max });
const log = (min, max) => ({ r: f => C.logScale(f, min, max), f: v => C.logScaleInv(v, min, max), min, max });
const SC = {
  gthr: lin(-80, 0), grange: lin(3, 60), att: lin(0, 120), hold: log(0.02, 2000), rel: log(5, 4000),
  freq: log(20, 20000), hpf: log(20, 400), q: log(10, 0.3), eqg: lin(-15, 15), trim: lin(-18, 18),
  ha: lin(-12, 60), delay: lin(0.3, 500), dthr: lin(-60, 0), knee: lin(0, 5), mgain: lin(0, 24), mix: lin(0, 100),
};
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const r4 = v => (typeof v === "number" && !Number.isInteger(v)) ? Math.round(v * 10000) / 10000 : v;
const num = (a, d) => (typeof C.S[a] === "number" ? C.S[a] : d);

// ------------------------------------------------------------ formatters
const sgn = (x, d = 1) => { const t = x.toFixed(d); return (+t > 0 ? "+" : "") + (+t === 0 ? (0).toFixed(d) : t); };
const fdB = x => sgn(x, 1) + " dB";
const fms = x => x >= 1000 ? (x / 1000).toFixed(2) + " s" : x >= 100 ? x.toFixed(0) + " ms" : x >= 10 ? x.toFixed(1) + " ms" : x.toFixed(2) + " ms";
const fHz = x => { const s = C.fmtHz(x); return s.endsWith("k") ? s + "Hz" : s; };
const RATIOS = ["1.1", "1.3", "1.5", "2", "2.5", "3", "4", "5", "7", "10", "20", "100"];
const GATE_MODES = ["EXP2", "EXP3", "EXP4", "GATE", "DUCK"];
const FILTER_TYPES = ["LC6", "LC12", "HC6", "HC12", "BP Q1", "BP Q2", "BP Q3", "BP Q5", "BP Q10"];
const EQ_TYPES = ["LCut", "LShv", "PEQ", "VEQ", "HShv", "HCut", "BU6", "BU12", "BS12", "LR12", "BU18", "BU24", "BS24", "LR24"];
const TAPS = ["In/LC", "<-EQ", "EQ->", "Pre", "Post", "Grp"];
const BAND_COL = ["#ff6b6b", "#ffa94d", "#ffd43b", "#69db7c", "#4dabf7", "#da77f2"];
function srcLabel(i) {
  if (i === 0) return "Off";
  if (i <= 32) return "In " + C.pad(i);
  if (i <= 38) return "Aux " + (i - 32);
  if (i === 39) return "USB L";
  if (i === 40) return "USB R";
  if (i <= 48) { const k = i - 41; return "FX " + (Math.floor(k / 2) + 1) + (k % 2 ? "R" : "L"); }
  return "Bus " + C.pad(i - 48);
}
const SRC_OPTS = Array.from({ length: 65 }, (_, i) => [i, srcLabel(i)]);
const KEY_OPTS = SRC_OPTS.map(([i, l]) => [i, i === 0 ? "Self" : l]);   // keysrc 0: see report (reference says "as config/source")

// ------------------------------------------------------------ tab state
const ORDER = Object.entries(C.KINDS).flatMap(([k, d]) => Array.from({ length: d.count }, (_, i) => [k, i + 1]));
let root = null, body = null, subBar = null, info = null, unsel = null, stopBank = null, bankFn = null;
let need = [];          // addresses the open sub-tab shows (sent with want() after building)
let selBand = 0;        // EQ band picked for drag / pinch

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
function grp(title, ...kids) {
  const g = el("section", "grp"); if (title) g.appendChild(el("h4", "", title));
  const r = el("div", "row"); r.append(...kids.filter(Boolean)); g.appendChild(r); return g;
}
// coalesced redraw on any of the addresses (released with el)
function watch(host, addrs, fn) {
  let raf = 0, tmo = 0;   // next frame, or 60 ms if frames are paused (background tab)
  const run = () => { cancelAnimationFrame(raf); clearTimeout(tmo); raf = tmo = 0; fn(); };
  const go = () => { if (!raf) { raf = requestAnimationFrame(run); tmo = setTimeout(run, 60); } };
  for (const a of addrs) C.own(host, C.bind(a, go));
  C.own(host, () => { cancelAnimationFrame(raf); clearTimeout(tmo); raf = tmo = 0; });
  go();
  return go;
}

// ------------------------------------------------------------ live writes while dragging (40 ms gap, like core)
const queue = new Map(); let qTimer = null, qLast = 0;
function qSend() { qTimer = null; qLast = performance.now(); for (const [a, v] of queue) C.send({ t: "set", a, v: r4(v) }); queue.clear(); }
function liveSet(a, v) {
  C.setLocal(a, v); queue.set(a, v);
  const w = 40 - (performance.now() - qLast);
  if (w <= 0) qSend(); else if (!qTimer) qTimer = setTimeout(qSend, w);
}
function qFlush() { if (qTimer) { clearTimeout(qTimer); qSend(); } }

// ------------------------------------------------------------ widgets (each records its address in need)
function K(addr, label, sc, fmt, o = {}) {
  need.push(addr);
  const span = sc ? sc.max - sc.min : 1;
  return C.knob(addr, { min: 0, max: 1, label, center: o.center ?? (sc && o.centerReal !== undefined ? sc.f(o.centerReal) : 0.5),
    step: o.stepReal ? Math.abs(o.stepReal / span) : o.step, fmt: f => fmt(sc ? sc.r(f) : f) });
}
function Kenum(addr, label, labels, center = 0) {
  need.push(addr);
  return C.knob(addr, { min: 0, max: labels.length - 1, step: 1, center, label, fmt: i => labels[Math.round(i)] ?? "" });
}
function T(addr, label, cls = "") { need.push(addr); return C.toggle(addr, label, cls); }
function seg(addr, labels) {
  need.push(addr);
  const box = el("div", "seg");
  const bs = labels.map((l, i) => {
    const b = el("button", "", l); b.dataset.a = addr;
    b.onclick = () => C.set(addr, i); box.appendChild(b); return b;
  });
  C.own(box, C.bind(addr, v => bs.forEach((b, i) => b.classList.toggle("on", i === v))));
  return box;
}
function sel(addr, opts, label) {
  need.push(addr);
  const s = el("select"); s.dataset.a = addr; if (label) s.setAttribute("aria-label", label);
  for (const [v, l] of opts) { const o = el("option", "", l); o.value = v; s.appendChild(o); }
  s.value = "";
  C.own(s, C.bind(addr, v => { s.value = String(v); }));
  s.onchange = () => { if (!C.set(addr, +s.value)) s.value = addr in C.S ? String(C.S[addr]) : ""; };
  if (!label) return s;
  const w = el("label", "lsel"); w.append(el("span", "", label), s); return w;
}
// horizontal level slider (send level), relative drag; lbl shows dB
function hslider(addr, lbl) {
  need.push(addr);
  const e = el("div", "hsl"); e.dataset.a = addr;
  e.innerHTML = '<div class="tr"><div class="fl"></div><div class="z"></div></div><div class="th"></div>';
  const fl = e.querySelector(".fl"), th = e.querySelector(".th");
  let v = 0, id = null, sx = 0, sv = 0;
  const draw = () => { fl.style.width = (v * 100) + "%"; th.style.left = "calc(11px + (100% - 22px) * " + v.toFixed(4) + ")"; if (lbl) lbl.textContent = C.fmtDb(v); };
  C.own(e, C.bind(addr, x => { if (id === null) { v = +x || 0; draw(); } }));
  draw();
  e.addEventListener("pointerdown", ev => {
    if (!C.editable(addr)) { C.toast(C.whyNot()); return; }
    id = ev.pointerId; try { e.setPointerCapture(id); } catch (err) {}
    e.classList.add("drag"); sx = ev.clientX; sv = v;
  });
  e.addEventListener("pointermove", ev => {
    if (ev.pointerId !== id) return;
    const nv = clamp(sv + (ev.clientX - sx) / Math.max(1, e.clientWidth), 0, 1);
    if (nv !== v) { v = nv; draw(); liveSet(addr, v); }
  });
  const end = ev => { if (ev.pointerId !== id) return; id = null; e.classList.remove("drag"); qFlush(); };
  e.addEventListener("pointerup", end); e.addEventListener("pointercancel", end);
  return e;
}
// SVG graph that fills its box and redraws on resize / value change
function graph(cls, draw) {
  const g = el("div", "graph " + cls);
  const svg = document.createElementNS(NS, "svg"); g.appendChild(svg);
  const dim = { w: 300, h: 200 };
  const redraw = () => {
    const r = g.getBoundingClientRect(); dim.w = Math.max(50, r.width); dim.h = Math.max(50, r.height);
    svg.setAttribute("viewBox", `0 0 ${dim.w} ${dim.h}`); svg.innerHTML = draw(dim.w, dim.h);
  };
  const ro = new ResizeObserver(() => redraw()); ro.observe(g); C.own(g, () => ro.disconnect());
  return { g, svg, dim, redraw };
}
// pointer drag on a graph: start(e, x, y) -> state|null, move(dx, dy, st), optional pinch(scale, st)
function dragOn(g, o) {
  const pts = new Map(); let st = null, d0 = 0;
  const dist = () => { const [a, b] = [...pts.values()]; return Math.hypot(a.x - b.x, a.y - b.y) || 1; };
  g.addEventListener("pointerdown", e => {
    if (o.sync) o.sync();   // fresh size and point positions before picking
    const r = g.getBoundingClientRect();
    pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
    try { g.setPointerCapture(e.pointerId); } catch (err) {}
    e.preventDefault();
    if (pts.size === 1) { st = o.start(e.clientX - r.left, e.clientY - r.top); if (st) { st.x = e.clientX; st.y = e.clientY; } }
    else if (pts.size === 2 && st && o.pinch) { d0 = dist(); st.pinch = o.pinchStart ? o.pinchStart(st) : null; }
  });
  g.addEventListener("pointermove", e => {
    if (!pts.has(e.pointerId)) return;
    pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (!st) return;
    if (pts.size >= 2 && o.pinch && st.pinch !== undefined) o.pinch(dist() / d0, st);
    else if (pts.size === 1 && st.pinch === undefined) o.move(e.clientX - st.x, e.clientY - st.y, st);
  });
  const end = e => { if (!pts.delete(e.pointerId)) return; if (!pts.size) { st = null; qFlush(); } };
  g.addEventListener("pointerup", end); g.addEventListener("pointercancel", end);
}
function canEdit(addrs) {
  for (const a of addrs) if (!C.editable(a)) { C.toast(C.whyNot()); return false; }
  return true;
}
// gain-reduction bar (0 at top, grows down to -30 dB)
function grMeter() {
  const e = el("div", "grm"); e.innerHTML = "<i></i><b>GR</b><span>0</span>";
  const bar = e.querySelector("i"), txt = e.querySelector("span");
  return { e, set(db) { const g = typeof db === "number" && db > -89 ? Math.min(0, db) : 0;   // -90 = no reading (fakedesk, or bank not arrived)
     bar.style.height = (clamp(-g / 30, 0, 1) * 100) + "%"; txt.textContent = g < -0.5 ? g.toFixed(0) : "0"; } };
}

// ------------------------------------------------------------ SVG pieces
const line = (x1, y1, x2, y2, cls) => `<line class="${cls}" x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}"/>`;
const text = (x, y, t, cls = "gl", anchor = "start") => `<text class="${cls}" x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="${anchor}">${t}</text>`;
const pathOf = pts => pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join("");
const PAD = { l: 30, r: 8, t: 8, b: 18 };
// transfer-curve frame for dB in lo..0 on both axes
function transferFrame(w, h, lo, step) {
  const pw = w - PAD.l - PAD.r, ph = h - PAD.t - PAD.b;
  const X = d => PAD.l + (d - lo) / -lo * pw, Y = d => PAD.t + (1 - (d - lo) / -lo) * ph;
  let s = "";
  for (let d = lo; d <= 0; d += step) {
    s += line(X(d), PAD.t, X(d), PAD.t + ph, "gg") + line(PAD.l, Y(d), PAD.l + pw, Y(d), "gg");
    s += text(PAD.l - 3, Y(d) + 3, d, "gl", "end") + (d > lo ? text(X(d), h - 5, d, "gl", "middle") : "");
  }
  s += line(X(lo), Y(lo), X(0), Y(0), "gd");
  return { X, Y, pw, ph, s };
}

// ------------------------------------------------------------ strip picker
function picker() {
  const bar = el("div", "dpick");
  const idx = ORDER.findIndex(([k, n]) => k === info.kind && n === info.n);
  const go = d => { const [k, n] = ORDER[(idx + d + ORDER.length) % ORDER.length]; C.select({ kind: k, n }); };
  const prev = el("button", "arrow", "‹"), next = el("button", "arrow", "›");
  prev.setAttribute("aria-label", "Previous strip"); next.setAttribute("aria-label", "Next strip");
  prev.onclick = () => go(-1); next.onclick = () => go(1);
  const nm = el("div", "pname"), n1 = el("span", "num", info.num), n2 = el("span", "txt", info.fallback);
  nm.append(n1, n2);
  C.own(nm, C.bind(info.nameAddr, v => { n2.textContent = v || info.fallback; }));
  C.own(nm, C.bind(info.colorAddr, v => { const c = C.colorStyle(v); nm.style.borderLeftColor = c.bar; nm.style.background = c.bg; nm.style.color = c.fg; }));
  const kind = el("select", "kind"); kind.setAttribute("aria-label", "Strip type");
  for (const k in C.KINDS) { const o = el("option", "", C.KINDS[k].label); o.value = k; kind.appendChild(o); }
  kind.value = info.kind;
  kind.onchange = () => C.select({ kind: kind.value, n: 1 });
  const nsel = el("select", "nsel"); nsel.setAttribute("aria-label", "Strip number");
  const cnt = C.KINDS[info.kind].count;
  for (let n = 1; n <= cnt; n++) { const o = el("option", "", String(n)); o.value = n; nsel.appendChild(o); }
  nsel.value = info.n; nsel.hidden = cnt < 2;
  nsel.onchange = () => C.select({ kind: info.kind, n: +nsel.value });
  bar.append(prev, nm, next, kind, nsel);
  return bar;
}

function subTabs(i) {
  const t = [{ id: "cfg", label: i.preamp ? "Preamp" : "Config" }];
  if (i.gate) t.push({ id: "gate", label: "Gate" });
  if (i.dyn) t.push({ id: "dyn", label: "Dynamics" });
  if (i.eqBands) t.push({ id: "eq", label: "EQ" });
  if (i.busSends || i.mtxSends) t.push({ id: "sends", label: i.busSends ? "Sends" : "Mtx sends" });
  return t;
}
function curSub() { const t = subTabs(info), id = C.load("detsub", "cfg"); return (t.find(x => x.id === id) || t[0]).id; }

// ------------------------------------------------------------ render
function render() {
  if (!root) return;
  stopMeters(); C.dispose(root); root.innerHTML = "";
  info = C.selected || C.strip("ch", 1);
  root.appendChild(picker());
  subBar = el("div", "dsubs"); root.appendChild(subBar);
  body = el("div", "dbody"); root.appendChild(body);
  renderBody();
}
function stopMeters() { if (stopBank) { stopBank(); stopBank = null; } bankFn = null; }
function useBank(bank, fn) { bankFn = fn; stopBank = C.meters(bank, v => { if (bankFn) bankFn(v || []); }); }

function renderBody() {
  stopMeters(); C.dispose(body); body.innerHTML = ""; need = [];
  const id = curSub();
  subBar.innerHTML = "";
  for (const t of subTabs(info)) {
    const b = el("button", t.id === id ? "sel" : "", t.label);
    b.onclick = () => { C.store("detsub", t.id); renderBody(); };
    subBar.appendChild(b);
  }
  const build = { cfg: tabConfig, gate: tabGate, dyn: tabDyn, eq: tabEq, sends: tabSends }[id];
  try { body.appendChild(build(info)); } catch (e) { console.error(e); }
  C.want(need);
  C.applyEditable();
}

// ------------------------------------------------------------ 1. Preamp / Config
function tabConfig(i) {
  const box = el("div", "ctrls cfg"), p = i.prefix;
  // name + colour
  need.push(i.nameAddr, i.colorAddr);
  const inp = el("input", "name"); inp.type = "text"; inp.maxLength = 12; inp.dataset.a = i.nameAddr;
  inp.placeholder = i.fallback; inp.setAttribute("aria-label", "Name"); inp.autocomplete = "off"; inp.spellcheck = false;
  C.own(inp, C.bind(i.nameAddr, v => { if (document.activeElement !== inp) inp.value = v || ""; }));
  inp.onchange = () => { const v = inp.value.replace(/[\x00-\x1f]/g, "").slice(0, 12); if (!C.set(i.nameAddr, v)) inp.value = C.S[i.nameAddr] || ""; };
  inp.onkeydown = e => { if (e.key === "Enter") inp.blur(); };
  const sw = el("div", "swatches");
  const sws = C.COLORS.map((c, n) => {
    const b = el("button", "sw" + (c.inv ? " inv" : ""), c.name); b.dataset.a = i.colorAddr;
    b.style.setProperty("--c", c.css); b.setAttribute("aria-label", "Colour " + c.name);
    b.onclick = () => C.set(i.colorAddr, n); sw.appendChild(b); return b;
  });
  C.own(sw, C.bind(i.colorAddr, v => sws.forEach((b, n) => b.classList.toggle("on", n === v))));
  box.appendChild(grp("Name", inp));
  box.appendChild(grp("Colour", sw));
  if (i.preamp) {
    const src = p + "/config/source";
    const g = grp("Input", sel(src, SRC_OPTS, "Source"));
    const ha = el("div", "ha"); g.querySelector(".row").appendChild(ha);
    const row2 = el("div", "row");
    row2.append(K(p + "/preamp/trim", "Trim", SC.trim, fdB, { centerReal: 0, stepReal: 0.25 }), T(p + "/preamp/invert", "Ø Phase"));
    g.appendChild(row2);
    // headamp: source In 1..32 -> local headamp source-1 (default routing assumed; /-ha/NN/index isn't in x32map)
    const inner = el("div", "row"); ha.appendChild(inner);
    C.own(ha, C.bind(src, v => {
      C.dispose(inner); inner.innerHTML = "";
      if (v >= 1 && v <= 32) {
        const h = "/headamp/" + String(v - 1).padStart(3, "0"), gain = h + "/gain", ph = h + "/phantom";
        const keep = need; need = [];
        inner.appendChild(K(gain, "Gain", SC.ha, fdB, { centerReal: 0, stepReal: 0.5 }));
        const hb = C.holdButton("48V", () => C.set(ph, num(ph, 0) ? 0 : 1));
        hb.classList.add("p48"); hb.dataset.a = ph;
        C.own(hb, C.bind(ph, x => { hb.classList.toggle("on", !!x); hb.querySelector(".lbl").textContent = x ? "48V ON" : "48V off"; }));
        need.push(ph); inner.appendChild(hb);
        inner.appendChild(el("span", "hint", "Headamp " + v + " (hold 1 s for 48V)"));
        C.want(need); need = keep;
      } else inner.appendChild(el("span", "hint", "No local headamp for this source: use Trim."));
      C.applyEditable();
    }));
    box.appendChild(g);
  }
  if (i.kind === "mtx") box.appendChild(grp("Input", T(p + "/config/preamp/invert", "Ø Phase")));
  if (i.kind === "ch") {
    box.appendChild(grp("Low cut", T(p + "/preamp/hpon", "On"),
      K(p + "/preamp/hpf", "Freq", SC.hpf, fHz, { centerReal: 80 }), seg(p + "/preamp/hpslope", ["12", "18", "24"]),
      el("span", "hint", "dB/oct")));
  }
  if (i.delay) box.appendChild(grp("Delay", T(p + "/delay/on", "On"), K(p + "/delay/time", "Time", SC.delay, fms, { centerReal: 0.3, stepReal: 0.1 })));
  return box;
}

// ------------------------------------------------------------ 2. Gate
function gateOut(x, thr, range, mode) {
  if (mode === 4) return x >= thr ? x - range : x;                    // DUCK
  if (x >= thr) return x;
  if (mode === 3) return x - range;                                   // GATE
  return Math.max(x - range, thr + (x - thr) * (mode + 2));           // EXP2/3/4
}
function levelIdx(i) { return { ch: i.n - 1, bus: i.n - 1, mtx: 15 + i.n, main: 22, mc: 24 }[i.kind]; }
function dynGrIdx(i) { return { ch: 63 + i.n, bus: 24 + i.n, mtx: 40 + i.n, main: 47, mc: 48 }[i.kind]; }

function split(gcol, ctrls) { const s = el("div", "split"); s.append(gcol, ctrls); return s; }

function tabGate(i) {
  const p = i.prefix + "/gate", A = { thr: p + "/thr", range: p + "/range", mode: p + "/mode", on: p + "/on" };
  let lvl = -90;
  const G = graph("gate", (w, h) => {
    const thr = SC.gthr.r(num(A.thr, 0.25)), range = SC.grange.r(num(A.range, 0.5)), mode = num(A.mode, 3);
    const F = transferFrame(w, h, -80, 20);
    const pts = []; for (let x = -80; x <= 0; x += 0.5) pts.push([F.X(x), F.Y(clamp(gateOut(x, thr, range, mode), -80, 0))]);
    let s = F.s + line(F.X(thr), PAD.t, F.X(thr), PAD.t + F.ph, "gthr");
    s += `<path class="gc${num(A.on, 0) ? "" : " off"}" d="${pathOf(pts)}"/>`;
    s += text(F.X(thr) + 4, PAD.t + 12, "thr " + thr.toFixed(1), "gv") + text(PAD.l + 4, PAD.t + F.ph - 6, GATE_MODES[mode] + " · range " + range.toFixed(0) + " dB", "gv");
    if (lvl > -80) s += `<circle class="gdot" cx="${F.X(lvl).toFixed(1)}" cy="${F.Y(clamp(gateOut(lvl, thr, range, mode), -80, 0)).toFixed(1)}" r="5"/>`;
    return s;
  });
  const redraw = watch(G.g, [A.thr, A.range, A.mode, A.on], G.redraw);
  dragOn(G.g, {
    sync: G.redraw,
    start() { if (!canEdit([A.thr, A.range])) return null; return { thr: SC.gthr.r(num(A.thr, 0.25)), range: SC.grange.r(num(A.range, 0.5)) }; },
    move(dx, dy, st) {
      const pw = G.dim.w - PAD.l - PAD.r, ph = G.dim.h - PAD.t - PAD.b;
      const thr = Math.round(clamp(st.thr + dx / pw * 80, -80, 0) * 2) / 2, range = Math.round(clamp(st.range + dy / ph * 57, 3, 60));
      if (Math.abs(SC.gthr.f(thr) - num(A.thr, -1)) > 1e-6) liveSet(A.thr, SC.gthr.f(thr));
      if (Math.abs(SC.grange.f(range) - num(A.range, -1)) > 1e-6) liveSet(A.range, SC.grange.f(range));
    },
  });
  const gr = grMeter();
  if (i.kind === "ch") useBank(1, v => { lvl = typeof v[i.n - 1] === "number" ? v[i.n - 1] : -90; gr.set(v[31 + i.n]); redraw(); });
  const gcol = el("div", "gcol"), gw = el("div", "gwrap"); gw.append(G.g, gr.e); gcol.append(gw, el("div", "hint", "Drag: left/right = threshold, up/down = range"));
  const ctrls = el("div", "ctrls");
  ctrls.append(
    grp("Gate", T(A.on, "On"), seg(A.mode, GATE_MODES)),
    grp("", K(A.thr, "Threshold", SC.gthr, fdB, { stepReal: 0.5, centerReal: -40 }), K(A.range, "Range", SC.grange, x => x.toFixed(0) + " dB", { stepReal: 1, centerReal: 30 }),
      K(p + "/attack", "Attack", SC.att, fms, { centerReal: 0 }), K(p + "/hold", "Hold", SC.hold, fms), K(p + "/release", "Release", SC.rel, fms)),
    grp("Key", sel(p + "/keysrc", KEY_OPTS, "Source"), T(p + "/filter/on", "Filter"), sel(p + "/filter/type", FILTER_TYPES.map((l, n) => [n, l]), "Type"),
      K(p + "/filter/f", "Freq", SC.freq, fHz)),
  );
  return split(gcol, ctrls);
}

// ------------------------------------------------------------ 3. Dynamics
function compOut(x, thr, ratio, knee, mode) {
  if (mode === 1) return x >= thr ? x : thr + (x - thr) * ratio;      // EXP: downward expander
  const w = knee * 2;   // knee 0..5 drawn as 0..10 dB wide (cosmetic)
  if (w > 0 && Math.abs(x - thr) <= w / 2) return x + (1 / ratio - 1) * Math.pow(x - thr + w / 2, 2) / (2 * w);
  return x <= thr ? x : thr + (x - thr) / ratio;
}
function tabDyn(i) {
  const p = i.prefix + "/dyn", A = { thr: p + "/thr", ratio: p + "/ratio", knee: p + "/knee", mode: p + "/mode", mgain: p + "/mgain", on: p + "/on" };
  let lvl = -90;
  const G = graph("dyn", (w, h) => {
    const thr = SC.dthr.r(num(A.thr, 0.5)), ri = num(A.ratio, 5), ratio = +RATIOS[ri] || 3, knee = SC.knee.r(num(A.knee, 0.2));
    const mode = num(A.mode, 0), mg = SC.mgain.r(num(A.mgain, 0));
    const F = transferFrame(w, h, -60, 10);
    const out = x => clamp(compOut(x, thr, ratio, knee, mode) + mg, -60, 0);
    const pts = []; for (let x = -60; x <= 0; x += 0.5) pts.push([F.X(x), F.Y(out(x))]);
    let s = F.s + line(F.X(thr), PAD.t, F.X(thr), PAD.t + F.ph, "gthr");
    s += `<path class="gc${num(A.on, 0) ? "" : " off"}" d="${pathOf(pts)}"/>`;
    s += text(F.X(thr) + 4, PAD.t + 12, "thr " + thr.toFixed(1), "gv") + text(PAD.l + 4, PAD.t + F.ph - 6, (mode ? "EXP " : "COMP ") + RATIOS[ri] + ":1" + (mg ? " · +" + mg.toFixed(1) + " dB" : ""), "gv");
    if (lvl > -60) s += `<circle class="gdot" cx="${F.X(lvl).toFixed(1)}" cy="${F.Y(out(lvl)).toFixed(1)}" r="5"/>`;
    return s;
  });
  const redraw = watch(G.g, Object.values(A), G.redraw);
  dragOn(G.g, {
    sync: G.redraw,
    start() { if (!canEdit([A.thr, A.ratio])) return null; return { thr: SC.dthr.r(num(A.thr, 0.5)), ratio: num(A.ratio, 5) }; },
    move(dx, dy, st) {
      const pw = G.dim.w - PAD.l - PAD.r;
      const thr = Math.round(clamp(st.thr + dx / pw * 60, -60, 0) * 2) / 2, ratio = clamp(Math.round(st.ratio - dy / 18), 0, 11);
      if (Math.abs(SC.dthr.f(thr) - num(A.thr, -1)) > 1e-6) liveSet(A.thr, SC.dthr.f(thr));
      if (ratio !== num(A.ratio, -1)) liveSet(A.ratio, ratio);
    },
  });
  const gr = grMeter();
  const li = levelIdx(i), gi = dynGrIdx(i);
  useBank(i.kind === "ch" ? 1 : 2, v => { lvl = typeof v[li] === "number" ? v[li] : -90; gr.set(v[gi]); redraw(); });
  const gcol = el("div", "gcol"), gw = el("div", "gwrap"); gw.append(G.g, gr.e); gcol.append(gw, el("div", "hint", "Drag: left/right = threshold, up/down = ratio"));
  const ctrls = el("div", "ctrls");
  ctrls.append(
    grp("Compressor", T(A.on, "On"), seg(A.mode, ["COMP", "EXP"]), seg(p + "/det", ["PEAK", "RMS"]), seg(p + "/env", ["LIN", "LOG"])),
    grp("", K(A.thr, "Threshold", SC.dthr, fdB, { stepReal: 0.5, centerReal: -20 }), Kenum(A.ratio, "Ratio", RATIOS.map(r => r + ":1"), 5),
      K(A.knee, "Knee", SC.knee, x => x.toFixed(0), { stepReal: 1, centerReal: 1 }), K(A.mgain, "Gain", SC.mgain, fdB, { stepReal: 0.5, centerReal: 0 }),
      K(p + "/mix", "Mix", SC.mix, x => x.toFixed(0) + " %", { stepReal: 5, centerReal: 100 })),
    grp("", K(p + "/attack", "Attack", SC.att, fms, { centerReal: 10 }), K(p + "/hold", "Hold", SC.hold, fms), K(p + "/release", "Release", SC.rel, fms),
      T(p + "/auto", "Auto")),
    grp("Position", seg(p + "/pos", ["Pre EQ", "Post EQ"])),
    grp("Key", ["ch", "bus"].includes(i.kind) ? sel(p + "/keysrc", KEY_OPTS, "Source") : null, T(p + "/filter/on", "Filter"),
      sel(p + "/filter/type", FILTER_TYPES.map((l, n) => [n, l]), "Type"), K(p + "/filter/f", "Freq", SC.freq, fHz)),
  );
  return split(gcol, ctrls);
}

// ------------------------------------------------------------ 4. EQ (RBJ biquads at 48 kHz; shapes approximate the desk)
function biq(kind, F, G, Q) {
  const w0 = 2 * Math.PI * clamp(F, 10, FS * 0.45) / FS, c = Math.cos(w0), s = Math.sin(w0), al = s / (2 * Q), A = Math.pow(10, G / 40), sq = 2 * Math.sqrt(A) * al;
  switch (kind) {
    case "peak": return [1 + al * A, -2 * c, 1 - al * A, 1 + al / A, -2 * c, 1 - al / A];
    case "ls": return [A * ((A + 1) - (A - 1) * c + sq), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - sq), (A + 1) + (A - 1) * c + sq, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - sq];
    case "hs": return [A * ((A + 1) + (A - 1) * c + sq), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - sq), (A + 1) - (A - 1) * c + sq, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - sq];
    case "hp": return [(1 + c) / 2, -(1 + c), (1 + c) / 2, 1 + al, -2 * c, 1 - al];
    case "lp": return [(1 - c) / 2, 1 - c, (1 - c) / 2, 1 + al, -2 * c, 1 - al];
    case "hp1": { const k = Math.tan(w0 / 2); return [1, -1, 0, 1 + k, k - 1, 0]; }
    case "lp1": { const k = Math.tan(w0 / 2); return [k, k, 0, 1 + k, k - 1, 0]; }
  }
  return [1, 0, 0, 1, 0, 0];
}
function magDb(sx, w) {
  const c1 = Math.cos(w), s1 = Math.sin(w), c2 = Math.cos(2 * w), s2 = Math.sin(2 * w);
  const nr = sx[0] + sx[1] * c1 + sx[2] * c2, ni = -(sx[1] * s1 + sx[2] * s2), dr = sx[3] + sx[4] * c1 + sx[5] * c2, di = -(sx[4] * s1 + sx[5] * s2);
  return 10 * Math.log10((nr * nr + ni * ni) / (dr * dr + di * di) + 1e-30);
}
// filter of order 1..4 (Butterworth / Bessel / Linkwitz-Riley Q values)
const XO = { 6: [1, [0]], 7: [2, [0.7071]], 8: [2, [0.5774]], 9: [2, [0.5]], 10: [3, [1]], 11: [4, [0.5412, 1.3066]], 12: [4, [0.5219, 0.8055]], 13: [4, [0.7071, 0.7071]] };
function crossover(type, F, high) {
  const [order, qs] = XO[type], k = high ? "lp" : "hp";
  if (order === 1) return [biq(k + "1", F)];
  if (order === 3) return [biq(k + "1", F), biq(k, F, 0, 1)];
  return qs.map(q => biq(k, F, 0, q));
}
function bandSecs(type, F, G, Q, high) {
  if (type === 0) return [biq("hp", F, 0, 0.7071)];
  if (type === 1) return [biq("ls", F, G, Math.min(Q, 2))];
  if (type === 2 || type === 3) return [biq("peak", F, G, Q)];
  if (type === 4) return [biq("hs", F, G, Math.min(Q, 2))];
  if (type === 5) return [biq("lp", F, 0, 0.7071)];
  if (XO[type]) return crossover(type, F, high);
  return [];
}
const lowCutSecs = (F, slope) => slope === 1 ? [biq("hp1", F), biq("hp", F, 0, 1)] : slope === 2 ? [biq("hp", F, 0, 0.5412), biq("hp", F, 0, 1.3066)] : [biq("hp", F, 0, 0.7071)];
const hasGain = t => t >= 1 && t <= 4;

function tabEq(i) {
  const p = i.prefix + "/eq", nb = i.eqBands, maxType = ["mtx", "main", "mc"].includes(i.kind) ? 13 : 5;
  const B = Array.from({ length: nb }, (_, b) => { const q = p + "/" + (b + 1); return { type: q + "/type", f: q + "/f", g: q + "/g", q: q + "/q" }; });
  const hp = i.kind === "ch" ? { on: i.prefix + "/preamp/hpon", f: i.prefix + "/preamp/hpf", slope: i.prefix + "/preamp/hpslope" } : null;
  if (hp) need.push(hp.on, hp.f, hp.slope);
  need.push(p + "/on");
  if (selBand >= nb) selBand = 0;
  const band = b => ({ type: num(B[b].type, 2), F: SC.freq.r(num(B[b].f, 0.5)), G: SC.eqg.r(num(B[b].g, 0.5)), Q: SC.q.r(num(B[b].q, 0.5)) });
  const LO = -16, HI = 16, FX = [20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000];
  let pos = [];   // band points in px, for picking
  const G = graph("eq", (w, h) => {
    const pw = w - PAD.l - PAD.r, ph = h - PAD.t - PAD.b;
    const X = f => PAD.l + Math.log(f / 20) / Math.log(1000) * pw, Y = d => PAD.t + (1 - (clamp(d, LO, HI) - LO) / (HI - LO)) * ph;
    let s = "";
    for (const f of FX) s += line(X(f), PAD.t, X(f), PAD.t + ph, "gg") + (f > 20 && f < 20000 ? text(X(f), h - 5, f >= 1000 ? f / 1000 + "k" : f, "gl", "middle") : "");
    for (let d = -15; d <= 15; d += 5) s += line(PAD.l, Y(d), PAD.l + pw, Y(d), d === 0 ? "gd" : "gg") + text(PAD.l - 3, Y(d) + 3, (d > 0 ? "+" : "") + d, "gl", "end");
    const on = !!num(p + "/on", 1), N = Math.max(60, Math.round(pw / 3));
    const freqs = Array.from({ length: N + 1 }, (_, k) => 20 * Math.pow(1000, k / N)), ws = freqs.map(f => 2 * Math.PI * f / FS);
    const total = freqs.map(() => 0);
    const bs = B.map((_, b) => band(b));
    bs.forEach((bd, b) => {
      const sx = bandSecs(bd.type, bd.F, bd.G, bd.Q, b >= nb / 2);
      const db = ws.map(w0 => sx.reduce((a, x) => a + magDb(x, w0), 0));
      if (on) db.forEach((d, k) => { total[k] += d; });
      s += `<path class="gb" style="stroke:${BAND_COL[b]}" d="${pathOf(db.map((d, k) => [X(freqs[k]), Y(d)]))}"/>`;
    });
    if (hp && num(hp.on, 0)) {
      const sx = lowCutSecs(SC.hpf.r(num(hp.f, 0)), num(hp.slope, 0));
      ws.forEach((w0, k) => { total[k] += sx.reduce((a, x) => a + magDb(x, w0), 0); });
    }
    const tp = total.map((d, k) => [X(freqs[k]), Y(d)]);
    s += `<path class="gfill${on ? "" : " off"}" d="${pathOf(tp)}L${X(20000).toFixed(1)} ${Y(0).toFixed(1)}L${X(20).toFixed(1)} ${Y(0).toFixed(1)}Z"/>`;
    s += `<path class="gc${on ? "" : " off"}" d="${pathOf(tp)}"/>`;
    pos = bs.map((bd, b) => [X(bd.F), Y(hasGain(bd.type) ? bd.G : 0)]);
    pos.forEach(([x, y], b) => {
      s += `<circle class="gpt${b === selBand ? " sel" : ""}" style="fill:${BAND_COL[b]}" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${b === selBand ? 13 : 11}"/>` + text(x, y + 4, b + 1, "gpn", "middle");
    });
    if (!on) s += text(PAD.l + 6, PAD.t + 14, "EQ off", "gv");
    return s;
  });
  const addrs = [p + "/on", ...B.flatMap(b => [b.type, b.f, b.g, b.q])].concat(hp ? [hp.on, hp.f, hp.slope] : []);
  const redraw = watch(G.g, addrs, G.redraw);
  const rows = [];
  const pick = b => { selBand = b; rows.forEach((r, n) => r.classList.toggle("sel", n === b)); redraw(); };
  dragOn(G.g, {
    sync: G.redraw,
    start(x, y) {
      let best = -1, bd = 1e9;
      pos.forEach(([px, py], b) => { const d = Math.hypot(px - x, py - y); if (d < bd) { bd = d; best = b; } });
      if (best < 0 || bd > 44) return null;
      pick(best);
      const a = B[best];
      if (!canEdit([a.f, a.g])) return null;
      return { b: best, f: num(a.f, 0.5), g: num(a.g, 0.5), q: num(a.q, 0.5), gain: hasGain(num(a.type, 2)) };
    },
    move(dx, dy, st) {
      const pw = G.dim.w - PAD.l - PAD.r, ph = G.dim.h - PAD.t - PAD.b, a = B[st.b];
      const f = Math.round(clamp(st.f + dx / pw, 0, 1) * 200) / 200;
      if (Math.abs(f - num(a.f, -1)) > 1e-6) liveSet(a.f, f);
      if (st.gain) {
        const g = Math.round(clamp(st.g - dy / ph * (HI - LO) / 30, 0, 1) * 120) / 120;
        if (Math.abs(g - num(a.g, -1)) > 1e-6) liveSet(a.g, g);
      }
    },
    pinchStart: st => SC.q.r(st.q),
    pinch(scale, st) {   // spread = wider = lower Q
      const a = B[st.b], q = Math.round(clamp(SC.q.f(clamp(st.pinch / scale, 0.3, 10)), 0, 1) * 71) / 71;
      if (Math.abs(q - num(a.q, -1)) > 1e-6) liveSet(a.q, q);
    },
  });
  const ctrls = el("div", "ctrls");
  ctrls.appendChild(grp("EQ", T(p + "/on", "On"), hp ? T(hp.on, "Low cut") : null, hp ? K(hp.f, "LC freq", SC.hpf, fHz, { centerReal: 80 }) : null));
  const types = EQ_TYPES.slice(0, maxType + 1).map((l, n) => [n, l]);
  B.forEach((a, b) => {
    const r = el("section", "grp band" + (b === selBand ? " sel" : ""));
    const chip = el("button", "bn", String(b + 1)); chip.style.background = BAND_COL[b]; chip.setAttribute("aria-label", "Band " + (b + 1));
    chip.onclick = () => pick(b);
    const row = el("div", "row");
    row.append(chip, sel(a.type, types), K(a.f, "Freq", SC.freq, fHz, { stepReal: 0 }), K(a.g, "Gain", SC.eqg, fdB, { centerReal: 0, stepReal: 0.25 }),
      K(a.q, "Q", SC.q, x => x.toFixed(2)));
    r.appendChild(row); rows.push(r); ctrls.appendChild(r);
  });
  const gcol = el("div", "gcol");
  gcol.append(G.g, el("div", "hint", "Drag a point: freq + gain. Pinch (or the Q knob): width."));
  return split(gcol, ctrls);
}

// ------------------------------------------------------------ 5. Sends
function tabSends(i) {
  const box = el("div", "ctrls sends"), max = i.busSends || i.mtxSends, toMtx = !i.busSends;
  const taps = TAPS.slice(0, i.busSends ? 6 : 5).map((l, n) => [n, l]);
  box.appendChild(el("div", "hint", toMtx ? "Sends to the 6 matrices." : "Sends to the 16 mix buses. Pan and tap point are set on odd sends (they apply to the pair)."));
  for (let b = 1; b <= max; b++) {
    const a = C.sendAddrs(i, b); if (!a) continue;
    const tgt = (toMtx ? "/mtx/" : "/bus/") + C.pad(b) + "/config/name";
    need.push(tgt);
    const r = el("section", "grp send");
    const nm = el("div", "sname"), n1 = el("span", "num", (toMtx ? "M" : "B") + b), n2 = el("span", "txt", "");
    nm.append(n1, n2);
    C.own(nm, C.bind(tgt, v => { n2.textContent = v || ""; }));
    const db = el("span", "sdb");
    const row = el("div", "row");
    row.append(nm, T(a.on, "ON"), hslider(a.level, db), db);
    if (a.pan) row.appendChild(K(a.pan, "Pan", null, C.fmtPan));
    if (a.type) row.appendChild(sel(a.type, taps, "Tap"));
    C.own(r, C.bind(a.on, v => r.classList.toggle("off", !v)));
    r.appendChild(row); box.appendChild(r);
  }
  return box;
}

// ------------------------------------------------------------ tab
C.registerTab({
  id: "detail", label: "Detail", engineerOnly: true,
  mount(e) {
    root = e; root.classList.add("det");
    if (!C.selected) C.select({ kind: "ch", n: 1 });
    unsel = C.onSelect(() => render());
    render();
  },
  unmount() {
    qFlush(); stopMeters();
    if (unsel) { unsel(); unsel = null; }
    root = body = subBar = null;
  },
});
