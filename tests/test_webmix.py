"""webmix.py against the practice desk (fakedesk.py): reads, safety, writes, live updates.

    python -m unittest discover -s tests -v
"""

import base64
import io
import json
import os
import socket
import sys
import threading
import time
import unittest
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fakedesk  # noqa: E402
import webmix  # noqa: E402
import x32peek as xp  # noqa: E402


class WSClient:
    """Minimal browser stand-in: WebSocket handshake, masked text frames, JSON."""

    def __init__(self, port):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=3)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(("GET /ws HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % key).encode())
        self.f = self.sock.makefile("rb")
        status = self.f.readline()
        assert b"101" in status, status
        headers = {}
        while True:
            line = self.f.readline().strip()
            if not line:
                break
            k, v = line.decode().split(":", 1)
            headers[k.lower()] = v.strip()
        assert headers["sec-websocket-accept"] == webmix.ws_accept_key(key)
        self.state = {}
        self.msgs = []

    def send(self, obj):
        self.sock.sendall(webmix.ws_frame(json.dumps(obj), mask=True))

    def recv(self, timeout=3):
        self.sock.settimeout(timeout)
        op, data = webmix.ws_read(self.f)
        msg = json.loads(data)
        self.msgs.append(msg)
        if msg.get("t") in ("state", "upd"):
            self.state.update(msg["s"])
        return msg

    def wait(self, pred, timeout=5):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                m = self.recv(max(0.05, end - time.monotonic()))
            except (socket.timeout, TimeoutError):
                break
            if pred(m):
                return m
        raise AssertionError("timed out; last messages: %s" % [x.get("t") for x in self.msgs[-8:]])

    def close(self):
        self.sock.close()


def recording(desk):
    """Wrap FakeDesk.handle so every write (a message with arguments) is recorded."""
    writes = []
    orig = desk.handle

    def handle(data, src):
        try:
            address, args = xp.osc_parse(data)
            if args and address not in ("/meters", "/node", "/batchsubscribe", "/subscribe",
                                        "/formatsubscribe", "/renew", "/unsubscribe"):
                writes.append((address, args))
        except ValueError:
            pass
        orig(data, src)
    desk.handle = handle
    return writes


class Base(unittest.TestCase):
    allow_write = False

    def setUp(self):
        self.desk = fakedesk.FakeDesk(port=0)
        fakedesk.apply_demo(self.desk.store)
        self.desk.store["/bus/03/config/name"] = ["s", "Ear Jedi"]
        self.writes = recording(self.desk)
        threading.Thread(target=self.desk.serve, daemon=True).start()
        self.bridge = webmix.Bridge("127.0.0.1", self.desk.port, host="127.0.0.1", http_port=0,
                                    allow_write=self.allow_write, pin="4321")
        self.bridge.start()
        self.clients = []

    def tearDown(self):
        for c in self.clients:
            c.close()
        self.bridge.stop()
        self.desk.stop()

    def page(self, **hello):
        c = WSClient(self.bridge.http_port)
        self.clients.append(c)
        c.send(dict({"t": "hello"}, **hello))
        c.wait(lambda m: m.get("t") == "hello")
        return c

    def loaded(self, c):
        if [m for m in c.msgs if m.get("t") == "desk"][-1:] and [m for m in c.msgs if m.get("t") == "desk"][-1]["loaded"]:
            return c
        c.wait(lambda m: m.get("t") == "desk" and m.get("loaded"), timeout=15)
        return c


class ReadOnly(Base):
    def test_serves_page(self):
        body = urllib.request.urlopen("http://127.0.0.1:%d/" % self.bridge.http_port, timeout=3).read()
        self.assertIn(b"webmix", body)

    def test_loads_desk_state_without_writing(self):
        c = self.loaded(self.page())
        self.assertEqual(c.state["/ch/05/config/name"], "Vox")
        self.assertAlmostEqual(c.state["/ch/05/mix/fader"], 0.72, places=3)
        self.assertEqual(c.state["/ch/04/mix/on"], 0)
        self.assertAlmostEqual(c.state["/ch/05/mix/01/level"], 0.7, places=3)
        self.assertEqual(c.state["/bus/03/config/name"], "Ear Jedi")
        self.assertEqual(c.state["/dca/2/config/name"], "Band")
        missing = [a for a in webmix.ADDRESSES if a not in self.bridge.hub.state]
        self.assertEqual(missing, [])
        self.assertEqual(self.writes, [], "the bridge must never write on startup/connect")
        sent = {a for a, args in self.bridge.desk.sent if args}
        self.assertEqual(sent, {"/meters"})

    def test_read_only_refuses_writes(self):
        c = self.loaded(self.page(pin="4321"))
        c.send({"t": "set", "a": "/ch/05/mix/on", "v": 0})
        m = c.wait(lambda m: m.get("t") == "err")
        self.assertIn("Read-only", m["msg"])
        self.assertEqual(m["v"], 1)  # page snaps back to the desk value
        time.sleep(0.2)
        self.assertEqual(self.writes, [])
        self.assertEqual(self.desk.store["/ch/05/mix/on"], ["i", 1])

    def test_desk_change_reaches_page(self):
        c = self.loaded(self.page())
        other = xp.X32("127.0.0.1", self.desk.port, 0.3)  # e.g. X32-Edit or the desk itself
        other.send("/ch/09/mix/fader", ("f", 0.25))
        other.close()
        c.wait(lambda m: m.get("t") == "upd" and m["s"].get("/ch/09/mix/fader") == 0.25)

    def test_meters(self):
        c = self.loaded(self.page())
        m = c.wait(lambda m: m.get("t") == "m" and max(m["in"]) > -60)
        self.assertEqual(len(m["in"]), 32)
        self.assertEqual(len(m["bus"]), 16)
        self.assertEqual(len(m["main"]), 2)
        self.assertGreater(m["in"][4], -60)   # Vox (named) moves on the practice desk
        self.assertEqual(m["in"][19], -90)    # Ch 20 (unnamed) silent

    def test_desk_offline_then_back(self):
        self.loaded(self.page())
        port = self.desk.port
        self.desk.stop()
        c = self.clients[0]
        c.wait(lambda m: m.get("t") == "desk" and not m["online"], timeout=8)
        self.desk = fakedesk.FakeDesk(port=port)
        threading.Thread(target=self.desk.serve, daemon=True).start()
        c.wait(lambda m: m.get("t") == "desk" and m["online"] and m["loaded"], timeout=15)


class Writes(Base):
    allow_write = True

    def test_no_write_at_startup_even_with_writes_on(self):
        self.loaded(self.page(pin="4321"))
        self.assertEqual(self.writes, [])

    def test_engineer_write_reaches_desk_and_other_pages(self):
        eng = self.loaded(self.page(pin="4321"))
        self.assertEqual(eng.msgs[0]["t"], "desk")
        self.assertEqual([m for m in eng.msgs if m["t"] == "hello"][-1]["role"], "engineer")
        watcher = self.loaded(self.page())
        eng.send({"t": "set", "a": "/ch/05/mix/on", "v": 0})
        watcher.wait(lambda m: m.get("t") == "upd" and m["s"].get("/ch/05/mix/on") == 0)
        time.sleep(0.1)
        self.assertEqual(self.desk.store["/ch/05/mix/on"], ["i", 0])
        eng.send({"t": "set", "a": "/main/st/mix/fader", "v": 0.5})
        watcher.wait(lambda m: m.get("t") == "upd" and m["s"].get("/main/st/mix/fader") == 0.5)
        self.assertEqual(self.writes, [("/ch/05/mix/on", [0]), ("/main/st/mix/fader", [0.5])])

    def test_wrong_pin_is_musician(self):
        c = self.page(pin="0000")
        self.assertTrue(any(m.get("t") == "err" and "PIN" in m["msg"] for m in c.msgs))
        self.assertEqual(c.msgs[-1]["role"], "musician")

    def test_musician_only_own_bus(self):
        c = self.loaded(self.page(bus=3, locked=True))
        for a, v in (("/ch/05/mix/fader", 0.1), ("/ch/05/mix/on", 0), ("/main/st/mix/fader", 0.1),
                     ("/dca/2/fader", 0.1), ("/ch/05/mix/04/level", 0.1), ("/bus/04/mix/fader", 0.1)):
            c.send({"t": "set", "a": a, "v": v})
            m = c.wait(lambda m: m.get("t") == "err")
            self.assertIn("Bus 3", m["msg"], a)
        c.send({"t": "bus", "b": 4})  # locked: can't switch to another musician's mix
        m = c.wait(lambda m: m.get("t") == "hello")
        self.assertEqual(m["bus"], 3)
        c.send({"t": "set", "a": "/ch/09/mix/03/level", "v": 0.6})
        c.send({"t": "set", "a": "/bus/03/mix/fader", "v": 0.7})
        time.sleep(0.3)
        self.assertEqual(self.writes, [("/ch/09/mix/03/level", [0.6000000238418579]),
                                       ("/bus/03/mix/fader", [0.699999988079071])])
        c.send({"t": "auth", "pin": "4321"})  # the engineer unlocks it
        m = c.wait(lambda m: m.get("t") == "hello")
        self.assertEqual((m["role"], m["locked"]), ("engineer", False))

    def test_lock_drops_engineer(self):
        c = self.page(pin="4321")
        c.send({"t": "lock", "b": 6})
        m = c.wait(lambda m: m.get("t") == "hello")
        self.assertEqual((m["role"], m["bus"], m["locked"]), ("musician", 6, True))


class Pieces(unittest.TestCase):
    def test_check_write(self):
        ok = webmix.check_write
        self.assertEqual(ok("/ch/01/mix/fader", 0.75, "engineer", 1), ("f", 0.75))
        self.assertEqual(ok("/ch/32/mix/16/on", 1, "engineer", 1), ("i", 1))
        self.assertEqual(ok("/dca/8/on", 0, "engineer", 1), ("i", 0))
        self.assertEqual(ok("/ch/07/mix/03/level", 1, "musician", 3), ("f", 1.0))
        self.assertEqual(ok("/bus/03/mix/on", 0, "musician", 3), ("i", 0))
        for a, v, role, bus in (
                ("/ch/33/mix/fader", 0.5, "engineer", 1),       # no such channel
                ("/ch/5/mix/fader", 0.5, "engineer", 1),        # wrong zero-padding (GOTCHAS)
                ("/dca/01/fader", 0.5, "engineer", 1),
                ("/ch/01/config/name", "x", "engineer", 1),     # names are read-only in V1
                ("/ch/01/eq/1/g", 0.5, "engineer", 1),          # EQ out of scope
                ("/ch/01/mix/fader", 1.5, "engineer", 1),
                ("/ch/01/mix/fader", float("nan"), "engineer", 1),
                ("/ch/01/mix/fader", "0.5", "engineer", 1),
                ("/ch/01/mix/on", 2, "engineer", 1),
                ("/ch/01/mix/on", True, "engineer", 1),
                ("/ch/01/mix/03/level", 0.5, "musician", 4),
                ("/ch/01/mix/fader", 0.5, "musician", 1),
                ("/xremote", 0, "engineer", 1)):
            with self.assertRaises(ValueError, msg=a):
                ok(a, v, role, bus)

    def test_ws_frames_roundtrip(self):
        for n in (0, 5, 125, 126, 300, 70000):
            payload = os.urandom(n)
            for mask in (False, True):
                op, data = webmix.ws_read(io.BytesIO(webmix.ws_frame(payload, opcode=2, mask=mask)))
                self.assertEqual((op, data), (2, payload))

    def test_ws_fragments(self):
        a = bytes([0x01, 0x83]) + b"\0\0\0\0" + b"abc"      # text, not final, masked (zero key)
        b = bytes([0x80, 0x02]) + b"de"                      # continuation, final
        self.assertEqual(webmix.ws_read(io.BytesIO(a + b)), (1, b"abcde"))

    def test_meter_dbs(self):
        self.assertEqual(webmix.meter_dbs([1.0, 0.1, 0.0]), [0, -20, -90])


if __name__ == "__main__":
    unittest.main()
