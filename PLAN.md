# PLAN — current state and next work

_The current state only, not a log. Over ~200 lines: move finished entries to `docs/archive/PLAN-<date>.md` and leave a pointer._

## Current checkpoint (2026-11-21)
- `x32peek.py` (scan / status / ch N / meters / watch, read-only; `set` behind `--allow-write`): `python -m unittest discover -s tests -v` → 18 tests OK on 2026-11-21 (Python 3.14.6), against the test responder in `tests/test_x32peek.py` and `fakedesk.py` (`tests/test_fakedesk.py`). The tests also check that the read commands send no writes.
- `watch` (D-006): subscribes with `/xremote`, renews it every 9 s, collapses a fader move into one line, hides `/-stat` screen noise. Tested offline only.
- `python x32peek.py scan` on the laptop with no desk attached → "No X32 answered", exit 1 (expected).
- X32-Edit 4.4 downloaded, signature checked and extracted (hash and path in `NOTES.md`). It has been run against the practice desk only.
- `fakedesk.py` with X32-Edit 4.4 (checked 2026-11-21, screenshots): X32-Edit connects to 127.0.0.1, completes a full sync (about 2,000 `/node` requests), and shows the demo names, faders, mutes, DCAs, 48V and moving meters. Moving the Vox fader, muting Ch 02 and turning on 48V in X32-Edit each showed up in `x32peek watch` (D-007). Routing, outputs, FX and preferences screens get empty answers, so they show defaults.
- Real desk (2026-11-21, venue): `scan`, `status`, `meters`, `watch` work; firmware 4.09; `watch` sees iPad moves. Details and output routing in `NOTES.md` § Venue network / x32peek on the real desk.
- `webmix.py` (browser mixer, D-008) **in progress, uncommitted**: bridge (HTTP + stdlib WebSocket <-> OSC, `/xremote` + `/meters/1|2` renewed every 9 s, rolling re-read), page `webmix/index.html` (Ch 1–32, DCAs, Main LR, sends-on-faders per bus, meters, engineer PIN, per-device bus lock), `tests/test_webmix.py`. 2026-11-21: full suite 33 tests OK; after the last bridge edit (drain loop) `tests.test_webmix` 15 OK. Full desk read against `fakedesk.py` takes ~3.4 s. Not yet opened in a browser.
- Subagents `x32-investigator` / `x32-implementer` / `x32-ui-checker` added (`CLAUDE.md` § Subagents; claude-usage D-037), uncommitted.
- **Not verified:** meter-to-channel mapping with a real signal (D-003); x32peek alongside X32-Edit on the real desk (the user mixes on the iPad instead).

## Next
0. Finish webmix V1 (D-008). (a) Start `python fakedesk.py --demo` and `python webmix.py --ip 127.0.0.1 --allow-write --pin 1234`, then send `x32-ui-checker` to http://127.0.0.1:8032 (Ch view, Sends view; iPhone/iPad sizes) and fix what it finds (`x32-implementer` for settled fixes). (b) Optional: load faster than ~3.4 s. (c) Add venue run steps to `NOTES.md` and a line to `README.md`, run the full tests, commit (code + agents + `CLAUDE.md`). Done = works at phone size against the practice desk, tests pass, committed. The real desk only with the user's go-ahead (D-001).
1. At the venue: connect the laptop (see `NOTES.md`), check the firmware in Setup, start X32-Edit. Done = X32-Edit shows the desk live.
2. Run `scan`, `status`, `ch 1`, `meters` and `watch` against the real desk. Done = names, faders and levels match what the desk shows, and moving a fader in X32-Edit prints one line in `watch`. Fix the meter mapping or the `watch` wording if they don't.
3. Once the user describes the program (speakers, band, playback, mic count): write a channel plan, a run sheet and a pre-show checklist.

## Later / ideas
- fakedesk: real `/node` formats for routing, outputs, FX and EQ bands, if practice needs those screens. Gaps are listed in `fakedesk.log`.
- GitHub remote: only if the user asks (D-004).
