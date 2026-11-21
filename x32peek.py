#!/usr/bin/env python3
"""x32peek - read-only status for a Behringer X32 over OSC (UDP 10023).

Plain Python 3 standard library, no installs.

    python x32peek.py scan                    find desks on the network
    python x32peek.py --ip 192.168.0.64 status       one-screen summary
    python x32peek.py --ip 192.168.0.64 ch 5         one channel in detail
    python x32peek.py --ip 192.168.0.64 meters       live input levels (Ctrl+C stops)
    python x32peek.py --ip 192.168.0.64 watch        print each change as it is made (Ctrl+C stops)

Read-only by default: every command above only asks the desk questions.
The one write command, `set`, refuses to run without --allow-write and is
only to be used after the person running the show has said yes to that
one change:

    python x32peek.py --ip 192.168.0.64 --allow-write set /ch/05/mix/on i 0
"""

import argparse
import math
import socket
import struct
import sys
import time

X32_PORT = 10023


# ---------------------------------------------------------------- OSC codec

def _pad(b):
    return b + b"\0" * (4 - len(b) % 4)


def _pad_blob(b):
    return b + b"\0" * ((4 - len(b) % 4) % 4)


def osc_message(address, *args):
    """Build an OSC message. args are (typetag, value) pairs: 's', 'i', 'f', 'b'."""
    tags = ","
    data = b""
    for tag, value in args:
        tags += tag
        if tag == "s":
            data += _pad(value.encode())
        elif tag == "i":
            data += struct.pack(">i", int(value))
        elif tag == "f":
            data += struct.pack(">f", float(value))
        elif tag == "b":
            data += struct.pack(">i", len(value)) + _pad_blob(value)
        else:
            raise ValueError("unsupported OSC type " + tag)
    return _pad(address.encode()) + _pad(tags.encode()) + data


def _read_string(data, pos):
    end = data.index(b"\0", pos)
    s = data[pos:end].decode("utf-8", "replace")
    return s, (end + 4) & ~3


def osc_parse(data):
    """Parse one OSC message -> (address, [values]). Raises ValueError on junk."""
    try:
        address, pos = _read_string(data, 0)
        if pos >= len(data):
            return address, []
        tags, pos = _read_string(data, pos)
        values = []
        for tag in tags[1:]:
            if tag == "s":
                s, pos = _read_string(data, pos)
                values.append(s)
            elif tag == "i":
                values.append(struct.unpack_from(">i", data, pos)[0])
                pos += 4
            elif tag == "f":
                values.append(struct.unpack_from(">f", data, pos)[0])
                pos += 4
            elif tag == "b":
                n = struct.unpack_from(">i", data, pos)[0]
                pos += 4
                values.append(data[pos:pos + n])
                pos += (n + 3) & ~3
            else:
                raise ValueError("unsupported OSC type " + tag)
        return address, values
    except (struct.error, IndexError) as e:
        raise ValueError("bad OSC packet: %s" % e)


# ------------------------------------------------------- X32 value scaling

def fader_db(f):
    """X32 fader float 0..1 -> dB (the desk's 4-segment curve)."""
    if f is None:
        return None
    if f <= 0:
        return -math.inf
    if f >= 0.5:
        return f * 40 - 30
    if f >= 0.25:
        return f * 80 - 50
    if f >= 0.0625:
        return f * 160 - 70
    return f * 480 - 90


def fmt_db(db):
    if db is None:
        return "  ?"
    if db == -math.inf:
        return " -inf"
    return "%+5.1f" % db


def meter_db(level):
    """Meter value (linear, 1.0 = 0 dBFS) -> dBFS."""
    return 20 * math.log10(level) if level > 1e-9 else -math.inf


