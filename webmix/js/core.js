// webmix core: connection, desk state, roles, tabs, selection, widgets, strip helpers.
// Every tab module imports from here; nothing here knows about a particular tab.
//
// ---- connection + state
//   S                         desk values by OSC address (read it; change it only through set/setLocal)
//   bind(addr, fn) -> unbind  fn(value) now (if known) and on every change; skipped while this page drags addr
//   set(addr, v) -> bool      write a value: checks editable() (toasts whyNot() if not), updates S, sends {t:"set"}
//   setLocal(addr, v)         update S and the binds without sending (optimistic UI, reverts)
//   send(msg) -> bool         raw JSON message to the bridge (false when not connected)
//   want(addresses, {force}?) ask the bridge for non-core values ({t:"get"}): dedupes, chunks of <=300, skips
//                             addresses asked in the last 20 s (force: ask anyway), re-asks everything after a reconnect.
//                             The bridge refuses a whole chunk if one address isn't in x32map, so only ask
//                             for addresses x32map lists (docs/x32-osc-reference.md).
//   onMsg(type, fn) -> unsub  fn(msg) for bridge messages after core handled them: "scene", "scenes", "err",
//                             "m" (meters), "upd", "state", "desk", "hello"; plus "ws" ({open}) from core.
//   meters(bank, fn?) -> stop subscribe an extra meter bank (0-16, not 5/6; reference section 6), renewed every
//                             10 s. One extra bank per page (bridge limit): a newer call replaces the older.
//                             fn(values in dB) on each update; meterBar(bank, i) shows one value.
//   meterValue(src, i)        latest dB (-90 = nothing) of the always-on banks: src "in" (ch 0-31),
//                             "bus" (0-15), "main" (0 L, 1 R); or a number = extra bank last received.
//   desk, wsOk                {online, loaded, name, ip, model, fw}; WebSocket open
//
// ---- roles (values are live: re-read them, don't copy)
//   role "engineer"|"musician", canWrite (bridge --allow-write), locked (musician page locked to its bus),
//   bus (this page's mix bus 1-16), editable(addr) (same rules as the bridge), whyNot() (reason text),
//   toast(text), chooseBus(b), lockToBus(b) (asks confirm), askPin(), exitEngineer()
//
// ---- tabs
//   registerTab({id, label, engineerOnly, mount(el), unmount()})  call at module load (app.js import order =
//                             tab order). mount gets an empty <main id="view-ID">; after unmount() core runs
//                             dispose(el) and empties it. A tab is remounted when role, bus or lock change.
//   showTab(id)               switch tab (remembered in localStorage wm.view); currentTab() -> id
//
// ---- selection
//   selected                  strip info (see strip()) or null; select(info|{kind,n}|null); onSelect(fn) -> unsub
//
// ---- widgets (each returns an element; binds are released by dispose() of an ancestor)
//   fader(addr, labelEl?)     vertical fader, relative drag (a tap never jumps it); labelEl shows dB
//   muteButton(addr)          MUTE button for an .../on address (lit when the value is 0)
//   knob(addr, {min=0, max=1, step, fmt, center, label})  vertical drag (200 px = full range), double-tap
//                             resets to center (default middle). Values are wire values; step 1 for ints.
//   toggle(addr, label, cls?) button lit when the value is non-zero; tap flips 0/1
//   holdButton(label, onConfirm, {ms=1000}?)  press and hold to confirm (fill animation); early release cancels
//   meterBar(src, i)          one meter (src as meterValue)
//   enumSelect(addr, labels, {values}?)  <select> for an int enum: option i shows labels[i], writes values?.[i] ?? i
//   confirmRow(text, holdLabel, onConfirm, {ms, onCancel}?)  a row "text [hold holdLabel] [Cancel]"; it removes
//                             itself after the hold fires or Cancel (shared "tap to pick, hold to do it" pattern)
//   sheet(title, build(body)) -> {el, body, close}  overlay panel over the page (one at a time); closes on the
//                             X button, Esc or a tap on the backdrop; its binds are disposed on close
//   own(el, fn) / dispose(root)  run fn when root (or an ancestor) is disposed
//   applyEditable()           re-mark [data-a] elements read-only/writable (core calls it on role changes)
//
// ---- formatters
//   faderToDb(f), dbToFader(db), fmtDb(f) ("-∞", "+3.0"; fader and send level curve, reference section 0)
//   logScale(f, min, max) = min*(max/min)^f, logScaleInv(v, min, max); linScale(f, min, max), linScaleInv
//   fmtHz(hz) ("120 Hz", "1.2k"), fmtPan(f) ("C", "L40", "R40")
//
// ---- strips
//   KINDS                     kind -> {count, label}: ch auxin fxrtn bus mtx main (/main/st) mc (/main/m) dca
//   strip(kind, n) -> info    {kind, n, id, prefix, label, num, fallback, nameAddr, colorAddr, fader, on, pan|null,
//                             solo, meters:[[src,i],..], meterBank|null, busSends, mtxSends, eqBands, preamp
//                             ("ch"|"trim"|null), gate, dyn, insert, delay, groups, chId}
//   stripName(info)           current name or fallback
//   sendAddrs(info, b)        {level, on, pan|null, type|null} for send b (bus 1-16 or matrix 1-6) or null
//   COLORS                    16 X32 colours [{name, css, inv}]; colorStyle(v) -> {bar, bg, fg}
//   NUM_CH, NUM_BUS, NUM_DCA, $, pad, store(k, v), load(k, default)   (localStorage keys are "wm." + k)
//   el(tag, cls?, text?)      createElement helper;  loadCss(name)  add css/NAME.css once (any tab's own sheet)

