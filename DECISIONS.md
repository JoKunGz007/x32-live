# DECISIONS (append-only)

_Supersede an entry by adding a new one that references it; never edit old entries. Add every entry to the index._

## Index
- D-001 — 2026-11-21 — Desk changes during a show need the user's yes, per change
- D-002 — 2026-11-21 — x32peek is plain-socket Python, read-only by default
- D-003 — 2026-11-21 — Meters read from `/meters/1`, first 32 values = inputs (unverified)
- D-004 — 2026-11-21 — Repo stays local; no GitHub remote without asking (superseded 2026-11-22: private remote)
- D-005 — 2026-11-21 — X32-Edit is the control app; x32peek only observes
- D-006 — 2026-11-21 — "Same picture" through `watch` on the desk, not by scripting X32-Edit
- D-007 — 2026-11-21 — Practice desk (`fakedesk.py`) for rehearsing with X32-Edit
- D-008 — 2026-11-21 — Browser mixer `webmix.py`: stdlib bridge, read-only by default, engineer PIN
- D-009 — 2026-11-21 — webmix V2: full mixer (Home, Detail, FX, Scenes, Meters, Routing)
- D-010 — 2026-11-22 — webmix V3: the remaining X32-Mix features, so it works standalone
- D-011 — 2026-11-22 — webmix looks like M32-Mix (first pass)

## D-001 — 2026-11-21 — Desk changes during a show need the user's yes, per change
Status: accepted
Decision: Nothing (Claude, scripts, `x32peek.py set`) changes the X32 during the show without the user's explicit yes for that one change. A yes doesn't carry over to later changes.
Rationale: A live event with a non-engineer operator. An unexpected mute or fader jump is heard by the whole room. The user makes the sound calls.
Evidence: handoff `~/.claude/handoffs/x32-live-handoff-2026-11-21a.md`; `x32peek.py` `cmd_set`

## D-002 — 2026-11-21 — x32peek is plain-socket Python, read-only by default
Status: accepted
Decision: Use OSC over UDP 10023 with a hand-written codec and the standard library only. Every command only reads, except `set`, which refuses without `--allow-write`. Before writing, `set` reads the address back and writes nothing if the desk doesn't answer.
Rationale: `python-osc` isn't installed, and nothing should need installing at the venue. Reading first catches typos, because the desk ignores unknown addresses silently (see GOTCHAS).
Evidence: `x32peek.py`; `tests/test_x32peek.py` (`test_set_*`, `assertNoWrites`)

## D-003 — 2026-11-21 — Meters read from `/meters/1`, first 32 values = inputs (unverified)
Status: provisional (to be checked on the real desk)
Decision: `meters` subscribes to `/meters/1`, renews every 9 s, and reads the first 32 blob values as input channels 1–32. Other values aren't shown because their layout isn't confirmed.
Rationale: This comes from the community X32 OSC documentation, from memory, and hasn't been checked on hardware.
Evidence: `x32peek.py` `cmd_meters`, `parse_meter_blob`

## D-004 — 2026-11-21 — Repo stays local; no GitHub remote without asking
Status: superseded 2026-11-22
Decision: No remote is created or pushed to unless the user asks.
Update 2026-11-22: at the user's request the repo now has a private remote, https://github.com/JoKunGz007/x32-live (`origin`). Push only when the user asks.
Evidence: handoff `x32-live-handoff-2026-11-21a.md`

## D-005 — 2026-11-21 — X32-Edit is the control app; x32peek only observes
Status: accepted
Decision: The user mixes in Behringer X32-Edit (4.4, for firmware 4.x) or on the desk itself. x32peek talks to the desk directly, not to X32-Edit, so Claude can see the desk's state for troubleshooting. Both can be connected at the same time, because the X32 accepts several network clients.
Rationale: X32-Edit has no scripting interface. Testing x32peek needs the desk, not X32-Edit.
Evidence: `README.md`; `NOTES.md` § X32-Edit download

