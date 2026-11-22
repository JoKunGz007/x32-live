# Testing without the real desk

How to practise and test x32peek / webmix on the laptop. Venue steps are in `NOTES.md`; traps in `GOTCHAS.md`.

## Practice desk
- `python fakedesk.py --demo --quiet` = a practice X32 on 127.0.0.1:10023 (fixed port, so only one at a time). It writes `fakedesk.log` in the repo unless given `--log`; anything it doesn't know is listed there.
- Then `python webmix.py --ip 127.0.0.1 --allow-write --pin 1234` and open http://127.0.0.1:8032 (phones on the same Wi-Fi: the address the bridge prints).
- A second bridge for an agent or a screenshot run: same fakedesk, own page port, e.g. `python webmix.py --ip 127.0.0.1 --http-port 8044 --host 127.0.0.1 --pin 4242`. Don't stop the user's bridge on 8032.
- Demo USB stick: folder "Show" with 4 entries; record then stop adds a file. Scene snapshots leave out `/-libs`, `/-usb` and tape values.

## Unit tests
- Full suite: `python -m unittest discover -s tests` (~180 s). webmix only: `python -m unittest tests.test_webmix` (~160 s). Both exceed the 120 s shell default: run in the background.

## Screenshots and JS-error check
- `python tools/webmix_shot.py <url> <tag> --pin <PIN> --view <tab> [--sub eq] [--sizes 375x812,768x1024,1024x768] [--out shots]` drives headless Edge, saves `<tag>-<width>.png`, prints scrollWidth vs clientWidth (equal = no sideways scroll) and any JS errors. Without `--pin` the page is the musician view. `shots/` is git-ignored.
- Browser pane (`x32-ui-checker`): engineer login needs the `wm.pin` localStorage workaround, and clicks need care at phone sizes (`GOTCHAS.md` § Browser pane).

## Generated code
- `webmix/js/fx.js` `TABLE` is generated from `docs/x32-osc-reference.md` §3.4: change the doc and regenerate, don't hand-edit (the generator was a scratch script; re-create it if needed).
