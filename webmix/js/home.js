// Home tab: the 8-strip mixer by layer, a fixed master strip on the right, sends on fader, mute groups.
// Musician pages (no PIN) see only this tab: Ch layers, sends on fader fixed to their own bus.
import * as C from "./core.js";

const range = (kind, from, count) => Array.from({ length: count }, (_, i) => [kind, from + i]);
const LAYERS = [
  { id: "ch1", label: "Ch 1-8", strips: range("ch", 1, 8) },
  { id: "ch9", label: "Ch 9-16", strips: range("ch", 9, 8) },
  { id: "ch17", label: "Ch 17-24", strips: range("ch", 17, 8) },
  { id: "ch25", label: "Ch 25-32", strips: range("ch", 25, 8) },
  { id: "aux", label: "Aux 1-8", strips: range("auxin", 1, 8) },
  { id: "fx", label: "FX Ret", strips: range("fxrtn", 1, 8) },
  { id: "bus1", label: "Bus 1-8", strips: range("bus", 1, 8) },
  { id: "bus9", label: "Bus 9-16", strips: range("bus", 9, 8) },
  { id: "mtx", label: "Mtx + M", strips: range("mtx", 1, 6).concat([["mc", 1]]) },
  { id: "dca", label: "DCA", strips: range("dca", 1, 8) },
].map(l => Object.assign(l, { info: l.strips.map(([k, n]) => C.strip(k, n)) }));
LAYERS.forEach(l => { l.sof = l.info.every(i => i.busSends > 0); l.bank = (l.info.find(i => i.meterBank !== null) || {}).meterBank ?? null; });

let root = null, stopBank = null;
const eng = () => C.role === "engineer";