export const NUM_CH = 32, NUM_BUS = 16, NUM_DCA = 8;
const MAX_GET = 300, WANT_AGAIN_MS = 20000, BANK_RENEW_MS = 10000, SEND_GAP_MS = 40;

export const $ = id => document.getElementById(id);
export const pad = n => String(n).padStart(2, "0");
export function store(k, v) { try { if (v === null) localStorage.removeItem("wm." + k); else localStorage.setItem("wm." + k, v); } catch (e) {} }
export function load(k, d) { try { const v = localStorage.getItem("wm." + k); return v === null ? d : v; } catch (e) { return d; } }
export function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
export function loadCss(name) {   // also notices links a tab added itself (by href or data-wm)
  const href = "css/" + name + ".css";
  if (document.querySelector('link[data-wm="' + name + '"], link[href="' + href + '"]')) return;
  const l = document.createElement("link"); l.rel = "stylesheet"; l.href = href; l.dataset.wm = name;
  document.head.appendChild(l);
}
const clampBus = b => Math.min(NUM_BUS, Math.max(1, b | 0 || 1));

// ------------------------------------------------------------ state
export const S = {};
const binds = new Map();       // address -> Set(fn)
const touching = new Set();    // addresses this page is dragging
function notify(a, v) {
  const set = binds.get(a);
  if (set) for (const fn of [...set]) { try { fn(v); } catch (e) { console.error(e); } }
}
export function setLocal(a, v) { S[a] = v; if (!touching.has(a)) notify(a, v); }
export function bind(a, fn) {
  let set = binds.get(a); if (!set) binds.set(a, set = new Set());
  set.add(fn);
  if (a in S) { try { fn(S[a]); } catch (e) { console.error(e); } }
  return () => { set.delete(fn); if (!set.size) binds.delete(a); };
}
const round4 = v => (typeof v === "number" && !Number.isInteger(v)) ? Math.round(v * 10000) / 10000 : v;
export function set(a, v) {
  if (!editable(a)) { toast(whyNot()); return false; }
  setLocal(a, v); send({ t: "set", a, v: round4(v) }); return true;
}

// ------------------------------------------------------------ connection
let ws = null, retry = 500, helloSeen = false;
export let wsOk = false;
export let role = "musician", canWrite = false, locked = load("locked", "0") === "1", bus = clampBus(+load("bus", "1"));
let pin = load("pin", "");
export let desk = { online: false, loaded: false, name: "", ip: "", model: "", fw: "" };
const handlers = new Map();    // type -> Set(fn)

export function send(msg) { if (ws && ws.readyState === 1) { ws.send(JSON.stringify(msg)); return true; } return false; }
export function onMsg(type, fn) {
  let s = handlers.get(type); if (!s) handlers.set(type, s = new Set());
  s.add(fn); return () => s.delete(fn);
}
function dispatch(type, m) { const s = handlers.get(type); if (s) for (const fn of [...s]) { try { fn(m); } catch (e) { console.error(e); } } }

function connect() {
  ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
  ws.onopen = () => {
    wsOk = true; retry = 500; helloSeen = false;
    send({ t: "hello", pin: pin || undefined, bus, locked: locked && !pin });
    status(); dispatch("ws", { t: "ws", open: true });
  };
  ws.onclose = () => {
    const was = wsOk; wsOk = false; status();
    if (was) dispatch("ws", { t: "ws", open: false });
    setTimeout(connect, retry); retry = Math.min(retry * 2, 5000);
  };
  ws.onmessage = ev => {
    let m; try { m = JSON.parse(ev.data); } catch (e) { return; }
    if (!m || typeof m !== "object") return;
    if (m.t === "m") onMeters(m);
    else if (m.t === "upd" || m.t === "state") { for (const a in m.s) setLocal(a, m.s[a]); }
    else if (m.t === "desk") { desk = m; status(); }
    else if (m.t === "hello") onHello(m);
    else if (m.t === "err") {
      toast(m.msg);
      if (m.a && m.v !== undefined && m.v !== null) { touching.delete(m.a); setLocal(m.a, m.v); }
    }
    dispatch(m.t, m);
  };
}

