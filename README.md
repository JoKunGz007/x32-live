# x32-live

Tools and notes for running live sound on a Behringer X32 from a Windows laptop. I built them for the
Intania Music Club's X32 Rack at Chulalongkorn University, where I mix the club's concerts. `webmix` is
meant to replace Behringer's iPad mixer app, which was removed from the App Store.

The code was written with Claude Code. My part was deciding what each tool should do, testing it against
the practice desk and the real one, and making the calls during shows. `x32peek` ran on the real desk at
the club's shows on 21-22 Nov 2026.

- `x32peek.py`: read-only status over the X32's OSC interface (UDP 10023), standard-library Python only.
  - `python x32peek.py scan` (add `--subnet 192.168.0` to sweep a subnet) finds the desk.
  - `python x32peek.py --ip <desk-ip> status`: names, faders, mutes, sources for ch 1-32, aux, buses, DCAs, main.
  - `python x32peek.py --ip <desk-ip> ch 5`: one channel (source, gain, phantom, low cut, fader, pan, DCAs, bus sends).
  - `python x32peek.py --ip <desk-ip> meters`: live input levels (Ctrl+C to stop).
  - `python x32peek.py --ip <desk-ip> watch`: prints each change as it happens, from the desk, X32-Edit or a tablet ("Ch 03 (Vox 3) MUTED"). It only listens (Ctrl+C to stop; `--all` also shows desk screen noise).
  - The only write is `set <address> <i|f|s> <value>`, which refuses without `--allow-write`. During a show, use it only after the person running the show says yes to that one change.
  - Tests (offline, fake desk on 127.0.0.1): `python -m unittest discover -s tests -v`. `scan`, `status`, `meters` and `watch` work on the real desk (2026-11-21, `NOTES.md`).
- `fakedesk.py`: a practice X32 on this laptop. Run `python fakedesk.py --demo`, then connect X32-Edit to `127.0.0.1` (Setup → Connection, sync Mixer → PC) and/or run `python x32peek.py --ip 127.0.0.1 watch`. It stores common mixer values, answers X32-Edit's full sync, passes changes on to other connected apps, and sends made-up meter levels. Anything it doesn't know is listed in `fakedesk.log`.
- `webmix.py`: browser mixer for phones/tablets on the venue Wi-Fi: a full mixer for the engineer behind a PIN (Home, Detail, FX, Scenes, Meters, Routing, USB, talkback and monitor; M32-Mix look, D-011) and locked in-ear send pages for musicians; read-only unless `--allow-write`. Not yet used on the real desk. `python webmix.py --ip <desk-ip>`, then open the printed address. Venue steps in `NOTES.md` § webmix at the venue.
- Testing without the desk (practice desk, unit tests, `tools/webmix_shot.py` screenshots): `docs/testing.md`.
- Control apps: Behringer X32-Edit for Windows (official, free; the version must match the desk firmware), or Mixing Station (paid).
- Connection: Ethernet from the X32 to the laptop with a manual IP in the desk's subnet and no gateway, so internet stays on Wi-Fi. See `NOTES.md`.
