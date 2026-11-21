"""Offline tests for x32peek.py against a fake X32 OSC responder on 127.0.0.1.

    python -m unittest discover -s tests -v
"""

import contextlib
import io
import os
import socket
import struct
import sys
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import x32peek as xp  # noqa: E402


class FakeX32(threading.Thread):
    """Answers reads like an X32 and records every message it receives."""

    def __init__(self):
        super().__init__(daemon=True)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.received = []
        self.values = {"/xinfo": [("s", "127.0.0.1"), ("s", "FakeDesk"), ("s", "X32"), ("s", "4.06")]}
        for n in range(1, 33):
            p = "/ch/%02d" % n
            self.values[p + "/config/name"] = [("s", "Vox %d" % n if n <= 4 else "")]
            self.values[p + "/mix/fader"] = [("f", 0.75)]           # 0 dB
            self.values[p + "/mix/on"] = [("i", 0 if n == 3 else 1)]  # ch 3 muted
            self.values[p + "/config/source"] = [("i", n)]
        self.values["/ch/01/mix/fader"] = [("f", 0.0)]              # -inf
        self.values["/ch/01/preamp/hpon"] = [("i", 1)]
        self.values["/ch/01/preamp/hpf"] = [("f", 0.5)]             # ~89 Hz
        self.values["/ch/01/mix/03/level"] = [("f", 0.75)]
        self.values["/ch/01/mix/03/on"] = [("i", 1)]
        self.values["/ch/01/grp/dca"] = [("i", 0b101)]
        self.values["/headamp/000/gain"] = [("f", 0.5)]             # +24 dB
        self.values["/headamp/000/phantom"] = [("i", 1)]
        self.values["/main/st/mix/fader"] = [("f", 0.75)]
        self.values["/main/st/mix/on"] = [("i", 1)]
        self.drop_once = {"/ch/07/mix/fader"}                       # exercise the retry path
        self.pushes = [("/ch/01/mix/fader", [("f", f)]) for f in (0.1, 0.3, 0.5, 0.75)]  # one fader move
        self.pushes += [
            ("/ch/03/mix/on", [("i", 0)]),
            ("/-stat/selidx", [("i", 4)]),                   # screen noise, hidden
            ("/headamp/001/phantom", [("i", 1)]),
            ("/ch/02/mix/05/level", [("f", 0.5)]),
            ("/ch/09/config/name", [("s", "Guitar")]),
            ("/ch/09/mix/on", [("i", 0)]),
            ("/dca/2/fader", [("f", 0.25)]),
        ]
        self.running = True

    def run(self):
        while self.running:
            try:
                data, src = self.sock.recvfrom(65536)
            except OSError:
                return
            addr, args = xp.osc_parse(data)
            self.received.append((addr, args))
            if addr == "/xremote":
                pushes, self.pushes = self.pushes, []
                for a, vals in pushes:  # changes "made in X32-Edit", sent to subscribers
                    self.sock.sendto(xp.osc_message(a, *vals), src)
            elif addr == "/meters":
                levels = [0.0] * 70
                levels[0] = 1.0      # ch 1 at 0 dBFS -> CLIP
                levels[1] = 0.1      # ch 2 at -20 dBFS
                blob = struct.pack("<i", len(levels)) + struct.pack("<%df" % len(levels), *levels)
                for _ in range(3):
                    self.sock.sendto(xp.osc_message("/meters/1", ("b", blob)), src)
            elif args:  # a write
                tag = "i" if isinstance(args[0], int) else "f" if isinstance(args[0], float) else "s"
                self.values[addr] = [(tag, args[0])]
            elif addr in self.drop_once:
                self.drop_once.discard(addr)
            elif addr in self.values:
                self.sock.sendto(xp.osc_message(addr, *self.values[addr]), src)
            # unknown addresses get no answer, like the real desk

    def writes(self):
        return [(a, v) for a, v in self.received if v and a != "/meters"]

    def stop(self):
        self.running = False
        self.sock.close()


def run_cli(*argv):
    out = io.StringIO()
    code = None
    with contextlib.redirect_stdout(out):
        try:
            code = xp.main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue()


class CodecTests(unittest.TestCase):
    def test_roundtrip(self):
        m = xp.osc_message("/ch/01/mix/fader", ("f", 0.5), ("i", 7), ("s", "abc"), ("b", b"\x01\x02\x03"))
        self.assertEqual(len(m) % 4, 0)
        addr, v = xp.osc_parse(m)
        self.assertEqual(addr, "/ch/01/mix/fader")
        self.assertAlmostEqual(v[0], 0.5)
        self.assertEqual(v[1:], [7, "abc", b"\x01\x02\x03"])

    def test_query_has_no_args(self):
        self.assertEqual(xp.osc_parse(xp.osc_message("/xinfo")), ("/xinfo", []))

    def test_fader_curve(self):
        self.assertEqual(xp.fader_db(0.0), float("-inf"))
        self.assertAlmostEqual(xp.fader_db(0.75), 0.0)
        self.assertAlmostEqual(xp.fader_db(1.0), 10.0)
        self.assertAlmostEqual(xp.fader_db(0.5), -10.0)
        self.assertAlmostEqual(xp.fader_db(0.25), -30.0)
        self.assertAlmostEqual(xp.fader_db(0.0625), -60.0)

    def test_source_names(self):
        self.assertEqual(xp.source_name(0), "OFF")
        self.assertEqual(xp.source_name(5), "In 05")
        self.assertEqual(xp.source_name(39), "USB L")
        self.assertEqual(xp.source_name(42), "FX 1R")
        self.assertEqual(xp.source_name(49), "Bus 01")

    def test_bad_packet(self):
        with self.assertRaises(ValueError):
            xp.osc_parse(b"/x\0\0,f\0\0\x00")