function onHello(m) {
  const before = role + "|" + bus + "|" + locked;
  role = m.role; canWrite = !!m.write; bus = clampBus(m.bus); locked = !!m.locked;
  store("bus", bus); store("locked", locked ? "1" : "0");
  if (role !== "engineer" && pin) { pin = ""; store("pin", null); }
  if (!helloSeen) { helloSeen = true; resendWants(); if (extra) send({ t: "meters", bank: extra.bank }); }
  renderTabs();
  if (before !== role + "|" + bus + "|" + locked || !current) showTab(wantedTab);
  status();
}

export function chooseBus(b) {
  if (locked) { toast("This page is locked to Bus " + bus + "."); return; }
  const nb = clampBus(b);
  if (send({ t: "bus", b: nb })) return;   // the bridge answers with hello; onHello remounts the tab
  bus = nb; store("bus", bus); showTab(wantedTab);   // offline: show it now, the bridge hears on connect
}
export function lockToBus(b) {
  b = clampBus(b);
  const nm = S["/bus/" + pad(b) + "/config/name"];
  if (!confirm("Hand this device to a musician? It will only control the mix for Bus " + b +
    (nm ? " (" + nm + ")" : "") + ". The PIN unlocks it again.")) return;
  pin = ""; store("pin", null); locked = true; store("locked", "1"); send({ t: "lock", b });
}
export function askPin() {
  const p = prompt("Engineer PIN (shown where webmix runs):");
  if (!p) return;
  pin = p.trim(); store("pin", pin); send({ t: "auth", pin });
}
export function exitEngineer() { pin = ""; store("pin", null); send({ t: "hello", bus, locked: false }); }

// ------------------------------------------------------------ get (detail values on demand)
const wantedAt = new Map();    // address -> Date.now() when last asked
function sendGets(list) { for (let i = 0; i < list.length; i += MAX_GET) send({ t: "get", a: list.slice(i, i + MAX_GET) }); }
export function want(addresses, o = {}) {
  const now = Date.now(), fresh = [];
  for (const a of new Set(addresses || [])) {
    if (typeof a !== "string" || (!o.force && now - (wantedAt.get(a) ?? -1e12) < WANT_AGAIN_MS)) continue;
    wantedAt.delete(a); wantedAt.set(a, now); fresh.push(a);
  }
  while (wantedAt.size > 5000) wantedAt.delete(wantedAt.keys().next().value);   // the bridge keeps <=6000
  if (wsOk && helloSeen) sendGets(fresh);
}
function resendWants() { const now = Date.now(), all = [...wantedAt.keys()]; for (const a of all) wantedAt.set(a, now); sendGets(all); }

// ------------------------------------------------------------ meters
let lastM = { in: [], bus: [], main: [] };
const bankData = {};
let extra = null;              // {bank, fn, timer}
const meterEls = new Set();    // {el, src, i}
export function meterValue(src, i) {
  const arr = typeof src === "number" ? bankData[src] : lastM[src];
  const v = arr && arr[i];
  return typeof v === "number" ? v : -90;
}
function stopExtra() { if (!extra) return; clearInterval(extra.timer); extra = null; send({ t: "meters", bank: null }); }
export function meters(bank, fn) {
  stopExtra();
  if (bank === null || bank === undefined) return () => {};
  const e = { bank, fn };
  extra = e; send({ t: "meters", bank });
  e.timer = setInterval(() => send({ t: "meters", bank }), BANK_RENEW_MS);
  return () => { if (extra === e) stopExtra(); };
}
function drawMeter(x) {
  const db = meterValue(x.src, x.i);
  x.el.style.height = (Math.max(0, Math.min(1, (db + 60) / 60)) * 100) + "%";
  x.el.className = db > -1 ? "clip" : db > -9 ? "hot" : "";
}
function onMeters(m) {
  const isBank = typeof m.bank === "number";
  if (isBank) { bankData[m.bank] = m.v || []; if (extra && extra.bank === m.bank && extra.fn) { try { extra.fn(bankData[m.bank]); } catch (e) { console.error(e); } } }
  else lastM = m;
  for (const x of meterEls) if ((typeof x.src === "number") === isBank && (!isBank || x.src === m.bank)) drawMeter(x);
}
export function meterBar(src, i) {
  const el = document.createElement("div"); el.className = "meter"; el.innerHTML = "<i></i>";
  const x = { el: el.firstChild, src, i };
  meterEls.add(x); drawMeter(x);
  own(el, () => meterEls.delete(x));
  return el;
}

