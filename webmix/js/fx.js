// FX tab (engineer only): the rack of 8 FX slots, and an editor for one slot.
// Values: docs/x32-osc-reference.md section 3. Slots 1-4 take every type and are fed by source L/R
// (send effects, returns on FX Ret 2N-1/2N); slots 5-8 take the 34 insert types and use other numbers.
import * as C from "./core.js";

function css(name) {   // this tab's stylesheet, once
  if (document.querySelector('link[data-wm="' + name + '"]')) return;
  const l = document.createElement("link");
  l.rel = "stylesheet"; l.href = "css/" + name + ".css"; l.dataset.wm = name;
  document.head.appendChild(l);
}
css("fx");

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

// ------------------------------------------------------------ type lists (reference 3.2, 3.3)
const TYPES_1_4 = ("HALL AMBI RPLT ROOM CHAM PLAT VREV VRM GATE RVRS DLY 3TAP 4TAP CRS FLNG PHAS DIMC FILT ROTA PAN " +
  "SUB D/RV CR/R FL/R D/CR D/FL MODD GEQ2 GEQ TEQ2 TEQ DES2 DES P1A P1A2 PQ5 PQ5S WAVD LIM CMB " +
  "CMB2 FAC FAC1M FAC2 LEC LEC2 ULC ULC2 ENH2 ENH EXC2 EXC IMG EDI SON AMP2 AMP DRV2 DRV PIT2 PIT").split(" ");
const TYPES_5_8 = ("GEQ2 GEQ TEQ2 TEQ DES2 DES P1A P1A2 PQ5 PQ5S WAVD LIM FAC FAC1M FAC2 LEC LEC2 ULC ULC2 ENH2 " +
  "ENH EXC2 EXC IMG EDI SON AMP2 AMP DRV2 DRV PHAS FILT PAN SUB").split(" ");
const LONG = {
  HALL: "Hall Reverb", AMBI: "Ambiance", RPLT: "Rich Plate", ROOM: "Room", CHAM: "Chamber", PLAT: "Plate",
  VREV: "Vintage Reverb", VRM: "Vintage Room", GATE: "Gated Reverb", RVRS: "Reverse Reverb", DLY: "Stereo Delay",
  "3TAP": "3-Tap Delay", "4TAP": "Rhythm Delay", CRS: "Stereo Chorus", FLNG: "Stereo Flanger", PHAS: "Stereo Phaser",
  DIMC: "Dimension-C", FILT: "Mood Filter", ROTA: "Rotary Speaker", PAN: "Tremolo/Panner", SUB: "Suboctaver",
  "D/RV": "Delay+Chamber", "CR/R": "Chorus+Chamber", "FL/R": "Flanger+Chamber", "D/CR": "Delay+Chorus",
  "D/FL": "Delay+Flanger", MODD: "Modulation Delay", GEQ2: "Dual GEQ", GEQ: "Stereo GEQ", TEQ2: "Dual TrueEQ",
  TEQ: "Stereo TrueEQ", DES2: "Dual DeEsser", DES: "Stereo DeEsser", P1A: "Xtec EQ1", P1A2: "Dual Xtec EQ1",
  PQ5: "Xtec EQ5", PQ5S: "Stereo Xtec EQ5", WAVD: "Wave Designer", LIM: "Precision Limiter", CMB: "Combinator",
  CMB2: "Dual Combinator", FAC: "Fair Comp", FAC1M: "Fair Comp M/S", FAC2: "Dual Fair Comp", LEC: "Leisure Comp",
  LEC2: "Dual Leisure Comp", ULC: "Ultimo Comp", ULC2: "Dual Ultimo Comp", ENH2: "Dual Enhancer", ENH: "Stereo Enhancer",
  EXC2: "Dual Exciter", EXC: "Stereo Exciter", IMG: "Imager", EDI: "Edison EX1", SON: "Sound Maxer",
  AMP2: "Dual Guitar Amp", AMP: "Stereo Guitar Amp", DRV2: "Dual Tube Stage", DRV: "Stereo Tube Stage",
  PIT2: "Dual Pitch Shifter", PIT: "Stereo Pitch Shifter",
};
const typesOf = n => (n <= 4 ? TYPES_1_4 : TYPES_5_8);
const typeName = (n, v) => (Number.isInteger(v) ? typesOf(n)[v] : undefined);
const typeLabel = short => (short ? (LONG[short] || short) : "…");

