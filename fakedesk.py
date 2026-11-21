#!/usr/bin/env python3
"""fakedesk - a practice X32 on this laptop, for X32-Edit and x32peek.

    python fakedesk.py              listen on 127.0.0.1:10023 (this laptop only)
    python fakedesk.py --demo       preload hotel-gig channel names and levels

Then in X32-Edit connect to IP 127.0.0.1, and/or run
    python x32peek.py --ip 127.0.0.1 status / watch

It is a stand-in, not a full X32: it stores every value in x32map.py (channels,
aux, FX returns, buses, matrices, main, DCAs, headamps, FX, routing, scene
names...), answers reads, applies writes, tells /xremote subscribers about every
change, keeps 100 scene slots (/save stores a snapshot, /-action/goscene restores
it) and sends made-up meter levels. Anything it does not know is listed in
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
        elif address == "/-action/goscene" and args and isinstance(args[0], int):
            self.recall_scene(args[0], now)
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
        snap = {a: tuple(v) for a, v in self.store.items() if not a.startswith("/-show/")}
        self.scenes[n] = {"name": name, "note": note, "snap": snap}
        self.store["/-show/showfile/scene/%03d/name" % n] = ["s", name]
        self.store["/-show/showfile/scene/%03d/hasdata" % n] = ["i", 1]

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