// ------------------------------------------------------------ roles
export function editable(a) {
  if (!canWrite || !desk.online || !wsOk) return false;
  if (role === "engineer") return true;
  const m = a.match(/^\/ch\/\d\d\/mix\/(\d\d)\/(level|on)$/) || a.match(/^\/bus\/(\d\d)\/mix\/(fader|on)$/);
  return !!m && +m[1] === bus;
}
export function whyNot() {
  if (!wsOk) return "Not connected to webmix.";
  if (!desk.online) return "Desk not answering.";
  if (!canWrite) return "Read-only: webmix was started without --allow-write.";
  if (role !== "engineer") return "This page can only change the mix for Bus " + bus + ".";
  return "Not allowed.";
}
export function applyEditable() {
  document.querySelectorAll("[data-a]").forEach(el => el.classList.toggle("ro", !editable(el.dataset.a)));
}
let toastTimer = null;
export function toast(t) {
  const el = $("toast"); if (!el || !t) return;
  el.textContent = t; el.classList.add("show");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => el.classList.remove("show"), 2500);
}

function status() {
  $("dot").classList.toggle("on", wsOk && desk.online);
  $("deskname").textContent = desk.name ? desk.name + (desk.ip ? " · " + desk.ip : "") : (wsOk ? "waiting for desk…" : "connecting…");
  $("mode").textContent = (role === "engineer" ? "Engineer" : locked ? "Musician (locked)" : "Musician") + " · " + (canWrite ? "writes on" : "read-only");
  $("rolebtn").textContent = role === "engineer" ? "Exit" : locked ? "Unlock" : "Engineer";
  const bn = $("banner"); let msg = "", bad = false;
  if (!wsOk) { msg = "Lost the connection to webmix. Retrying…"; bad = true; }
  else if (!desk.online) { msg = "Desk not answering (" + (desk.ip || "?") + "). Check the desk, its cable and the Wi-Fi."; bad = true; }
  else if (!desk.loaded) msg = "Reading the desk…";
  else if (!canWrite) msg = "Read-only: you can look, not change. Restart webmix with --allow-write to mix.";
  bn.textContent = msg; bn.classList.toggle("show", !!msg); bn.classList.toggle("bad", bad);
  applyEditable();
}

// ------------------------------------------------------------ tabs
const tabs = [];
let current = null, currentEl = null, wantedTab = load("view", "home");
const allowed = t => !t.engineerOnly || role === "engineer";
export function registerTab(t) { if (!tabs.some(x => x.id === t.id)) tabs.push(t); }
export function currentTab() { return current ? current.id : null; }
function viewEl(id) {
  let el = $("view-" + id);
  if (!el) { el = document.createElement("main"); el.id = "view-" + id; el.className = "view"; el.hidden = true; $("views").appendChild(el); }
  return el;
}
export function showTab(id) {
  if (tabs.some(x => x.id === id)) { wantedTab = id; store("view", id); }
  const t = tabs.find(x => x.id === id && allowed(x)) || tabs.find(allowed);
  if (current) {
    try { if (current.unmount) current.unmount(); } catch (e) { console.error(e); }
    dispose(currentEl); currentEl.innerHTML = ""; currentEl.hidden = true;
  }
  current = t || null; currentEl = null;
  if (t) {
    currentEl = viewEl(t.id); currentEl.hidden = false;
    try { t.mount(currentEl); } catch (e) { console.error(e); }
  }
  renderTabs(); applyEditable();
}
// simple own line-art icons (24x24, stroke = currentColor), drawn for webmix
const TAB_ICONS = {
  home: '<path d="M3.5 11.5 12 4l8.5 7.5M6 10v10h4.5v-6h3v6H18V10"/>',
  detail: '<path d="M6 3v18M12 3v18M18 3v18"/><rect x="3.5" y="14" width="5" height="3" fill="currentColor"/><rect x="9.5" y="6" width="5" height="3" fill="currentColor"/><rect x="15.5" y="11" width="5" height="3" fill="currentColor"/>',
  fx: '<path d="M2.5 12h3l2.5-7 4 14 3-10 2 3h4.5"/>',
  scenes: '<path d="M9 6h12M9 12h12M9 18h12"/><circle cx="4.5" cy="6" r="1.2" fill="currentColor"/><circle cx="4.5" cy="12" r="1.2" fill="currentColor"/><circle cx="4.5" cy="18" r="1.2" fill="currentColor"/>',
  meters: '<rect x="4" y="12" width="3.5" height="8" fill="currentColor"/><rect x="10.2" y="5" width="3.5" height="15" fill="currentColor"/><rect x="16.5" y="9" width="3.5" height="11" fill="currentColor"/>',
  routing: '<circle cx="5" cy="6" r="2"/><circle cx="5" cy="18" r="2"/><circle cx="19" cy="12" r="2"/><path d="M7 6h4l6 6M7 18h4l6-6"/>',
  usb: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.5" fill="currentColor"/>',
  other: '<rect x="5" y="5" width="14" height="14" rx="2"/>',
};
function renderTabs() {
  const bar = $("tabs"); bar.innerHTML = "";
  const vis = tabs.filter(allowed);
  bar.hidden = vis.length < 2;
  for (const t of vis) {
    const b = document.createElement("button");
    b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true">' + (TAB_ICONS[t.id] || TAB_ICONS.other) + "</svg><span></span>";
    b.lastChild.textContent = t.label; b.className = current === t ? "sel" : "";
    b.title = t.label;
    b.onclick = () => showTab(t.id);
    bar.appendChild(b);
  }
}