def source_name(i):
    """/ch/NN/config/source index -> name."""
    if i is None:
        return "?"
    if i == 0:
        return "OFF"
    if 1 <= i <= 32:
        return "In %02d" % i
    if 33 <= i <= 38:
        return "Aux %d" % (i - 32)
    if i == 39:
        return "USB L"
    if i == 40:
        return "USB R"
    if 41 <= i <= 48:
        n = i - 41
        return "FX %d%s" % (n // 2 + 1, "LR"[n % 2])
    if 49 <= i <= 64:
        return "Bus %02d" % (i - 48)
    return "src %d" % i


# ---------------------------------------------------------------- client

class X32:
    def __init__(self, ip, port=X32_PORT, timeout=1.0):
        self.addr = (ip, port)
        self.timeout = timeout
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("", 0))

    def close(self):
        self.sock.close()

    def send(self, address, *args):
        self.sock.sendto(osc_message(address, *args), self.addr)

    def _recv(self, until):
        while True:
            left = until - time.monotonic()
            if left <= 0:
                return None
            self.sock.settimeout(left)
            try:
                data, src = self.sock.recvfrom(65536)
            except socket.timeout:
                return None
            except ConnectionResetError:  # Windows: ICMP port unreachable
                continue
            try:
                return osc_parse(data)
            except ValueError:
                continue

    def query_many(self, addresses, retries=2):
        """Ask for each address (no arguments = read). Returns {address: [values]}."""
        want = list(dict.fromkeys(addresses))
        got = {}
        for _ in range(retries + 1):
            missing = [a for a in want if a not in got]
            if not missing:
                break
            # Small batches so the desk's input buffer is never flooded.
            for i in range(0, len(missing), 16):
                batch = missing[i:i + 16]
                for a in batch:
                    self.send(a)
                until = time.monotonic() + self.timeout
                pending = set(batch)
                while pending:
                    msg = self._recv(until)
                    if msg is None:
                        break
                    got[msg[0]] = msg[1]
                    pending.discard(msg[0])
        return got

    def get(self, address):
        return self.query_many([address]).get(address)

    def xinfo(self):
        """-> (ip, name, model, firmware) or None if the desk does not answer."""
        v = self.get("/xinfo")
        if not v or len(v) < 4:
            return None
        return tuple(v[:4])


def first(d, key):
    v = d.get(key)
    return v[0] if v else None


# ---------------------------------------------------------------- commands

def cmd_scan(args):
    targets = list(args.targets or [])
    if not targets:
        targets.append("255.255.255.255")
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                ip = info[4][0]
                if not ip.startswith("127."):
                    targets.append(ip.rsplit(".", 1)[0] + ".255")
        except socket.gaierror:
            pass
        if args.subnet:
            targets += ["%s.%d" % (args.subnet, n) for n in range(1, 255)]
    targets = list(dict.fromkeys(targets))
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.bind(("", 0))
    msg = osc_message("/xinfo")
    for t in targets:
        try:
            s.sendto(msg, (t, args.port))
        except OSError:
            pass
    found = {}
    until = time.monotonic() + args.wait
    while True:
        left = until - time.monotonic()
        if left <= 0:
            break
        s.settimeout(left)
        try:
            data, src = s.recvfrom(4096)
        except socket.timeout:
            break
        except ConnectionResetError:
            continue
        try:
            address, v = osc_parse(data)
        except ValueError:
            continue
        if address == "/xinfo" and len(v) >= 4:
            found[src[0]] = v
    s.close()
    if not found:
        print("No X32 answered. Check: cable plugged in, laptop Ethernet IP in the desk's")
        print("subnet (see NOTES.md), desk IP in Setup -> Network, Windows firewall allows Python.")
        print("Tried: " + ", ".join(targets[:6]) + (" ..." if len(targets) > 6 else ""))
        return 1
    for src, v in found.items():
        print("Found %s  name=%s  model=%s  firmware=%s  (desk says IP %s)" % (src, v[1], v[2], v[3], v[0]))
    return 0


def connect(args):
    if not args.ip:
        sys.exit("Need --ip (run `python x32peek.py scan` to find the desk).")
    desk = X32(args.ip, args.port, args.timeout)
    info = desk.xinfo()
    if not info:
        desk.close()
        sys.exit("No answer from %s:%d. Check cable, laptop IP and the desk IP (Setup -> Network)." % (args.ip, args.port))
    return desk, info