// ------------------------------------------------------------ parameters by type (reference 3.4)
const fmtUnit = (v, u) => {
  if (u === "Hz") return C.fmtHz(v);
  if (u === "ms") return (v < 10 ? v.toFixed(1) : Math.round(v)) + " ms";
  if (u === "s") return v.toFixed(v < 10 ? 2 : 1) + " s";
  if (u === "dB") return (v > 0 ? "+" : "") + v.toFixed(1) + " dB";
  if (u === "%") return Math.round(v) + "%";
  if (u === "x") return v.toFixed(2) + "x";
  if (u === "deg") return Math.round(v) + "°";
  if (u === "+-") return (v > 0 ? "+" : "") + Math.round(v);
  return String(Math.round(v * 10) / 10);
};
const lin = (n, name, a, b, u = "") => ({ n, name, fmt: f => fmtUnit(C.linScale(f, a, b), u) });
const log = (n, name, a, b, u = "") => ({ n, name, fmt: f => fmtUnit(C.logScale(f, a, b), u) });
const enm = (n, name, opts) => ({ n, name, opts });
const FACTORS = ["1/4", "3/8", "1/2", "2/3", "1", "4/3", "3/2", "2", "3"];

const revHead = (decayMax, decayMin = 0.2) => [lin(1, "Pre Delay", 0, 200, "ms"), log(2, "Decay", decayMin, decayMax, "s")];
const revMid = [log(4, "Damping", 1000, 20000, "Hz"), lin(5, "Diffuse", 1, 30), lin(6, "Level", -12, 12, "dB"),
  log(7, "Lo Cut", 10, 500, "Hz"), log(8, "Hi Cut", 200, 20000, "Hz")];
const roomTail = (size, p11, p13to16) => [...revHead(29, 0.3), lin(3, "Size", size[0], size[1]), ...revMid,
  log(9, "Bass Multi", 0.25, 4, "x"), lin(10, "Spread", 0, 50), p11, lin(12, "Spin", 0, 100), ...p13to16];
const echo = [lin(13, "Echo L", 0, 1200, "ms"), lin(14, "Echo R", 0, 1200, "ms"),
  lin(15, "Echo Feed L", -100, 100, "+-"), lin(16, "Echo Feed R", -100, 100, "+-")];
const modFx = (p10to12) => [log(1, "Speed", 0.05, 5, "Hz"), lin(2, "Depth L", 0, 100, "%"), lin(3, "Depth R", 0, 100, "%"),
  log(4, "Delay L", 0.5, 20, "ms"), log(5, "Delay R", 0.5, 20, "ms"), lin(6, "Mix", 0, 100, "%"),
  log(7, "Lo Cut", 10, 500, "Hz"), log(8, "Hi Cut", 200, 20000, "Hz"), lin(9, "Phase", 0, 180, "deg"), ...p10to12];