// ------------------------------------------------------------ selection
const selFns = new Set();
export let selected = null;
const validStrip = s => !!(s && KINDS[s.kind] && s.n >= 1 && s.n <= KINDS[s.kind].count);
function loadSelection() {   // called from start(): KINDS isn't defined yet at this point of the module
  try { const v = JSON.parse(load("sel", "null")); if (validStrip(v)) selected = strip(v.kind, v.n); } catch (e) {}
}
export function select(s) {
  selected = validStrip(s) ? strip(s.kind, s.n) : null;
  store("sel", selected ? JSON.stringify({ kind: selected.kind, n: selected.n }) : null);
  for (const fn of [...selFns]) { try { fn(selected); } catch (e) { console.error(e); } }
}
export function onSelect(fn) { selFns.add(fn); return () => selFns.delete(fn); }

// ------------------------------------------------------------ ownership (cleanup of binds/meters/observers)
export function own(el, fn) { (el._own = el._own || []).push(fn); el.dataset.own = ""; }
export function dispose(root) {
  if (!root) return;
  const list = [...root.querySelectorAll("[data-own]")];
  if (root.dataset && "own" in root.dataset) list.push(root);
  for (const el of list) { for (const fn of el._own || []) { try { fn(); } catch (e) { console.error(e); } } el._own = []; delete el.dataset.own; }
}

// ------------------------------------------------------------ formatters
export function faderToDb(f) {
  if (!(f > 0)) return -Infinity;
  if (f >= 0.5) return f * 40 - 30;
  if (f >= 0.25) return f * 80 - 50;
  if (f >= 0.0625) return f * 160 - 70;
  return f * 480 - 90;
}
export function dbToFader(d) {
  if (d === -Infinity || d <= -90) return 0;
  const f = d < -60 ? (d + 90) / 480 : d < -30 ? (d + 70) / 160 : d < -10 ? (d + 50) / 80 : (d + 30) / 40;
  return Math.min(1, Math.max(0, f));
}
export function fmtDb(f) {
  if (typeof f !== "number") return "";
  const d = faderToDb(f);
  return d === -Infinity ? "-∞" : (d > 0 ? "+" : "") + d.toFixed(1);
}
export const logScale = (f, min, max) => min * Math.pow(max / min, f);
export const logScaleInv = (v, min, max) => Math.log(v / min) / Math.log(max / min);
export const linScale = (f, min, max) => min + f * (max - min);
export const linScaleInv = (v, min, max) => (v - min) / (max - min);
export function fmtHz(hz) {
  if (typeof hz !== "number" || !isFinite(hz)) return "";
  if (hz >= 1000) return (hz >= 10000 ? (hz / 1000).toFixed(1) : (hz / 1000).toFixed(2)).replace(/\.?0+$/, "") + "k";
  return Math.round(hz) + " Hz";
}
export function fmtPan(f) {
  if (typeof f !== "number") return "";
  const p = Math.round((f * 200 - 100) / 2) * 2;
  return p === 0 ? "C" : (p < 0 ? "L" : "R") + Math.abs(p);
}

// ------------------------------------------------------------ strips
export const KINDS = {
  ch: { count: 32, label: "Ch" }, auxin: { count: 8, label: "Aux" }, fxrtn: { count: 8, label: "FX Ret" },
  bus: { count: 16, label: "Bus" }, mtx: { count: 6, label: "Mtx" }, main: { count: 1, label: "Main LR" },
  mc: { count: 1, label: "M/C" }, dca: { count: 8, label: "DCA" },
};
const BASE_COLORS = [["OFF", "#4a5059"], ["RD", "#ff4d4f"], ["GN", "#3ddc84"], ["YE", "#ffd43b"],
  ["BL", "#4c8dff"], ["MG", "#e05bd9"], ["CY", "#22d3ee"], ["WH", "#f1f3f5"]];
