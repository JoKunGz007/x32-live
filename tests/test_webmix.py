"""webmix.py against the practice desk (fakedesk.py): reads, safety, writes, live updates.

    python -m unittest discover -s tests -v
"""

import base64
import http.client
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


    def test_core_set_is_all_known_and_loaded(self):
        for a in webmix.ADDRESSES:
            self.assertIsNotNone(webmix.x32map.lookup(a), a)
        self.assertLess(len(webmix.ADDRESSES), 2500)
        for a in ("/auxin/01/mix/pan", "/fxrtn/08/config/color", "/mtx/06/mix/fader", "/main/m/mix/on",
                  "/config/mute/6", "/ch/32/grp/dca", "/ch/32/grp/mute", "/ch/05/mix/16/on"):
            self.assertIn(a, webmix.TRACKED)
        c = self.loaded(self.page())
        self.assertIn("/config/mute/6", c.state)
        self.assertEqual(c.state["/ch/05/grp/dca"], 2)
        self.assertNotIn("/ch/05/eq/1/g", c.state)  # detail values only on request

    def test_get_detail_values(self):
        self.desk.store["/ch/05/eq/2/f"] = ["f", 0.3]
        self.desk.store["/ch/05/gate/mode"] = ["i", 2]
        self.desk.store["/ch/05/config/source"] = ["i", 7]
        c = self.loaded(self.page())
        want = ["/ch/05/eq/2/f", "/ch/05/gate/mode", "/ch/05/config/source", "/fx/1/par/01"]
        c.send({"t": "get", "a": want})
        c.wait(lambda m: m.get("t") == "upd" and all(a in c.state for a in want))
        self.assertAlmostEqual(c.state["/ch/05/eq/2/f"], 0.3, places=3)
        self.assertEqual(c.state["/ch/05/gate/mode"], 2)
        self.assertEqual(c.state["/ch/05/config/source"], 7)
        self.assertEqual(c.state["/fx/1/par/01"], 0.5)
        self.assertEqual(self.writes, [])

    def test_get_uses_cache_then_rereads_old_values(self):
        c = self.loaded(self.page())
        addr = "/ch/06/eq/1/g"
        c.send({"t": "get", "a": [addr]})
        c.wait(lambda m: m.get("t") == "upd" and addr in m["s"])
        before = [a for a, args in self.bridge.desk.sent if a == addr]
        c.send({"t": "get", "a": [addr]})                    # cached and fresh: answered at once, desk not asked
        c.wait(lambda m: m.get("t") == "upd" and addr in m["s"])
        time.sleep(0.3)
        self.assertEqual([a for a, args in self.bridge.desk.sent if a == addr], before)
        self.bridge.hub.stamp[addr] -= 31                    # older than 30 s: cached value now, desk asked again
        self.desk.store[addr] = ["f", 0.9]
        c.send({"t": "get", "a": [addr]})
        c.wait(lambda m: m.get("t") == "upd" and m["s"].get(addr) == 0.9)
        self.assertEqual(len([a for a, args in self.bridge.desk.sent if a == addr]), len(before) + 1)

    def test_get_limits(self):
        c = self.loaded(self.page())
        c.send({"t": "get", "a": ["/ch/05/eq/1/g", "/ch/05/nonsense"]})
        self.assertIn("Unknown", c.wait(lambda m: m.get("t") == "err")["msg"])
        c.send({"t": "get", "a": ["/ch/01/mix/fader"] * 301})
        self.assertIn("Too many", c.wait(lambda m: m.get("t") == "err")["msg"])
        c.send({"t": "get", "a": ["/ch/01/mix/fader"] * 300})  # exactly the limit is fine
        c.send({"t": "get", "a": "/ch/01/mix/fader"})           # not a list: ignored
        c.send({"t": "ping"})
        c.wait(lambda m: m.get("t") == "pong")

    def test_detail_updates_only_for_pages_that_asked(self):
        a = self.loaded(self.page())
        b = self.loaded(self.page())
        addr = "/ch/07/eq/3/g"
        a.send({"t": "get", "a": [addr]})
        a.wait(lambda m: m.get("t") == "upd" and addr in m["s"])
        other = xp.X32("127.0.0.1", self.desk.port, 0.3)
        other.send(addr, ("f", 0.8))
        other.send("/ch/10/mix/fader", ("f", 0.33))          # core value: every page
        other.close()
        a.wait(lambda m: m.get("t") == "upd" and abs(m["s"].get(addr, 0) - 0.8) < 1e-3)
        b.wait(lambda m: m.get("t") == "upd" and "/ch/10/mix/fader" in m["s"])
        self.assertNotIn(addr, b.state)

    def test_scenes_refused_read_only(self):
        c = self.loaded(self.page(pin="4321"))
        for msg in ({"t": "scene", "op": "recall", "n": 1}, {"t": "scene", "op": "save", "n": 2, "name": "x", "note": ""},
                    {"t": "scene", "op": "delete", "n": 2}):
            c.send(msg)
            self.assertIn("Read-only", c.wait(lambda m: m.get("t") == "err")["msg"])
        c.send({"t": "scenes"})  # the list is a read: allowed read-only
        self.assertIn("list", c.wait(lambda m: m.get("t") == "scenes", timeout=8))
        time.sleep(0.2)
        self.assertEqual(self.writes, [])

    def test_extra_meter_bank(self):
        c = self.loaded(self.page())
        c.send({"t": "meters", "bank": 0})
        m = c.wait(lambda m: m.get("t") == "m" and m.get("bank") == 0)
        self.assertEqual(len(m["v"]), 70)
        self.assertTrue(all(isinstance(v, int) for v in m["v"]))
        self.assertGreater(m["v"][4], -60)            # bank 0 starts with ch 1-32: Vox moves
        self.assertEqual(m["v"][19], -90)
        c.send({"t": "meters", "bank": 15})           # int16 blob: 50 words = 100 values
        m = c.wait(lambda m: m.get("t") == "m" and m.get("bank") == 15)
        self.assertEqual(len(m["v"]), 100)
        self.assertTrue(all(-90 <= v <= 0 for v in m["v"]), m["v"])
        c.send({"t": "meters", "bank": 16})
        m = c.wait(lambda m: m.get("t") == "m" and m.get("bank") == 16)
        self.assertEqual(len(m["v"]), 96)
        for bad in (17, -1, 5, 6, "3", True):
            c.send({"t": "meters", "bank": bad})
            c.wait(lambda m: m.get("t") == "err")

    def test_meter_bank_dropped_when_nobody_asks(self):
        c = self.loaded(self.page())
        other = self.loaded(self.page())
        c.send({"t": "meters", "bank": 3})
        c.wait(lambda m: m.get("t") == "m" and m.get("bank") == 3)
        self.assertEqual(self.bridge.hub.meter_banks(), {3})
        self.assertEqual([m for m in other.msgs if m.get("bank") == 3], [])  # only the page that asked
        for cl in list(self.bridge.hub.clients):
            cl.meter_asked -= 21
        self.assertEqual(self.bridge.hub.meter_banks(), set())
        time.sleep(0.3)
        self.assertEqual(self.bridge.desk.wanted_banks, set())
        self.assertNotIn(3, self.bridge.desk.bank_sub)
        c.send({"t": "meters", "bank": None})
        c.send({"t": "ping"})
        c.wait(lambda m: m.get("t") == "pong")


