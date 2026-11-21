#!/usr/bin/env python3
"""fakedesk - a practice X32 on this laptop, for X32-Edit and x32peek.

    python fakedesk.py              listen on 127.0.0.1:10023 (this laptop only)
    python fakedesk.py --demo       preload hotel-gig channel names and levels

Then in X32-Edit connect to IP 127.0.0.1, and/or run
    python x32peek.py --ip 127.0.0.1 status / watch

It is a stand-in, not a full X32: it stores every value in x32map.py (channels,
aux, FX returns, buses, matrices, main, DCAs, headamps, FX, routing, scene
names...), answers reads, applies writes, tells /xremote subscribers about every
change, keeps 100 scene slots (/save stores a snapshot and its note, /-action/goscene
restores it, /delete empties the slot; scene safes are stored but not applied on
recall) and sends made-up meter levels. Library presets (/save, /load, /delete libchan|libfx|librout,
slot N 0..99 shown at /-libs/<ch|fx|r>/N+1) store a snapshot: a channel preset loads by scope bit
(0 preamp, 1 config+delay, 2 gate, 3 dyn, 4 eq, 5 sends; /headamp is not touched), an FX preset loads
type + 64 pars (fails if the type isn't allowed on that slot), a routing preset loads the routing and
outputs values. The USB recorder runs a clock: play/record count /-stat/tape/etime up once a second,
/-action/recselect N plays file N of the demo folder, /-action/playtrack -1|1 steps through files, and
a recording becomes a new file when stopped. Link, talkback and monitor writes are just
stored (linking does not copy one strip to the other here). Anything it does not know is listed in
fakedesk.log, so gaps show up there.
"""

import argparse
import math
import os
import random
import socket
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import x32map  # noqa: E402
from x32peek import osc_message, osc_parse  # noqa: E402

SUB_LIFETIME_S = 10.0
METER_PERIOD_S = 0.1

# Float counts per meter bank, as far as known (unlisted banks get 96).
METER_SIZES = {0: 70, 1: 96, 2: 49, 3: 22, 4: 82, 5: 27, 6: 4, 7: 16, 8: 6,
               9: 32, 10: 32, 11: 5, 12: 4, 13: 48, 14: 80, 15: 50, 16: 48}


PREPOS = "/-show/prepos/current"
INT16_BANKS = (15, 16)  # sent as int16 words, like the desk (reference section 6)
LIB_ADDR = {"libchan": "ch", "libfx": "fx", "librout": "r"}  # /save|/load|/delete kind -> /-libs/<kind>/
# Strip id 0..71 (reference 1.1) -> strip path
STRIP_IDS = (["/ch/%02d" % n for n in range(1, 33)] + ["/auxin/%02d" % n for n in range(1, 9)]
             + ["/fxrtn/%02d" % n for n in range(1, 9)] + ["/bus/%02d" % n for n in range(1, 17)]
             + ["/mtx/%02d" % n for n in range(1, 7)] + ["/main/st", "/main/m"])
# Channel preset scope bit -> what part of a strip it loads (reference 5.1 /load libchan; a subset)
LIB_SCOPE = ((0, ("/preamp/",)), (1, ("/config/", "/delay/")), (2, ("/gate/",)), (3, ("/dyn/",)),
             (4, ("/eq/",)), (5, ("/mix/0", "/mix/1")))
TAPE = "/-stat/tape/"
NOT_IN_SCENES = ("/-show/", "/-libs/", "/-usb/", TAPE, "/-stat/usbmounted")  # a scene doesn't store these
DEMO_USB = ("[..]", "Walk-in.wav", "Break music.wav", "Speech intro.wav")  # /-usb/dir/001.. on the demo stick
DEMO_TRACK_S = 180  # every demo file is 3 minutes long


def default_store(ip, name):
    """Every address in x32map at its default, in /node order."""
    s = {}
    for a in x32map.all_addresses():
        spec = x32map.lookup(a)
        s[a] = [spec.tag, spec.default]
    s["/config/name"] = ["s", name]
    return s