// index = /config/color value 0..15 (reference 1.2); 8..15 are the inverted versions
export const COLORS = [false, true].flatMap(inv => BASE_COLORS.map(([name, css]) => ({ name: name + (inv ? "i" : ""), css, inv })));
export function colorStyle(v) {
  const c = COLORS[(v | 0) & 15] || COLORS[0];
  return c.inv ? { bar: c.css, bg: c.css, fg: "#111" } : { bar: c.css, bg: "", fg: "" };
}

export function strip(kind, n = 1) {
  const k = KINDS[kind]; if (!k) return null;
  const i = { kind, n, id: kind + n, label: k.label + (k.count > 1 ? " " + n : ""), busSends: 0, mtxSends: 0,
    eqBands: 0, preamp: null, gate: false, dyn: false, insert: false, delay: false, groups: false, pan: null,
    meters: [], meterBank: null, chId: null };
  if (kind === "dca") {
    i.prefix = "/dca/" + n; i.num = "D" + n; i.fallback = "DCA " + n;
    i.fader = i.prefix + "/fader"; i.on = i.prefix + "/on"; i.solo = "/-stat/solosw/" + pad(72 + n);
  } else {
    i.prefix = kind === "main" ? "/main/st" : kind === "mc" ? "/main/m" : "/" + kind + "/" + pad(n);
    i.fader = i.prefix + "/mix/fader"; i.on = i.prefix + "/mix/on";
    i.eqBands = ["ch", "auxin", "fxrtn"].includes(kind) ? 4 : 6;
    if (kind !== "mtx" && kind !== "mc") i.pan = i.prefix + "/mix/pan";
    i.dyn = i.insert = !["auxin", "fxrtn"].includes(kind);
    i.groups = ["ch", "auxin", "fxrtn", "bus"].includes(kind);
    if (i.groups && kind !== "bus") i.busSends = 16;
    if (["bus", "main", "mc"].includes(kind)) i.mtxSends = 6;
    const solo = { ch: 0, auxin: 32, fxrtn: 40, bus: 48, mtx: 64, main: 70, mc: 71 }[kind] + n;
    i.solo = "/-stat/solosw/" + pad(solo);
    i.chId = solo - 1;
    if (kind === "ch") {
      i.num = String(n); i.fallback = "Ch " + pad(n); i.preamp = "ch"; i.gate = i.delay = true; i.meters = [["in", n - 1]];
    } else if (kind === "auxin") {
      i.num = "A" + n; i.fallback = "Aux " + n; i.preamp = "trim"; i.meters = [[0, 31 + n]]; i.meterBank = 0;
    } else if (kind === "fxrtn") {
      i.num = "F" + n; i.fallback = "Fx " + Math.ceil(n / 2) + (n % 2 ? "L" : "R"); i.meters = [[0, 39 + n]]; i.meterBank = 0;
    } else if (kind === "bus") {
      i.num = "B" + n; i.fallback = "Bus " + n; i.meters = [["bus", n - 1]];
    } else if (kind === "mtx") {
      i.num = "M" + n; i.fallback = "Mtx " + n; i.meters = [[2, 15 + n]]; i.meterBank = 2;
    } else if (kind === "main") {
      i.num = "LR"; i.fallback = "Main LR"; i.meters = [["main", 0], ["main", 1]];
    } else {
      i.num = "M/C"; i.fallback = "M/C"; i.meters = [[2, 24]]; i.meterBank = 2;
    }
  }
  i.nameAddr = i.prefix + "/config/name"; i.colorAddr = i.prefix + "/config/color";
  return i;
}
export const stripName = info => S[info.nameAddr] || info.fallback;
export function sendAddrs(info, b) {
  const max = info.busSends || info.mtxSends;
  if (!(b >= 1 && b <= max)) return null;
  const p = info.prefix + "/mix/" + pad(b);
  return { level: p + "/level", on: p + "/on", pan: b % 2 ? p + "/pan" : null, type: b % 2 ? p + "/type" : null };
}

// ------------------------------------------------------------ widgets
function throttledSender(addr) {
  let last = 0, timer = null, pending;
  const go = () => { timer = null; last = performance.now(); S[addr] = pending; send({ t: "set", a: addr, v: round4(pending) }); };
  return {
    push(v) { pending = v; const w = SEND_GAP_MS - (performance.now() - last); if (w <= 0) go(); else if (!timer) timer = setTimeout(go, w); },
    flush() { if (timer) { clearTimeout(timer); go(); } },
  };
}

