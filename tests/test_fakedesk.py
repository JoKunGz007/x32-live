"""fakedesk.py driven by x32peek: reads, a write, and the change reaching a watcher."""

import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fakedesk  # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