const PARS = {
  HALL: [...revHead(5), lin(3, "Size", 2, 100), ...revMid, log(9, "Bass Multi", 0.5, 2, "x"), lin(10, "Spread", 0, 50),
    lin(11, "Shape", 0, 250), lin(12, "Mod Speed", 0, 100)],
  PLAT: [...revHead(10), lin(3, "Size", 2, 100), ...revMid, log(9, "Bass Multi", 0.5, 2, "x"), log(10, "Xover", 10, 500, "Hz"),
    lin(11, "Mod", 0, 50), lin(12, "Mod Speed", 0, 100)],
  AMBI: [...revHead(7.3), lin(3, "Size", 2, 100), ...revMid, lin(9, "Modulate", 0, 100), lin(10, "Tail Gain", 0, 100)],
  ROOM: roomTail([4, 72], lin(11, "Shape", 0, 250), echo),
  RPLT: roomTail([4, 39], lin(11, "Attack", 0, 100), echo),
  CHAM: roomTail([4, 72], lin(11, "Shape", 0, 250), [lin(13, "Reflect L", 0, 500), lin(14, "Reflect R", 0, 500),
    lin(15, "Refl Gain L", 0, 100), lin(16, "Refl Gain R", 0, 100)]),
  DLY: [lin(1, "Mix", 0, 100, "%"), lin(2, "Time", 0, 3000, "ms"), enm(3, "Mode", ["ST", "X", "M"]),
    enm(4, "Factor L", FACTORS), enm(5, "Factor R", FACTORS), lin(6, "Offset L/R", -100, 100, "+-"),
    log(7, "Lo Cut", 10, 500, "Hz"), log(8, "Hi Cut", 200, 20000, "Hz"), log(9, "Feed Lo Cut", 10, 500, "Hz"),
    lin(10, "Feed Left", 1, 100, "%"), lin(11, "Feed Right", 1, 100, "%"), log(12, "Feed Hi Cut", 200, 20000, "Hz")],
  CRS: modFx([lin(10, "Wave", 0, 100), lin(11, "Spread", 0, 100)]),
  FLNG: modFx([log(10, "Feed Lo Cut", 10, 500, "Hz"), log(11, "Feed Hi Cut", 200, 20000, "Hz"), lin(12, "Feed", -90, 90, "+-")]),
};
// 31 third-octave bands 20 Hz..20 kHz (reference 3.4: 31 bands over that range; ISO centres)
const GEQ_HZ = [20, 25, 31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600,
  2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000, 20000];
const GEQ_TYPES = { GEQ: 1, TEQ: 1, GEQ2: 2, TEQ2: 2 };   // value = sides (A, B)
const GENERIC_FIRST = 16;

// ------------------------------------------------------------ FX source (reference 3.1) and return strips
const SOURCES = ["INS"].concat(Array.from({ length: 16 }, (_, i) => "MIX" + (i + 1)), ["M/C"]);
const busName = n => C.S["/bus/" + C.pad(n) + "/config/name"] || "";
function sourceLabel(v) {
  if (!Number.isInteger(v)) return "…";
  if (v === 0) return "Insert";
  if (v === 17) return "M/C";
  if (v >= 1 && v <= 16) return "Bus " + v + (busName(v) ? " · " + busName(v) : "");
  return String(v);
}

const A = n => ({ type: "/fx/" + n + "/type", srcL: "/fx/" + n + "/source/l", srcR: "/fx/" + n + "/source/r",
  par: k => "/fx/" + n + "/par/" + C.pad(k) });

// ------------------------------------------------------------ view
let root = null, slot = 0, geqSide = 0, showAll = false;
const eng = () => C.role === "engineer";

function render() {
  C.dispose(root); root.innerHTML = "";
  const wrap = el("div", "fxwrap");
  root.appendChild(wrap);
  if (slot) editor(wrap, slot); else rack(wrap);
  C.applyEditable();
}

function rack(wrap) {
  const need = [];
  wrap.appendChild(el("div", "fxhint", "FX 1-4: send effects (reverb, delay…), returned on FX Ret. FX 5-8: insert effects. Tap a slot to edit it."));
  const grid = el("div", "fxrack");
  for (let n = 1; n <= 8; n++) {
    const a = A(n);
    need.push(a.type);
    if (n <= 4) need.push(a.srcL, a.srcR);
    grid.appendChild(card(n));
  }
  wrap.appendChild(grid);
  C.want(need);
}