class DeskTests(unittest.TestCase):
    def setUp(self):
        self.desk = FakeX32()
        self.desk.start()
        self.base = ["--ip", "127.0.0.1", "--port", str(self.desk.port), "--timeout", "0.3"]

    def tearDown(self):
        self.desk.stop()

    def assertNoWrites(self):
        self.assertEqual(self.desk.writes(), [], "read-only command sent a write")

    def test_scan(self):
        code, out = run_cli("--port", str(self.desk.port), "scan", "--targets", "127.0.0.1", "--wait", "0.5")
        self.assertEqual(code, 0)
        self.assertIn("name=FakeDesk", out)
        self.assertIn("firmware=4.06", out)
        self.assertNoWrites()

    def test_status(self):
        code, out = run_cli(*self.base, "status")
        self.assertEqual(code, 0, out)
        self.assertIn("firmware=4.06", out)
        self.assertRegex(out, r"Ch 01\s+Vox 1\s+-inf dB  on")
        self.assertRegex(out, r"Ch 03\s+Vox 3\s+\+0.0 dB  MUTE")
        self.assertRegex(out, r"Ch 07\s+\+0.0 dB")  # answered after a retry
        self.assertIn("Main LR", out)
        self.assertNoWrites()

    def test_channel(self):
        code, out = run_cli(*self.base, "ch", "1")
        self.assertEqual(code, 0, out)
        self.assertIn("source    In 01", out)
        self.assertIn("+24.0 dB   phantom 48V on", out)
        self.assertIn("low cut   on   89 Hz", out)
        self.assertIn("DCAs 1,3", out)
        self.assertIn("bus 3 +0.0", out)
        self.assertNoWrites()

    def test_meters(self):
        code, out = run_cli(*self.base, "meters", "--count", "1")
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"Ch 01 Vox 1\s+0 \|#+\s*\| CLIP")
        self.assertRegex(out, r"Ch 02 Vox 2\s+-20 \|")
        subs = [v for a, v in self.desk.received if a == "/meters"]
        self.assertEqual(subs[0], ["/meters/1"])
        self.assertNoWrites()

    def test_watch(self):
        old = xp.XREMOTE_RENEW_S
        xp.XREMOTE_RENEW_S = 0.4
        try:
            code, out = run_cli(*self.base, "watch", "--seconds", "1.5")
        finally:
            xp.XREMOTE_RENEW_S = old
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("Ch 01 (Vox 1) fader"), 1, out)  # burst collapsed to one line
        self.assertIn("Ch 01 (Vox 1) fader +0.0 dB", out)
        self.assertIn("Ch 03 (Vox 3) MUTED", out)
        self.assertIn("Input 02 48V phantom ON", out)
        self.assertIn("Ch 02 (Vox 2) send to Bus 05 -10.0 dB", out)
        self.assertIn('Ch 09 renamed "Guitar"', out)
        self.assertIn("Ch 09 (Guitar) MUTED", out)
        self.assertIn("DCA 2 fader -30.0 dB", out)
        self.assertNotIn("selidx", out)
        self.assertGreaterEqual(sum(1 for a, _ in self.desk.received if a == "/xremote"), 2)  # renewed
        self.assertNoWrites()

    def test_no_desk(self):
        self.desk.stop()
        code, out = run_cli(*self.base, "status")
        self.assertIn("No answer", str(code))

    def test_set_refused_without_flag(self):
        code, _ = run_cli(*self.base, "set", "/ch/05/mix/on", "i", "0")
        self.assertIn("Refusing", str(code))
        self.assertEqual(self.desk.received, [])  # not even a connection attempt

    def test_set_with_flag(self):
        code, out = run_cli(*self.base, "--allow-write", "set", "/ch/05/mix/on", "i", "0")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.desk.writes(), [("/ch/05/mix/on", [0])])
        self.assertIn("before: [1]", out)
        self.assertIn("now: [0]", out)

    def test_set_unknown_address_writes_nothing(self):
        code, _ = run_cli(*self.base, "--allow-write", "set", "/ch/05/nope", "i", "0")
        self.assertIn("Nothing changed", str(code))
        self.assertNoWrites()


if __name__ == "__main__":
    unittest.main()
