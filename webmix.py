#!/usr/bin/env python3
"""webmix - a browser mixer for the X32: phones and tablets on the venue Wi-Fi.

    python webmix.py --ip 192.168.50.94                 read-only (default): look, don't touch
    python webmix.py --ip 192.168.50.94 --allow-write   faders and mutes in the page work
    python webmix.py --ip 127.0.0.1                     against the practice desk (fakedesk.py)

Then open the printed address (http://<laptop-ip>:8032) in any browser on the
same Wi-Fi. Browsers can't speak UDP, so this program is the go-between: it
serves the page, keeps one OSC link to the desk (UDP 10023, /xremote and
/meters renewed every 9 s) and relays over a WebSocket, so a change made on the
desk, in X32-Edit or on another phone shows up in every open page.

Safety (D-001, D-008):
  * Read-only unless started with --allow-write. Even then, nothing is written
    at startup or when a desk or page connects: the bridge only reads.
  * The full mixer (channel faders, mutes, DCAs, Main LR) needs the engineer PIN
    (printed at startup, or --pin). Without it a page is a musician page: it can
    only change the sends to one mix bus (an in-ear mix) and that bus's master.
  * A musician page can be locked to its bus; changing the bus then needs the PIN.
  * Values are written only through the x32map.py table (check_write); whole-desk commands
    (/save, /load, /delete, /-action/goscene|playtrack|recselect) only through RAW_COMMANDS (check_raw).

Bridge API (JSON over the WebSocket at /ws; webmix/js/core.js is the page side)
  page -> bridge
    {t:"hello", pin?, bus?, locked?}   who this page is; answered with "hello"
    {t:"auth", pin}                    become engineer;   {t:"lock", b}  musician page locked to bus b
    {t:"bus", b}                       musician: switch to mix bus b (refused when locked)
    {t:"set", a, v}                    write one x32map value (needs --allow-write; musician: own bus sends
                                       and that bus's master only). Includes, engineer only:
                                         monitor   /config/solo/* (level source sourcetrim chmode busmode
                                                   dcamode exclusive followsel followsolo dimatt dim mono
                                                   delay delaytime masterctrl mute dimpfl)
                                         talkback  /config/talk/enable|source, /config/talk/A|B/level|latch|
                                                   dim|destmap, the TALK buttons /-stat/talk/A|B (0/1)
                                         links     /config/chlink/1-2..31-32, auxlink/1-2..7-8,
                                                   fxlink/1-2..7-8, buslink/1-2..15-16, mtxlink/1-2..5-6,
                                                   /config/linkcfg/hadly|eq|dyn|fdrmute
                                         safes     /-show/showfile/scene/NNN/safes, /-show/showfile/show/
                                                   inputs|mxsends|mxbuses|console|chan16|chan32|return|
                                                   buses|lrmtxdca|effects
                                         routing   /outputs/<fam>/NN/src|pos, /config/userrout/in|out/NN,
                                                   /config/routing/...
                                         USB       /-stat/tape/state 0..6, /config/tape/gainL|gainR|autoplay
    {t:"get", a:[addresses]}           read values (<= 300); answered with "upd", later changes follow
    {t:"scenes"}                       scene list (a read: any role, also read-only)
    {t:"scene", op:"recall"|"save"|"delete", n, name?, note?}
                                       engineer + --allow-write. save: name <= 12, note <= 100 chars.
                                       delete: n 1..99 (scene 0 always exists)
    {t:"libs", kind:"ch"|"fx"|"rout"}  library preset list (a read: any role, also read-only)
    {t:"lib", op:"load", kind, n, target?, scope?}   engineer + --allow-write; n = slot 0..99.
                                       ch: target strip path ("/ch/01".."/main/m"), scope 1..63 bits
                                       0 head amp, 1 config, 2 gate, 3 compressor, 4 EQ, 5 sends.
                                       fx: target "/fx/1".."/fx/8".  rout: no target (whole routing)
    {t:"lib", op:"save", kind, n, name, source?}     name 1..12 chars; source as target (ch, fx)
    {t:"lib", op:"delete", kind, n}
    {t:"usbfiles"}                     USB stick folder listing (a read: any role, also read-only)
    {t:"usb", op, n?}                  engineer + --allow-write. op: play stop pause record pauserec
                                       ff rew (writes /-stat/tape/state), next prev (/-action/playtrack),
                                       select n (/-action/recselect: play file n of the folder, 1..999)
                                       Recorder values for get: /-stat/tape/state|file|etime|rtime,
                                       /-stat/usbmounted, /-usb/path|title, /-usb/dir/dirpos|maxpos
    {t:"meters", bank}                 extra meter bank 0..16 (not 5, 6) for this page; null = none
    {t:"ping"}
  bridge -> page
    {t:"desk", online, loaded, ip, name, model, fw}   {t:"hello", role, write, bus, locked}
    {t:"state", s:{addr: value}}  core set     {t:"upd", s:{...}}  changes
    {t:"scenes", list:[{n, name, note}], complete}    {t:"scene", op, n, ok:true}
    {t:"libs", kind, list:[{n, name}], complete}      {t:"lib", op, kind, n, ok:true}
    {t:"usbfiles", mounted, path, list:[{n, name}], complete}  ("[name]" = folder)   {t:"usb", op, ok:true}
    {t:"m", in, bus, main} meters (dB)        {t:"m", bank, v:[dB...]} extra bank
    {t:"err", msg, a?, v?}  refused; v = the bridge's current value so the page can snap back
    {t:"pong"}
  There is no strip copy/paste command: the desk's /copy only copies stored scenes and library
  presets, so the page copies a strip by reading its values (get) and writing them (set).

Standard library only (D-002).
"""

import argparse
import base64
import hashlib
import hmac
import json
import math
import os
import queue
import random
import re
import socket
import struct
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import x32map  # noqa: E402
from x32peek import X32, X32_PORT, parse_meter_blob  # noqa: E402