class ReadOnlyLibsUsb(Base):
    def test_lists_work_controls_refused(self):
        eng = self.loaded(self.page(pin="4321"))
        self.desk.library("save", ["librout", 4, "Band"])
        eng.send({"t": "libs", "kind": "rout"})
        self.assertEqual(eng.wait(lambda m: m.get("t") == "libs", timeout=8)["list"], [{"n": 4, "name": "Band"}])
        eng.send({"t": "usbfiles"})
        self.assertEqual(len(eng.wait(lambda m: m.get("t") == "usbfiles", timeout=8)["list"]), 4)
        for msg in ({"t": "lib", "op": "load", "kind": "rout", "n": 4}, {"t": "usb", "op": "play"},
                    {"t": "usb", "op": "record"}, {"t": "set", "a": "/-stat/tape/state", "v": 4}):
            eng.send(msg)
            self.assertIn("Read-only", eng.wait(lambda m: m.get("t") == "err")["msg"])
        time.sleep(0.2)
        self.assertEqual(self.writes, [])


class StaticFiles(Base):
    """Page files: index.html, css/*.css, js/*.js (ES modules); nothing else, no way out of webmix/."""

    def fetch(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.bridge.http_port, timeout=3)
        try:
            conn.request("GET", path)  # sent as written: no client-side ".." clean-up
            r = conn.getresponse()
            return r.status, r.getheader("Content-Type") or "", r.read()
        finally:
            conn.close()

    def test_good_files(self):
        status, ctype, body = self.fetch("/css/app.css")
        self.assertEqual((status, ctype.split(";")[0]), (200, "text/css"))
        status, ctype, body = self.fetch("/js/core.js")
        self.assertEqual((status, ctype.split(";")[0]), (200, "text/javascript"))
        self.assertIn(b"export function registerTab", body)
        status, ctype, _ = self.fetch("/index.html")
        self.assertEqual((status, ctype.split(";")[0]), (200, "text/html"))

    def test_every_module_served_and_page_loads_app(self):
        js_dir = os.path.join(webmix.STATIC_DIR, "js")
        names = sorted(n for n in os.listdir(js_dir) if n.endswith(".js"))
        self.assertIn("app.js", names)
        for n in names:
            status, ctype, body = self.fetch("/js/" + n)
            self.assertEqual((status, ctype.split(";")[0]), (200, "text/javascript"), n)
            with open(os.path.join(js_dir, n), "rb") as f:
                self.assertEqual(body, f.read(), n)
        _, _, page = self.fetch("/")
        self.assertIn(b'<script type="module" src="js/app.js">', page)
        self.assertIn(b'href="css/app.css"', page)
        _, _, app = self.fetch("/js/app.js")
        for n in names:  # app.js imports core and every tab module
            if n != "app.js":
                self.assertIn(('"./%s"' % n).encode(), app, n)

    def test_wrong_type_unknown_and_traversal_are_404(self):
        for path in ("/js/app.css", "/css/core.js", "/js/nothere.js", "/css/nothere.css", "/js/Core.js",
                     "/js/core.js.bak", "/js/../webmix.py", "/js/..%2fwebmix.py", "/js/%2e%2e/webmix.py",
                     "/css/../../x32map.py", "/js/sub/core.js", "/js/.js", "/webmix.py", "/x32map.py",
                     "/js/", "/css", "/img/logo.png", "/js/core.js/", "/js\\core.js"):
            status = self.fetch(path)[0]
            self.assertEqual(status, 404, path)
        status, _, _ = self.fetch("/js/core.js?v=2")  # a query string is ignored
        self.assertEqual(status, 200)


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


    def test_scene_save_change_recall(self):
        eng = self.loaded(self.page(pin="4321"))
        eng.send({"t": "scene", "op": "save", "n": 7, "name": "Sunday", "note": "after lunch"})
        eng.wait(lambda m: m.get("t") == "scene" and m.get("op") == "save")
        time.sleep(0.2)
        self.assertEqual(self.desk.scenes[7]["name"], "Sunday")
        self.assertEqual(self.desk.store["/-show/showfile/scene/007/name"], ["s", "Sunday"])
        self.assertIn(("/save", ["scene", 7, "Sunday", "after lunch"]), self.writes)
        eng.send({"t": "set", "a": "/ch/05/mix/fader", "v": 0.1})
        eng.send({"t": "set", "a": "/ch/09/config/name", "v": "Floor tom"})
        time.sleep(0.3)
        self.assertAlmostEqual(self.desk.store["/ch/05/mix/fader"][1], 0.1, places=5)
        eng.send({"t": "scene", "op": "recall", "n": 7})
        eng.wait(lambda m: m.get("t") == "scene" and m.get("op") == "recall")
        eng.wait(lambda m: m.get("t") == "upd" and abs(m["s"].get("/ch/05/mix/fader", 0) - 0.72) < 1e-3, timeout=6)
        self.assertAlmostEqual(self.desk.store["/ch/05/mix/fader"][1], 0.72, places=3)
        self.assertEqual(self.desk.store["/ch/09/config/name"], ["s", "Kick"])
        self.assertEqual(self.desk.store["/-show/prepos/current"], ["i", 7])
        self.assertIn(("/-action/goscene", [7]), self.writes)
        self.assertAlmostEqual(self.bridge.hub.state["/ch/05/mix/fader"], 0.72, places=3)

    def test_scenes_list(self):
        fakedesk.apply_demo_scenes(self.desk)
        self.desk.save_scene(12, "Encore")
        eng = self.loaded(self.page(pin="4321"))
        eng.send({"t": "scenes"})
        m = eng.wait(lambda m: m.get("t") == "scenes", timeout=8)
        self.assertEqual(m["list"], [{"n": 0, "name": "Soundcheck", "note": "demo"},
                                     {"n": 1, "name": "Show", "note": "demo"},
                                     {"n": 12, "name": "Encore", "note": ""}])
        self.assertTrue(m["complete"])
        self.assertEqual(self.writes, [])  # listing only reads

    def test_scene_ops_refused_for_non_engineer(self):
        fakedesk.apply_demo_scenes(self.desk)
        self.desk.store["/ch/05/mix/fader"] = ["f", 0.2]
        c = self.loaded(self.page(bus=3, locked=True))
        for msg in ({"t": "scene", "op": "recall", "n": 1}, {"t": "scene", "op": "save", "n": 2, "name": "x", "note": ""},
                    {"t": "scene", "op": "delete", "n": 1}):
            c.send(msg)
            self.assertIn("engineer", c.wait(lambda m: m.get("t") == "err")["msg"])
        c.send({"t": "scenes"})  # any role may read the list
        self.assertEqual(c.wait(lambda m: m.get("t") == "scenes", timeout=8)["list"][0]["name"], "Soundcheck")
        time.sleep(0.3)
        self.assertEqual(self.writes, [])
        self.assertAlmostEqual(self.desk.store["/ch/05/mix/fader"][1], 0.2)
        self.assertEqual(self.desk.store["/-show/prepos/current"], ["i", 0])

    def test_scene_bad_arguments(self):
        eng = self.loaded(self.page(pin="4321"))
        for msg in ({"t": "scene", "op": "recall", "n": 100}, {"t": "scene", "op": "recall", "n": -1},
                    {"t": "scene", "op": "recall", "n": "1"}, {"t": "scene", "op": "recall", "n": True},
                    {"t": "scene", "op": "save", "n": 1, "name": "x" * 13, "note": ""},
                    {"t": "scene", "op": "save", "n": 1, "name": 5, "note": ""},
                    {"t": "scene", "op": "delete", "n": 0},             # scene 0 always exists
                    {"t": "scene", "op": "delete", "n": 100},
                    {"t": "scene", "op": "copy", "n": 1}):
            eng.send(msg)
            eng.wait(lambda m: m.get("t") == "err")
        time.sleep(0.2)
        self.assertEqual(self.writes, [])

    def test_scene_delete(self):
        fakedesk.apply_demo_scenes(self.desk)
        self.desk.save_scene(12, "Encore", "last one")
        eng = self.loaded(self.page(pin="4321"))
        eng.send({"t": "scenes"})
        m = eng.wait(lambda m: m.get("t") == "scenes", timeout=8)
        self.assertIn({"n": 12, "name": "Encore", "note": "last one"}, m["list"])
        eng.send({"t": "scene", "op": "delete", "n": 12})
        eng.wait(lambda m: m.get("t") == "scene" and m.get("op") == "delete" and m.get("n") == 12)
        time.sleep(0.3)
        self.assertIn(("/delete", ["scene", 12]), self.writes)
        self.assertNotIn(12, self.desk.scenes)
        self.assertEqual(self.desk.store["/-show/showfile/scene/012/hasdata"], ["i", 0])
        time.sleep(0.5)  # the bridge re-reads the slot after a delete
        eng.send({"t": "scenes"})
        m = eng.wait(lambda m: m.get("t") == "scenes", timeout=8)
        self.assertEqual([x["n"] for x in m["list"]], [0, 1])

    def test_monitor_talk_link_routing_writes(self):
        eng = self.loaded(self.page(pin="4321"))
        mus = self.loaded(self.page(bus=3, locked=True))
        values = [("/config/talk/enable", 1), ("/-stat/talk/A", 1), ("/config/talk/A/destmap", 5),
                  ("/config/talk/B/level", 0.6), ("/config/solo/level", 0.4), ("/config/solo/source", 3),
                  ("/config/solo/dim", 1), ("/config/chlink/3-4", 1), ("/config/buslink/1-2", 1),
                  ("/config/linkcfg/eq", 1), ("/-show/showfile/scene/001/safes", 0x106),
                  ("/-show/showfile/show/effects", 3), ("/outputs/main/02/pos", 8), ("/config/userrout/out/10", 207)]
        for a, v in values:
            mus.send({"t": "set", "a": a, "v": v})
            self.assertIn("Bus 3", mus.wait(lambda m: m.get("t") == "err")["msg"], a)
        time.sleep(0.2)
        self.assertEqual(self.writes, [])
        for a, v in values:
            eng.send({"t": "set", "a": a, "v": v})
        time.sleep(0.5)
        for a, v in values:
            self.assertAlmostEqual(self.desk.store[a][1], v, places=5, msg=a)
        self.assertEqual(len(self.writes), len(values))
        for a, v in (("/config/solo/source", 7), ("/config/talk/A/destmap", 1 << 18), ("/config/chlink/2-3", 1),
                     ("/outputs/main/02/pos", 9), ("/-show/showfile/scene/001/notes", "x")):
            eng.send({"t": "set", "a": a, "v": v})
            eng.wait(lambda m: m.get("t") == "err")
        time.sleep(0.2)
        self.assertEqual(len(self.writes), len(values))

    def test_link_rereads_both_strips(self):
        eng = self.loaded(self.page(pin="4321"))
        eng.send({"t": "get", "a": ["/ch/02/eq/1/g"]})
        eng.wait(lambda m: m.get("t") == "upd" and "/ch/02/eq/1/g" in m["s"])
        # the desk copies ch 1 onto ch 2 when linking; it may not say so over /xremote
        self.desk.store["/ch/02/mix/fader"] = ["f", 0.33]
        self.desk.store["/ch/02/eq/1/g"] = ["f", 0.8]
        eng.send({"t": "set", "a": "/config/chlink/1-2", "v": 1})
        eng.wait(lambda m: m.get("t") == "upd" and abs(m["s"].get("/ch/02/eq/1/g", 0) - 0.8) < 1e-3, timeout=4)
        end = time.monotonic() + 3
        while time.monotonic() < end and abs(self.bridge.hub.state.get("/ch/02/mix/fader", 0) - 0.33) > 1e-3:
            time.sleep(0.05)
        self.assertAlmostEqual(self.bridge.hub.state["/ch/02/mix/fader"], 0.33, places=3)
        self.assertEqual(self.writes, [("/config/chlink/1-2", [1])])

    def test_engineer_writes_detail_values(self):
        eng = self.loaded(self.page(pin="4321"))
        eng.send({"t": "set", "a": "/ch/05/config/name", "v": "Vox 2"})
        eng.send({"t": "set", "a": "/ch/05/eq/1/g", "v": 0.6})
        eng.send({"t": "set", "a": "/headamp/004/phantom", "v": 1})
        time.sleep(0.4)
        self.assertEqual(self.desk.store["/ch/05/config/name"], ["s", "Vox 2"])
        self.assertEqual(self.desk.store["/headamp/004/phantom"], ["i", 1])
        eng.send({"t": "set", "a": "/-show/showfile/scene/001/name", "v": "hack"})
        self.assertIn("not a value", eng.wait(lambda m: m.get("t") == "err")["msg"])
        eng.send({"t": "set", "a": "/ch/05/eq/1/g", "v": 2})
        eng.wait(lambda m: m.get("t") == "err")

    def test_fx_enum_par_uses_slot_type(self):
        eng = self.loaded(self.page(pin="4321"))
        eng.send({"t": "get", "a": ["/fx/3/type", "/fx/3/par/03", "/fx/1/type"]})
        eng.wait(lambda m: m.get("t") == "upd" and m["s"].get("/fx/3/type") == 10)
        eng.send({"t": "set", "a": "/fx/3/par/03", "v": 2})      # demo FX 3 = Stereo Delay: Mode is an int
        eng.send({"t": "set", "a": "/fx/1/par/03", "v": 0.25})   # FX 1 = Hall: Size is a float
        time.sleep(0.4)
        self.assertEqual(self.desk.store["/fx/3/par/03"], ["i", 2])
        self.assertEqual(self.desk.store["/fx/1/par/03"], ["f", 0.25])
        eng.send({"t": "set", "a": "/fx/3/par/03", "v": 0.5})    # not a whole number
        self.assertIn("whole number", eng.wait(lambda m: m.get("t") == "err")["msg"])

    def test_channel_library_save_list_load_delete(self):
        eng = self.loaded(self.page(pin="4321"))
        self.desk.store["/ch/05/eq/1/g"] = ["f", 0.8]
        eng.send({"t": "lib", "op": "save", "kind": "ch", "n": 3, "name": "Vox EQ", "source": "/ch/05"})
        eng.wait(lambda m: m.get("t") == "lib" and m.get("op") == "save")
        time.sleep(0.6)
        eng.send({"t": "libs", "kind": "ch"})
        m = eng.wait(lambda m: m.get("t") == "libs", timeout=8)
        self.assertEqual((m["kind"], m["list"], m["complete"]), ("ch", [{"n": 3, "name": "Vox EQ"}], True))
        eng.send({"t": "get", "a": ["/ch/09/eq/1/g"]})
        eng.wait(lambda m: m.get("t") == "upd" and "/ch/09/eq/1/g" in m["s"])
        eng.send({"t": "lib", "op": "load", "kind": "ch", "n": 3, "target": "/ch/09", "scope": 16})
        eng.wait(lambda m: m.get("t") == "upd" and abs(m["s"].get("/ch/09/eq/1/g", 0) - 0.8) < 1e-3, timeout=4)
        self.assertEqual(self.desk.store["/ch/09/config/name"], ["s", "Kick"])
        eng.send({"t": "lib", "op": "delete", "kind": "ch", "n": 3})
        eng.wait(lambda m: m.get("t") == "lib" and m.get("op") == "delete")
        time.sleep(0.6)
        eng.send({"t": "libs", "kind": "ch"})
        self.assertEqual(eng.wait(lambda m: m.get("t") == "libs", timeout=8)["list"], [])
        self.assertEqual(self.writes, [("/save", ["libchan", 3, "Vox EQ", 4]), ("/load", ["libchan", 3, 8, 16]),
                                       ("/delete", ["libchan", 3])])

    def test_fx_and_routing_library(self):
        eng = self.loaded(self.page(pin="4321"))
        eng.send({"t": "lib", "op": "save", "kind": "fx", "n": 0, "name": "Delay", "source": "/fx/3"})
        eng.send({"t": "lib", "op": "load", "kind": "fx", "n": 0, "target": "/fx/1"})
        eng.send({"t": "lib", "op": "save", "kind": "rout", "n": 1, "name": "Band"})
        eng.wait(lambda m: m.get("t") == "lib" and m.get("kind") == "rout")
        time.sleep(0.3)
        self.assertEqual(self.desk.store["/fx/1/type"], ["i", 10])
        self.desk.store["/outputs/main/02/src"] = ["i", 7]
        eng.send({"t": "lib", "op": "load", "kind": "rout", "n": 1})
        eng.wait(lambda m: m.get("t") == "lib" and m.get("op") == "load" and m.get("kind") == "rout")
        time.sleep(0.3)
        self.assertEqual(self.desk.store["/outputs/main/02/src"], ["i", 0])
        self.assertEqual(self.writes, [("/save", ["libfx", 0, "Delay", 2]), ("/load", ["libfx", 0, 0]),
                                       ("/save", ["librout", 1, "Band"]), ("/load", ["librout", 1])])

    def test_library_refused_and_bad_arguments(self):
        mus = self.loaded(self.page(bus=3, locked=True))
        for msg in ({"t": "lib", "op": "load", "kind": "rout", "n": 1},
                    {"t": "lib", "op": "save", "kind": "fx", "n": 1, "name": "x", "source": "/fx/1"},
                    {"t": "lib", "op": "delete", "kind": "ch", "n": 1}):
            mus.send(msg)
            self.assertIn("engineer", mus.wait(lambda m: m.get("t") == "err")["msg"])
        mus.send({"t": "libs", "kind": "fx"})  # any role may read the list
        mus.wait(lambda m: m.get("t") == "libs", timeout=8)
        eng = self.loaded(self.page(pin="4321"))
        for msg in ({"t": "lib", "op": "load", "kind": "mon", "n": 1},
                    {"t": "lib", "op": "load", "kind": "rout", "n": 100},
                    {"t": "lib", "op": "load", "kind": "rout", "n": "1"},
                    {"t": "lib", "op": "load", "kind": "ch", "n": 1, "target": "/ch/05"},           # no scope
                    {"t": "lib", "op": "load", "kind": "ch", "n": 1, "target": "/ch/05", "scope": 64},
                    {"t": "lib", "op": "load", "kind": "ch", "n": 1, "target": "/ch/05", "scope": 0},
                    {"t": "lib", "op": "load", "kind": "ch", "n": 1, "target": "/ch/33", "scope": 1},
                    {"t": "lib", "op": "load", "kind": "ch", "n": 1, "target": 4, "scope": 1},
                    {"t": "lib", "op": "load", "kind": "fx", "n": 1, "target": "/fx/9"},
                    {"t": "lib", "op": "save", "kind": "fx", "n": 1, "name": "x"},                  # no source
                    {"t": "lib", "op": "save", "kind": "rout", "n": 1, "name": "x" * 13},
                    {"t": "lib", "op": "save", "kind": "rout", "n": 1, "name": ""},
                    {"t": "lib", "op": "copy", "kind": "rout", "n": 1},
                    {"t": "libs", "kind": "scene"}):
            eng.send(msg)
            eng.wait(lambda m: m.get("t") == "err")
        time.sleep(0.2)
        self.assertEqual(self.writes, [])

    def test_usb_list_and_transport(self):
        eng = self.loaded(self.page(pin="4321"))
        eng.send({"t": "usbfiles"})
        m = eng.wait(lambda m: m.get("t") == "usbfiles", timeout=8)
        self.assertEqual((m["mounted"], m["path"], m["complete"]), (True, "Show", True))
        self.assertEqual([x["name"] for x in m["list"]], list(fakedesk.DEMO_USB))
        eng.send({"t": "get", "a": webmix.TAPE_READ})
        eng.send({"t": "usb", "op": "select", "n": 2})
        eng.wait(lambda m: m.get("t") == "upd" and m["s"].get("/-stat/tape/file") == "/Show/Walk-in.wav", timeout=4)
        eng.wait(lambda m: m.get("t") == "upd" and (m["s"].get("/-stat/tape/etime") or 0) >= 1, timeout=4)
        eng.send({"t": "usb", "op": "next"})
        eng.wait(lambda m: m.get("t") == "upd" and m["s"].get("/-usb/title") == "Break music.wav", timeout=4)
        eng.send({"t": "usb", "op": "stop"})
        eng.send({"t": "usb", "op": "record"})
        eng.wait(lambda m: m.get("t") == "upd" and str(m["s"].get("/-stat/tape/file", "")).startswith("/R_"),
                 timeout=4)
        eng.send({"t": "usb", "op": "stop"})
        eng.wait(lambda m: m.get("t") == "usb" and m.get("op") == "stop" and len(eng.msgs) > 0)
        time.sleep(0.3)
        self.assertEqual(self.desk.store["/-usb/dir/maxpos"], ["i", 5])
        self.assertEqual(self.writes, [("/-action/recselect", [2]), ("/-action/playtrack", [1]),
                                       ("/-stat/tape/state", [0]), ("/-stat/tape/state", [4]),
                                       ("/-stat/tape/state", [0])])
        mus = self.loaded(self.page(bus=3, locked=True))
        for msg in ({"t": "usb", "op": "record"}, {"t": "usb", "op": "play"}, {"t": "usb", "op": "next"},
                    {"t": "set", "a": "/-stat/tape/state", "v": 4}):
            mus.send(msg)
            mus.wait(lambda m: m.get("t") == "err")
        for msg in ({"t": "usb", "op": "eject"}, {"t": "usb", "op": "select", "n": 0},
                    {"t": "usb", "op": "select", "n": "2"}, {"t": "usb", "op": "select", "n": 1000}):
            eng.send(msg)
            eng.wait(lambda m: m.get("t") == "err")
        time.sleep(0.2)
        self.assertEqual(len(self.writes), 5)

    def test_fx_type_change_reshapes_pars(self):
        eng = self.loaded(self.page(pin="4321"))
        want = ["/fx/1/type"] + ["/fx/1/par/%02d" % k for k in (3, 4, 5)]
        eng.send({"t": "get", "a": want})
        eng.wait(lambda m: m.get("t") == "upd" and m["s"].get("/fx/1/type") == 0)
        eng.send({"t": "set", "a": "/fx/1/type", "v": 10})        # Hall -> Stereo Delay
        eng.wait(lambda m: m.get("t") == "upd" and m["s"].get("/fx/1/par/04") == 0)
        self.assertEqual(self.desk.store["/fx/1/par/04"], ["i", 0])
        eng.send({"t": "set", "a": "/fx/1/par/04", "v": 6})
        time.sleep(0.3)
        self.assertEqual(self.desk.store["/fx/1/par/04"], ["i", 6])