## D-006 — 2026-11-21 — "Same picture" through `watch` on the desk, not by scripting X32-Edit
Status: accepted
Decision: To see what the user sees in X32-Edit, `x32peek.py watch` subscribes to the desk with `/xremote` and prints each change in plain words. Claude doesn't drive or screen-read X32-Edit.
Rationale: X32-Edit has no scripting hook, and its state is the desk's state. `/xremote` is a listen-only subscription and changes nothing. The user chose watch mode first, with a practice fake desk later (PLAN § Next).
Evidence: `x32peek.py` `cmd_watch`, `describe`; `tests/test_x32peek.py` `test_watch`

## D-007 — 2026-11-21 — Practice desk (`fakedesk.py`) for rehearsing with X32-Edit
Status: accepted
Decision: Build a partial X32 emulator on 127.0.0.1:10023 that X32-Edit and x32peek both connect to. It answers every `/node` request, writing known values in the X32 text format (ON/OFF, dB, pan, Hz) and leaving unknown ones empty so X32-Edit's step-by-step sync never stalls. It applies writes and passes them on to `/xremote` subscribers. It listens on this laptop only by default. Claude watched X32-Edit through PowerShell PrintWindow screenshots of its windows, because computer use wasn't available in the session yet.
Rationale: The user wanted to rehearse and to check that Claude sees what they see. A full emulator wasn't needed for that.
Evidence: `fakedesk.py`; `tests/test_fakedesk.py`; the 2026-11-21 session (X32-Edit showed demo state; watch logged the user's three test moves)

## D-008 — 2026-11-21 — Browser mixer `webmix.py`: stdlib bridge, read-only by default, engineer PIN
Status: accepted (V1 in progress)
Decision: The iPad's X32-Mix app is gone from the App Store, so phones and tablets get a web page. Browsers can't send UDP, so `webmix.py` on the laptop serves the page and relays WebSocket <-> OSC (one UDP socket to the desk, reusing `x32peek.py`'s codec). Standard library only (D-002), so the WebSocket server is hand-written. It starts read-only; `--allow-write` turns writes on. It never writes at startup or on connect: it only reads, subscribes (`/xremote`, `/meters/1`, `/meters/2`) and re-reads slowly to heal lost packets. Writes go through an allowlist (channel/DCA/Main/bus fader and on, sends level and on; no names, EQ, routing, FX). The full mixer needs the engineer PIN (random at startup or `--pin`); without it a page is a musician page that can only change the sends to its own bus and that bus's master. A device can be locked to its bus; changing the bus then needs the PIN. The lock lives in the browser, so clearing site data undoes it; the PA mix stays protected by the PIN either way.
Rationale: one page for the user's iPad and the band's phones, nothing to install. Rejected: Server-Sent Events + POST (task asked for WebSocket, and two channels are more to keep in step); relying on Mixing Station alone (paid per device; its Pro edition does have per-bus permissions, `NOTES.md`).
Evidence: `webmix.py`, `webmix/index.html`, `tests/test_webmix.py` (`test_loads_desk_state_without_writing`, `test_read_only_refuses_writes`, `test_musician_only_own_bus`)

## D-009 — 2026-11-21 — webmix V2: full mixer (Home, Detail, FX, Scenes, Meters, Routing)
Status: accepted (built 2026-11-22; not yet on the real desk)
Decision: Extend webmix to a full mixer with a tab layout like M32-Mix/X32-Mix (original look, no Behringer artwork): Home (8-fader banks by layer: Ch 1-8 … 25-32, Aux, FX returns, Bus 1-8/9-16, Matrix+Main, DCA; pan, mute groups, solo, sends-on-fader), Detail (preamp, gate, dynamics, EQ graph, sends, name/colour), FX, Scenes, Meters, Routing. Addresses and value scales come from `docs/x32-osc-reference.md`.
- Bridge: reads a core set at start (as V1), loads detail values on demand when a page asks (`get`), caches everything it has seen. Write checks use one table of address patterns with type and range; nothing outside it is written.
- Roles unchanged: musician pages only change their own bus sends; everything else needs the engineer PIN. Scene recall/save and routing/output patch changes also need press-and-hold to confirm.
- Page split into plain ES modules under `webmix/` (no build step, stdlib server).
- Core set = V1 + every strip's name/colour/fader/on/pan, mute groups, ch groups; sends of ch only (all strips' sends took 6 s to load; others come by `get`). Scene slots 0–99; scene safes not handled. After a recall the bridge re-reads the core set (whether the real desk pushes recall changes over /xremote is unverified).
- The scene list is a read: any role, also read-only. Recall and save need `--allow-write` + engineer.
- Detail maps channel source "In N" to headamp N−1 (default routing) until the bridge reads `/-ha/NN/index`; the page says so.
- `fakedesk.py` gets defaults for every address in the table, scene names and recall (restores a stored snapshot), so all screens can be practised offline.
Rationale: the user asked for a full replacement for the removed X32-Mix iPad app that runs in any browser on ASUS_58. Behringer's MX-Mix (early access) and Mixing Station were offered as alternatives; the user chose to build. Built in phases: bridge+fakedesk, Home, Detail, Scenes+Meters, FX+Routing.
Evidence: research 2026-11-21 (drewbrashler.com X32-Mix v3 tutorials; Maillot "Unofficial X32/M32 OSC Remote Protocol" v4.02); `docs/x32-osc-reference.md`

## D-010 — 2026-11-22 — webmix V3: the remaining X32-Mix features, so it works standalone
Status: accepted (in progress)
Decision: The user asked for every remaining feature. Added on top of D-009, all engineer-only (musician pages unchanged):
- Header: TALK button (press = momentary, double-tap = latch) and a Monitor sheet (solo/monitor level, source, dim, mono, talkback A/B destinations).
- Detail: channel/bus link (`/config/chlink`, `/config/buslink`, hold to change: linking copies one side's settings to the other on the desk), copy/paste of strip sections (hold to paste), channel library load/save.
- Scenes: delete (hold), scene safes, show and keep the note.
- FX: named parameters for every type in the reference; FX library load/save. FX 5–8 have no source (insert effects).
- Routing: output tap point, user in/out patch, routing library.
- New USB tab: recorder transport and file list.
- Meters: bus/matrix gain reduction where the bank layout is documented.
- iPhone Home: all 8 strips fit from 360 px wide.
- Scene 0 can't be deleted from webmix (the doc says it always exists). Strip copy/paste is done by the page with `get` + `set`: the desk's `/copy` only copies stored scenes and library presets.
- Detail copy/paste covers preamp (trim, phase, low cut, delay), gate, dynamics, EQ, sends, and optionally name + colour; never fader, mute, pan, headamp gain/48V, inserts or source. Paste only to a strip of the same kind. Channel library load ticks gate, compressor and EQ by default (scope 28).
- Clear Solo writes 0 to each lit `/-stat/solosw/NN` (`/-action/clearsolo` isn't in the bridge allowlist; adding it is a possible follow-up).
- Header tabs sit on their own row below 900 px wide, so 7 tabs fit on portrait iPads and phones.
- A channel library load needs an explicit scope (1..63). The library and USB file lists are reads (any role, also read-only); load/save/delete and the recorder need engineer + `--allow-write`.
- Anything that changes many settings at once (library load, link, paste, scene delete, routing) needs press-and-hold. New writes go through the `x32map.py` table; raw commands (`/load`, `/save`, `/delete`, `/copy`, `/-action/...`) are one allowlist in the bridge with tests.
Rationale: the X32-Mix iPad app is gone; the user wants webmix to replace it fully. Addresses from the Maillot OSC doc 4.02 (FW 4.09 desk, so 4.03+ changes are not covered) and must be checked on the real desk.
Evidence: `docs/x32-osc-reference.md`


## D-011 — 2026-11-22 — webmix looks like M32-Mix (first pass)
Status: accepted
Decision: The user asked webmix to copy the look of the Midas M32-Mix iPad app first and tweak later. Look only, no feature or address changes: near-black background, bevelled grey buttons, top tab row with own line-art SVG icons, bank tiles with mini LED meters, left column (Sends on fader, MG1-6) at >= 768 px that folds into one row on phones, yellow/desk-colour scribble strips, blue/orange pan bar (not a true wedge), silver fader cap with a yellow line, LED meters, mute lit red, EQ as a blue filled curve on a black grid with numbered square markers, red-lit on/off buttons. No M32/Midas logo or artwork; the logo spot says "webmix".
Rationale: the user knows the M32-Mix layout; matching it makes webmix familiar at a show.
Evidence: App Store screenshots of M32-Mix (Home, Detail EQ, FX), viewed 2026-11-22; https://apps.apple.com/us/app/m32-mix/id881937732
