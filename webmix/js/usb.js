// USB tab (engineer only): the desk's USB stick recorder/player. Transport, record (hold), file list.
// Values: docs/x32-osc-reference.md section 5.2. Bridge: {t:"usbfiles"} (a read), {t:"usb", op, n?} (writes).
import * as C from "./core.js";
C.loadCss("usb");
const { el } = C;

const STATE = "/-stat/tape/state", FILE = "/-stat/tape/file", ETIME = "/-stat/tape/etime", RTIME = "/-stat/tape/rtime";
const MOUNTED = "/-stat/usbmounted", PATH = "/-usb/path", TITLE = "/-usb/title", POS = "/-usb/dir/dirpos";
const READ = [STATE, FILE, ETIME, RTIME, MOUNTED, PATH, TITLE, POS, "/-usb/dir/maxpos"];
const STATES = ["Stopped", "Paused", "Playing", "Recording paused", "Recording", "Fast forward", "Rewind"];
const RUNNING = new Set([2, 4]);
// ops that write /-stat/tape/state (webmix.py TAPE_OPS); the bridge doesn't echo our own write back to us
const TAPE_OPS = { stop: 0, pause: 1, play: 2, pauserec: 3, record: 4, ff: 5, rew: 6 };   // states where the clock counts up

let root = null, files = null, filesMsg = "", pick = null, offs = [], tick = null, etimeAt = 0, drawMsg = () => {};

const mmss = s => { s = Math.max(0, s | 0); const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60;
  return (h ? h + ":" + C.pad(m) : m) + ":" + C.pad(s % 60); };
const canDo = () => C.editable(STATE);   // engineer + --allow-write + desk online + connected

function act(op, n) {
  if (!canDo()) { C.toast(C.whyNot()); return; }
  const m = { t: "usb", op }; if (n !== undefined) m.n = n;
  if (!C.send(m)) { C.toast("Not connected to webmix."); return; }
  if (op in TAPE_OPS) C.setLocal(STATE, TAPE_OPS[op]);
}

function message() {
  if (!C.wsOk) return "Not connected to webmix. Retrying…";
  if (!C.desk.online) return "The desk isn't answering, so the recorder can't be shown.";
  if (C.S[MOUNTED] === 0) return "No USB stick in the desk.";
  if (!C.canWrite) return "Read-only: you can see the recorder, not control it (webmix was started without --allow-write).";
  return "";
}

