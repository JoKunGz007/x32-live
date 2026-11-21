"""fakedesk.py driven by x32peek: reads, a write, and the change reaching a watcher."""

import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fakedesk  # noqa: E402
import x32map  # noqa: E402
import x32peek as xp  # noqa: E402
from test_x32peek import run_cli  # noqa: E402


class FakeDeskTests(unittest.TestCase):
    def setUp(self):
        self.desk = fakedesk.FakeDesk(port=0)
        fakedesk.apply_demo(self.desk.store)
        self.thread = threading.Thread(target=self.desk.serve, daemon=True)
        self.thread.start()
        self.base = ["--ip", "127.0.0.1", "--port", str(self.desk.port), "--timeout", "0.3"]

    def tearDown(self):
        self.desk.stop()

    def test_status_reads_demo(self):
        code, out = run_cli(*self.base, "status")
        self.assertEqual(code, 0, out)
        self.assertIn("name=Practice X32", out)
        self.assertRegex(out, r"Ch 04\s+\+?-inf dB  MUTE|Ch 04\s+-inf dB  MUTE")
        self.assertRegex(out, r"Ch 05\s+Vox\s+-1.2 dB  on")
        self.assertNotIn("did not answer", out)

    def test_write_reaches_watcher(self):
        out = {}

        def watch():
            out["w"] = run_cli(*self.base, "watch", "--seconds", "1.5")[1]

        t = threading.Thread(target=watch)
        t.start()
        time.sleep(0.6)  # watcher is subscribed
        code, set_out = run_cli(*self.base, "--allow-write", "set", "/ch/05/mix/on", "i", "0")
        self.assertEqual(code, 0, set_out)
        t.join()
        self.assertIn("Ch 05 (Vox) MUTED", out["w"])
        self.assertEqual(self.desk.store["/ch/05/mix/on"], ["i", 0])

    def test_meters(self):
        code, out = run_cli(*self.base, "meters", "--count", "1")
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"Ch 05 Vox\s+-\d+ \|#")      # named channel moves
        self.assertRegex(out, r"Ch 20\s+-inf \|")           # unnamed channel silent

    def test_unknown_logged(self):
        d = xp.X32("127.0.0.1", self.desk.port, 0.3)
        d.send("/ch/01/nonsense")
        d.get("/xinfo")
        d.close()
        self.assertIn("read /ch/01/nonsense", self.desk.unknown)


    def test_answers_every_table_address(self):
        d = xp.X32("127.0.0.1", self.desk.port, 0.3)
        sample = x32map.all_addresses()[::37] + ["/-show/showfile/scene/099/name", "/-show/prepos/current",
                                                 "/config/routing/IN/AUX", "/headamp/127/gain", "/fx/8/par/64"]
        got = d.query_many(sample)
        d.close()
        self.assertEqual([a for a in sample if a not in got], [])
        self.assertEqual(self.desk.unknown, set())

    def test_scene_save_and_recall_notifies_subscribers(self):
        d = xp.X32("127.0.0.1", self.desk.port, 0.5)
        watcher = xp.X32("127.0.0.1", self.desk.port, 0.5)
        watcher.send("/xremote")
        time.sleep(0.1)
        d.send("/save", ("s", "scene"), ("i", 9), ("s", "Test"), ("s", "a note"))
        self.assertEqual(d._recv(time.monotonic() + 1.0), ("/save", ["scene", 1]))
        self.assertEqual(d.get("/-show/showfile/scene/009/name"), ["Test"])
        self.assertEqual(d.get("/-show/showfile/scene/009/hasdata"), [1])
        d.send("/ch/05/mix/fader", ("f", 0.1))
        d.send("/-action/goscene", ("i", 9))
        got = {}
        end = time.monotonic() + 1.5
        while time.monotonic() < end and "/-show/prepos/current" not in got:
            m = watcher._recv(time.monotonic() + 0.2)
            if m:
                got[m[0]] = m[1]
        d.close()
        watcher.close()
        self.assertAlmostEqual(got["/ch/05/mix/fader"][0], 0.72, places=3)
        self.assertEqual(got["/-show/prepos/current"], [9])
        self.assertAlmostEqual(self.desk.store["/ch/05/mix/fader"][1], 0.72, places=3)
        self.assertEqual(self.desk.store["/-show/prepos/current"], ["i", 9])

    def test_recall_empty_slot_is_ignored(self):
        before = {a: list(v) for a, v in self.desk.store.items()}
        d = xp.X32("127.0.0.1", self.desk.port, 0.3)
        d.send("/-action/goscene", ("i", 55))
        d.get("/xinfo")
        d.close()
        self.assertEqual(self.desk.store, before)

    def test_demo_scenes(self):
        fakedesk.apply_demo_scenes(self.desk)
        d = xp.X32("127.0.0.1", self.desk.port, 0.3)
        self.assertEqual(d.get("/-show/showfile/scene/000/name"), ["Soundcheck"])
        self.assertEqual(d.get("/-show/showfile/scene/001/name"), ["Show"])
        self.assertEqual(d.get("/-show/showfile/scene/002/hasdata"), [0])
        d.send("/-action/goscene", ("i", 1))
        self.assertAlmostEqual(d.get("/ch/05/mix/fader")[0], 0.80, places=3)
        d.send("/-action/goscene", ("i", 0))
        self.assertAlmostEqual(d.get("/ch/05/mix/fader")[0], 0.72, places=3)
        d.close()

    def test_extra_meter_banks_have_the_right_count(self):
        import struct
        d = xp.X32("127.0.0.1", self.desk.port, 0.5)
        for bank, count in ((0, 70), (3, 22), (9, 32), (13, 48)):
            d.send("/meters", ("s", "/meters/%d" % bank))
            end = time.monotonic() + 1.5
            blob = None
            while time.monotonic() < end and blob is None:
                m = d._recv(time.monotonic() + 0.2)
                if m and m[0] == "/meters/%d" % bank:
                    blob = m[1][0]
            self.assertIsNotNone(blob, bank)
            self.assertEqual(len(xp.parse_meter_blob(blob)), count, bank)
        d.send("/meters", ("s", "/meters/15"))
        end = time.monotonic() + 1.5
        blob = None
        while time.monotonic() < end and blob is None:
            m = d._recv(time.monotonic() + 0.2)
            if m and m[0] == "/meters/15":
                blob = m[1][0]
        d.close()
        self.assertEqual(len(blob), 4 + 100 * 2)  # 50 words of int16
        self.assertEqual(len(struct.unpack_from("<100h", blob, 4)), 100)


if __name__ == "__main__":
    unittest.main()