DEMO = {  # channel: (name, fader 0..1, phantom)
    1: ("MC", 0.70, 0), 2: ("Speech 2", 0.65, 0), 3: ("Lectern", 0.60, 1),
    5: ("Vox", 0.72, 0), 6: ("Guitar", 0.62, 1), 7: ("Keys L", 0.60, 0), 8: ("Keys R", 0.60, 0),
    9: ("Kick", 0.55, 0), 10: ("Snare", 0.55, 0), 11: ("OH", 0.50, 1),
}


def apply_demo(s):
    for ch, (name, fader, phantom) in DEMO.items():
        s["/ch/%02d/config/name" % ch] = ["s", name]
        s["/ch/%02d/mix/fader" % ch] = ["f", fader]
        s["/headamp/%03d/phantom" % (ch - 1)] = ["i", phantom]
        s["/ch/%02d/preamp/hpon" % ch] = ["i", 1]
        s["/ch/%02d/preamp/hpf" % ch] = ["f", 0.5]
    s["/ch/07/mix/pan"] = ["f", 0.0]
    s["/ch/08/mix/pan"] = ["f", 1.0]
    s["/ch/04/mix/on"] = ["i", 0]
    s["/auxin/07/config/name"] = ["s", "Laptop"]
    s["/auxin/07/mix/fader"] = ["f", 0.6]
    s["/bus/01/config/name"] = ["s", "Stage mon"]
    s["/bus/01/mix/fader"] = ["f", 0.75]
    s["/ch/05/mix/01/level"] = ["f", 0.7]
    s["/dca/1/config/name"] = ["s", "Speech"]
    s["/dca/2/config/name"] = ["s", "Band"]
    for ch in (1, 2, 3):
        s["/ch/%02d/grp/dca" % ch] = ["i", 1]
    for ch in range(5, 12):
        s["/ch/%02d/grp/dca" % ch] = ["i", 2]
    s["/main/st/mix/fader"] = ["f", 0.75]
    s["/-stat/usbmounted"] = ["i", 1]
    s["/-usb/path"] = ["s", "Show"]
    s["/-usb/dir/maxpos"] = ["i", len(DEMO_USB)]
    for n, name in enumerate(DEMO_USB, 1):
        s["/-usb/dir/%03d/name" % n] = ["s", name]
    # FX rack: 1 Hall and 2 Plate fed by buses 13/14, 3 Stereo Delay (enum pars are ints), 4 Chorus, 5 GEQ
    for n, t, src in ((1, 0, 13), (2, 5, 14), (3, 10, 15), (4, 13, 16)):
        s["/fx/%d/type" % n] = ["i", t]
        s["/fx/%d/source/l" % n] = s["/fx/%d/source/r" % n] = ["i", src]
    s["/fx/3/par/02"] = ["f", 0.15]
    s["/fx/3/par/03"] = ["i", 0]
    s["/fx/3/par/04"] = ["i", 4]
    s["/fx/3/par/05"] = ["i", 2]
    s["/fx/5/type"] = ["i", 1]
    for n, name in ((1, "Hall"), (3, "Plate"), (5, "Delay"), (7, "Chorus")):
        s["/fxrtn/%02d/config/name" % n] = ["s", name]
        s["/fxrtn/%02d/mix/fader" % n] = ["f", 0.6]


def apply_demo_scenes(desk):
    """Scene 0 "Soundcheck" = the demo as loaded; scene 1 "Show" = a few faders and a mute changed."""
    desk.save_scene(0, "Soundcheck", "demo")
    base = {a: list(v) for a, v in desk.store.items() if not a.startswith("/-show/")}
    desk.store["/ch/05/mix/fader"] = ["f", 0.80]
    desk.store["/ch/09/mix/fader"] = ["f", 0.65]
    desk.store["/ch/04/mix/on"] = ["i", 1]
    desk.store["/main/st/mix/fader"] = ["f", 0.80]
    desk.save_scene(1, "Show", "demo")
    desk.store.update({a: list(v) for a, v in base.items()})
    desk.store[PREPOS] = ["i", 0]