HTTP_PORT = 8032
SUB_RENEW_S = 9          # /xremote and /meters expire after 10 s
OFFLINE_AFTER_S = 3.0    # no packet from the desk for this long -> "desk not answering"
LOAD_BATCH_GAP_S = 0.02  # initial read: 16 queries every 20 ms
REFRESH_BATCH_GAP_S = 0.5  # afterwards: re-read 16 values every 0.5 s (full pass ~40 s) to heal lost UDP
GET_FRESH_S = 30.0       # a page's get re-reads values older than this
MAX_GET = 300            # addresses per get message
METER_BANK_ASK_S = 20.0  # an extra meter bank is dropped when no page asked for it this long
SCENES_WAIT_S = 4.0      # how long a scene list waits for the desk
WRITE_GUARD_S = 1.0      # ignore desk values for an address this long after we wrote it
FLUSH_S = 0.05           # batch desk updates to pages every 50 ms
METER_SEND_S = 0.1       # meters to pages at 10 Hz
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webmix")
# Page files: webmix/index.html, webmix/css/<name>.css, webmix/js/<name>.js (ES modules). Only plain
# lower-case names match, so a path can't leave those two folders.
STATIC_RE = re.compile(r"/(css|js)/([a-z0-9_-]+\.(css|js))")  # used with fullmatch
STATIC_TYPES = {"css": "text/css; charset=utf-8", "js": "text/javascript; charset=utf-8"}
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

NUM_CH, NUM_BUS, NUM_DCA = 32, 16, 8


# ------------------------------------------------------------ what we track

# (strip path, strip names, sends each): level and on of every send in the core set.
# Aux/FX-return/bus/main sends add ~1000 reads and took the load from ~4 s to ~6 s against
# fakedesk, so they are left to `get` (the Detail page asks when it opens).
SEND_STRIPS = [("/ch", ["%02d" % n for n in range(1, NUM_CH + 1)], 16)]


def state_addresses():
    """The core set: every desk value the Home page shows. All are read; only some can be written.

    Everything else (EQ, gate, routing, FX...) is read when a page asks (`get`).
    Only addresses x32map lists, so a nonexistent one never stalls the load.
    """
    a = []

    def strip(prefix, group_too=False):
        for leaf in ("/config/name", "/config/color", "/mix/fader", "/mix/on", "/mix/pan"):
            a.append(prefix + leaf)
        if group_too:
            a.extend((prefix + "/grp/mute", prefix + "/grp/dca"))

    for n in range(1, NUM_CH + 1):
        strip("/ch/%02d" % n, True)
    for b in range(1, NUM_BUS + 1):
        strip("/bus/%02d" % b)
    for d in range(1, NUM_DCA + 1):
        p = "/dca/%d" % d
        a += [p + "/config/name", p + "/config/color", p + "/fader", p + "/on"]
    strip("/main/st")
    strip("/main/m")
    for n in range(1, 9):
        strip("/auxin/%02d" % n)
    for n in range(1, 9):
        strip("/fxrtn/%02d" % n)
    for n in range(1, 7):
        strip("/mtx/%02d" % n)
    a += ["/config/mute/%d" % n for n in range(1, 7)]
    for base, strips, sends in SEND_STRIPS:  # sends last: names and faders show first while loading
        for n in strips:
            for b in range(1, sends + 1):
                p = "%s/%s/mix/%02d" % (base, n, b)
                a += [p + "/level", p + "/on"]
    return [x for x in a if x32map.lookup(x)]


ADDRESSES = state_addresses()
TRACKED = set(ADDRESSES)

_CH = r"(0[1-9]|[12]\d|3[0-2])"
_BUS = r"(0[1-9]|1[0-6])"
_SEND = re.compile(r"^/ch/%s/mix/%s/(level|on)$" % (_CH, _BUS))
_BUSMASTER = re.compile(r"^/bus/%s/mix/(fader|on)$" % _BUS)
_FX_PAR_SLOT = re.compile(r"^/fx/([1-8])/par/\d\d$")
_FX_TYPE = re.compile(r"^/fx/([1-8])/type$")
FX_REREAD_S = 0.3  # after an FX type write, re-read that slot's pars this much later


def check_write(address, value, role, bus, fx_type=None):
    """-> (tag, value) to send, or raises ValueError with a plain reason.

    role is "engineer" or "musician"; bus is the musician page's mix bus (1-16).
    fx_type: for /fx/N/par/PP, the slot's current /fx/N/type (x32map.coerce).
    The engineer may write anything x32map marks writable; a musician page only the
    sends to its own bus and that bus's master.
    """
    spec = x32map.lookup(address)
    if spec is None or not spec.writable:
        raise ValueError("not a value this page may change: %r" % (address,))
    if role != "engineer":
        m = _SEND.match(address) or _BUSMASTER.match(address)
        own = m and int(m.group(2) if m.re is _SEND else m.group(1)) == bus
        if not own:
            raise ValueError("this page can only change the mix for Bus %s" % bus)
    return x32map.coerce(address, value, fx_type)


# Whole-desk commands the bridge may send (D-010): address -> {first string or None: (type tags, int ranges)}.
# Each int argument must lie in its (lo, hi) range, in order; a set lists the only allowed values.
# Nothing else that isn't an x32map value is ever written.
_SLOT = (0, 99)  # scene / library preset index on the wire (reference 5, 5.1)
RAW_COMMANDS = {
    "/-action/goscene": {None: ("i", (_SLOT,))},                  # recall scene N (reference 5)
    "/-action/playtrack": {None: ("i", ({-1, 1},))},              # USB: -1 previous, 1 next track (p.68)
    "/-action/recselect": {None: ("i", ((1, 999),))},             # USB: play file N of the folder (p.69)
    "/save": {"scene": ("siss", (_SLOT,)),                         # /save scene N name note
              "libchan": ("sisi", (_SLOT, (0, 71))),               # /save libchan N name channel-id
              "libfx": ("sisi", (_SLOT, (0, 7))),                  # /save libfx N name fx-slot (0 = FX1)
              "librout": ("sis", (_SLOT,))},                       # /save librout N name
    "/load": {"libchan": ("siii", (_SLOT, (0, 71), (0, 63))),      # /load libchan N channel-id scope
              "libfx": ("sii", (_SLOT, (0, 7))),                   # /load libfx N fx-slot
              "librout": ("si", (_SLOT,))},                        # /load librout N
    "/delete": {k: ("si", (_SLOT,)) for k in ("scene", "libchan", "libfx", "librout")},
}