function card(n) {
  const a = A(n), c = el("div", "fxcard" + (n > 4 ? " ins" : ""));
  const head = el("button", "fxhead");
  const num = el("span", "fxnum", "FX " + n), nm = el("span", "fxname", "…"), sh = el("span", "fxshort", "");
  head.append(num, nm, sh);
  C.own(head, C.bind(a.type, v => { const s = typeName(n, v); nm.textContent = typeLabel(s); sh.textContent = s || ""; }));
  head.onclick = () => { slot = n; geqSide = 0; showAll = false; render(); };
  c.appendChild(head);
  if (n <= 4) {
    const src = el("div", "fxsrc");
    const draw = () => {
      const l = C.S[a.srcL], r = C.S[a.srcR];
      src.textContent = "Source: " + (l === r ? sourceLabel(l) : sourceLabel(l) + " / " + sourceLabel(r));
    };
    C.own(src, C.bind(a.srcL, draw)); C.own(src, C.bind(a.srcR, draw));
    for (let b = 1; b <= 16; b++) C.own(src, C.bind("/bus/" + C.pad(b) + "/config/name", draw));
    draw();
    c.appendChild(src);
    // return strips FX Ret 2n-1 (L) and 2n (R)
    const rt = el("div", "fxret");
    for (const k of [2 * n - 1, 2 * n]) {
      const info = C.strip("fxrtn", k), col = el("div", "fxretcol");
      const lab = el("div", "fxretlab", info.fallback), db = el("div", "fxretdb");
      C.own(lab, C.bind(info.nameAddr, v => { lab.textContent = v || info.fallback; }));
      const body = el("div", "fxretbody");
      for (const [s, i] of info.meters) body.appendChild(C.meterBar(s, i));
      body.appendChild(C.fader(info.fader, db));
      col.append(lab, db, body, C.muteButton(info.on));
      C.own(col, C.bind(info.on, v => col.classList.toggle("off", !v)));
      rt.appendChild(col);
    }
    c.appendChild(rt);
  } else {
    c.appendChild(el("div", "fxsrc", "Insert effect: put it on a channel or bus insert at the desk."));
  }
  const open = el("button", "fxopen", "Edit FX " + n);
  open.onclick = head.onclick;
  c.appendChild(open);
  return c;
}

// a select whose new value only goes out after a hold (used for type and source)
function holdSelect(addr, options, label, holdText) {
  const box = el("div", "fxhs");
  box.appendChild(el("div", "fxlab", label));
  const now = el("div", "fxnow");
  const sel = el("select", "fxsel"); sel.dataset.a = addr; sel.setAttribute("aria-label", label);
  options.forEach(([v, t]) => { const o = el("option", "", t); o.value = v; sel.appendChild(o); });
  const hold = C.holdButton(holdText, () => {
    const v = +sel.value;
    if (C.set(addr, v)) hold.hidden = true;
  });
  hold.classList.add("fxhold"); hold.hidden = true;
  let cur;
  const sync = () => { hold.hidden = !Number.isInteger(cur) || +sel.value === cur; };
  C.own(box, C.bind(addr, v => {
    const pending = Number.isInteger(cur) && +sel.value !== cur;
    cur = v;
    const o = options.find(x => x[0] === v);
    now.textContent = "Now: " + (o ? o[1] : "…");
    if (!pending) sel.value = v;
    sync();
  }));
  sel.onchange = () => {
    if (!C.editable(addr)) { C.toast(C.whyNot()); if (Number.isInteger(cur)) sel.value = cur; return; }
    sync();
  };
  box.append(now, sel, hold);
  return box;
}

function editor(wrap, n) {
  const a = A(n);
  const bar = el("div", "fxbar");
  const back = el("button", "fxback", "‹ Rack");
  back.onclick = () => { slot = 0; render(); };
  const title = el("div", "fxtitle");
  C.own(title, C.bind(a.type, v => { title.textContent = "FX " + n + " · " + typeLabel(typeName(n, v)); }));
  if (!title.textContent) title.textContent = "FX " + n;
  const nav = el("div", "fxnav");
  for (let k = 1; k <= 8; k++) {
    const b = el("button", k === n ? "sel" : "", String(k));
    b.onclick = () => { slot = k; geqSide = 0; showAll = false; render(); };
    nav.appendChild(b);
  }
  bar.append(back, title, nav);
  wrap.appendChild(bar);

  const top = el("div", "fxtop");
  const types = typesOf(n).map((s, i) => [i, C.pad(i) + " " + typeLabel(s) + " (" + s + ")"]);
  top.appendChild(holdSelect(a.type, types, "Effect type", "Hold to change effect"));
  if (n <= 4) {
    const srcOpts = SOURCES.map((s, i) => [i, sourceLabel(i)]);
    top.appendChild(holdSelect(a.srcL, srcOpts, "Source L", "Hold to apply"));
    top.appendChild(holdSelect(a.srcR, srcOpts, "Source R", "Hold to apply"));
  }
  wrap.appendChild(top);

  const parBox = el("div", "fxpars");
  wrap.appendChild(parBox);
  let shown = null;
  const drawPars = v => {
    const s = typeName(n, v) || null;
    if (s === shown && parBox.firstChild) return;
    shown = s; C.dispose(parBox); parBox.innerHTML = "";
    if (s && GEQ_TYPES[s]) geq(parBox, n, GEQ_TYPES[s]);
    else if (s && PARS[s]) named(parBox, n, PARS[s]);
    else generic(parBox, n);
    C.applyEditable();
  };
  // owned by `top`, not parBox: redraws dispose parBox and would drop this bind
  C.own(top, C.bind(a.type, drawPars));
  if (!parBox.firstChild) drawPars(C.S[a.type]);
  C.want([a.type].concat(n <= 4 ? [a.srcL, a.srcR] : []));
}

