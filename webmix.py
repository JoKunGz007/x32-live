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
from x32peek import X32, X32_PORT, parse_meter_blob  # noqa: E402

HTTP_PORT = 8032
SUB_RENEW_S = 9          # /xremote and /meters expire after 10 s
OFFLINE_AFTER_S = 3.0    # no packet from the desk for this long -> "desk not answering"
LOAD_BATCH_GAP_S = 0.02  # initial read: 16 queries every 20 ms
REFRESH_BATCH_GAP_S = 0.5  # afterwards: re-read 16 values every 0.5 s (full pass ~40 s) to heal lost UDP
WRITE_GUARD_S = 1.0      # ignore desk values for an address this long after we wrote it
FLUSH_S = 0.05           # batch desk updates to pages every 50 ms
METER_SEND_S = 0.1       # meters to pages at 10 Hz
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webmix")
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

NUM_CH, NUM_BUS, NUM_DCA = 32, 16, 8


# ------------------------------------------------------------ what we track

def state_addresses():
    """Every desk value the page shows. All are read; only some can be written."""
    a = []
    for n in range(1, NUM_CH + 1):
        p = "/ch/%02d" % n
        a += [p + "/config/name", p + "/config/color", p + "/mix/fader", p + "/mix/on"]
    for b in range(1, NUM_BUS + 1):
        p = "/bus/%02d" % b
        a += [p + "/config/name", p + "/config/color", p + "/mix/fader", p + "/mix/on"]
    for d in range(1, NUM_DCA + 1):
        p = "/dca/%d" % d
        a += [p + "/config/name", p + "/config/color", p + "/fader", p + "/on"]
    a += ["/main/st/mix/fader", "/main/st/mix/on"]
    for n in range(1, NUM_CH + 1):  # sends last: names and faders show first while loading
        for b in range(1, NUM_BUS + 1):
            p = "/ch/%02d/mix/%02d" % (n, b)
            a += [p + "/level", p + "/on"]
    return a


ADDRESSES = state_addresses()
TRACKED = set(ADDRESSES)

_CH = r"(0[1-9]|[12]\d|3[0-2])"
_BUS = r"(0[1-9]|1[0-6])"
_WRITABLE = [
    re.compile(r"^/ch/%s/mix/(fader|on)$" % _CH),
    re.compile(r"^/ch/%s/mix/%s/(level|on)$" % (_CH, _BUS)),
    re.compile(r"^/bus/%s/mix/(fader|on)$" % _BUS),
    re.compile(r"^/dca/[1-8]/(fader|on)$"),
    re.compile(r"^/main/st/mix/(fader|on)$"),
]
_SEND = re.compile(r"^/ch/%s/mix/%s/(level|on)$" % (_CH, _BUS))
_BUSMASTER = re.compile(r"^/bus/%s/mix/(fader|on)$" % _BUS)


def check_write(address, value, role, bus):
    """-> (tag, value) to send, or raises ValueError with a plain reason.

    role is "engineer" or "musician"; bus is the musician page's mix bus (1-16).
    """
    if not isinstance(address, str) or not any(r.match(address) for r in _WRITABLE):
        raise ValueError("not a value this page may change: %r" % (address,))
    if role != "engineer":
        m = _SEND.match(address) or _BUSMASTER.match(address)
        own = m and int(m.group(2) if m.re is _SEND else m.group(1)) == bus
        if not own:
            raise ValueError("this page can only change the mix for Bus %s" % bus)
    if address.endswith("/on"):
        if isinstance(value, bool) or value not in (0, 1):
            raise ValueError("on/off must be 0 or 1")
        return "i", int(value)
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0.0 <= value <= 1.0 \
            or math.isnan(value):
        raise ValueError("fader values are 0.0-1.0")
    return "f", float(value)


def meter_dbs(levels):
    return [max(-90, round(20 * math.log10(v))) if v > 1e-9 else -90 for v in levels]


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
                if self.state.get(a) != v:
                    self.state[a] = v
                    changed[a] = v
            clients = list(self.clients)
        if changed:
            frame = ws_frame(json.dumps({"t": "upd", "s": _round(changed)}, separators=(",", ":")))
            for c in clients:
                c.send_raw(frame)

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

    def push_meters(self):
        with self.lock:
            frame = ws_frame(json.dumps(dict(self.meters, t="m"), separators=(",", ":")))
            clients = list(self.clients)
        for c in clients:
            c.send_raw(frame)

    # -- page side
    def add(self, client):
        with self.lock:
            self.clients.add(client)
            snap = _round(self.state)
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
        elif t == "ping":
            client.send({"t": "pong"})

    def write(self, client, address, value):
        if not self.allow_write:
            client.send({"t": "err", "msg": "Read-only: the bridge was started without --allow-write.",
                         "a": address, "v": self.state.get(address)})
            return
        try:
            tag, v = check_write(address, value, client.role, client.bus)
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
            self.written_at[address] = time.monotonic()
            others = [c for c in self.clients if c is not client]
        frame = ws_frame(json.dumps({"t": "upd", "s": _round({address: v})}, separators=(",", ":")))
        for c in others:
            c.send_raw(frame)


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
                self.queue = list(ADDRESSES)
                self.last_sub = -1e9
                self.next_batch = 0.0
                self.hub.desk_status(True, tuple(values[:4]), loaded=False)
            return
        if address == "/meters/1" and values and isinstance(values[0], bytes):
            lv = parse_meter_blob(values[0])
            if len(lv) >= NUM_CH:
                self.hub.set_meters("in", meter_dbs(lv[:NUM_CH]))
            return
        if address == "/meters/2" and values and isinstance(values[0], bytes):
            lv = parse_meter_blob(values[0])
            if len(lv) >= 24:  # 0-15 Bus 1-16, 22-23 Main L/R (NOTES.md)
                self.hub.set_meters("bus", meter_dbs(lv[:NUM_BUS]))
                self.hub.set_meters("main", meter_dbs(lv[22:24]))
            return
        if address in TRACKED and values:
            self.seen.add(address)
            self.pending[address] = values[0]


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