def check_raw(address, args):
    """args: [(tag, value), ...] for a whole-desk command. Raises ValueError unless RAW_COMMANDS allows it."""
    if address not in RAW_COMMANDS:
        raise ValueError("not a command this bridge sends: %r" % (address,))
    forms = RAW_COMMANDS[address]
    first = args[0][1] if args and args[0][0] == "s" else None
    if first not in forms:
        raise ValueError("%s can't be used on %r" % (address, first))
    tags, ranges = forms[first]
    if "".join(t for t, _ in args) != tags:
        raise ValueError("wrong arguments for %s" % address)
    ints = [v for t, v in args if t == "i"]
    for v, r in zip(ints, ranges):
        if isinstance(v, bool) or not isinstance(v, int) or not (v in r if isinstance(r, set) else r[0] <= v <= r[1]):
            raise ValueError("number out of range for %s %s" % (address, first or ""))
    for t, v in args:
        if t == "s" and (not isinstance(v, str) or any(ord(c) < 32 for c in v)):
            raise ValueError("bad text for %s" % address)


_LINK = re.compile(r"^/config/(ch|aux|fx|bus|mtx)link/(\d+)-(\d+)$")
_LINK_STRIP = {"ch": "/ch", "aux": "/auxin", "fx": "/fxrtn", "bus": "/bus", "mtx": "/mtx"}
LINK_REREAD_S = 0.5  # after linking a pair, re-read both strips (the desk copies one side to the other)


def meter_dbs(levels):
    return [max(-90, round(20 * math.log10(v))) if v > 1e-9 else -90 for v in levels]


