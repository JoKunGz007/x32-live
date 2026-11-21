# DECISIONS (append-only)

_Supersede an entry by adding a new one that references it; never edit old entries. Add every entry to the index._

## Index
- D-001 — 2026-11-21 — Desk changes during a show need the user's yes, per change
- D-002 — 2026-11-21 — x32peek is plain-socket Python, read-only by default
- D-003 — 2026-11-21 — Meters read from `/meters/1`, first 32 values = inputs (unverified)
- D-004 — 2026-11-21 — Repo stays local; no GitHub remote without asking
- D-005 — 2026-11-21 — X32-Edit is the control app; x32peek only observes
- D-006 — 2026-11-21 — "Same picture" through `watch` on the desk, not by scripting X32-Edit
- D-007 — 2026-11-21 — Practice desk (`fakedesk.py`) for rehearsing with X32-Edit
- D-008 — 2026-11-21 — Browser mixer `webmix.py`: stdlib bridge, read-only by default, engineer PIN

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
Status: accepted
Decision: No remote is created or pushed to unless the user asks.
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