_ONOFF = {"on", "st", "mono", "invert", "hpon", "phantom"}


def _db_text(f):
    from x32peek import fader_db
    db = fader_db(f)
    return "-oo" if db == -math.inf else "%+.1f" % db


def _node_value(leaf, tag, v):
    """One value as the X32 writes it in /node text (ON/OFF, dB, pan, Hz)."""
    if tag == "s":
        return '"%s"' % v
    if leaf in _ONOFF and tag == "i":
        return "ON" if v else "OFF"
    if tag == "f":
        if leaf in ("fader", "level", "mlevel"):
            return _db_text(v)
        if leaf == "pan":
            return "%+d" % round(v * 200 - 100)
        if leaf == "trim":
            return "%+.1f" % (v * 36 - 18)
        if leaf == "gain":
            return "%+.1f" % (v * 72 - 12)
        if leaf == "hpf":
            return "%.1f" % (20 * 20 ** v)
        return "%.4f" % v
    return "%d" % v


def _node_text(address, store):
    """Best-effort /node reply: the values directly under `address`, in X32's line style."""
    prefix = address.rstrip("/") + "/"
    vals = []
    for a, (tag, v) in store.items():
        leaf = a[len(prefix):]
        if a.startswith(prefix) and "/" not in leaf:
            vals.append(_node_value(leaf, tag, v))
    return (address + " " + " ".join(vals) + "\n") if vals else None


