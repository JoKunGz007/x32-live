# PLAN — current state and next work

_The current state only, not a log. Over ~200 lines: move finished entries to `docs/archive/PLAN-<date>.md` and leave a pointer._

## Current checkpoint (2026-11-22)
- Full suite `python -m unittest discover -s tests` → 93 OK on 2026-11-22 (~180 s; includes webmix and `x32map`).
- webmix M32-Mix look (D-011), 2026-11-22: all tabs restyled, look only. Headless screenshots at 375/768/1024 (no JS errors, no sideways scroll); browser pane at 375/768/1280 as engineer and musician: fader, mute, bank tiles, Sends on fader, MON sheet work. Open: on phones the 8 strips' buttons are ~35 px wide and long names clip ("Lectern"); pan drag not confirmed in the pane; TALK hold look not checked.
- webmix V3 (D-010) built 2026-11-22: TALK + Monitor sheet in the header, USB recorder tab, Detail Tools (link, copy/paste, channel library), named parameters for every FX type + FX library, scene notes/delete/safes, routing tap point/user patch/library, bus and matrix gain-reduction meters, all 8 Home strips on a phone. Each part checked headless against `fakedesk.py` by the agent that built it; all 7 tabs headless at 360/375/768/1024 with writes on and off (no JS errors, no sideways scroll); phone layout looked at in the browser pane. Every new desk address comes from the Maillot doc 4.02 and is unchecked on the real desk (`NOTES.md` § webmix at the venue).
- webmix V2 (D-009) built 2026-11-21/22: tabs Home, Detail, FX, Scenes, Meters, Routing; addresses and write checks in `x32map.py`; page split into `webmix/js/*.js` + `webmix/css/*.css`. Checked headless (Edge + DevTools, 2026-11-22) against `fakedesk.py` at 375, 768 and 1024 wide, write and read-only: every tab loads, no JS errors, no sideways scroll; each tab's controls were exercised by the agent that built it. Checked in the browser pane by `x32-ui-checker` on 2026-11-22 (all six tabs, 375/768/1024): two fixes (FX editor not redrawing after a type change; tab bar hiding Routing on phones, now its own row below 600 px). Open: Detail at iPhone size and the musician view at iPhone/iPad were not covered; on iPhone Home shows ~4 of 8 strips and scrolls sideways inside the bank (by design for now). Not yet on a real phone or the real desk.
- `x32peek.py` (scan / status / ch N / meters / watch, read-only; `set` behind `--allow-write`): `python -m unittest discover -s tests -v` → 18 tests OK on 2026-11-21 (Python 3.14.6), against the test responder in `tests/test_x32peek.py` and `fakedesk.py` (`tests/test_fakedesk.py`). The tests also check that the read commands send no writes.
- `watch` (D-006): subscribes with `/xremote`, renews it every 9 s, collapses a fader move into one line, hides `/-stat` screen noise. Tested offline only.
- `python x32peek.py scan` on the laptop with no desk attached → "No X32 answered", exit 1 (expected).
- X32-Edit 4.4 downloaded, signature checked and extracted (hash and path in `NOTES.md`). It has been run against the practice desk only.
- `fakedesk.py` with X32-Edit 4.4 (checked 2026-11-21, screenshots): X32-Edit connects to 127.0.0.1, completes a full sync (about 2,000 `/node` requests), and shows the demo names, faders, mutes, DCAs, 48V and moving meters. Moving the Vox fader, muting Ch 02 and turning on 48V in X32-Edit each showed up in `x32peek watch` (D-007). Routing, outputs, FX and preferences screens get empty answers, so they show defaults.
- Real desk (2026-11-21, venue): `scan`, `status`, `meters`, `watch` work; firmware 4.09; `watch` sees iPad moves. Details and output routing in `NOTES.md` § Venue network / x32peek on the real desk.
- `webmix.py` (browser mixer, D-008), V1 done 2026-11-21: bridge (HTTP + stdlib WebSocket <-> OSC, `/xremote` + `/meters/1|2` renewed every 9 s, rolling re-read), page `webmix/index.html` (Ch 1–32, DCAs, Main LR, sends-on-faders per bus, meters, engineer PIN, per-device bus lock), `tests/test_webmix.py`. Checked in the browser pane at iPhone and iPad sizes against `fakedesk.py`: musician Sends, engineer Ch/DCA/Sends, bus picker, Lock to bus (survives reload), Unlock/Exit, fader and mute changes reach the desk, no console errors. Full desk read takes ~3.4 s. Venue steps: `NOTES.md` § webmix at the venue. Not yet tried on the real desk or a real phone.
- Subagents `x32-investigator` / `x32-implementer` / `x32-ui-checker` (`CLAUDE.md` § Subagents; claude-usage D-037).
- **Not verified:** meter-to-channel mapping with a real signal (D-003); x32peek alongside X32-Edit on the real desk (the user mixes on the iPad instead).

## Next
0. webmix (V3) on the user's iPad/phone against the practice desk, then the real-desk checks in `NOTES.md` § webmix at the venue.
1. webmix on the real desk, with the user's go-ahead (D-001): start read-only first (`python webmix.py --ip 192.168.50.94`), open it on a phone on ASUS_58, check names/faders/meters match the desk; then `--allow-write` for in-ear sends. Optional: load faster than ~3.4 s. Done = a musician mixes their in-ears from a phone.
2. At the venue: connect the laptop (see `NOTES.md`), check the firmware in Setup, start X32-Edit. Done = X32-Edit shows the desk live.
3. Run `scan`, `status`, `ch 1`, `meters` and `watch` against the real desk. Done = names, faders and levels match what the desk shows, and moving a fader in X32-Edit prints one line in `watch`. Fix the meter mapping or the `watch` wording if they don't.
4. Once the user describes the program (speakers, band, playback, mic count): write a channel plan, a run sheet and a pre-show checklist.

## Later / ideas
- fakedesk: real `/node` formats for routing, outputs, FX and EQ bands, if practice needs those screens. Gaps are listed in `fakedesk.log`.
- GitHub remote: only if the user asks (D-004).