function render() {
  if (!root) return;
  C.dispose(root); root.innerHTML = "";
  if (C.role !== "engineer") { root.appendChild(el("p", "usb-msg", "The USB recorder is for the engineer page only.")); return; }
  const wrap = el("div", "usb");
  const msg = el("p", "usb-msg"); wrap.appendChild(msg);

  // status: state, file, time
  const st = el("div", "usb-status");
  const state = el("div", "usb-state"), file = el("div", "usb-file"), time = el("div", "usb-time");
  st.append(state, file, time); wrap.appendChild(st);
  const drawTime = () => {
    const s = C.S[STATE], r = C.S[RTIME];
    let e = typeof C.S[ETIME] === "number" ? C.S[ETIME] : null;
    if (e !== null && RUNNING.has(s)) e += Math.floor((Date.now() - etimeAt) / 1000);   // count between updates
    let t = e === null ? "--:--" : mmss(e);
    if (typeof r === "number") t += r < 0 ? "  ·  dropouts: " + (-r - 1) : r > 0 ? "  ·  " + mmss(r) + " left" : "";
    time.textContent = t;
  };
  const drawState = () => {
    const s = C.S[STATE];
    state.textContent = typeof s === "number" ? (STATES[s] || "State " + s) : "…";
    state.className = "usb-state" + (s === 4 ? " rec" : s === 3 ? " recp" : s === 2 ? " play" : "");
    wrap.classList.toggle("recording", s === 4 || s === 3);
    drawTime();
  };
  const drawFile = () => {
    const f = C.S[FILE] || C.S[TITLE] || "";
    file.textContent = f ? f.replace(/^.*\//, "") : "No file";
    file.title = C.S[FILE] || "";
  };
  C.own(st, C.bind(STATE, drawState));
  C.own(st, C.bind(ETIME, () => { etimeAt = Date.now(); drawTime(); }));
  C.own(st, C.bind(RTIME, drawTime));
  C.own(st, C.bind(FILE, drawFile)); C.own(st, C.bind(TITLE, drawFile));
  drawState(); drawFile();
  tick = setInterval(() => { if (RUNNING.has(C.S[STATE])) drawTime(); }, 1000);

  // transport
  const tr = el("div", "usb-transport");
  const tb = (label, op, aria, cls = "") => {
    const b = el("button", "usb-btn " + cls, label); b.dataset.a = STATE; b.setAttribute("aria-label", aria);
    b.onclick = () => act(op); return b;
  };
  const play = tb("▶", "play", "Play", "play"), pause = tb("❚❚", "pause", "Pause"), stop = tb("■", "stop", "Stop");
  pause.onclick = () => act(C.S[STATE] === 4 ? "pauserec" : C.S[STATE] === 3 ? "record" : "pause");
  tr.append(tb("⏮", "prev", "Previous file"), tb("⏪", "rew", "Rewind"), play, pause, stop, tb("⏩", "ff", "Fast forward"),
    tb("⏭", "next", "Next file"));
  const lit = () => {
    const s = C.S[STATE];
    play.classList.toggle("on", s === 2); pause.classList.toggle("on", s === 1 || s === 3); stop.classList.toggle("on", s === 0);
  };
  C.own(tr, C.bind(STATE, lit)); lit();
  wrap.appendChild(tr);
  const rec = C.holdButton("● Hold to record", () => act("record"));
  rec.classList.add("usb-rec"); rec.dataset.a = STATE;
  const recRow = el("div", "usb-recrow"); recRow.append(rec, el("span", "usb-hint", "Records onto the stick in the desk. Stop ends the file."));
  wrap.appendChild(recRow);

  // file list
  const head = el("div", "usb-listhead");
  const where = el("div", "usb-path");
  C.own(where, C.bind(PATH, v => { where.textContent = "Folder: " + (v || "?"); }));
  if (!(PATH in C.S)) where.textContent = "Folder: ?";
  const again = el("button", "usb-refresh", "Refresh list");
  again.onclick = askFiles;
  head.append(where, again); wrap.appendChild(head);
  const confirmBox = el("div", "usb-confirm"); wrap.appendChild(confirmBox);
  const list = el("div", "usb-list");
  if (files === null) list.appendChild(el("p", "usb-empty", filesMsg || "Reading the file list…"));
  else if (!files.length) list.appendChild(el("p", "usb-empty", filesMsg || "The folder is empty."));
  else {
    const cur = C.S[POS];
    for (const f of files) {
      const folder = /^\[.*\]$/.test(f.name);
      const r = el("button", "usb-row" + (folder ? " folder" : "") + (f.n === cur ? " cur" : "") + (pick === f.n ? " pick" : ""));
      r.append(el("span", "usb-n", String(f.n)), el("span", "usb-name", f.name || "(no name)"));
      if (folder) r.title = "Folders can't be opened from webmix (the desk's command for it isn't documented).";
      r.onclick = () => {
        if (folder) { C.toast("Open folders on the desk; webmix can only play files in the current folder."); return; }
        if (!canDo()) { C.toast(C.whyNot()); return; }
        pick = f.n; render();
      };
      list.appendChild(r);
    }
  }
  if (files && filesMsg) list.appendChild(el("p", "usb-empty", filesMsg));
  wrap.appendChild(list);
  if (pick !== null && files) {
    const f = files.find(x => x.n === pick);
    if (f) confirmBox.appendChild(C.confirmRow("Play " + f.name + "?", "Hold to play", () => { pick = null; act("select", f.n); render(); },
      { onCancel: () => { pick = null; render(); } }));
  }

  root.appendChild(wrap);
  drawMsg = () => { const m = message(); msg.textContent = m; msg.hidden = !m; };
  drawMsg(); C.own(msg, C.bind(MOUNTED, drawMsg));
  C.own(wrap, () => { clearInterval(tick); tick = null; });
  C.applyEditable();
}

function askFiles() {
  if (!C.send({ t: "usbfiles" })) { filesMsg = "Not connected to webmix."; render(); }
}

function onFiles(m) {
  files = Array.isArray(m.list) ? m.list : [];
  filesMsg = !m.mounted ? "No USB stick in the desk." : m.complete === false ? "Some names didn't arrive; tap Refresh list." : "";
  if (!m.mounted) files = [];
  if (pick !== null && !files.some(f => f.n === pick)) pick = null;
  render();
}

C.registerTab({
  id: "usb", label: "USB", engineerOnly: true,
  mount(e) {
    root = e; root.classList.add("usbview");
    offs = [
      C.onMsg("usbfiles", onFiles),
      C.onMsg("usb", m => { if (m.op === "select" || m.op === "next" || m.op === "prev") C.want(READ, { force: true }); }),
      C.onMsg("hello", () => { C.want(READ, { force: true }); askFiles(); }),
      C.onMsg("desk", () => drawMsg()),
      C.onMsg("ws", () => drawMsg()),
      C.onMsg("err", () => C.want(READ, { force: true })),   // a refused action: show the desk's real state again
    ];
    C.want(READ, { force: true });
    askFiles();
    render();
  },
  unmount() {
    for (const f of offs) f();
    offs = []; pick = null; drawMsg = () => {};
    if (tick) { clearInterval(tick); tick = null; }
    root = null;
  },
});
