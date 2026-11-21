# PLAN — current state and next work

_The current state only, not a log. Over ~200 lines: move finished entries to `docs/archive/PLAN-<date>.md` and leave a pointer._

## Current checkpoint (2026-11-21)
- `x32peek.py` (scan / status / ch N / meters, read-only; `set` behind `--allow-write`): `python -m unittest discover -s tests -v` → 13 tests OK on 2026-11-21 (Python 3.14.6), against the fake desk in `tests/test_x32peek.py`. The tests also check that the read commands send no writes.
- `python x32peek.py scan` on the laptop with no desk attached → "No X32 answered", exit 1 (expected).
- X32-Edit 4.4 downloaded, signature checked and extracted. It has not been run. Hash and path are in `NOTES.md`.
- **Not verified:** nothing has been tested against a real X32. That includes the meter layout (D-003), the desk firmware version, and running x32peek alongside X32-Edit.

## Next
1. At the venue: connect the laptop (see `NOTES.md`), check the firmware in Setup, start X32-Edit. Done = X32-Edit shows the desk live.
2. Run `scan`, `status`, `ch 1` and `meters` against the real desk. Done = names, faders and levels match what the desk shows. Fix the meter mapping if they don't.
3. Once the user describes the program (speakers, band, playback, mic count): write a channel plan, a run sheet and a pre-show checklist.

## Later / ideas
- GitHub remote: only if the user asks (D-004).