function named(box, n, list) {
  const a = A(n), grid = el("div", "fxknobs");
  for (const p of list) {
    const addr = a.par(p.n);
    if (p.opts) {
      const cell = el("label", "fxenum");
      cell.appendChild(el("span", "kl", p.name));
      const sel = el("select", "fxsel"); sel.dataset.a = addr;
      p.opts.forEach((t, i) => { const o = el("option", "", t); o.value = i; sel.appendChild(o); });
      C.own(sel, C.bind(addr, v => { sel.value = Number.isInteger(v) ? v : ""; }));
      sel.onchange = () => { if (!C.set(addr, +sel.value)) sel.value = Number.isInteger(C.S[addr]) ? C.S[addr] : ""; };
      cell.appendChild(sel);
      grid.appendChild(cell);
    } else {
      grid.appendChild(C.knob(addr, { fmt: p.fmt, label: p.name }));
    }
  }
  box.appendChild(grid);
  C.want(list.map(p => a.par(p.n)));
}

function generic(box, n) {
  const a = A(n), grid = el("div", "fxknobs"), count = showAll ? 64 : GENERIC_FIRST, need = [];
  box.appendChild(el("div", "fxhint", "No parameter names for this effect yet: raw values 0..1. Check the sound after each change."));
  for (let k = 1; k <= count; k++) {
    need.push(a.par(k));
    grid.appendChild(C.knob(a.par(k), { label: "Par " + C.pad(k), fmt: v => v.toFixed(2) }));
  }
  box.appendChild(grid);
  if (!showAll) {
    const more = el("button", "fxmore", "Show Par 17-64");
    more.onclick = () => { showAll = true; C.dispose(box); box.innerHTML = ""; generic(box, n); C.applyEditable(); };
    box.appendChild(more);
  }
  C.want(need);
}

function geq(box, n, sides) {
  const a = A(n);
  if (sides === 2) {
    const sw = el("div", "fxnav fxside");
    ["A", "B"].forEach((t, i) => {
      const b = el("button", i === geqSide ? "sel" : "", "Side " + t);
      b.onclick = () => { geqSide = i; C.dispose(box); box.innerHTML = ""; geq(box, n, sides); C.applyEditable(); };
      sw.appendChild(b);
    });
    box.appendChild(sw);
  }
  const base = geqSide * 32, need = [];
  const bands = el("div", "geq");
  GEQ_HZ.forEach((hz, i) => {
    const addr = a.par(base + i + 1), col = el("div", "geqband");
    const db = el("div", "geqdb");
    C.own(db, C.bind(addr, v => { const d = C.linScale(+v || 0, -15, 15); db.textContent = (d > 0 ? "+" : "") + d.toFixed(1); }));
    const f = C.fader(addr);
    f.classList.add("geqf");
    col.append(db, f, el("div", "geqhz", C.fmtHz(hz).replace(" Hz", "")));
    bands.appendChild(col);
    need.push(addr);
  });
  box.appendChild(bands);
  const m = a.par(base + 32);
  const mrow = el("div", "fxknobs");
  mrow.appendChild(C.knob(m, { label: sides === 2 ? "Master " + "AB"[geqSide] : "Master", fmt: v => v.toFixed(2) }));
  box.appendChild(mrow);
  need.push(m);
  C.want(need);
}

C.registerTab({
  id: "fx", label: "FX", engineerOnly: true,
  mount(e) { root = e; root.classList.add("fxview"); if (!eng()) slot = 0; render(); },
  unmount() { root = null; },
});
