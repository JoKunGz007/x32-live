// webmix page entry: import order = tab order. Each tab module calls registerTab() when loaded.
// Also the engineer's header controls: the TALK button (A or B) and the Monitor sheet
// (docs/x32-osc-reference.md section 2: /config/solo/*, /config/talk/*, /-stat/talk/A|B, /-stat/solosw/NN).
import * as C from "./core.js";
import "./home.js";
import "./detail.js";
import "./fx.js";
import "./scenes.js";
import "./meters.js";
import "./routing.js";
import "./usb.js";

const { el } = C;
const SOLO = "/config/solo/", TALK = "/config/talk/";
const SOLO_SW = Array.from({ length: 80 }, (_, i) => "/-stat/solosw/" + C.pad(i + 1));
const MON_ADDRS = ["level", "source", "sourcetrim", "chmode", "busmode", "dcamode", "exclusive", "followsel",
  "followsolo", "dimatt", "dim", "mono", "delay", "delaytime", "masterctrl", "mute", "dimpfl"].map(x => SOLO + x);
const TALK_ADDRS = [TALK + "enable", TALK + "source"].concat(...["A", "B"].map(s =>
  ["level", "latch", "dim", "destmap"].map(x => TALK + s + "/" + x)), ["/-stat/talk/A", "/-stat/talk/B"]);
// destmap: 18 bits; which bit is which destination is not in the PDF (reference section 2) - assumed order
const DEST_LABELS = Array.from({ length: 16 }, (_, i) => "Bus " + (i + 1)).concat(["LR", "M/C"]);
const eng = () => C.role === "engineer";

// ------------------------------------------------------------ TALK: hold = on while held, double-tap = latch,
// a tap while it's on turns it off (also when the desk or another page turned it on)
let talkSide = C.load("talk", "A") === "B" ? "B" : "A";
const talkAddr = () => "/-stat/talk/" + talkSide;
let unbindTalk = null;

function setupTalk() {
  const btn = C.$("talkbtn"), side = C.$("talkside");
  const draw = () => {
    btn.textContent = "TALK " + talkSide; side.textContent = talkSide === "A" ? "B" : "A";
    side.setAttribute("aria-label", "Use talkback " + (talkSide === "A" ? "B" : "A"));
    btn.dataset.a = talkAddr();
    if (unbindTalk) unbindTalk();
    unbindTalk = C.bind(talkAddr(), v => btn.classList.toggle("on", !!v));
    if (!(talkAddr() in C.S)) btn.classList.remove("on");
    C.applyEditable();
  };
  let downAt = 0, lastTap = 0, swallow = false, id = null;
  const off = () => { if (C.S[talkAddr()]) C.set(talkAddr(), 0); };
  btn.addEventListener("pointerdown", e => {
    e.preventDefault();
    if (!C.editable(talkAddr())) { C.toast(C.whyNot()); return; }
    id = e.pointerId; try { btn.setPointerCapture(id); } catch (err) {}
    if (C.S[talkAddr()]) { swallow = true; C.set(talkAddr(), 0); lastTap = 0; return; }   // latched: tap = off
    swallow = false; downAt = performance.now(); C.set(talkAddr(), 1);
  });
  const up = e => {
    if (e.pointerId !== id) return;
    id = null;
    if (swallow) { swallow = false; return; }
    const now = performance.now(), tap = now - downAt < 300;
    if (tap && now - lastTap < 450) { lastTap = 0; return; }   // second quick tap: stay on (latched)
    lastTap = tap ? now : 0;
    off();
  };
  btn.addEventListener("pointerup", up); btn.addEventListener("pointercancel", up);
  btn.addEventListener("contextmenu", e => e.preventDefault());
  side.onclick = () => {
    if (C.S[talkAddr()] && C.editable(talkAddr())) C.set(talkAddr(), 0);   // don't leave the other side on
    talkSide = talkSide === "A" ? "B" : "A"; C.store("talk", talkSide); draw();
  };
  document.addEventListener("visibilitychange", () => { if (document.hidden && id !== null) { id = null; off(); } });
  draw();
}

// ------------------------------------------------------------ Monitor sheet
const linKnob = (addr, min, max, step, unit, label, center) => C.knob(addr, {
  step: step / (max - min), center: center === undefined ? undefined : (center - min) / (max - min), label,
  fmt: v => { const x = min + v * (max - min); return (Math.round(x * 10) / 10) + (unit ? " " + unit : ""); } });