def cmd_status(args):
    desk, info = connect(args)
    print("X32 %s  name=%s  model=%s  firmware=%s" % (info[0], info[1], info[2], info[3]))
    q = []
    for n in range(1, 33):
        p = "/ch/%02d" % n
        q += [p + "/config/name", p + "/mix/fader", p + "/mix/on", p + "/config/source"]
    for n in range(1, 9):
        q += ["/auxin/%02d/config/name" % n, "/auxin/%02d/mix/fader" % n, "/auxin/%02d/mix/on" % n]
    for n in range(1, 17):
        p = "/bus/%02d" % n
        q += [p + "/config/name", p + "/mix/fader", p + "/mix/on"]
    for n in range(1, 9):
        q += ["/dca/%d/config/name" % n, "/dca/%d/fader" % n, "/dca/%d/on" % n]
    q += ["/main/st/mix/fader", "/main/st/mix/on", "/main/m/mix/fader", "/main/m/mix/on"]
    r = desk.query_many(q)
    desk.close()

    def line(label, name, fader, on, extra=""):
        mute = "?" if on is None else ("on  " if on else "MUTE")
        return "%-7s %-12s %s dB  %s %s" % (label, (name or "")[:12], fmt_db(fader_db(fader)), mute, extra)

    print("\nInputs")
    for n in range(1, 33):
        p = "/ch/%02d" % n
        print(line("Ch %02d" % n, first(r, p + "/config/name"), first(r, p + "/mix/fader"),
                   first(r, p + "/mix/on"), source_name(first(r, p + "/config/source"))))
    for n in range(1, 9):
        p = "/auxin/%02d" % n
        print(line("Aux %d" % n, first(r, p + "/config/name"), first(r, p + "/mix/fader"), first(r, p + "/mix/on")))
    print("\nBuses")
    for n in range(1, 17):
        p = "/bus/%02d" % n
        print(line("Bus %02d" % n, first(r, p + "/config/name"), first(r, p + "/mix/fader"), first(r, p + "/mix/on")))
    print("\nDCAs")
    for n in range(1, 9):
        p = "/dca/%d" % n
        print(line("DCA %d" % n, first(r, p + "/config/name"), first(r, p + "/fader"), first(r, p + "/on")))
    print("\nMain")
    print(line("Main LR", "", first(r, "/main/st/mix/fader"), first(r, "/main/st/mix/on")))
    print(line("Mono", "", first(r, "/main/m/mix/fader"), first(r, "/main/m/mix/on")))
    missing = [a for a in q if a not in r]
    if missing:
        print("\n(%d values did not answer, shown as ?)" % len(missing))
    return 0


def cmd_ch(args):
    n = args.n
    if not 1 <= n <= 32:
        sys.exit("Channel must be 1-32.")
    desk, info = connect(args)
    p = "/ch/%02d" % n
    q = [p + s for s in ("/config/name", "/config/source", "/preamp/trim", "/preamp/invert",
                         "/preamp/hpon", "/preamp/hpf", "/gate/on", "/dyn/on", "/eq/on",
                         "/mix/fader", "/mix/on", "/mix/pan", "/mix/st", "/mix/mono",
                         "/grp/dca", "/grp/mute")]
    q += [p + "/mix/%02d/on" % b for b in range(1, 17)]
    q += [p + "/mix/%02d/level" % b for b in range(1, 17)]
    r = desk.query_many(q)
    src = first(r, p + "/config/source")
    head = None
    if src and 1 <= src <= 32:  # local input: show its preamp
        h = "/headamp/%03d" % (src - 1)
        r.update(desk.query_many([h + "/gain", h + "/phantom"]))
        head = h
    desk.close()

    def g(s):
        return first(r, p + s)

    def onoff(v):
        return "?" if v is None else ("on" if v else "off")

    def bits(v, count):
        if v is None:
            return "?"
        on = [str(i + 1) for i in range(count) if v >> i & 1]
        return ",".join(on) or "none"

    print("Ch %02d  %s" % (n, g("/config/name") or ""))
    print("  source    %s" % source_name(src))
    if head:
        gain = first(r, head + "/gain")
        print("  gain      %s dB   phantom 48V %s" % ("?" if gain is None else "%+.1f" % (gain * 72 - 12),
                                                     onoff(first(r, head + "/phantom"))))
    trim = g("/preamp/trim")
    print("  trim      %s dB   polarity flip %s" % ("?" if trim is None else "%+.1f" % (trim * 36 - 18),
                                                   onoff(g("/preamp/invert"))))
    hpf = g("/preamp/hpf")
    print("  low cut   %s   %s Hz" % (onoff(g("/preamp/hpon")), "?" if hpf is None else "%.0f" % (20 * 20 ** hpf)))
    print("  gate %s   comp %s   eq %s" % (onoff(g("/gate/on")), onoff(g("/dyn/on")), onoff(g("/eq/on"))))
    on = g("/mix/on")
    print("  fader     %s dB   %s" % (fmt_db(fader_db(g("/mix/fader"))), "?" if on is None else ("on" if on else "MUTED")))
    pan = g("/mix/pan")
    print("  pan       %s" % ("?" if pan is None else "%+.0f" % (pan * 200 - 100)))
    print("  to main LR %s   to mono %s" % (onoff(g("/mix/st")), onoff(g("/mix/mono"))))
    print("  DCAs %s   mute groups %s" % (bits(g("/grp/dca"), 8), bits(g("/grp/mute"), 6)))
    sends = []
    for b in range(1, 17):
        lvl = first(r, p + "/mix/%02d/level" % b)
        son = first(r, p + "/mix/%02d/on" % b)
        if lvl is not None and lvl > 0 and son:
            sends.append("bus %d %s" % (b, fmt_db(fader_db(lvl)).strip()))
    print("  bus sends %s" % (", ".join(sends) or "none active"))
    return 0


