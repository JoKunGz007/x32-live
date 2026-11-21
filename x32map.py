"""x32map - the one table of X32 OSC addresses webmix and fakedesk share.

Built from docs/x32-osc-reference.md (section numbers in comments). Each entry
says what the desk expects on the wire:

    tag 'f'  float 0..1                      (lo, hi = 0.0, 1.0)
    tag 'i'  integer lo..hi                  (on/off is 0..1, enums 0..n)
    tag 's'  string, at most hi characters   (lo = 0)

plus the default fakedesk starts with and whether a page may write it.
Addresses the table doesn't list are never written by webmix. Entries come in
the order the X32 lists them in a /node reply (fakedesk relies on that).

    lookup(address)            -> Spec or None
    coerce(address, value)     -> (tag, value) to send; ValueError with a plain reason
    all_addresses(groups=None) -> list of addresses (groups: see GROUPS)

Standard library only (D-002).
"""

import math
import re
from collections import namedtuple

Spec = namedtuple("Spec", "tag lo hi default writable group")

GROUPS = ("ch", "auxin", "fxrtn", "bus", "mtx", "main", "dca", "headamp", "config", "stat",
          "fx", "routing", "outputs", "show")

_SPECS = {}
_BY_GROUP = {g: [] for g in GROUPS}


def _add(group, address, tag, lo, hi, default, writable=True):
    _SPECS[address] = Spec(tag, lo, hi, default, writable, group)
    _BY_GROUP[group].append(address)


def _f(g, a, default=0.5, writable=True):
    _add(g, a, "f", 0.0, 1.0, default, writable)


def _i(g, a, lo, hi, default=0, writable=True):
    _add(g, a, "i", lo, hi, default, writable)


def _s(g, a, maxlen=12, default="", writable=True):
    _add(g, a, "s", 0, maxlen, default, writable)


def _filter(g, p):
    _i(g, p + "/on", 0, 1, 0)
    _i(g, p + "/type", 0, 8, 0)
    _f(g, p + "/f", 0.5)


def _strip(g, base, kind, source=None):
    """kind: ch auxin fxrtn bus mtx main_st main_m (section table, reference 1.1)."""
    _s(g, base + "/config/name", 12)
    _i(g, base + "/config/icon", 1, 74, 1)
    _i(g, base + "/config/color", 0, 15, 0)
    if kind in ("ch", "auxin"):
        _i(g, base + "/config/source", 0, 64, source)
    if kind == "mtx":
        _i(g, base + "/config/preamp/invert", 0, 1, 0)
    if kind == "ch":
        _i(g, base + "/delay/on", 0, 1, 0)
        _f(g, base + "/delay/time", 0.0)
    if kind in ("ch", "auxin"):
        _f(g, base + "/preamp/trim", 0.5)
        _i(g, base + "/preamp/invert", 0, 1, 0)
    if kind == "ch":
        _i(g, base + "/preamp/hpon", 0, 1, 0)
        _i(g, base + "/preamp/hpslope", 0, 2, 0)
        _f(g, base + "/preamp/hpf", 0.0)
        p = base + "/gate"
        _i(g, p + "/on", 0, 1, 0)
        _i(g, p + "/mode", 0, 4, 3)
        _f(g, p + "/thr", 0.25)
        _f(g, p + "/range", 0.5)
        _f(g, p + "/attack", 0.0)
        _f(g, p + "/hold", 0.4)
        _f(g, p + "/release", 0.5)
        _i(g, p + "/keysrc", 0, 64, 0)
        _filter(g, p + "/filter")
    if kind in ("ch", "bus", "mtx", "main_st", "main_m"):
        p = base + "/dyn"
        _i(g, p + "/on", 0, 1, 0)
        _i(g, p + "/mode", 0, 1, 0)
        _i(g, p + "/det", 0, 1, 0)
        _i(g, p + "/env", 0, 1, 0)
        _f(g, p + "/thr", 0.5)
        _i(g, p + "/ratio", 0, 11, 5)
        _f(g, p + "/knee", 0.2)
        _f(g, p + "/mgain", 0.0)
        _f(g, p + "/attack", 0.1)
        _f(g, p + "/hold", 0.4)
        _f(g, p + "/release", 0.5)
        _i(g, p + "/pos", 0, 1, 1)
        if kind in ("ch", "bus"):
            _i(g, p + "/keysrc", 0, 64, 0)
        _f(g, p + "/mix", 1.0)
        _i(g, p + "/auto", 0, 1, 0)
        _filter(g, p + "/filter")
        p = base + "/insert"
        _i(g, p + "/on", 0, 1, 0)
        _i(g, p + "/pos", 0, 1, 1)
        _i(g, p + "/sel", 0, 22, 0)
    bands = 4 if kind in ("ch", "auxin", "fxrtn") else 6
    max_type = 13 if kind in ("mtx", "main_st", "main_m") else 5
    _i(g, base + "/eq/on", 0, 1, 1)
    for b in range(1, bands + 1):
        p = "%s/eq/%d" % (base, b)
        first, last = (1, 4) if bands == 4 else (0, 5)
        _i(g, p + "/type", 0, max_type, first if b == 1 else last if b == bands else 2)
        _f(g, p + "/f", (b - 0.5) / bands)
        _f(g, p + "/g", 0.5)
        _f(g, p + "/q", 0.5)
    _i(g, base + "/mix/on", 0, 1, 1)
    _f(g, base + "/mix/fader", 0.0)
    full = kind in ("ch", "auxin", "fxrtn", "bus")
    if full:
        _i(g, base + "/mix/st", 0, 1, 1)
    if kind not in ("mtx", "main_m"):  # reference 1.1: main/m has no pan; mtx pan isn't listed
        _f(g, base + "/mix/pan", 0.5)
    if full:
        _i(g, base + "/mix/mono", 0, 1, 0)
        _f(g, base + "/mix/mlevel", 0.0)
    sends = {"ch": 16, "auxin": 16, "fxrtn": 16, "bus": 6, "main_st": 6, "main_m": 6}.get(kind, 0)
    for n in range(1, sends + 1):
        p = "%s/mix/%02d" % (base, n)
        _i(g, p + "/on", 0, 1, 1)
        _f(g, p + "/level", 0.0)
        if n % 2:
            _f(g, p + "/pan", 0.5)
            _i(g, p + "/type", 0, 5 if sends == 16 else 4, 3)
    if kind in ("ch", "auxin", "fxrtn", "bus"):
        _i(g, base + "/grp/dca", 0, 255, 0)
        _i(g, base + "/grp/mute", 0, 63, 0)