class Pieces(unittest.TestCase):
    def test_check_write(self):
        ok = webmix.check_write
        self.assertEqual(ok("/ch/01/mix/fader", 0.75, "engineer", 1), ("f", 0.75))
        self.assertEqual(ok("/ch/32/mix/16/on", 1, "engineer", 1), ("i", 1))
        self.assertEqual(ok("/dca/8/on", 0, "engineer", 1), ("i", 0))
        self.assertEqual(ok("/ch/01/config/name", "Kick", "engineer", 1), ("s", "Kick"))
        self.assertEqual(ok("/ch/01/eq/4/g", 0.5, "engineer", 1), ("f", 0.5))
        self.assertEqual(ok("/headamp/127/phantom", 1, "engineer", 1), ("i", 1))
        self.assertEqual(ok("/ch/07/mix/03/level", 1, "musician", 3), ("f", 1.0))
        self.assertEqual(ok("/bus/03/mix/on", 0, "musician", 3), ("i", 0))
        self.assertEqual(ok("/fx/2/par/04", 3, "engineer", 1, fx_type=10), ("i", 3))
        self.assertEqual(ok("/fx/2/par/04", 0.3, "engineer", 1), ("f", 0.3))
        with self.assertRaises(ValueError):
            ok("/fx/2/par/04", 0.3, "engineer", 1, fx_type=10)
        with self.assertRaises(ValueError):
            ok("/fx/2/par/04", 3, "musician", 1, fx_type=10)
        for a, v, role, bus in (
                ("/ch/33/mix/fader", 0.5, "engineer", 1),       # no such channel
                ("/ch/5/mix/fader", 0.5, "engineer", 1),        # wrong zero-padding (GOTCHAS)
                ("/dca/01/fader", 0.5, "engineer", 1),
                ("/ch/01/config/name", "x" * 13, "engineer", 1),  # name too long
                ("/ch/01/eq/5/g", 0.5, "engineer", 1),          # ch has 4 EQ bands
                ("/-show/showfile/scene/001/name", "x", "engineer", 1),  # read-only value
                ("/-action/goscene", 1, "engineer", 1),         # actions are not values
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

    def test_new_values_engineer_only(self):
        ok = webmix.check_write
        for a, v in (("/config/talk/enable", 1), ("/config/chlink/1-2", 1), ("/config/solo/level", 0.5),
                     ("/-stat/talk/B", 1), ("/-show/showfile/scene/003/safes", 2), ("/outputs/aux/01/pos", 3),
                     ("/config/userrout/in/05", 3)):
            self.assertEqual(ok(a, v, "engineer", 1)[1], v)
            with self.assertRaises(ValueError, msg=a):
                ok(a, v, "musician", 1)

    def test_check_raw(self):
        raw = webmix.check_raw
        raw("/-action/goscene", [("i", 5)])
        raw("/save", [("s", "scene"), ("i", 99), ("s", "Name"), ("s", "note")])
        raw("/delete", [("s", "scene"), ("i", 1)])
        for a, args in (("/-action/initall", [("i", 1)]),              # never: wipes the desk
                        ("/-action/setip", [("i", 1)]),
                        ("/copy", [("s", "scene"), ("i", 1), ("i", 2)]),  # not in the allowlist
                        ("/load", [("s", "scene"), ("i", 1)]),
                        ("/delete", [("s", "libmon"), ("i", 1)]),
                        ("/delete", [("s", "scene"), ("i", 100)]),
                        ("/delete", [("s", "scene"), ("i", True)]),
                        ("/delete", [("s", "scene")]),
                        ("/save", [("s", "scene"), ("i", 1), ("s", "a\nb"), ("s", "")]),
                        ("/-action/goscene", [("f", 1.0)]),
                        ("/ch/01/mix/fader", [("f", 0.5)])):
            with self.assertRaises(ValueError, msg=(a, args)):
                raw(a, args)
        bridge_desk = webmix.DeskLink(None, "127.0.0.1", 9)  # the desk link refuses too
        try:
            with self.assertRaises(ValueError):
                bridge_desk.send_raw("/-action/initall", ("i", 1))
            self.assertEqual(bridge_desk.sent, [])
        finally:
            bridge_desk.x.close()

    def test_check_raw_libraries_and_usb(self):
        raw = webmix.check_raw
        for a, args in (("/load", [("s", "libchan"), ("i", 0), ("i", 71), ("i", 63)]),
                        ("/load", [("s", "libfx"), ("i", 99), ("i", 7)]),
                        ("/load", [("s", "librout"), ("i", 5)]),
                        ("/save", [("s", "libchan"), ("i", 1), ("s", "Vox"), ("i", 0)]),
                        ("/save", [("s", "libfx"), ("i", 1), ("s", "Hall"), ("i", 3)]),
                        ("/save", [("s", "librout"), ("i", 1), ("s", "Band")]),
                        ("/delete", [("s", "libfx"), ("i", 99)]),
                        ("/-action/playtrack", [("i", -1)]), ("/-action/playtrack", [("i", 1)]),
                        ("/-action/recselect", [("i", 1)]), ("/-action/recselect", [("i", 999)])):
            raw(a, args)
        for a, args in (("/load", [("s", "libchan"), ("i", 0), ("i", 72), ("i", 63)]),   # no strip 72
                        ("/load", [("s", "libchan"), ("i", 0), ("i", 0), ("i", 64)]),    # scope is 6 bits
                        ("/load", [("s", "libchan"), ("i", 0), ("i", 0)]),               # scope missing
                        ("/load", [("s", "libfx"), ("i", 0), ("i", 8)]),
                        ("/load", [("s", "libfx"), ("i", 100), ("i", 0)]),
                        ("/load", [("s", "librout"), ("i", 1), ("i", 1)]),
                        ("/load", [("s", "libmon"), ("i", 1)]),
                        ("/load", [("s", "snippet"), ("i", 1)]),
                        ("/save", [("s", "libfx"), ("i", 1), ("s", "Hall")]),             # slot missing
                        ("/save", [("s", "librout"), ("i", 1), ("s", "a\x07")]),
                        ("/save", [("s", "snippet"), ("i", 1), ("s", "x")]),
                        ("/-action/playtrack", [("i", 0)]), ("/-action/playtrack", [("i", 2)]),
                        ("/-action/recselect", [("i", 0)]), ("/-action/recselect", [("i", 1000)]),
                        ("/-action/recselect", [("s", "x")]),
                        ("/-action/formatcard", [("i", 1)]), ("/-action/initlib", [("i", 1)]),
                        ("/rename", [("s", "libchan"), ("i", 1), ("s", "x")])):
            with self.assertRaises(ValueError, msg=(a, args)):
                raw(a, args)

    def test_usb_values(self):
        ok = webmix.check_write
        self.assertEqual(ok("/-stat/tape/state", 4, "engineer", 1), ("i", 4))
        self.assertEqual(ok("/config/tape/gainL", 0.5, "engineer", 1), ("f", 0.5))
        for a, v, role in (("/-stat/tape/state", 4, "musician"), ("/-stat/tape/state", 7, "engineer"),
                           ("/-stat/tape/etime", 0, "engineer"), ("/-usb/dir/001/name", "x", "engineer"),
                           ("/-libs/ch/001/name", "x", "engineer"), ("/-libs/fx/100/hasdata", 1, "engineer")):
            with self.assertRaises(ValueError, msg=a):
                ok(a, v, role, 1)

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