METER_RENEW_S = 9  # X32 subscriptions expire after 10 s


def parse_meter_blob(blob):
    """X32 meter blob: little-endian int32 count, then count little-endian float32."""
    if len(blob) < 4:
        return []
    count = struct.unpack_from("<i", blob, 0)[0]
    count = max(0, min(count, (len(blob) - 4) // 4))
    return list(struct.unpack_from("<%df" % count, blob, 4))


def cmd_meters(args):
    desk, info = connect(args)
    names = desk.query_many(["/ch/%02d/config/name" % n for n in range(1, 33)])
    print("Live input levels from %s (dBFS peak). Ctrl+C to stop." % info[1])
    last_renew = 0
    frames = 0
    shown = time.monotonic()
    try:
        while args.count is None or frames < args.count:
            now = time.monotonic()
            if now - last_renew > METER_RENEW_S:
                desk.send("/meters", ("s", "/meters/1"))
                last_renew = now
            msg = desk._recv(now + 1.0)
            if msg is None or msg[0] != "/meters/1" or not msg[1] or not isinstance(msg[1][0], bytes):
                continue
            levels = parse_meter_blob(msg[1][0])
            if len(levels) < 32:
                continue
            if time.monotonic() - shown < args.interval and frames:
                continue
            shown = time.monotonic()
            frames += 1
            out = []
            for n in range(32):
                db = meter_db(levels[n])
                bar = 0 if db == -math.inf else max(0, min(20, int((db + 60) / 3)))
                flag = " CLIP" if db > -0.5 else (" hot" if db > -6 else "")
                name = first(names, "/ch/%02d/config/name" % (n + 1)) or ""
                out.append("Ch %02d %-10s %6s |%-20s|%s" % (n + 1, name[:10],
                           "-inf" if db == -math.inf else "%.0f" % db, "#" * bar, flag))
            print("\n".join(out))
            if args.count is None or frames < args.count:
                print("-" * 50)
    except KeyboardInterrupt:
        pass
    finally:
        desk.close()
    return 0


XREMOTE_RENEW_S = 9   # /xremote also expires after 10 s
WATCH_SETTLE_S = 0.3  # a fader move sends many updates; print the value it settles on

_STRIPS = (("ch", "Ch", 2), ("auxin", "Aux", 2), ("fxrtn", "FX ret", 2), ("bus", "Bus", 2),
           ("mtx", "Matrix", 2), ("dca", "DCA", 1))


def _onoff(v, on="on", off="off"):
    return on if v else off


def describe(address, values, names):
    """Turn one change pushed by the desk into a plain sentence, or None to hide it."""
    v = values[0] if values else None
    parts = address.strip("/").split("/")
    if parts[0].startswith("-"):  # /-stat (screen, selection), /-prefs: desk UI noise
        if address.startswith("/-show/prepos/current") or address.startswith("/-show/showfile/scene"):
            return "scene/snippet action: %s %s" % (address, values)
        return None
    if parts[0] == "headamp" and len(parts) == 3 and parts[1].isdigit():
        n = int(parts[1]) + 1
        who = "Input %02d" % n if n <= 32 else "Headamp %d" % n
        if parts[2] == "gain" and isinstance(v, float):
            return "%s gain %+.1f dB" % (who, v * 72 - 12)
        if parts[2] == "phantom":
            return "%s 48V phantom %s" % (who, _onoff(v).upper())
    if parts[0] == "main" and len(parts) >= 2:
        who, rest = ("Main LR" if parts[1] == "st" else "Mono"), parts[2:]
    else:
        who, rest = None, None
        for key, label, width in _STRIPS:
            if parts[0] == key and len(parts) >= 2 and parts[1].isdigit():
                base = "/%s/%s" % (key, parts[1])
                name = names.get(base, "")
                who = "%s %s" % (label, parts[1]) + (" (%s)" % name if name else "")
                rest = parts[2:]
                if rest == ["config", "name"] and isinstance(v, str):
                    names[base] = v
                break
    if who is None:
        return "%s = %s" % (address, values)
    tail = "/".join(rest)
    if tail in ("mix/fader", "fader") and isinstance(v, float):
        return "%s fader %s dB" % (who, fmt_db(fader_db(v)).strip())
    if tail in ("mix/on", "on"):
        return "%s %s" % (who, _onoff(v, "unmuted", "MUTED"))
    if tail == "config/name":
        return '%s renamed "%s"' % (who, v)
    if tail == "mix/pan" and isinstance(v, float):
        return "%s pan %+.0f" % (who, v * 200 - 100)
    if tail == "mix/st":
        return "%s to main LR %s" % (who, _onoff(v))
    if tail == "mix/mono":
        return "%s to mono %s" % (who, _onoff(v))
    if len(rest) == 3 and rest[0] == "mix" and rest[1].isdigit():
        if rest[2] == "level" and isinstance(v, float):
            return "%s send to Bus %s %s dB" % (who, rest[1], fmt_db(fader_db(v)).strip())
        if rest[2] == "on":
            return "%s send to Bus %s %s" % (who, rest[1], _onoff(v))
        if rest[2] == "pan" and isinstance(v, float):
            return "%s send to Bus %s pan %+.0f" % (who, rest[1], v * 200 - 100)
    if tail == "preamp/trim" and isinstance(v, float):
        return "%s trim %+.1f dB" % (who, v * 36 - 18)
    if tail == "preamp/hpon":
        return "%s low cut %s" % (who, _onoff(v))
    if tail == "preamp/hpf" and isinstance(v, float):
        return "%s low cut at %.0f Hz" % (who, 20 * 20 ** v)
    if tail == "preamp/invert":
        return "%s polarity flip %s" % (who, _onoff(v))
    for key, label in (("gate/on", "gate"), ("dyn/on", "compressor"), ("eq/on", "EQ")):
        if tail == key:
            return "%s %s %s" % (who, label, _onoff(v))
    if tail == "config/source":
        return "%s input source -> %s" % (who, source_name(v))
    return "%s %s = %s" % (who, tail, values)


def cmd_watch(args):
    desk, info = connect(args)
    q = []
    for key, label, width in _STRIPS:
        count = {"ch": 32, "auxin": 8, "fxrtn": 8, "bus": 16, "mtx": 6, "dca": 8}[key]
        q += ["/%s/%s/config/name" % (key, ("%02d" if width == 2 else "%d") % n) for n in range(1, count + 1)]
    got = desk.query_many(q)
    names = {a.rsplit("/config/name", 1)[0]: v[0] for a, v in got.items() if v and v[0]}
    print("Watching %s (firmware %s). Every change made on the desk, X32-Edit or a"
          " tablet shows here. This only listens. Ctrl+C stops." % (info[1], info[3]))
    sys.stdout.flush()
    pending = {}  # address -> (values, time last seen)
    last_renew = 0
    end = None if args.seconds is None else time.monotonic() + args.seconds
    try:
        while end is None or time.monotonic() < end:
            now = time.monotonic()
            if now - last_renew > XREMOTE_RENEW_S:
                desk.send("/xremote")
                last_renew = now
            msg = desk._recv(now + 0.1)
            now = time.monotonic()
            if msg is not None and msg[0] not in ("/xremote", "/xinfo") and not msg[0].startswith("/meters"):
                pending[msg[0]] = (msg[1], now)
            for address in [a for a, (_, t) in pending.items() if now - t >= WATCH_SETTLE_S]:
                values, _ = pending.pop(address)
                text = describe(address, values, names)
                if text or args.all:
                    print("%s  %s" % (time.strftime("%H:%M:%S"), text or "%s = %s" % (address, values)))
                    sys.stdout.flush()
    except KeyboardInterrupt:
        pass
    finally:
        desk.close()
    return 0


def parse_value(tag, text):
    if tag == "i":
        return int(text)
    if tag == "f":
        v = float(text)
        if not 0.0 <= v <= 1.0:
            sys.exit("X32 float values are 0.0-1.0 (got %s)." % text)
        return v
    if tag == "s":
        return text
    sys.exit("Type must be i, f or s.")


def cmd_set(args):
    if not args.allow_write:
        sys.exit("Refusing to change the desk: `set` needs --allow-write, and only after the\n"
                 "person running the show has said yes to this one change.")
    if not args.address.startswith("/") or args.address in ("/", "/xremote", "/meters"):
        sys.exit("Need a full X32 address such as /ch/05/mix/on.")
    value = parse_value(args.type, args.value)
    desk, info = connect(args)
    before = desk.get(args.address)
    if before is None:
        desk.close()
        sys.exit("%s did not answer a read, so it is not a value this desk has. Nothing changed." % args.address)
    print("Desk %s  %s  before: %s" % (info[1], args.address, before))
    desk.send(args.address, (args.type, value))
    time.sleep(0.1)
    after = desk.get(args.address)
    desk.close()
    print("Sent %s %s %s   now: %s" % (args.address, args.type, value, after))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read-only Behringer X32 status over OSC (UDP 10023).")
    ap.add_argument("--ip", help="desk IP (see X32 Setup -> Network)")
    ap.add_argument("--port", type=int, default=X32_PORT, help=argparse.SUPPRESS)
    ap.add_argument("--timeout", type=float, default=1.0, help="seconds to wait for answers (default 1)")
    ap.add_argument("--allow-write", action="store_true", help="needed by `set`; nothing else writes")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("scan", help="find X32 desks on the local network")
    p.add_argument("--subnet", help="also try every address in e.g. 192.168.0 (1-254)")
    p.add_argument("--targets", nargs="*", help=argparse.SUPPRESS)
    p.add_argument("--wait", type=float, default=2.0, help="seconds to listen (default 2)")
    p.set_defaults(func=cmd_scan)

    sub.add_parser("status", help="one-screen summary").set_defaults(func=cmd_status)

    p = sub.add_parser("ch", help="one channel in detail")
    p.add_argument("n", type=int)
    p.set_defaults(func=cmd_ch)

    p = sub.add_parser("meters", help="live input levels")
    p.add_argument("--interval", type=float, default=0.5, help="seconds between screens")
    p.add_argument("--count", type=int, help="stop after this many screens")
    p.set_defaults(func=cmd_meters)

    p = sub.add_parser("watch", help="print every change as it happens (listen only)")
    p.add_argument("--all", action="store_true", help="also show desk screen/selection noise")
    p.add_argument("--seconds", type=float, help="stop after this many seconds")
    p.set_defaults(func=cmd_watch)

    p = sub.add_parser("set", help="WRITE one value (needs --allow-write and a yes)")
    p.add_argument("address")
    p.add_argument("type", choices=["i", "f", "s"])
    p.add_argument("value")
    p.set_defaults(func=cmd_set)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