def meter_dbs16(blob, bank):
    """Banks 15 (RTA) and 16 (gains) are little-endian int16 after the 4-byte count (reference section 6).

    15: dB = v / 256.  16: v / 32767 is a 0..1 gain, shown as dB. Counted from the blob length.
    """
    n = max(0, (len(blob) - 4) // 2)
    vals = struct.unpack_from("<%dh" % n, blob, 4)
    if bank == 15:
        return [max(-90, round(v / 256)) for v in vals]
    return meter_dbs([max(0, v) / 32767 for v in vals])


# ------------------------------------------------------------ WebSocket (RFC 6455, minimal)

def ws_accept_key(key):
    return base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()


def ws_frame(payload, opcode=1, mask=False):
    if isinstance(payload, str):
        payload = payload.encode()
    n = len(payload)
    head = bytes([0x80 | opcode])
    mbit = 0x80 if mask else 0
    if n < 126:
        head += bytes([mbit | n])
    elif n < 65536:
        head += bytes([mbit | 126]) + struct.pack(">H", n)
    else:
        head += bytes([mbit | 127]) + struct.pack(">Q", n)
    if mask:
        key = os.urandom(4)
        payload = bytes(b ^ key[i % 4] for i, b in enumerate(payload))
        head += key
    return head + payload


def _read_exact(f, n):
    data = f.read(n)
    if data is None or len(data) < n:
        raise EOFError
    return data


def ws_read(f, limit=1 << 20):
    """Read one whole message -> (opcode, bytes). Handles masking and fragments."""
    parts, first_op = [], None
    while True:
        b1, b2 = _read_exact(f, 2)
        op, fin, n = b1 & 0x0F, b1 & 0x80, b2 & 0x7F
        if n == 126:
            n = struct.unpack(">H", _read_exact(f, 2))[0]
        elif n == 127:
            n = struct.unpack(">Q", _read_exact(f, 8))[0]
        if n > limit:
            raise ValueError("frame too big")
        key = _read_exact(f, 4) if b2 & 0x80 else None
        data = _read_exact(f, n) if n else b""
        if key:
            data = bytes(b ^ key[i % 4] for i, b in enumerate(data))
        if op >= 8:  # control frames may arrive between fragments
            return op, data
        if first_op is None:
            first_op = op
        parts.append(data)
        if fin:
            return first_op, b"".join(parts)


# ------------------------------------------------------------ hub: state + pages

class Client:
    def __init__(self, hub, wfile, peer):
        self.hub = hub
        self.wfile = wfile
        self.peer = peer
        self.role = "musician"
        self.bus = 1
        self.locked = False
        self.wants = set()        # non-core addresses this page asked for (get): it gets their updates
        self.meter_bank = None    # extra meter bank this page wants (meters message)
        self.meter_asked = 0.0
        self.out = queue.Queue(maxsize=400)
        self.alive = True
        self.thread = threading.Thread(target=self._writer, daemon=True)
        self.thread.start()

    def send(self, obj):
        if not self.alive:
            return
        try:
            self.out.put_nowait(ws_frame(json.dumps(obj, separators=(",", ":"))))
        except queue.Full:  # a phone that stopped reading: drop it, it reconnects
            self.close()

    def send_raw(self, frame):
        try:
            self.out.put_nowait(frame)
        except queue.Full:
            self.close()

    def _writer(self):
        while self.alive:
            try:
                frame = self.out.get(timeout=1.0)
            except queue.Empty:
                continue
            if frame is None:
                break
            try:
                self.wfile.write(frame)
                self.wfile.flush()
            except OSError:
                break
        self.alive = False

    def close(self):
        self.alive = False
        try:
            self.out.put_nowait(None)
        except queue.Full:
            pass


class Hub:
    def __init__(self, allow_write, pin):
        self.allow_write = allow_write
        self.pin = pin
        self.lock = threading.Lock()
        self.state = {}
        self.clients = set()
        self.desk_info = None
        self.online = False
        self.loaded = False
        self.meters = {"in": [-90] * NUM_CH, "bus": [-90] * NUM_BUS, "main": [-90, -90]}
        self.written_at = {}
        self.stamp = {}    # address -> when a desk value (or our write) last arrived
        self.bank_latest = {}  # extra meter bank -> newest values in dB, until pushed
        self.desk = None  # DeskLink, set by Bridge
        self.writes_sent = 0

    # -- desk side
    def desk_values(self, updates):
        """Values read or pushed from the desk: store and tell every page."""
        now = time.monotonic()
        changed = {}
        with self.lock:
            for a, v in updates.items():
                if now - self.written_at.get(a, -1e9) < WRITE_GUARD_S:
                    continue
                self.stamp[a] = now
                if self.state.get(a) != v:
                    self.state[a] = v
                    changed[a] = v
        if changed:
            self._push_upd(changed)

    def _push_upd(self, changed, skip=None):
        """Tell pages: core values go to every page, others only to pages that asked (get)."""
        with self.lock:
            clients = [c for c in self.clients if c is not skip]
        core = {a: v for a, v in changed.items() if a in TRACKED}
        frame = ws_frame(json.dumps({"t": "upd", "s": _round(core)}, separators=(",", ":"))) if core else None
        rest = {a: v for a, v in changed.items() if a not in core}
        for c in clients:
            if frame:
                c.send_raw(frame)
            mine = {a: v for a, v in rest.items() if a in c.wants} if rest else None
            if mine:
                c.send({"t": "upd", "s": _round(mine)})

    def desk_status(self, online, info=None, loaded=None):
        with self.lock:
            self.online = online
            if info:
                self.desk_info = info
            if loaded is not None:
                self.loaded = loaded
            msg = self._status_msg()
            clients = list(self.clients)
        for c in clients:
            c.send(msg)

    def _status_msg(self):
        info = self.desk_info or ("", "", "", "")
        return {"t": "desk", "online": self.online, "loaded": self.loaded,
                "ip": info[0], "name": info[1], "model": info[2], "fw": info[3]}

    def set_meters(self, key, values):
        with self.lock:
            self.meters[key] = values

    def set_bank_meter(self, bank, dbs):
        with self.lock:
            self.bank_latest[bank] = dbs

    def meter_banks(self):
        """Extra meter banks some page asked for in the last METER_BANK_ASK_S seconds."""
        now = time.monotonic()
        with self.lock:
            return {c.meter_bank for c in self.clients
                    if c.meter_bank is not None and now - c.meter_asked <= METER_BANK_ASK_S}

    def push_meters(self):
        now = time.monotonic()
        with self.lock:
            frame = ws_frame(json.dumps(dict(self.meters, t="m"), separators=(",", ":")))
            clients = list(self.clients)
            banks = {b: ws_frame(json.dumps({"t": "m", "bank": b, "v": v}, separators=(",", ":")))
                     for b, v in self.bank_latest.items()}
            self.bank_latest = {}
        for c in clients:
            c.send_raw(frame)
            if c.meter_bank in banks and now - c.meter_asked <= METER_BANK_ASK_S:
                c.send_raw(banks[c.meter_bank])

    # -- page side
    def add(self, client):
        with self.lock:
            self.clients.add(client)
            snap = _round({a: v for a, v in self.state.items() if a in TRACKED})
            status = self._status_msg()
        client.send(status)
        client.send({"t": "state", "s": snap})

    def remove(self, client):
        with self.lock:
            self.clients.discard(client)
        client.close()

    def hello_msg(self, client):
        return {"t": "hello", "role": client.role, "write": self.allow_write,
                "bus": client.bus, "locked": client.locked}

    def pin_ok(self, pin):
        return isinstance(pin, str) and bool(self.pin) and hmac.compare_digest(pin, self.pin)

    def handle(self, client, msg):
        t = msg.get("t")
        if t == "hello":
            client.role = "engineer" if self.pin_ok(msg.get("pin")) else "musician"
            client.bus = _bus(msg.get("bus"), 1)
            client.locked = bool(msg.get("locked")) and client.role != "engineer"
            if msg.get("pin") and client.role != "engineer":
                client.send({"t": "err", "msg": "Wrong PIN."})
            client.send(self.hello_msg(client))
        elif t == "auth":
            if self.pin_ok(msg.get("pin")):
                client.role, client.locked = "engineer", False
            else:
                client.send({"t": "err", "msg": "Wrong PIN."})
            client.send(self.hello_msg(client))
        elif t == "bus":
            if client.locked:
                client.send({"t": "err", "msg": "This page is locked to Bus %d." % client.bus})
            else:
                client.bus = _bus(msg.get("b"), client.bus)
            client.send(self.hello_msg(client))
        elif t == "lock":  # hand a page to a musician: musician role, locked to its bus
            client.bus = _bus(msg.get("b"), client.bus)
            client.role, client.locked = "musician", True
            client.send(self.hello_msg(client))
        elif t == "set":
            self.write(client, msg.get("a"), msg.get("v"))
        elif t == "get":
            self.get(client, msg.get("a"))
        elif t == "scene":
            self.scene(client, msg)
        elif t == "scenes":
            self.scenes(client)
        elif t == "libs":
            self.libs(client, msg.get("kind"))
        elif t == "lib":
            self.lib(client, msg)
        elif t == "usbfiles":
            self.usbfiles(client)
        elif t == "usb":
            self.usb(client, msg)
        elif t == "meters":
            self.meters_bank(client, msg.get("bank"))
        elif t == "ping":
            client.send({"t": "pong"})

    def write(self, client, address, value):
        if not self.allow_write:
            client.send({"t": "err", "msg": "Read-only: the bridge was started without --allow-write.",
                         "a": address, "v": self.state.get(address)})
            return
        fx = _FX_PAR_SLOT.match(address) if isinstance(address, str) else None
        with self.lock:
            fx_type = self.state.get("/fx/%s/type" % fx.group(1)) if fx else None
        try:
            tag, v = check_write(address, value, client.role, client.bus, fx_type)
        except ValueError as e:
            client.send({"t": "err", "msg": str(e), "a": address, "v": self.state.get(address)})
            return
        if not self.online or self.desk is None:
            client.send({"t": "err", "msg": "Desk not answering; nothing changed.",
                         "a": address, "v": self.state.get(address)})
            return
        self.desk.write(address, tag, v)
        self.writes_sent += 1
        with self.lock:
            self.state[address] = v
            self.written_at[address] = self.stamp[address] = time.monotonic()
        self._push_upd({address: v}, skip=client)
        fx_slot = _FX_TYPE.match(address)
        if fx_slot:  # a new effect loads its own parameter set: re-read the pars pages asked for
            prefix = "/fx/%s/par/" % fx_slot.group(1)
            with self.lock:
                pars = sorted({a for c in self.clients for a in c.wants if a.startswith(prefix)})
            if pars:
                self.desk.schedule(FX_REREAD_S, extra=pars)
        link = _LINK.match(address)
        if link and v:  # linking copies one strip's settings to the other: re-read both strips
            base = _LINK_STRIP[link.group(1)]
            prefixes = tuple("%s/%02d/" % (base, int(link.group(k))) for k in (2, 3))
            with self.lock:
                wanted = {a for c in self.clients for a in c.wants}
            again = sorted(a for a in set(ADDRESSES) | wanted if a.startswith(prefixes))
            if again:
                self.desk.schedule(LINK_REREAD_S, extra=again)

    # -- detail values on demand
    def get(self, client, addresses):
        """Page asks for values: cached ones now, the desk is asked for missing or old ones."""
        if not isinstance(addresses, list) or not addresses:
            return
        if len(addresses) > MAX_GET:
            client.send({"t": "err", "msg": "Too many values in one request (max %d)." % MAX_GET})
            return
        bad = [a for a in addresses if x32map.lookup(a) is None]
        if bad:
            client.send({"t": "err", "msg": "Unknown value: %s" % (bad[0],)})
            return
        now = time.monotonic()
        with self.lock:
            client.wants.update(addresses)
            if len(client.wants) > 6000:  # a page that keeps asking for new things: start over
                client.wants = set(addresses)
            cached = {a: self.state[a] for a in addresses if a in self.state}
            stale = [a for a in addresses if now - self.stamp.get(a, -1e9) > GET_FRESH_S]
        if cached:
            client.send({"t": "upd", "s": _round(cached)})
        if stale and self.desk is not None:
            self.desk.request(stale)

    # -- scenes: recall/save are engineer only and need --allow-write; the list is a read
    def _scene_refused(self, client, what="Scenes"):
        if not self.allow_write:
            client.send({"t": "err", "msg": "Read-only: the bridge was started without --allow-write."})
        elif client.role != "engineer":
            client.send({"t": "err", "msg": "%s need the engineer PIN." % what})
        elif not self.online or self.desk is None:
            client.send({"t": "err", "msg": "Desk not answering; nothing changed."})
        else:
            return False
        return True

    def scene(self, client, msg):
        op, n = msg.get("op"), msg.get("n")
        if self._scene_refused(client):
            return
        if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= 99:
            client.send({"t": "err", "msg": "Scene number is 0 to 99."})
            return
        if op == "recall":
            self._raw("/-action/goscene", ("i", n))
            self.desk.schedule(0.5, core=True, extra=[PREPOS])
            self.desk.schedule(2.5, core=True, extra=[PREPOS])
        elif op == "save":
            name, note = msg.get("name", ""), msg.get("note", "")
            if not isinstance(name, str) or not isinstance(note, str) or len(name) > 12 or len(note) > 100 \
                    or any(ord(c) < 32 for c in name + note):
                client.send({"t": "err", "msg": "Scene name is up to 12 characters, note up to 100."})
                return
            self._raw("/save", ("s", "scene"), ("i", n), ("s", name), ("s", note))
            self.desk.schedule(0.4, extra=_scene_slot(n))
        elif op == "delete":
            if n == 0:  # reference 5: scene 0 always exists
                client.send({"t": "err", "msg": "Scene 0 can't be deleted."})
                return
            self._raw("/delete", ("s", "scene"), ("i", n))
            self.desk.schedule(0.4, extra=_scene_slot(n))
        else:
            client.send({"t": "err", "msg": "Unknown scene action."})
            return
        client.send({"t": "scene", "op": op, "n": n, "ok": True})

    def _raw(self, address, *args):
        check_raw(address, list(args))  # raises on anything RAW_COMMANDS doesn't allow
        self.desk.send_raw(address, *args)
        self.writes_sent += 1

    def scenes(self, client):
        # listing only reads, so it works read-only and for any role
        if not self.online or self.desk is None:
            client.send({"t": "err", "msg": "Desk not answering."})
            return
        threading.Thread(target=self._scene_list, args=(client,), daemon=True).start()

    def _read_wait(self, client, addrs):
        """Ask the desk for addrs and wait (up to SCENES_WAIT_S) for fresh answers. -> True if all came."""
        t0 = time.monotonic()
        self.desk.request(addrs)
        while time.monotonic() - t0 < SCENES_WAIT_S and client.alive:
            with self.lock:
                if all(self.stamp.get(a, -1e9) >= t0 for a in addrs):
                    return True
            time.sleep(0.05)
        with self.lock:
            return all(self.stamp.get(a, -1e9) >= t0 for a in addrs)

    def _scene_list(self, client):
        addrs = [a for n in range(100) for a in _scene_slot(n)]
        complete = self._read_wait(client, addrs)
        out = []
        with self.lock:
            for n in range(100):
                name, note, has = (self.state.get(a) for a in _scene_slot(n))
                if has or name:
                    out.append({"n": n, "name": name or "", "note": note or ""})
        client.send({"t": "scenes", "list": out, "complete": complete})

    # -- libraries (channel / effect / routing presets): the list is a read, load/save/delete
    #    are engineer + --allow-write and go out only through RAW_COMMANDS
    def _desk_or_err(self, client):
        if not self.online or self.desk is None:
            client.send({"t": "err", "msg": "Desk not answering."})
            return False
        return True

    def libs(self, client, kind):
        if kind not in LIB_WIRE:
            client.send({"t": "err", "msg": "Library kind is ch, fx or rout."})
        elif self._desk_or_err(client):
            threading.Thread(target=self._lib_list, args=(client, kind), daemon=True).start()

    def _lib_list(self, client, kind):
        addrs = [a for n in range(100) for a in _lib_slot(kind, n)]
        complete = self._read_wait(client, addrs)
        out = []
        with self.lock:
            for n in range(100):
                name, has = (self.state.get(a) for a in _lib_slot(kind, n))
                if has or name:
                    out.append({"n": n, "name": name or ""})
        client.send({"t": "libs", "kind": kind, "list": out, "complete": complete})

    def lib(self, client, msg):
        op, kind, n = msg.get("op"), msg.get("kind"), msg.get("n")
        if self._scene_refused(client, "Libraries"):
            return
        if kind not in LIB_WIRE:
            client.send({"t": "err", "msg": "Library kind is ch, fx or rout."})
            return
        if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= 99:
            client.send({"t": "err", "msg": "Library slot is 0 to 99."})
            return
        wire = LIB_WIRE[kind]
        target = None
        if op in ("load", "save") and kind != "rout":
            key = "target" if op == "load" else "source"
            target = _strip_id(msg.get(key)) if kind == "ch" else _fx_index(msg.get(key))
            if target is None:
                client.send({"t": "err", "msg": "Pick a channel strip." if kind == "ch" else "Pick FX slot 1 to 8."})
                return
        if op == "load":
            args = [("s", wire), ("i", n)]
            if kind == "ch":
                scope = msg.get("scope")
                if isinstance(scope, bool) or not isinstance(scope, int) or not 1 <= scope <= 63:
                    client.send({"t": "err", "msg": "Choose what to load (scope 1 to 63)."})
                    return
                args += [("i", target), ("i", scope)]
            elif kind == "fx":
                args.append(("i", target))
            self._raw("/load", *args)
            again = self._after_load(kind, msg.get("target"))
            for delay in (0.5, 2.0):  # the load may finish after the desk's reply (reference 5.1)
                self.desk.schedule(delay, extra=again)
        elif op == "save":
            name = msg.get("name", "")
            if not isinstance(name, str) or not name or len(name) > 12 or any(ord(c) < 32 for c in name):
                client.send({"t": "err", "msg": "Preset name is 1 to 12 characters."})
                return
            args = [("s", wire), ("i", n), ("s", name)] + ([("i", target)] if target is not None else [])
            self._raw("/save", *args)
            self.desk.schedule(0.4, extra=_lib_slot(kind, n))
        elif op == "delete":
            self._raw("/delete", ("s", wire), ("i", n))
            self.desk.schedule(0.4, extra=_lib_slot(kind, n))
        else:
            client.send({"t": "err", "msg": "Unknown library action."})
            return
        client.send({"t": "lib", "op": op, "kind": kind, "n": n, "ok": True})

    def _after_load(self, kind, target):
        """What to re-read after a preset load: the core set and what pages asked for, under the target."""
        if kind == "rout":
            prefixes = ("/config/routing/", "/config/userrout/", "/outputs/")
        else:
            prefixes = (target + "/",)
        with self.lock:
            wanted = {a for c in self.clients for a in c.wants}
        return sorted(a for a in set(ADDRESSES) | wanted if a.startswith(prefixes))

    # -- USB recorder: the file list is a read; transport is engineer + --allow-write
    def usbfiles(self, client):
        if self._desk_or_err(client):
            threading.Thread(target=self._usb_list, args=(client,), daemon=True).start()

    def _usb_list(self, client):
        head = ["/-stat/usbmounted", "/-usb/path", "/-usb/dir/maxpos"]
        complete = self._read_wait(client, head)
        with self.lock:
            top = self.state.get("/-usb/dir/maxpos")
        top = top if isinstance(top, int) and 0 < top <= x32map.USB_DIR_MAX else 0
        names = ["/-usb/dir/%03d/name" % n for n in range(1, top + 1)]
        if names:
            complete = self._read_wait(client, names) and complete
        with self.lock:
            mounted, path = self.state.get("/-stat/usbmounted"), self.state.get("/-usb/path")
            out = [{"n": n, "name": self.state.get(a) or ""} for n, a in enumerate(names, 1)]
        client.send({"t": "usbfiles", "mounted": bool(mounted), "path": path or "", "list": out,
                     "complete": complete})

    def usb(self, client, msg):
        op = msg.get("op")
        if self._scene_refused(client, "USB recorder controls"):
            return
        if op in TAPE_OPS:
            tag, v = check_write(TAPE_STATE, TAPE_OPS[op], client.role, client.bus)
            self.desk.write(TAPE_STATE, tag, v)
            self.writes_sent += 1
            with self.lock:
                self.state[TAPE_STATE] = v
                self.written_at[TAPE_STATE] = self.stamp[TAPE_STATE] = time.monotonic()
            self._push_upd({TAPE_STATE: v}, skip=client)
        elif op in ("next", "prev"):
            self._raw("/-action/playtrack", ("i", 1 if op == "next" else -1))
        elif op == "select":
            n = msg.get("n")
            if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= x32map.USB_DIR_MAX:
                client.send({"t": "err", "msg": "File number is 1 to %d." % x32map.USB_DIR_MAX})
                return
            self._raw("/-action/recselect", ("i", n))
        else:
            client.send({"t": "err", "msg": "Unknown recorder action."})
            return
        self.desk.schedule(0.3, extra=TAPE_READ)
        client.send({"t": "usb", "op": op, "ok": True})

    def meters_bank(self, client, bank):
        if bank is None:
            client.meter_bank = None
        elif isinstance(bank, bool) or not isinstance(bank, int) or not 0 <= bank <= 16:
            client.send({"t": "err", "msg": "Meter bank is 0 to 16."})
        elif bank in (5, 6):  # these two need extra numbers in the request (reference section 6)
            client.send({"t": "err", "msg": "Meter banks 5 and 6 are not supported."})
        else:
            client.meter_bank, client.meter_asked = bank, time.monotonic()


PREPOS = "/-show/prepos/current"


def _scene_slot(n):
    """What the scene list reads per slot (300 reads for 100 slots, ~0.4 s on the practice desk)."""
    p = "/-show/showfile/scene/%03d/" % n
    return [p + "name", p + "notes", p + "hasdata"]


LIB_WIRE = {"ch": "libchan", "fx": "libfx", "rout": "librout"}  # page kind -> /load|/save|/delete first arg
TAPE_STATE = "/-stat/tape/state"
TAPE_OPS = {"stop": 0, "pause": 1, "play": 2, "pauserec": 3, "record": 4, "ff": 5, "rew": 6}  # p.65
TAPE_READ = [TAPE_STATE, "/-stat/tape/file", "/-stat/tape/etime", "/-stat/tape/rtime", "/-usb/title",
             "/-usb/dir/dirpos"]
# strip path -> strip id 0..71 (reference 1.1): /load|/save libchan take the id
_STRIP_IDS = {p: i for i, p in enumerate(
    ["/ch/%02d" % n for n in range(1, 33)] + ["/auxin/%02d" % n for n in range(1, 9)]
    + ["/fxrtn/%02d" % n for n in range(1, 9)] + ["/bus/%02d" % n for n in range(1, 17)]
    + ["/mtx/%02d" % n for n in range(1, 7)] + ["/main/st", "/main/m"])}


def _strip_id(path):
    return _STRIP_IDS.get(path) if isinstance(path, str) else None


def _fx_index(path):
    """"/fx/1".."/fx/8" -> 0..7 (the FX slot index /load|/save libfx take), else None."""
    m = re.fullmatch(r"/fx/([1-8])", path) if isinstance(path, str) else None
    return int(m.group(1)) - 1 if m else None


def _lib_slot(kind, n):
    """What the library list reads per preset. Wire slot n (0..99) is /-libs/<k>/n+1: the PDF numbers
    /-libs 001..100 and /load|/save|/delete 000..099 [mapping UNCONFIRMED]."""
    p = "/-libs/%s/%03d/" % (x32map.LIB_KINDS[kind], n + 1)
    return [p + "name", p + "hasdata"]


def _bus(v, default):
    try:
        v = int(v)
    except (TypeError, ValueError):
        return default
    return v if 1 <= v <= NUM_BUS else default


def _round(d):
    return {a: (round(v, 4) if isinstance(v, float) else v) for a, v in d.items()}


# ------------------------------------------------------------ desk link (one UDP socket)

class DeskLink:
    """Reads the desk, keeps the subscriptions alive, relays pushes. Writes only via write()."""

    def __init__(self, hub, ip, port=X32_PORT):
        self.hub = hub
        self.x = X32(ip, port, timeout=0.05)
        self.ip = ip
        self.running = True
        self.online = False
        self.last_rx = 0.0
        self.last_sub = -1e9
        self.last_probe = -1e9
        self.last_flush = 0.0
        self.last_meter_push = 0.0
        self.queue = []         # addresses still to read in this pass
        self.next_batch = 0.0
        self.loading = False
        self.retries = 0
        self.seen = set()
        self.pending = {}       # desk updates waiting for the next flush
        self.urgent = []        # addresses a page asked for (get): read before the rolling pass
        self.awaiting = {}      # urgent address -> [retry deadline, tries]
        self.later = []         # [due time, addresses, core?]: re-reads after a scene change
        self.next_urgent = 0.0
        self.bank_sub = {}      # extra meter bank -> when we last asked the desk for it
        self.wanted_banks = set()
        self.dlock = threading.Lock()
        self.sent = []          # (address, args) of every packet sent, for tests

    def _send(self, address, *args):
        self.sent.append((address, args))
        if len(self.sent) > 5000:
            del self.sent[:2500]
        try:
            self.x.send(address, *args)
        except OSError:
            pass

    def write(self, address, tag, value):
        self._send(address, (tag, value))

    def send_raw(self, address, *args):
        check_raw(address, list(args))  # only RAW_COMMANDS, even if a caller forgot to check
        self._send(address, *args)

    def request(self, addresses):
        """Read these values soon (from any thread); the answers come through the normal path."""
        if not self.online:
            return
        now = time.monotonic()
        with self.dlock:
            for a in addresses:
                if a not in self.awaiting:
                    self.awaiting[a] = [now + 1.0, 0]
                    self.urgent.append(a)

    def schedule(self, delay, core=False, extra=()):
        """Re-read `extra` (and the core set if core) after `delay` seconds."""
        with self.dlock:
            self.later.append([time.monotonic() + delay, list(extra), core])

    def stop(self):
        self.running = False

    def run(self):
        try:
            while self.running:
                self.step()
        finally:
            self.x.close()

    def step(self):
        now = time.monotonic()
        if not self.online:
            if now - self.last_probe > 1.0:
                self._send("/xinfo")
                self.last_probe = now
        else:
            if now - self.last_sub > SUB_RENEW_S:
                self._send("/xremote")
                self._send("/meters", ("s", "/meters/1"))
                self._send("/meters", ("s", "/meters/2"))
                self.last_sub = now
            self.wanted_banks = self.hub.meter_banks()
            for b in self.wanted_banks:  # an extra bank is asked for as long as a page wants it
                if b not in (1, 2) and now - self.bank_sub.get(b, -1e9) > SUB_RENEW_S:
                    self._send("/meters", ("s", "/meters/%d" % b))
                    self.bank_sub[b] = now
            for b in [b for b in self.bank_sub if b not in self.wanted_banks]:
                del self.bank_sub[b]
            self._serve_requests(now)
            if now >= self.next_batch:
                if not self.queue:
                    self._next_pass()
                batch, self.queue = self.queue[:16], self.queue[16:]
                for a in batch:
                    self._send(a)
                self.next_batch = now + (LOAD_BATCH_GAP_S if self.loading else REFRESH_BATCH_GAP_S)
            if now - self.last_rx > OFFLINE_AFTER_S:
                self.online = False
                self.hub.desk_status(False)
        msg = self.x._recv(time.monotonic() + 0.02)
        for _ in range(200):  # drain what's waiting, then go round again
            if msg is None:
                break
            self.last_rx = time.monotonic()
            self._on_message(*msg)
            msg = self.x._recv(time.monotonic() + 0.001)
        now = time.monotonic()
        if self.pending and now - self.last_flush >= FLUSH_S:
            self.hub.desk_values(self.pending)
            self.pending = {}
            self.last_flush = now
        if self.online and now - self.last_meter_push >= METER_SEND_S:
            self.hub.push_meters()
            self.last_meter_push = now

    def _serve_requests(self, now):
        """Page-requested reads (16 per step), retries, and re-reads scheduled after a scene change."""
        with self.dlock:
            for item in [x for x in self.later if x[0] <= now]:
                self.later.remove(item)
                if item[2] and not self.loading:
                    self.queue = list(ADDRESSES)
                    self.next_batch = 0.0
                for a in item[1]:
                    if a not in self.awaiting:
                        self.awaiting[a] = [now + 1.0, 0]
                        self.urgent.append(a)
            for a in [a for a, (due, _) in self.awaiting.items() if due <= now]:
                tries = self.awaiting[a][1]
                if tries >= 2:
                    del self.awaiting[a]
                else:
                    self.awaiting[a] = [now + 1.0, tries + 1]
                    if a not in self.urgent:
                        self.urgent.append(a)
            if now < self.next_urgent or not self.urgent:
                return
            batch, self.urgent = self.urgent[:16], self.urgent[16:]
            self.next_urgent = now + LOAD_BATCH_GAP_S
        for a in batch:
            self._send(a)

    def _next_pass(self):
        if self.loading:
            missing = [a for a in ADDRESSES if a not in self.seen]
            if missing and self.retries < 2:
                self.retries += 1
                self.queue = missing
                return
            self.loading = False
            self.hub.desk_values(self.pending)
            self.pending = {}
            self.hub.desk_status(True, loaded=True)
        self.queue = list(ADDRESSES)

    def _on_message(self, address, values):
        if address == "/xinfo":
            if not self.online and len(values) >= 4:
                self.online = True
                self.loading = True
                self.retries = 0
                self.seen = set()
                with self.dlock:
                    self.urgent, self.awaiting, self.later = [], {}, []
                self.queue = list(ADDRESSES)
                self.last_sub = -1e9
                self.next_batch = 0.0
                self.hub.desk_status(True, tuple(values[:4]), loaded=False)
            return
        if address.startswith("/meters/") and values and isinstance(values[0], bytes):
            self._on_meters(address, values[0])
            return
        if values and x32map.lookup(address):
            if address in TRACKED:
                self.seen.add(address)
            with self.dlock:
                self.awaiting.pop(address, None)
            self.pending[address] = values[0]

    def _on_meters(self, address, blob):
        try:
            bank = int(address[len("/meters/"):])
        except ValueError:
            return
        if bank in (15, 16):  # int16 blobs (reference section 6)
            dbs = meter_dbs16(blob, bank)
        else:
            lv = parse_meter_blob(blob)
            if bank == 1 and len(lv) >= NUM_CH:
                self.hub.set_meters("in", meter_dbs(lv[:NUM_CH]))
            elif bank == 2 and len(lv) >= 24:  # 0-15 Bus 1-16, 22-23 Main L/R (NOTES.md)
                self.hub.set_meters("bus", meter_dbs(lv[:NUM_BUS]))
                self.hub.set_meters("main", meter_dbs(lv[22:24]))
            dbs = meter_dbs(lv) if bank in self.wanted_banks else None
        if dbs is not None and bank in self.wanted_banks:
            self.hub.set_bank_meter(bank, dbs)


# ------------------------------------------------------------ HTTP + WebSocket server

class Handler(BaseHTTPRequestHandler):
    server_version = "webmix"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # quiet
        pass

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/ws":
            return self._websocket()
        if path in ("/", "/index.html"):
            return self._file("index.html", "text/html; charset=utf-8")
        m = STATIC_RE.fullmatch(path)
        if m and m.group(1) == m.group(3):  # css/*.css, js/*.js; nothing else, no ".." possible
            return self._file(os.path.join(m.group(1), m.group(2)), STATIC_TYPES[m.group(3)])
        self.send_error(404)

    def _file(self, name, ctype):
        try:
            with open(os.path.join(STATIC_DIR, name), "rb") as f:
                body = f.read()
        except OSError:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _websocket(self):
        key = self.headers.get("Sec-WebSocket-Key")
        if not key or "websocket" not in (self.headers.get("Upgrade") or "").lower():
            return self.send_error(400)
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", ws_accept_key(key))
        self.end_headers()
        self.wfile.flush()
        self.close_connection = True
        hub = self.server.hub
        client = Client(hub, self.wfile, self.client_address)
        hub.add(client)
        try:
            while client.alive:
                op, data = ws_read(self.rfile)
                if op == 8:  # close
                    break
                if op == 9:  # ping
                    client.send_raw(ws_frame(data, opcode=10))
                    continue
                if op != 1:
                    continue
                try:
                    msg = json.loads(data.decode("utf-8"))
                except ValueError:
                    continue
                if isinstance(msg, dict):
                    hub.handle(client, msg)
        except (EOFError, OSError, ValueError):
            pass
        finally:
            hub.remove(client)


class Bridge:
    def __init__(self, desk_ip, desk_port=X32_PORT, host="0.0.0.0", http_port=HTTP_PORT,
                 allow_write=False, pin=None):
        self.hub = Hub(allow_write, pin)
        self.desk = DeskLink(self.hub, desk_ip, desk_port)
        self.hub.desk = self.desk
        self.httpd = ThreadingHTTPServer((host, http_port), Handler)
        self.httpd.daemon_threads = True
        self.httpd.hub = self.hub
        self.http_port = self.httpd.server_address[1]
        self.threads = []

    def start(self):
        for target in (self.desk.run, self.httpd.serve_forever):
            t = threading.Thread(target=target, daemon=True)
            t.start()
            self.threads.append(t)

    def stop(self):
        self.desk.stop()
        self.httpd.shutdown()
        self.httpd.server_close()
        for c in list(self.hub.clients):
            c.close()


def local_ips():
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except socket.gaierror:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Browser mixer for the X32 (bridge + web page).")
    ap.add_argument("--ip", required=True, help="desk IP (venue: 192.168.50.94; practice desk: 127.0.0.1)")
    ap.add_argument("--port", type=int, default=X32_PORT, help=argparse.SUPPRESS)
    ap.add_argument("--http-port", type=int, default=HTTP_PORT, help="web page port (default 8032)")
    ap.add_argument("--host", default="0.0.0.0", help="address to serve on (default: all, so phones can reach it)")
    ap.add_argument("--allow-write", action="store_true", help="let pages change faders and mutes (default read-only)")
    ap.add_argument("--pin", help="engineer PIN for the full mixer (default: a random 4-digit PIN)")
    args = ap.parse_args(argv)
    pin = args.pin or "%04d" % random.SystemRandom().randrange(10000)
    try:
        bridge = Bridge(args.ip, args.port, args.host, args.http_port, args.allow_write, pin)
    except OSError as e:
        sys.exit("Can't serve on port %d (%s). Is webmix already running?" % (args.http_port, e))
    bridge.start()
    print("webmix: desk %s, %s." % (args.ip, "WRITES ON (pages can change the mix)" if args.allow_write
                                    else "READ-ONLY (start with --allow-write to change the mix)"))
    print("Engineer PIN: %s" % pin)
    for ip in local_ips() or ["<this laptop's IP>"]:
        print("Open on a phone/tablet: http://%s:%d" % (ip, bridge.http_port))
    print("On this laptop: http://127.0.0.1:%d   Ctrl+C stops." % bridge.http_port)
    sys.stdout.flush()
    last = None
    try:
        while True:
            time.sleep(0.5)
            hub = bridge.hub
            now = (hub.online, hub.loaded)
            if now != last:
                last = now
                if hub.online:
                    info = hub.desk_info
                    print("%s  desk %s (%s, firmware %s) %s" % (time.strftime("%H:%M:%S"), info[1], info[0], info[3],
                                                             "ready" if hub.loaded else "connected, reading..."))
                else:
                    print("%s  desk %s not answering (cable, Wi-Fi, desk IP?)" % (time.strftime("%H:%M:%S"), args.ip))
                sys.stdout.flush()
    except KeyboardInterrupt:
        pass
    finally:
        bridge.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