def _routing_lists():
    """(path under /config/routing, max value) - reference 4.1."""
    out = [("routswitch", 1)]
    out += [("IN/" + r, 23) for r in ("1-8", "9-16", "17-24", "25-32")] + [("IN/AUX", 15)]
    for side in ("A", "B"):
        out += [("AES50%s/%s" % (side, r), 35) for r in ("1-8", "9-16", "17-24", "25-32", "33-40", "41-48")]
    out += [("CARD/" + r, 35) for r in ("1-8", "9-16", "17-24", "25-32")]
    out += [("OUT/" + r, 35) for r in ("1-4", "5-8", "9-12", "13-16")]
    out += [("PLAY/" + r, 23) for r in ("1-8", "9-16", "17-24", "25-32")] + [("PLAY/AUX", 15)]
    return out


def _build():
    for n in range(1, 33):
        _strip("ch", "/ch/%02d" % n, "ch", source=n)
    for n in range(1, 9):
        _strip("auxin", "/auxin/%02d" % n, "auxin", source=n + 32)
    for n in range(1, 9):
        _strip("fxrtn", "/fxrtn/%02d" % n, "fxrtn")
    for n in range(1, 17):
        _strip("bus", "/bus/%02d" % n, "bus")
    for n in range(1, 7):
        _strip("mtx", "/mtx/%02d" % n, "mtx")
    _strip("main", "/main/st", "main_st")
    _strip("main", "/main/m", "main_m")
    for n in range(1, 9):
        p = "/dca/%d" % n
        _i("dca", p + "/on", 0, 1, 1)
        _f("dca", p + "/fader", 0.75)
        _s("dca", p + "/config/name", 12)
        _i("dca", p + "/config/icon", 1, 74, 1)
        _i("dca", p + "/config/color", 0, 15, 0)
    for n in range(128):
        _f("headamp", "/headamp/%03d/gain" % n, 12 / 72)
        _i("headamp", "/headamp/%03d/phantom" % n, 0, 1, 0)
    for n in range(1, 7):
        _i("config", "/config/mute/%d" % n, 0, 1, 0)
    for n in range(1, 81):
        _i("stat", "/-stat/solosw/%02d" % n, 0, 1, 0)
    for n in range(1, 9):
        p = "/fx/%d" % n
        _i("fx", p + "/type", 0, 60 if n <= 4 else 33, 0)
        if n <= 4:
            _i("fx", p + "/source/l", 0, 17, 0)
            _i("fx", p + "/source/r", 0, 17, 0)
        for k in range(1, 65):
            _f("fx", "%s/par/%02d" % (p, k), 0.5)
    for path, top in _routing_lists():
        _i("routing", "/config/routing/" + path, 0, top, 0)
    for n in range(1, 33):
        _i("routing", "/config/userrout/in/%02d" % n, 0, 168, 0)
    for n in range(1, 49):
        _i("routing", "/config/userrout/out/%02d" % n, 0, 208, 0)
    for fam, count in (("main", 16), ("aux", 6), ("p16", 16), ("aes", 2), ("rec", 2)):
        for n in range(1, count + 1):
            _i("outputs", "/outputs/%s/%02d/src" % (fam, n), 0, 76, 0)
            _i("outputs", "/outputs/%s/%02d/pos" % (fam, n), 0, 8, 6)
    for n in range(100):  # read-only: changed by saving a scene, not by writing here
        _s("show", "/-show/showfile/scene/%03d/name" % n, 12, "", writable=False)
        _i("show", "/-show/showfile/scene/%03d/hasdata" % n, 0, 1, 0, writable=False)
    _i("show", "/-show/prepos/current", 0, 99, 0, writable=False)


