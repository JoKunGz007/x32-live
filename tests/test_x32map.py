"""x32map: the shared address table (types, ranges, which strip has which section)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import x32map  # noqa: E402


class Lookup(unittest.TestCase):
    def test_known_and_unknown(self):
        self.assertEqual(x32map.lookup("/ch/01/mix/fader").tag, "f")
        self.assertEqual(x32map.lookup("/ch/01/mix/on").tag, "i")
        self.assertEqual(x32map.lookup("/ch/01/config/name").tag, "s")
        self.assertEqual(x32map.lookup("/ch/01/config/name").hi, 12)
        for a in ("/ch/33/mix/fader", "/ch/1/mix/fader", "/xremote", "", None, 5, ["/ch/01/mix/on"],
                  "/main/m/mix/pan", "/bus/01/gate/on", "/mtx/01/mix/st", "/ch/01/eq/5/g", "/bus/01/eq/7/g",
                  "/ch/01/mix/02/pan", "/fx/5/source/l", "/dca/01/fader", "/fx/1/par/65"):
            self.assertIsNone(x32map.lookup(a), a)

    def test_sections_per_strip(self):
        have = {
            "/ch/32/gate/filter/f", "/ch/32/dyn/keysrc", "/ch/32/preamp/hpf", "/ch/32/delay/time",
            "/ch/01/mix/15/type", "/ch/01/mix/16/level", "/auxin/08/config/source", "/auxin/08/preamp/trim",
            "/fxrtn/08/eq/4/q", "/fxrtn/08/grp/dca", "/bus/16/dyn/keysrc", "/bus/16/eq/6/type",
            "/bus/16/mix/06/level", "/bus/16/mix/05/pan", "/mtx/06/config/preamp/invert", "/mtx/06/eq/6/g",
            "/mtx/06/dyn/thr", "/main/st/mix/pan", "/main/st/mix/05/type", "/main/m/insert/sel",
            "/dca/8/fader", "/dca/8/config/color", "/headamp/127/gain", "/config/mute/6",
            "/-stat/solosw/80", "/fx/4/source/r", "/fx/8/par/64", "/config/routing/IN/AUX",
            "/config/routing/AES50B/41-48", "/outputs/p16/16/src", "/outputs/rec/02/pos",
            "/-show/showfile/scene/099/name", "/-show/prepos/current",
        }
        missing = [a for a in have if x32map.lookup(a) is None]
        self.assertEqual(missing, [])
        self.assertIsNone(x32map.lookup("/auxin/01/gate/on"))
        self.assertIsNone(x32map.lookup("/fxrtn/01/preamp/trim"))
        self.assertIsNone(x32map.lookup("/mtx/01/mix/01/level"))
        self.assertIsNone(x32map.lookup("/bus/01/delay/on"))

    def test_ranges_from_reference(self):
        self.assertEqual((x32map.lookup("/ch/01/config/color").lo, x32map.lookup("/ch/01/config/color").hi), (0, 15))
        self.assertEqual(x32map.lookup("/ch/01/preamp/hpslope").hi, 2)
        self.assertEqual(x32map.lookup("/ch/01/grp/dca").hi, 255)
        self.assertEqual(x32map.lookup("/ch/01/grp/mute").hi, 63)
        self.assertEqual(x32map.lookup("/bus/01/eq/1/type").hi, 5)
        self.assertEqual(x32map.lookup("/main/st/eq/1/type").hi, 13)
        self.assertEqual(x32map.lookup("/ch/01/mix/01/type").hi, 5)
        self.assertEqual(x32map.lookup("/bus/01/mix/01/type").hi, 4)
        self.assertEqual(x32map.lookup("/fx/1/type").hi, 60)
        self.assertEqual(x32map.lookup("/fx/5/type").hi, 33)
        self.assertEqual(x32map.lookup("/outputs/main/01/src").hi, 76)
        self.assertEqual(x32map.lookup("/config/routing/IN/1-8").hi, 23)

    def test_read_only(self):
        for a in ("/-show/showfile/scene/000/name", "/-show/showfile/scene/000/hasdata", "/-show/prepos/current"):
            self.assertFalse(x32map.lookup(a).writable, a)
        self.assertTrue(x32map.lookup("/ch/01/mix/fader").writable)

    def test_all_addresses(self):
        every = x32map.all_addresses()
        self.assertEqual(len(every), len(set(every)))
        self.assertGreater(len(every), 5000)
        self.assertEqual(len(x32map.all_addresses(groups=["dca"])), 8 * 5)
        # 35 link pairs, 6 mute groups, 4 linkcfg, 17 solo/monitor, 2 + 2*4 talkback
        self.assertEqual(len(x32map.all_addresses("config")), 72)
        both = x32map.all_addresses(groups=("dca", "config"))
        self.assertEqual(len(both), 112)
        self.assertTrue(all(a.startswith("/ch/") for a in x32map.all_addresses("ch")))
        with self.assertRaises(ValueError):
            x32map.all_addresses(groups=["nope"])

    def test_node_order(self):
        """fakedesk answers /node in table order: mix is on, fader, st, pan, mono, mlevel."""
        mix = [a for a in x32map.all_addresses("ch") if a.startswith("/ch/01/mix/") and a.count("/") == 4]
        self.assertEqual([a.rsplit("/", 1)[1] for a in mix], ["on", "fader", "st", "pan", "mono", "mlevel"])

    def test_defaults_are_valid(self):
        for a in x32map.all_addresses():
            spec = x32map.lookup(a)
            if spec.tag == "s":
                self.assertIsInstance(spec.default, str, a)
                self.assertLessEqual(len(spec.default), spec.hi, a)
            elif spec.tag == "f":
                self.assertTrue(0.0 <= spec.default <= 1.0, a)
            else:
                self.assertIsInstance(spec.default, int, a)
                self.assertTrue(spec.lo <= spec.default <= spec.hi, a)


class Coerce(unittest.TestCase):
    def test_float(self):
        self.assertEqual(x32map.coerce("/ch/01/mix/fader", 0.75), ("f", 0.75))
        self.assertEqual(x32map.coerce("/ch/01/mix/fader", 1), ("f", 1.0))      # JSON 1 for a float field
        self.assertEqual(x32map.coerce("/ch/01/mix/fader", 0), ("f", 0.0))
        for v in (-0.01, 1.01, float("nan"), float("inf"), "0.5", None, True, [0.5]):
            with self.assertRaises(ValueError, msg=repr(v)):
                x32map.coerce("/ch/01/mix/fader", v)

    def test_int(self):
        self.assertEqual(x32map.coerce("/ch/01/mix/on", 1), ("i", 1))
        self.assertEqual(x32map.coerce("/ch/01/mix/on", 1.0), ("i", 1))          # whole float is fine
        self.assertEqual(x32map.coerce("/ch/01/config/color", 15), ("i", 15))
        self.assertEqual(x32map.coerce("/ch/01/grp/dca", 255), ("i", 255))
        for a, v in (("/ch/01/mix/on", 2), ("/ch/01/mix/on", -1), ("/ch/01/mix/on", 0.5), ("/ch/01/mix/on", True),
                     ("/ch/01/mix/on", "1"), ("/ch/01/config/color", 16), ("/ch/01/config/icon", 0),
                     ("/ch/01/config/icon", 75), ("/ch/01/preamp/hpslope", 3), ("/ch/01/grp/mute", 64),
                     ("/fx/5/type", 34), ("/ch/01/mix/on", float("nan")), ("/ch/01/mix/on", float("inf"))):
            with self.assertRaises(ValueError, msg=(a, v)):
                x32map.coerce(a, v)

    def test_string(self):
        self.assertEqual(x32map.coerce("/ch/01/config/name", "Kick In"), ("s", "Kick In"))
        self.assertEqual(x32map.coerce("/ch/01/config/name", "x" * 12), ("s", "x" * 12))
        self.assertEqual(x32map.coerce("/ch/01/config/name", ""), ("s", ""))
        for v in ("x" * 13, 5, None, "bad\nname", b"x"):
            with self.assertRaises(ValueError, msg=repr(v)):
                x32map.coerce("/ch/01/config/name", v)

    def test_unknown_and_read_only(self):
        for a in ("/ch/99/mix/fader", "/xremote", None, "/-show/showfile/scene/001/name", "/-show/prepos/current"):
            with self.assertRaises(ValueError, msg=a):
                x32map.coerce(a, 1)

    def test_fx_type_lists(self):
        self.assertEqual(len(x32map.FX_TYPES_1_4), 61)
        self.assertEqual(len(x32map.FX_TYPES_5_8), 34)
        self.assertEqual(x32map.fx_type_name(1, 10), "DLY")
        self.assertEqual(x32map.fx_type_name(1, 27), "GEQ2")
        self.assertEqual(x32map.fx_type_name(5, 0), "GEQ2")        # slots 5-8 number differently
        self.assertEqual(x32map.fx_type_name(8, 33), "SUB")
        for slot, v in ((1, 61), (5, 34), (1, -1), (1, None), (1, 1.5), (1, True)):
            self.assertIsNone(x32map.fx_type_name(slot, v), (slot, v))

    def test_fx_par_type_follows_fx_type(self):
        c = x32map.coerce
        # Stereo Delay (type 10 on slots 1-4): Mode and Factor L/R are ints
        self.assertEqual(c("/fx/3/par/03", 2, fx_type=10), ("i", 2))
        self.assertEqual(c("/fx/3/par/04", 8, fx_type=10), ("i", 8))
        self.assertEqual(c("/fx/3/par/05", 0.0, fx_type=10), ("i", 0))  # JSON 0 may arrive as 0.0
        self.assertEqual(c("/fx/3/par/02", 0.25, fx_type=10), ("f", 0.25))  # Time stays a float
        for a, v in (("/fx/3/par/03", 3), ("/fx/3/par/04", 9), ("/fx/3/par/04", 0.5), ("/fx/3/par/03", True)):
            with self.assertRaises(ValueError, msg=(a, v)):
                c(a, v, fx_type=10)
        # same par on a reverb, an unknown type, or a slot 5-8 type number that isn't DLY: float 0..1
        self.assertEqual(c("/fx/3/par/03", 0.5, fx_type=0), ("f", 0.5))
        self.assertEqual(c("/fx/3/par/03", 0.5), ("f", 0.5))
        self.assertEqual(c("/fx/7/par/03", 0.5, fx_type=10), ("f", 0.5))  # 10 on slot 7 = WAVD
        with self.assertRaises(ValueError):
            c("/fx/3/par/03", 2, fx_type=0)
        # fx_type doesn't affect other addresses
        self.assertEqual(c("/ch/01/mix/fader", 0.5, fx_type=10), ("f", 0.5))
        self.assertEqual(x32map.fx_par_range("/fx/1/par/04", 10), ("i", 0, 8))
        self.assertIsNone(x32map.fx_par_range("/fx/1/par/04", None))
        self.assertIsNone(x32map.fx_par_range("/fx/1/type", 10))

    def test_fx_int_pars_match_reference_tables(self):
        """docs/x32-osc-reference.md 3.4 has one table per FX type; its `i` rows are FX_INT_PARS."""
        path = os.path.join(os.path.dirname(__file__), "..", "docs", "x32-osc-reference.md")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        sec = text[text.index("### 3.4 "):text.index("## 4. Routing")]
        tables, names = {}, None
        for line in sec.splitlines():
            if line.startswith("#### "):
                names = line[5:].split()
                for n in names:
                    tables[n] = []
            elif names and line.startswith("| ") and line[2:3].isdigit():
                cells = [c.strip() for c in line.strip("|").split("|")]
                self.assertEqual(len(cells), 8, line)
                for n in names:
                    tables[n].append(cells)
        self.assertEqual(set(tables), set(x32map.FX_TYPES_1_4) | set(x32map.FX_TYPES_5_8))
        for name, rows in tables.items():
            pars = []
            for par, pname, tag, scale, lo, hi, unit, options in rows:
                a, _, b = par.partition("-")
                nums = range(int(a), int(b or a) + 1)
                pars += list(nums)
                self.assertIn(tag, ("i", "f"), (name, par))
                self.assertEqual(tag == "i", scale == "enum", (name, par))
                for k in nums:
                    got = x32map.FX_INT_PARS.get(name, {}).get(k)
                    if tag == "i":
                        self.assertEqual(got, (0, len(options.split(", ")) - 1), (name, k))
                    else:
                        self.assertIsNone(got, (name, k))
            self.assertEqual(pars, list(range(1, len(pars) + 1)), name)
            self.assertLessEqual(len(pars), 64, name)
        for name, pars in x32map.FX_INT_PARS.items():
            self.assertIn(name, tables)

    def test_fx_enum_pars_by_type(self):
        r = x32map.fx_par_range
        self.assertEqual(r("/fx/5/par/07", 11), ("i", 0, 1))      # slot 5 type 11 = LIM: Stereo Link
        self.assertIsNone(r("/fx/5/par/06", 11))                  # LIM Release is a float
        self.assertEqual(r("/fx/1/par/11", 39), ("i", 0, 13))     # CMB Ratio, 14 steps
        self.assertEqual(r("/fx/2/par/07", 17), ("i", 0, 6))      # FILT Wave
        self.assertEqual(r("/fx/6/par/07", 31), ("i", 0, 6))      # FILT on slots 5-8 is 31
        self.assertEqual(r("/fx/1/par/02", 21), ("i", 0, 13))     # D/RV Pattern
        self.assertIsNone(r("/fx/1/par/01", 27))                  # GEQ2: all floats
        self.assertIsNone(r("/fx/1/par/01", 0))                   # HALL: all floats
        self.assertEqual(x32map.coerce("/fx/4/par/20", 1, fx_type=34), ("i", 1))   # P1A2 Transformer B
        with self.assertRaises(ValueError):
            x32map.coerce("/fx/4/par/20", 2, fx_type=34)

    def test_library_and_usb_values(self):
        for a in ("/-libs/ch/001/name", "/-libs/fx/100/hasdata", "/-libs/r/050/pos", "/-stat/tape/file",
                  "/-stat/tape/etime", "/-usb/dir/999/name", "/-usb/dir/maxpos", "/-stat/usbmounted"):
            self.assertFalse(x32map.lookup(a).writable, a)
        for a in ("/-libs/ch/000/name", "/-libs/ch/101/name", "/-libs/mon/001/name", "/-usb/dir/1000/name",
                  "/-usb/dir/000/name"):
            self.assertIsNone(x32map.lookup(a), a)
        self.assertEqual(x32map.coerce("/-stat/tape/state", 4), ("i", 4))
        self.assertEqual(x32map.coerce("/config/tape/autoplay", 1), ("i", 1))
        with self.assertRaises(ValueError):
            x32map.coerce("/-stat/tape/state", 7)

    def test_links_talk_monitor(self):
        c = x32map.coerce
        pairs = {"chlink": 16, "auxlink": 4, "fxlink": 4, "buslink": 8, "mtxlink": 3}
        for kind, n in pairs.items():
            got = [a for a in x32map.all_addresses("config") if a.startswith("/config/%s/" % kind)]
            self.assertEqual(len(got), n, kind)
        for a in ("/config/chlink/1-2", "/config/chlink/31-32", "/config/auxlink/7-8", "/config/fxlink/7-8",
                  "/config/buslink/15-16", "/config/mtxlink/5-6", "/config/linkcfg/fdrmute",
                  "/config/talk/enable", "/config/talk/B/latch", "/-stat/talk/A", "/config/solo/dim"):
            self.assertEqual(c(a, 1), ("i", 1), a)
            with self.assertRaises(ValueError, msg=a):
                c(a, 2)
        for a in ("/config/chlink/2-3", "/config/chlink/33-34", "/config/chlink/1‐2", "/config/mtxlink/7-8",
                  "/config/auxlink/9-10", "/config/talk/C/level", "/-stat/talk/C", "/config/chlink/01-02"):
            self.assertIsNone(x32map.lookup(a), a)
        self.assertEqual(c("/config/solo/level", 0.75), ("f", 0.75))
        self.assertEqual(c("/config/solo/source", 6), ("i", 6))
        self.assertEqual(c("/config/talk/A/destmap", 262143), ("i", 262143))
        for a, v in (("/config/solo/source", 7), ("/config/talk/A/destmap", 262144), ("/config/talk/A/level", 1.5),
                     ("/config/solo/dimatt", -0.1), ("/config/talk/source", 2)):
            with self.assertRaises(ValueError, msg=(a, v)):
                c(a, v)

    def test_scene_note_and_safes(self):
        c = x32map.coerce
        for a in ("/-show/showfile/scene/000/notes", "/-show/showfile/scene/099/notes"):
            self.assertEqual(x32map.lookup(a).tag, "s")
            with self.assertRaises(ValueError):
                c(a, "x")                                           # changed only by /save
        self.assertEqual(c("/-show/showfile/scene/005/safes", 0x106), ("i", 0x106))
        self.assertEqual(c("/-show/showfile/show/effects", 255), ("i", 255))
        self.assertEqual(c("/-show/showfile/show/console", 15), ("i", 15))
        for a, v in (("/-show/showfile/scene/005/safes", 511), ("/-show/showfile/show/console", 16),
                     ("/-show/showfile/show/mxsends", 65536), ("/-show/showfile/show/inputs", -1)):
            with self.assertRaises(ValueError, msg=(a, v)):
                c(a, v)
        self.assertIsNone(x32map.lookup("/-show/showfile/scene/100/safes"))

    def test_routing_extras(self):
        c = x32map.coerce
        self.assertEqual(c("/outputs/main/16/pos", 8), ("i", 8))
        self.assertEqual(c("/outputs/aes/02/pos", 0), ("i", 0))
        self.assertEqual(c("/config/userrout/in/32", 168), ("i", 168))
        self.assertEqual(c("/config/userrout/out/48", 208), ("i", 208))
        for a, v in (("/outputs/aux/01/pos", 9), ("/config/userrout/in/01", 169), ("/config/userrout/out/01", 209)):
            with self.assertRaises(ValueError, msg=(a, v)):
                c(a, v)
        for a in ("/config/userrout/in/33", "/config/userrout/out/49", "/outputs/aux/07/pos"):
            self.assertIsNone(x32map.lookup(a), a)

    def test_plain_reason(self):
        with self.assertRaises(ValueError) as cm:
            x32map.coerce("/ch/01/mix/on", 2)
        self.assertIn("0 or 1", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