const levelKnob = (addr, label) => C.knob(addr, { fmt: C.fmtDb, center: C.dbToFader(0), label });

function row(label, ...kids) {
  const r = el("div", "monrow");
  r.appendChild(el("span", "monlbl", label));
  const k = el("div", "monctl"); k.append(...kids); r.appendChild(k);
  return r;
}

function clearSolo() {
  // The desk's /-action/clearsolo isn't a bridge command, so the page turns off each solo switch that is on.
  if (!C.editable(SOLO_SW[0])) { C.toast(C.whyNot()); return; }
  const on = SOLO_SW.filter(a => C.S[a]);
  if (!on.length) { C.toast("No solo is on."); return; }
  for (const a of on) C.set(a, 0);
}

let mon = null;
function openMonitor() {
  C.want(MON_ADDRS.concat(TALK_ADDRS, SOLO_SW), { force: true });
  mon = C.sheet("Monitor & talkback", body => {
    body.appendChild(el("h3", "", "Monitor (solo bus)"));
    const clr = el("button", "clearsolo", "Clear solo");
    clr.dataset.a = SOLO_SW[0]; clr.onclick = clearSolo;
    const anySolo = () => clr.classList.toggle("on", SOLO_SW.some(a => C.S[a]));
    for (const a of SOLO_SW) C.own(clr, C.bind(a, anySolo));
    anySolo();
    body.appendChild(row("Level", levelKnob(SOLO + "level"), clr));
    body.appendChild(row("Source", C.enumSelect(SOLO + "source", ["Off", "LR", "LR + C", "LR PFL", "LR AFL", "Aux 5/6", "Aux 7/8"]),
      linKnob(SOLO + "sourcetrim", -18, 18, 0.5, "dB", "trim", 0)));
    body.appendChild(row("Dim", C.toggle(SOLO + "dim", "Dim"), linKnob(SOLO + "dimatt", -40, 0, 1, "dB", "dim by"),
      C.toggle(SOLO + "dimpfl", "Dim on PFL")));
    body.appendChild(row("Output", C.toggle(SOLO + "mono", "Mono"), C.toggle(SOLO + "mute", "Mute")));
    const pa = ["PFL", "AFL"];
    body.appendChild(row("Solo mode", el("span", "monsub", "Ch"), C.enumSelect(SOLO + "chmode", pa),
      el("span", "monsub", "Bus"), C.enumSelect(SOLO + "busmode", pa), el("span", "monsub", "DCA"), C.enumSelect(SOLO + "dcamode", pa)));
    body.appendChild(row("Solo", C.toggle(SOLO + "exclusive", "Exclusive"), C.toggle(SOLO + "followsel", "Follows select")));

    body.appendChild(el("h3", "", "Talkback"));
    body.appendChild(row("Talkback", C.toggle(TALK + "enable", "Enable"), C.enumSelect(TALK + "source", ["Internal mic", "External mic"])));
    for (const s of ["A", "B"]) {
      const p = TALK + s + "/";
      body.appendChild(row("Talk " + s, levelKnob(p + "level"), C.toggle(p + "latch", "Latch"), C.toggle(p + "dim", "Dim")));
      const grid = el("div", "destgrid");
      DEST_LABELS.forEach((lbl, bit) => {
        const b = el("button", "toggle dest", lbl); b.dataset.a = p + "destmap";
        C.own(b, C.bind(p + "destmap", v => b.classList.toggle("on", !!((v | 0) & (1 << bit)))));
        b.onclick = () => C.set(p + "destmap", ((C.S[p + "destmap"] | 0) ^ (1 << bit)) >>> 0);
        grid.appendChild(b);
      });
      body.appendChild(row("Talk " + s + " to", grid));
    }
    body.appendChild(el("p", "monnote", "Destination order (Bus 1-16, LR, M/C) is a guess: the X32 manual doesn't list it. Check on the desk before the show."));
  });
}

// ------------------------------------------------------------ header visibility (engineer only)
function header() {
  const show = eng();
  C.$("talkbox").hidden = !show; C.$("monbtn").hidden = !show;
  if (!show && mon) { mon.close(); mon = null; }
  if (show && C.wsOk) C.want(["/-stat/talk/A", "/-stat/talk/B"]);
}

setupTalk();
C.$("monbtn").onclick = openMonitor;
for (const t of ["hello", "ws", "desk"]) C.onMsg(t, header);
C.start();
header();