_build()


# FX type enums (reference 3.2 / 3.3): index = /fx/N/type value. Slots 1-4 and 5-8 number differently.
FX_TYPES_1_4 = (
    "HALL AMBI RPLT ROOM CHAM PLAT VREV VRM GATE RVRS DLY 3TAP 4TAP CRS FLNG PHAS DIMC FILT ROTA PAN "
    "SUB D/RV CR/R FL/R D/CR D/FL MODD GEQ2 GEQ TEQ2 TEQ DES2 DES P1A P1A2 PQ5 PQ5S WAVD LIM CMB "
    "CMB2 FAC FAC1M FAC2 LEC LEC2 ULC ULC2 ENH2 ENH EXC2 EXC IMG EDI SON AMP2 AMP DRV2 DRV PIT2 PIT").split()
FX_TYPES_5_8 = (
    "GEQ2 GEQ TEQ2 TEQ DES2 DES P1A P1A2 PQ5 PQ5S WAVD LIM FAC FAC1M FAC2 LEC LEC2 ULC ULC2 ENH2 "
    "ENH EXC2 EXC IMG EDI SON AMP2 AMP DRV2 DRV PHAS FILT PAN SUB").split()

# Integer (enum) parameters per FX type: {type name: {par number: (lo, hi)}} (reference 3.4).
# Every other parameter is a float 0..1, also for the types reference 3.4 doesn't tabulate.
FX_INT_PARS = {
    "DLY": {3: (0, 2), 4: (0, 8), 5: (0, 8)},  # Mode {ST, X, M}; Factor L/R (9 multipliers)
}

_FX_PAR = re.compile(r"^/fx/([1-8])/par/(\d\d)$")


def fx_type_name(slot, value):
    """Type name ("HALL", "GEQ2"...) for slot 1-8 and its /fx/N/type value, or None."""
    names = FX_TYPES_1_4 if slot <= 4 else FX_TYPES_5_8
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value):
        return None
    value = int(value)
    return names[value] if 0 <= value < len(names) else None


def fx_par_range(address, fx_type):
    """For /fx/N/par/PP with that slot's current /fx/N/type value: ("i", lo, hi) for an enum
    parameter of that type, else None (a float 0..1, also when the type is unknown)."""
    m = _FX_PAR.match(address) if isinstance(address, str) else None
    if not m or fx_type is None:
        return None
    name = fx_type_name(int(m.group(1)), fx_type)
    r = FX_INT_PARS.get(name, {}).get(int(m.group(2)))
    return ("i",) + r if r else None


def lookup(address):
    """The table entry for an address, or None (also for anything that isn't a string)."""
    return _SPECS.get(address) if isinstance(address, str) else None


def all_addresses(groups=None):
    """Addresses in /node order. groups: None for all, or names from GROUPS."""
    if groups is None:
        return list(_SPECS)
    if isinstance(groups, str):
        groups = (groups,)
    out = []
    for g in groups:
        if g not in _BY_GROUP:
            raise ValueError("unknown group %r" % (g,))
        out += _BY_GROUP[g]
    return out


def coerce(address, value, fx_type=None):
    """Check a value for a writable address -> (tag, value) to send. Raises ValueError (plain reason).

    fx_type: for /fx/N/par/PP, that slot's current /fx/N/type value (None = unknown). It decides
    whether the parameter is an int (an enum of that effect, FX_INT_PARS) or a float 0..1.
    """
    spec = lookup(address)
    if spec is None:
        raise ValueError("not a value this page may change: %r" % (address,))
    if not spec.writable:
        raise ValueError("this value is read-only: %s" % address)
    r = fx_par_range(address, fx_type)
    if r:
        spec = spec._replace(tag="i", lo=r[1], hi=r[2])
    if spec.tag == "s":
        if not isinstance(value, str):
            raise ValueError("this value is text")
        if len(value) > spec.hi:
            raise ValueError("text is at most %d characters" % spec.hi)
        if any(ord(c) < 32 for c in value):
            raise ValueError("text can't contain control characters")
        return "s", value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("this value is a number")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError("this value is a number")
    if spec.tag == "f":
        if not 0.0 <= value <= 1.0:
            raise ValueError("this value is 0.0 to 1.0")
        return "f", float(value)
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError("this value is a whole number %d to %d" % (spec.lo, spec.hi))
        value = int(value)
    if not spec.lo <= value <= spec.hi:
        if (spec.lo, spec.hi) == (0, 1):
            raise ValueError("on/off must be 0 or 1")
        raise ValueError("this value is %d to %d" % (spec.lo, spec.hi))
    return "i", int(value)