export function fader(addr, label) {
  const el = document.createElement("div");
  el.className = "fader"; el.dataset.a = addr;
  el.innerHTML = '<div class="track"></div><div class="zero"></div><div class="cap"></div>';
  const cap = el.querySelector(".cap"), zero = el.querySelector(".zero");
  const capH = () => cap.offsetHeight || 28;   // the cap's height comes from CSS (taller on phones)
  let v = 0, startY = 0, startV = 0, id = null;
  const out = throttledSender(addr);
  const travel = () => Math.max(1, el.clientHeight - capH());
  const draw = () => {
    cap.style.top = ((1 - v) * travel()) + "px"; zero.style.top = (0.25 * travel() + capH() / 2) + "px";
    if (label) label.textContent = fmtDb(v);
  };
  own(el, bind(addr, x => { v = +x || 0; draw(); }));
  const ro = new ResizeObserver(draw); ro.observe(el); own(el, () => ro.disconnect());
  el.addEventListener("pointerdown", e => {
    if (!editable(addr)) { toast(whyNot()); return; }
    id = e.pointerId; el.setPointerCapture(id); el.classList.add("drag"); touching.add(addr);
    startY = e.clientY; startV = v; e.preventDefault();   // relative drag: a tap never jumps the fader
  });
  el.addEventListener("pointermove", e => {
    if (e.pointerId !== id) return;
    v = Math.min(1, Math.max(0, startV - (e.clientY - startY) / travel()));
    draw(); out.push(v);
  });
  const end = e => {
    if (e.pointerId !== id) return;
    id = null; el.classList.remove("drag"); out.flush(); touching.delete(addr);
    if (v !== startV) notify(addr, v);
  };
  el.addEventListener("pointerup", end); el.addEventListener("pointercancel", end);
  return el;
}

export function muteButton(addr) {
  const b = document.createElement("button");
  b.className = "mute"; b.dataset.a = addr; b.textContent = "MUTE";
  own(b, bind(addr, v => b.classList.toggle("on", !v)));
  b.onclick = () => set(addr, S[addr] ? 0 : 1);
  return b;
}

export function toggle(addr, label, cls = "") {
  const b = document.createElement("button");
  b.className = "toggle " + cls; b.dataset.a = addr; b.textContent = label;
  own(b, bind(addr, v => b.classList.toggle("on", !!v)));
  b.onclick = () => set(addr, S[addr] ? 0 : 1);
  return b;
}

const arcPath = (a0, a1, r = 15) => {
  const p = a => [20 + r * Math.sin(a), 20 - r * Math.cos(a)];
  const [x0, y0] = p(a0), [x1, y1] = p(a1);
  return `M${x0.toFixed(2)} ${y0.toFixed(2)}A${r} ${r} 0 ${Math.abs(a1 - a0) > Math.PI ? 1 : 0} ${a1 > a0 ? 1 : 0} ${x1.toFixed(2)} ${y1.toFixed(2)}`;
};
export function knob(addr, o = {}) {
  const min = o.min ?? 0, max = o.max ?? 1, center = o.center ?? (min + max) / 2, step = o.step;
  const fmt = o.fmt || (x => String(Math.round(x * 100) / 100));
  const el = document.createElement("div");
  el.className = "knob"; el.dataset.a = addr;
  el.innerHTML = '<svg viewBox="0 0 40 40" aria-hidden="true"><path class="kbg"/><path class="kval"/><line class="kptr" x1="20" y1="20"/></svg>' +
    '<span class="kv"></span>' + (o.label ? '<span class="kl"></span>' : "");
  if (o.label) el.querySelector(".kl").textContent = o.label;
  const A = 0.75 * Math.PI, kval = el.querySelector(".kval"), ptr = el.querySelector(".kptr"), txt = el.querySelector(".kv");
  el.querySelector(".kbg").setAttribute("d", arcPath(-A, A));
  let v = center, startY = 0, startV = 0, id = null, lastDown = 0;
  const out = throttledSender(addr);
  const frac = x => (max === min ? 0 : (x - min) / (max - min));
  const draw = () => {
    const a = -A + 2 * A * Math.min(1, Math.max(0, frac(v))), c = -A + 2 * A * Math.min(1, Math.max(0, frac(center)));
    kval.setAttribute("d", Math.abs(a - c) < 0.01 ? "" : arcPath(Math.min(a, c), Math.max(a, c)));
    ptr.setAttribute("x2", (20 + 13 * Math.sin(a)).toFixed(2)); ptr.setAttribute("y2", (20 - 13 * Math.cos(a)).toFixed(2));
    txt.textContent = fmt(v);
  };
  const snap = x => { x = Math.min(max, Math.max(min, x)); return step ? Math.round((x - min) / step) * step + min : x; };
  own(el, bind(addr, x => { v = +x || 0; draw(); }));
  draw();
  el.addEventListener("pointerdown", e => {
    if (!editable(addr)) { toast(whyNot()); return; }
    e.preventDefault();
    const now = performance.now();
    if (now - lastDown < 300) { lastDown = 0; v = snap(center); draw(); set(addr, v); return; }   // double-tap: reset
    lastDown = now;
    id = e.pointerId; el.setPointerCapture(id); el.classList.add("drag"); touching.add(addr);
    startY = e.clientY; startV = v;
  });
  el.addEventListener("pointermove", e => {
    if (e.pointerId !== id) return;
    const nv = snap(startV - (e.clientY - startY) / 200 * (max - min));
    if (nv !== v) { v = nv; draw(); out.push(v); }
  });
  const end = e => {
    if (e.pointerId !== id) return;
    id = null; el.classList.remove("drag"); out.flush(); touching.delete(addr);
    if (v !== startV) notify(addr, v);
  };
  el.addEventListener("pointerup", end); el.addEventListener("pointercancel", end);
  return el;
}