function sofOn() { return !eng() || C.load("sof", "0") === "1"; }
function layersShown() {
  return LAYERS.filter(l => (eng() || l.id.startsWith("ch")) && (!sofOn() || l.sof));
}
function layer() {
  const shown = layersShown(), id = C.load("layer", "ch1");
  return shown.find(l => l.id === id) || shown[0];
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function render() {
  if (stopBank) { stopBank(); stopBank = null; }
  C.dispose(root); root.innerHTML = "";
  const L = layer(), sof = sofOn(), b = C.bus;
  root.appendChild(sidebar(L, sof));
  root.appendChild(bankTiles(L));
  const mixer = el("div", "mixer"), bank = el("div", "bank"), master = el("div", "master");
  mixer.append(bank, master); root.appendChild(mixer);
  for (const info of L.info) bank.appendChild(stripEl(info, sof ? C.sendAddrs(info, b) : null));
  master.appendChild(stripEl(sof ? C.strip("bus", b) : C.strip("main"), null, true));
  // values outside the core set: solo switches, and sends of non-ch strips
  const need = [];
  if (eng()) need.push(...L.info.map(i => i.solo), sof ? C.strip("bus", b).solo : C.strip("main").solo);
  if (sof && L.info[0].kind !== "ch") for (const i of L.info) { const s = C.sendAddrs(i, b); need.push(s.level, s.on); }
  C.want(need);
  if (L.bank !== null) stopBank = C.meters(L.bank);
  C.applyEditable();
}

// bank selector: a row of tiles, each with tiny segment meters (only where webmix has live data for that bank:
// the always-streamed input/bus/main meters, or the selected bank's own meter feed) and the bank name below
function bankTiles(L) {
  const layers = el("div", "layers banks");
  for (const l of layersShown()) {
    const btn = el("button", "tile" + (l === L ? " sel" : ""));
    const bars = el("div", "tbars");
    if (l.info.some(i => i.meters.length)) {
      for (const i of l.info) for (const [src, n] of i.meters) {
        if (typeof src === "number" && l !== L) continue;
        bars.appendChild(C.meterBar(src, n));
      }
    }
    btn.append(bars, el("span", "tname", l.label));
    btn.onclick = () => { C.store("layer", l.id); render(); };
    layers.appendChild(btn);
  }
  return layers;
}

// left column (>= 768 px; a compact row above the strips on phones): sends on faders / bus picker, mute groups
function sidebar(L, sof) {
  const bar = el("div", "side");
  const sofBox = el("div", "sofbox");
  if (eng()) {
    const t = el("button", "sof" + (sof ? " on" : ""), "Sends on fader");
    t.onclick = () => { C.store("sof", sof ? "0" : "1"); render(); };
    sofBox.appendChild(t);
  }
  if (sof) {
    const nm = n => C.S["/bus/" + C.pad(n) + "/config/name"] || "";
    if (C.locked) {
      sofBox.appendChild(el("div", "bustitle", "Bus " + C.bus + (nm(C.bus) ? " · " + nm(C.bus) : "") + "  🔒"));
    } else {
      const sel = el("select", "bussel"); sel.setAttribute("aria-label", "Mix bus");
      for (let n = 1; n <= C.NUM_BUS; n++) {
        const o = el("option", "", ""); o.value = n; o.selected = n === C.bus;
        const draw = () => { o.textContent = "Bus " + n + (nm(n) ? " · " + nm(n) : ""); };
        draw(); C.own(sel, C.bind("/bus/" + C.pad(n) + "/config/name", draw));
        sel.appendChild(o);
      }
      sel.onchange = () => C.chooseBus(+sel.value);
      sofBox.appendChild(sel);
    }
    if (eng()) { const lk = el("button", "lockbtn", "Lock"); lk.onclick = () => C.lockToBus(C.bus); sofBox.appendChild(lk); }
  }
  if (sofBox.firstChild) bar.appendChild(sofBox);
  if (eng()) {
    const mg = el("div", "mgs");
    for (let n = 1; n <= 6; n++) mg.appendChild(C.toggle("/config/mute/" + n, "MG" + n, "mg"));
    bar.appendChild(el("div", "scap", "Mute groups"));
    bar.appendChild(mg);
  }
  return bar;
}

// scribble block colours: the desk colour as the fill with black text; the desk's inverted colours (8..15) show
// as a dark block with colour text. Desk colour OFF = yellow default.
function scribble(v) {
  const c = C.COLORS[(v | 0) & 15] || C.COLORS[0], css = (v | 0) % 8 === 0 ? "#ffd21f" : c.css;
  return c.inv ? { bg: "#111", fg: css, bd: css } : { bg: css, fg: "#000", bd: "#000" };
}

// fader dB scale: ticks and labels placed with the same travel maths as the fader cap (core.js fader())
const SCALE_DB = [10, 5, 0, -5, -10, -20, -30, -40, -50, -60, -70, -90];
function faderWithScale(f) {
  const wrap = el("div", "fwrap"), sc = el("div", "scale");
  const marks = SCALE_DB.map(d => { const m = el("span", "mk", String(d)); m.f = C.dbToFader(d); sc.appendChild(m); return m; });
  const place = () => {
    const cap = f.querySelector(".cap"), capH = (cap && cap.offsetHeight) || 28, travel = Math.max(1, f.clientHeight - capH);
    for (const m of marks) m.style.top = ((1 - m.f) * travel + capH / 2) + "px";
  };
  const ro = new ResizeObserver(place); ro.observe(f); C.own(wrap, () => ro.disconnect());
  wrap.append(sc, f);
  return wrap;
}

function stripEl(info, send, isMaster = false) {
  const s = el("div", "strip" + (isMaster ? " master" : ""));
  s.dataset.strip = info.id;
  // name: colour bar, tap = select (engineer: and open Detail)
  const name = el("button", "name"), num = el("span", "num", info.num), txt = el("span", "txt", info.fallback);
  name.append(num, txt);
  C.own(name, C.bind(info.nameAddr, v => { txt.textContent = v || info.fallback; }));
  C.own(name, C.bind(info.colorAddr, v => {
    const c = scribble(v); name.style.background = c.bg; name.style.color = c.fg; name.style.borderColor = c.bd;
  }));
  const mark = sel => name.classList.toggle("sel", !!sel && sel.id === info.id);
  mark(C.selected); C.own(name, C.onSelect(mark));
  name.onclick = () => { C.select(info); if (eng()) C.showTab("detail"); };
  s.appendChild(name);
  if (eng()) {
    // pan (strip pan, not send pan), then solo; placeholders keep the faders lined up
    if (info.pan && !send) {
      const k = C.knob(info.pan, { center: 0.5, fmt: C.fmtPan }), w = el("div", "wedge"), pm = el("i", "pm");
      w.appendChild(pm); k.appendChild(w);   // blue/orange pan bar with a position marker (the knob's drag behaviour is unchanged)
      C.own(k, C.bind(info.pan, v => { pm.style.left = (Math.min(1, Math.max(0, +v || 0)) * 100) + "%"; }));
      s.appendChild(k);
    } else s.appendChild(el("div", "knob ph"));
    s.appendChild(C.toggle(info.solo, "SOLO", "solo"));
  }
  s.appendChild(el("div", "chnum", info.num));
  const db = el("div", "db");
  s.appendChild(db);
  const body = el("div", "body");
  body.appendChild(faderWithScale(C.fader(send ? send.level : info.fader, db)));
  for (const [src, i] of info.meters) body.appendChild(C.meterBar(src, i));
  s.appendChild(body);
  const chip = el("div", "chip");
  if (send) C.own(chip, C.bind(info.on, v => { chip.textContent = v ? "" : "CH MUTED"; }));
  s.appendChild(chip);
  const onAddr = send ? send.on : info.on;
  s.appendChild(C.muteButton(onAddr));
  C.own(s, C.bind(onAddr, v => s.classList.toggle("off", !v)));
  return s;
}

C.registerTab({
  id: "home", label: "Home", engineerOnly: false,
  mount(e) { root = e; root.classList.add("home"); render(); },
  unmount() {   // core disposes the binds and empties the element afterwards
    if (stopBank) { stopBank(); stopBank = null; }
    root = null;
  },
});