class FakeDesk:
    def __init__(self, host="127.0.0.1", port=10023, name="Practice X32", log_path=None, verbose=False):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((host, port))
        self.port = self.sock.getsockname()[1]
        self.ip = host
        self.name = name
        self.store = default_store(host, name)
        self.xremote = {}  # client addr -> expiry
        self.meters = {}   # (client addr, bank) -> expiry
        self.scenes = {}   # slot -> {"name", "note", "snap": {address: (tag, value)}}
        self.libs = {}     # (libchan|libfx|librout, slot) -> {"name", "snap": {suffix or address: (tag, value)}}
        self.tape_tick = None  # when the recorder clock next counts a second (None = stopped)
        self.tape_was = 0
        self.unknown = set()
        self.nodes_asked = 0
        self.log_path = log_path
        self.verbose = verbose
        self.running = True
        self.t0 = time.monotonic()

    def log(self, text):
        line = "%s  %s" % (time.strftime("%H:%M:%S"), text)
        if self.verbose:
            print(line)
            sys.stdout.flush()
        if self.log_path:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(line + "\n")

    def reply(self, src, address, *args):
        self.sock.sendto(osc_message(address, *args), src)

    def handle(self, data, src):
        try:
            address, args = osc_parse(data)
        except ValueError:
            self.log("junk packet from %s:%d (%d bytes)" % (src[0], src[1], len(data)))
            return
        now = time.monotonic()
        if address == "/xinfo":
            self.reply(src, "/xinfo", ("s", self.ip), ("s", self.name), ("s", "X32"), ("s", "4.06"))
        elif address == "/info":
            self.reply(src, "/info", ("s", "V2.07"), ("s", "osc-server"), ("s", "X32"), ("s", "4.06"))
        elif address == "/status":
            self.reply(src, "/status", ("s", "active"), ("s", self.ip), ("s", self.name))
        elif address == "/xremote":
            if src not in self.xremote:
                self.log("client %s:%d subscribed to changes (/xremote)" % src)
            self.xremote[src] = now + SUB_LIFETIME_S
        elif address in ("/meters", "/batchsubscribe", "/formatsubscribe", "/subscribe"):
            bank = next((a for a in args if isinstance(a, str) and a.startswith("/meters/")), None)
            if bank and address in ("/meters", "/batchsubscribe"):
                try:
                    n = int(bank.rsplit("/", 1)[1])
                except ValueError:
                    n = None
                # /meters replies on "/meters/N"; /batchsubscribe on the alias given first
                reply_to = bank if address == "/meters" else str(args[0])
                if (src, n, reply_to) not in self.meters:
                    self.log("client %s:%d subscribed to meters %s as %s" % (src[0], src[1], bank, reply_to))
                self.meters[(src, n, reply_to)] = now + SUB_LIFETIME_S
            else:
                self._unknown("%s %s" % (address, args))
        elif address == "/renew":
            for key in list(self.meters):
                if key[0] == src:
                    self.meters[key] = now + SUB_LIFETIME_S
        elif address == "/unsubscribe":
            for key in [k for k in self.meters if k[0] == src]:
                del self.meters[key]
        elif address == "/node":
            target = args[0] if args and isinstance(args[0], str) else ""
            path = "/" + target.strip("/")
            text = _node_text(path, self.store)
            if not text:  # X32-Edit syncs node by node and stalls on silence: always answer
                self._unknown("/node %s (answered empty)" % target)
                text = path + "\n"
            self.nodes_asked += 1
            if self.nodes_asked % 200 == 0:
                self.log("%d /node requests answered so far (last %s)" % (self.nodes_asked, path))
            self.reply(src, "node", ("s", text))
        elif address == "/save" and len(args) >= 3 and args[0] == "scene" and isinstance(args[1], int):
            n = args[1]
            if 0 <= n <= 99:
                self.save_scene(n, args[2], args[3] if len(args) > 3 else "")
                self.log("scene %d saved as %r (from %s:%d)" % (n, args[2], src[0], src[1]))
                self.reply(src, "/save", ("s", "scene"), ("i", 1))
            else:
                self.reply(src, "/save", ("s", "scene"), ("i", 0))
        elif address == "/delete" and len(args) >= 2 and args[0] == "scene" and isinstance(args[1], int):
            ok = self.delete_scene(args[1])
            self.log("scene %d %s (from %s:%d)" % (args[1], "deleted" if ok else "delete failed", src[0], src[1]))
            self.reply(src, "/delete", ("s", "scene"), ("i", 1 if ok else 0))
        elif address == "/-action/goscene" and args and isinstance(args[0], int):
            self.recall_scene(args[0], now)
        elif address in ("/save", "/load", "/delete") and len(args) >= 2 and args[0] in LIB_ADDR \
                and isinstance(args[1], int):
            ok = self.library(address[1:], args, now)
            self.log("%s %s %r %s (from %s:%d)" % (address, args[0], args[1:], "ok" if ok else "failed",
                                                  src[0], src[1]))
            self.reply(src, address, ("s", args[0]), ("i", 1 if ok else 0))
        elif address in ("/-action/recselect", "/-action/playtrack") and args and isinstance(args[0], int):
            self.usb_action(address, args[0], now)
        elif not args:  # read
            if address in self.store:
                tag, v = self.store[address]
                self.reply(src, address, (tag, v))
            else:
                self._unknown("read " + address)
        else:  # write
            tag = "i" if isinstance(args[0], int) else "f" if isinstance(args[0], float) else \
                  "s" if isinstance(args[0], str) else None
            if tag is None:
                self._unknown("write %s %r" % (address, args))
                return
            if address not in self.store:
                self._unknown("write to new address %s %r (stored)" % (address, args))
            self.store[address] = [tag, args[0]]
            self.log("change %s = %r (from %s:%d)" % (address, args[0], src[0], src[1]))
            for client, expiry in list(self.xremote.items()):
                if expiry < now:
                    del self.xremote[client]
                elif client != src:
                    self.reply(client, address, (tag, args[0]))
            if address.startswith("/fx/") and address.endswith("/type"):
                self.fx_type_changed(address[:-len("/type")], now)
            if address == TAPE + "state":
                self.tape_changed(now)

    def fx_type_changed(self, slot, now):
        """A new FX type: its enum parameters become ints, the rest floats; tell every subscriber.

        Stand-in for the desk loading the type's parameter set [real values UNCONFIRMED]."""
        tag_v = self.store.get(slot + "/type", ["i", 0])
        changed = {}
        for k in range(1, 65):
            a = "%s/par/%02d" % (slot, k)
            r = x32map.fx_par_range(a, tag_v[1])
            cur = self.store.get(a)
            if cur is None:
                continue
            if r and cur[0] != "i":
                self.store[a] = ["i", r[1]]
            elif not r and cur[0] != "f":
                self.store[a] = ["f", 0.5]
            else:
                continue
            changed[a] = tuple(self.store[a])
        for client, expiry in list(self.xremote.items()):
            if expiry >= now:
                for a, (tag, v) in changed.items():
                    self.reply(client, a, (tag, v))

    def save_scene(self, n, name, note=""):
        """Store a snapshot of every live value (not the scene list itself) in slot n."""
        snap = {a: tuple(v) for a, v in self.store.items() if not a.startswith(NOT_IN_SCENES)}
        self.scenes[n] = {"name": name, "note": note, "snap": snap}
        self.store["/-show/showfile/scene/%03d/name" % n] = ["s", name]
        self.store["/-show/showfile/scene/%03d/notes" % n] = ["s", note]
        self.store["/-show/showfile/scene/%03d/hasdata" % n] = ["i", 1]

    def delete_scene(self, n):
        """Empty slot n (1..99; scene 0 always exists). -> True if it was deleted."""
        if not 1 <= n <= 99:
            return False
        self.scenes.pop(n, None)
        p = "/-show/showfile/scene/%03d/" % n
        self.store[p + "name"] = ["s", ""]
        self.store[p + "notes"] = ["s", ""]
        self.store[p + "safes"] = ["i", 0]
        self.store[p + "hasdata"] = ["i", 0]
        return True

    def recall_scene(self, n, now=None):
        """Restore slot n; every value that changes is pushed to /xremote subscribers."""
        sc = self.scenes.get(n)
        if sc is None:
            self._unknown("goscene %d (empty slot, ignored)" % n)
            return
        now = time.monotonic() if now is None else now
        changed = {}
        for a, (tag, v) in sc["snap"].items():
            if self.store.get(a) != [tag, v]:
                self.store[a] = [tag, v]
                changed[a] = (tag, v)
        self.store[PREPOS] = ["i", n]
        changed[PREPOS] = ("i", n)
        self.log("scene %d (%s) recalled: %d values changed" % (n, sc["name"], len(changed)))
        for client, expiry in list(self.xremote.items()):
            if expiry < now:
                del self.xremote[client]
                continue
            for a, (tag, v) in changed.items():
                self.reply(client, a, (tag, v))

    def push(self, changed, now=None):
        """Store {address: (tag, value)} and tell every /xremote subscriber."""
        now = time.monotonic() if now is None else now
        for a, (tag, v) in changed.items():
            self.store[a] = [tag, v]
        for client, expiry in list(self.xremote.items()):
            if expiry < now:
                del self.xremote[client]
                continue
            for a, (tag, v) in changed.items():
                self.reply(client, a, (tag, v))

    # -- libraries
    def library(self, op, args, now=None):
        """/save, /load or /delete of a channel/effect/routing preset. -> True if it worked."""
        kind, n, rest = args[0], args[1], args[2:]
        if not 0 <= n <= 99:
            return False
        p = "/-libs/%s/%03d/" % (LIB_ADDR[kind], n + 1)
        if op == "delete":
            if self.libs.pop((kind, n), None) is None:
                return False
            self.push({p + "pos": ("i", 0), p + "name": ("s", ""), p + "hasdata": ("i", 0)}, now)
            return True
        if op == "save":
            if not rest or not isinstance(rest[0], str):
                return False
            lib = {"name": rest[0]}
            if kind == "librout":
                lib["snap"] = {a: tuple(self.store[a]) for a in x32map.all_addresses(("routing", "outputs"))}
            else:
                base = self._lib_target(kind, rest[1]) if len(rest) >= 2 and isinstance(rest[1], int) else None
                if base is None:
                    return False
                lib["snap"] = {a[len(base):]: tuple(v) for a, v in self.store.items() if a.startswith(base + "/")}
                lib["slot"] = int(base[-1]) if kind == "libfx" else None
            self.libs[(kind, n)] = lib
            self.push({p + "pos": ("i", n + 1), p + "name": ("s", rest[0]), p + "hasdata": ("i", 1)}, now)
            return True
        lib = self.libs.get((kind, n))  # load
        if lib is None:
            return False
        if kind == "librout":
            changed = {a: v for a, v in lib["snap"].items() if self.store.get(a) != list(v)}
            self.push(changed, now)
            return True
        base = self._lib_target(kind, rest[0]) if rest and isinstance(rest[0], int) else None
        if base is None:
            return False
        if kind == "libchan":
            scope = rest[1] if len(rest) > 1 and isinstance(rest[1], int) else 0
            parts = tuple(x for bit, xs in LIB_SCOPE if scope >> bit & 1 for x in xs)
            snap = {k: v for k, v in lib["snap"].items() if parts and k.startswith(parts)}
        else:  # an FX preset: its type must exist on this slot (1-4 and 5-8 number differently)
            name = x32map.fx_type_name(lib["slot"], lib["snap"]["/type"][1])
            names = x32map.FX_TYPES_1_4 if int(base[-1]) <= 4 else x32map.FX_TYPES_5_8
            if name not in names:
                return False
            snap = {k: v for k, v in lib["snap"].items() if not k.startswith("/source/")}
            snap["/type"] = ("i", names.index(name))
        changed = {base + k: v for k, v in snap.items() if base + k in self.store and self.store[base + k] != list(v)}
        self.push(changed, now)
        return True

    @staticmethod
    def _lib_target(kind, idx):
        """Strip path (libchan, strip id 0..71) or FX slot path (libfx, 0..7), or None."""
        if kind == "libchan" and 0 <= idx < len(STRIP_IDS):
            return STRIP_IDS[idx]
        if kind == "libfx" and 0 <= idx <= 7:
            return "/fx/%d" % (idx + 1)
        return None

    # -- USB recorder
    def _usb_files(self):
        top = self.store.get("/-usb/dir/maxpos", ["i", 0])[1]
        return [self.store.get("/-usb/dir/%03d/name" % n, ["s", ""])[1] for n in range(1, top + 1)]

    def usb_action(self, address, v, now):
        """/-action/recselect N: play file N. /-action/playtrack -1|1: previous / next file (folders skipped)."""
        files = self._usb_files()
        if address == "/-action/recselect":
            n = v
        else:
            cur = self.store[TAPE + "file"][1].rsplit("/", 1)[-1]
            step = 1 if v > 0 else -1
            n = (files.index(cur) + 1 if cur in files else 0) + step
            while 1 <= n <= len(files) and files[n - 1].startswith("["):
                n += step
        if v == 0 or not 1 <= n <= len(files) or files[n - 1].startswith("["):
            self._unknown("%s %d (no such file, ignored)" % (address, v))
            return
        path = self.store.get("/-usb/path", ["s", ""])[1]
        self.push({"/-usb/title": ("s", files[n - 1]), "/-usb/dir/dirpos": ("i", n),
                   TAPE + "file": ("s", "/%s/%s" % (path, files[n - 1]) if path else "/" + files[n - 1]),
                   TAPE + "etime": ("i", 0), TAPE + "rtime": ("i", DEMO_TRACK_S), TAPE + "state": ("i", 2)}, now)
        self.tape_changed(now)

    def tape_changed(self, now):
        """The transport state changed: start/stop the clock; a stopped recording becomes a file."""
        state = self.store[TAPE + "state"][1]
        was, self.tape_was = self.tape_was, state
        if state == 4 and was not in (3, 4):  # a new recording
            name = time.strftime("R_%Y%m%d-%H%M%S.wav")
            self.push({TAPE + "file": ("s", "/" + name), TAPE + "etime": ("i", 0), TAPE + "rtime": ("i", 3600)}, now)
        if state == 0:
            if was in (3, 4):
                n = len(self._usb_files()) + 1
                if n <= x32map.USB_DIR_MAX:
                    self.push({"/-usb/dir/%03d/name" % n: ("s", self.store[TAPE + "file"][1].rsplit("/", 1)[-1]),
                               "/-usb/dir/maxpos": ("i", n)}, now)
            self.push({TAPE + "etime": ("i", 0)}, now)
        self.tape_tick = now + 1.0 if state in (2, 4) else None

    def tick_tape(self, now):
        """Count the recorder clock once a second while playing or recording."""
        if self.tape_tick is None or now < self.tape_tick:
            return
        self.tape_tick += 1.0
        e = self.store[TAPE + "etime"][1] + 1
        r = max(0, self.store[TAPE + "rtime"][1] - 1)
        self.push({TAPE + "etime": ("i", e), TAPE + "rtime": ("i", r)}, now)
        if r == 0 and self.store[TAPE + "state"][1] == 2:  # end of the file
            self.push({TAPE + "state": ("i", 0)}, now)
            self.tape_changed(now)

    def _unknown(self, what):
        if what not in self.unknown:
            self.unknown.add(what)
            self.log("UNKNOWN " + what)

    def meter_levels(self, bank, count):
        t = time.monotonic() - self.t0
        out = []
        for i in range(count):
            named = False
            if bank in (0, 1) and i < 32:
                named = bool(self.store.get("/ch/%02d/config/name" % (i + 1), ["s", ""])[1])
            level = 0.0
            if named or bank not in (0, 1):
                level = (0.05 + 0.25 * abs(math.sin(t * (1.3 + i * 0.17)))) * random.uniform(0.7, 1.0)
            out.append(level)
        return out

    def send_meters(self):
        now = time.monotonic()
        for key, expiry in list(self.meters.items()):
            client, bank, reply_to = key
            if expiry < now:
                del self.meters[key]
                continue
            count = METER_SIZES.get(bank, 96)
            if bank in INT16_BANKS:  # count = words; each word is two int16
                levels = self.meter_levels(bank, count * 2)
                if bank == 15:   # RTA: dB * 256
                    vals = [max(-32768, int(20 * math.log10(max(v, 1e-6)) * 256)) for v in levels]
                else:            # gains 0..1 * 32767
                    vals = [min(32767, int(v * 32767)) for v in levels]
                blob = struct.pack("<i", count) + struct.pack("<%dh" % len(vals), *vals)
            else:
                levels = self.meter_levels(bank, count)
                blob = struct.pack("<i", count) + struct.pack("<%df" % count, *levels)
            try:
                self.reply(client, reply_to, ("b", blob))
            except OSError:
                pass

    def serve(self, seconds=None):
        end = None if seconds is None else time.monotonic() + seconds
        next_meter = time.monotonic()
        while self.running and (end is None or time.monotonic() < end):
            self.sock.settimeout(max(0.0, next_meter - time.monotonic()) or 0.001)
            try:
                data, src = self.sock.recvfrom(65536)
                self.handle(data, src)
            except socket.timeout:
                pass
            except ConnectionResetError:  # Windows: a client went away
                pass
            except OSError:
                if not self.running:
                    return
                raise
            self.tick_tape(time.monotonic())
            if time.monotonic() >= next_meter:
                self.send_meters()
                next_meter = time.monotonic() + METER_PERIOD_S

    def stop(self):
        self.running = False
        self.sock.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Practice X32 for X32-Edit and x32peek.")
    ap.add_argument("--host", default="127.0.0.1", help="address to listen on (default this laptop only)")
    ap.add_argument("--port", type=int, default=10023)
    ap.add_argument("--demo", action="store_true", help="preload example channel names and levels")
    ap.add_argument("--log", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "fakedesk.log"))
    ap.add_argument("--quiet", action="store_true", help="don't print each change")
    args = ap.parse_args(argv)
    desk = FakeDesk(args.host, args.port, log_path=args.log, verbose=not args.quiet)
    if args.demo:
        apply_demo(desk.store)
        apply_demo_scenes(desk)
    print("Practice X32 listening on %s:%d. In X32-Edit connect to %s. Log: %s. Ctrl+C stops."
          % (args.host, desk.port, args.host, args.log))
    sys.stdout.flush()
    try:
        desk.serve()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