export function holdButton(label, onConfirm, o = {}) {
  const ms = o.ms ?? 1000;
  const b = document.createElement("button");
  b.className = "hold"; b.style.setProperty("--hold-ms", ms + "ms");
  b.innerHTML = '<span class="fill"></span><span class="lbl"></span>';
  b.querySelector(".lbl").textContent = label;
  let timer = null, fired = false;
  const cancel = () => {
    if (!timer) return;
    clearTimeout(timer); timer = null; b.classList.remove("holding");
    if (!fired) toast("Hold the button to confirm.");
  };
  b.addEventListener("pointerdown", e => {
    e.preventDefault(); fired = false; b.classList.add("holding");
    try { b.setPointerCapture(e.pointerId); } catch (err) {}
    timer = setTimeout(() => {
      timer = null; fired = true; b.classList.remove("holding"); b.classList.add("done");
      setTimeout(() => b.classList.remove("done"), 600);
      try { onConfirm(); } catch (err) { console.error(err); }
    }, ms);
  });
  b.addEventListener("pointerup", cancel); b.addEventListener("pointercancel", cancel);
  b.addEventListener("contextmenu", e => e.preventDefault());
  own(b, () => { if (timer) clearTimeout(timer); timer = null; });
  return b;
}

export function enumSelect(addr, labels, o = {}) {
  const s = document.createElement("select");
  s.dataset.a = addr;
  labels.forEach((t, i) => { const op = document.createElement("option"); op.value = String(o.values ? o.values[i] : i); op.textContent = t; s.appendChild(op); });
  const show = v => { s.value = String(v); if (s.selectedIndex < 0) s.value = ""; };
  own(s, bind(addr, show));
  s.onchange = () => { if (!set(addr, +s.value)) show(S[addr]); };
  return s;
}

export function confirmRow(text, holdLabel, onConfirm, o = {}) {
  const row = el("div", "confirmrow");
  row.appendChild(el("span", "ctext", text));
  const done = () => { dispose(row); row.remove(); };
  row.appendChild(holdButton(holdLabel, () => { done(); onConfirm(); }, { ms: o.ms }));
  const no = el("button", "cancel", "Cancel");
  no.onclick = () => { done(); if (o.onCancel) o.onCancel(); };
  row.appendChild(no);
  return row;
}

let openSheet = null;
export function sheet(title, build) {
  if (openSheet) openSheet.close();
  const back = el("div", "sheetback"), box = el("div", "sheet"), head = el("div", "sheethead"), body = el("div", "sheetbody");
  const x = el("button", "sheetx", "✕"); x.setAttribute("aria-label", "Close");
  head.append(el("div", "sheettitle", title), x); box.append(head, body); back.appendChild(box);
  const key = e => { if (e.key === "Escape") s.close(); };
  const s = { el: box, body, close() {
    if (openSheet !== s) return;
    openSheet = null; document.removeEventListener("keydown", key); dispose(back); back.remove();
  } };
  x.onclick = () => s.close();
  back.addEventListener("pointerdown", e => { if (e.target === back) s.close(); });
  document.addEventListener("keydown", key);
  document.body.appendChild(back); openSheet = s;
  try { if (build) build(body); } catch (e) { console.error(e); }
  applyEditable();
  return s;
}

// ------------------------------------------------------------ start (app.js calls this after importing the tabs)
export function start() {
  loadSelection();
  $("rolebtn").onclick = () => { if (role === "engineer") exitEngineer(); else askPin(); };
  setInterval(() => send({ t: "ping" }), 15000);
  renderTabs(); showTab(wantedTab); status();
  connect();
}
