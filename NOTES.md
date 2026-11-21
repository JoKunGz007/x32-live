# Notes

## Connecting the laptop (2026-11-21)
- X32 remote control is network only (OSC over UDP 10023); its USB port is audio, not control.
- Cable: X32 Ethernet -> laptop (or a USB-C Ethernet adapter). X32 Setup -> Network shows its IP (often 192.168.0.64 by default; check).
- Laptop Ethernet: manual IP in the same subnet (e.g. 192.168.0.100 / 255.255.255.0), gateway and DNS empty, so internet stays on Wi-Fi. If the hotel Wi-Fi is also 192.168.0.x, move the X32 to e.g. 10.10.10.64.
- Or a small router: X32 on its LAN port, laptop / iPad (X32-Mix) on its Wi-Fi. Don't put the X32 on hotel Wi-Fi (client isolation is common).
- Before the gig: note the desk firmware, get the matching X32-Edit, test-connect early, save a scene before changing anything.

## X32-Edit download (official)
- Page: behringer.com X32 product page (0603-ACE). Windows build: `X32-Edit_PC_4.4.zip` on cdn-media.empowertribe.com (Music Tribe, Behringer's parent), for firmware 4.x (current 4.15).
- Downloaded 2026-11-21 to `C:\Users\jozak\Downloads\X32-Edit_4.4\`: zip 9,296,137 bytes, sha256 `af32f032f21a1f84c7e51817bb708ea41d1481698ffc5ca49b7e46df202b1d68`. Contents: `X32-Edit.exe` (16.8 MB, Authenticode valid, signed by Empower Tribe Innovations DE GmbH, a Music Tribe company) and the v4.4 release notes PDF, extracted to `extracted\`.

## Venue network (2026-11-21, checked)
- Desk: X32 Rack "X32-IMC", firmware 4.09, at 192.168.50.94 on the ASUS_58 router (no internet). Laptop gets 192.168.50.240 by DHCP.
- Internet stays on iPhone USB tethering ("Ethernet 3", 172.20.10.x) at the same time: Windows picks it on its own (interface metric 25 vs Wi-Fi 30), no setting changed.
- The user mixes from the iPad (X32-Mix) on ASUS_58; the laptop only reads.

## x32peek on the real desk (2026-11-21)
- `scan --subnet 192.168.50`, `status`, `meters` and `watch` all work against the real desk. `watch` showed an iPad mute (Ch 13) as one line.
- Meter layout (`/meters/1`, first 32 values = input channels) looks right: Ch 1–16 sit at the analog noise floor, 17–32 at -128. Not yet confirmed with a real signal on a known channel.
- Output routing in this scene: Out 1–6 = Bus 1–6, Out 7/8 = Matrix 1/2 (stereo-linked, fed from Main LR, so Out 7 = L, Out 8 = R), Out 9–16 = Bus 9–16 / Matrix, Aux out 1/2 = Bus 7/8. Read with plain `/outputs/main/NN/src` queries (src index: 0 Off, 1–3 Main L/R/M, 4–19 Bus 1–16, 20–25 Matrix 1–6).
- Meters `/meters/2` (49 values): 0–15 Bus 1–16, 16–21 Matrix 1–6, 22–23 Main L/R, 24 Mono, then gain-reduction values. Matches the desk (Matrix 1/2 = Main L/R, Bus 16 silent).
- Changes made from the laptop during the show, each with the user's yes (2026-11-21): DCA 7 fader 0 dB, named "Guitar", Ch 10 GT and Ch 13 Gt2 added to it (`/ch/NN/grp/dca` 10 → 74, still on DCA 2 and 4). GT/Gt2 are one stereo guitar (L/R); its right output arrives ~7 dB weaker, evened out with faders (GT +3, Gt2 +10). Not saved to a scene yet.
- Also during the break, with the user's yes: bass (Ch 9) send tap to every ear pair (`/ch/09/mix/01|03|05|07/type`) PRE (3) → `<-EQ` (1), so the PA EQ and compressor no longer reach the in-ears. The tap is per bus pair (stored on the odd bus). Undo = set back to 3. Bassist = Ear Jedi (Bus 3).
- In-ears in use tonight: Ear Pi (Bus/Out 2), Ear Jedi (3), Ear Kaopun (4), Ear Vocal (6). With the user's yes, all four now have the same limiter as Kaopun: comp 100:1, threshold -7 dB, attack/release unchanged (Jedi and Vocal were off at 3:1/0 dB; Pi was on at 0 dB).
- If `scan` finds nothing but X32-Edit connects, allow Python through Windows Firewall or pass `--ip` directly.

## Phone/tablet mixing apps (2026-11-21)
- X32-Mix (iPad) is no longer in the App Store, hence `webmix.py` (D-008).
- Mixing Station (iOS/Android/desktop, paid, supports X32): its Pro edition can restrict a device to chosen mix buses ("permissions" on the connection screen), for personal in-ear mixing. Source: a ProSoundWeb forum thread and a Mixing Station Pro manual found by web search; not tried here.

## webmix at the venue (D-008)
- Laptop on ASUS_58 Wi-Fi (gets 192.168.50.240). Start: `python webmix.py --ip 192.168.50.94` (read-only), or add `--allow-write` so pages can move faders and mutes. Add `--pin NNNN` for a fixed engineer PIN; without it a random PIN is printed at start.
- Windows asks to allow Python through the firewall the first time: allow it on Private networks, or phones can't reach the page.
- Phones/tablets on ASUS_58 open `http://192.168.50.240:8032` (the bridge also prints every address it serves on). Without the PIN a page can change only its chosen bus's sends (in-ear mix). To hand a phone to a musician: Engineer → PIN, Sends, pick their bus, **Lock to bus**; the PIN unlocks it again.
- Practice first on the laptop: `python fakedesk.py --demo --quiet`, then `python webmix.py --ip 127.0.0.1 --allow-write --pin 1234`, open http://127.0.0.1:8032.
- With `--allow-write` every page change goes to the desk: during a show only with the user's yes (D-001).
- `fakedesk.py` writes `fakedesk.log` in the repo unless given `--log`.
- JS error check without the browser pane: headless Edge + DevTools protocol (stdlib WebSocket). Scratchpad scripts, not in the repo: `allsmoke.py` (every tab, 3 sizes, write and read-only, 2026-11-22), `det_smoke.py`, `fx_smoke.py`, `smoke2.py` (per tab).
- `webmix/js/fx.js` `TABLE` is generated from `docs/x32-osc-reference.md` §3.4: change the doc and regenerate, don't hand-edit (the generator was a scratch script; re-create it if needed).
- fakedesk demo USB stick: folder "Show" with 4 entries; record then stop adds a file. Scene snapshots leave out `/-libs`, `/-usb` and tape values.
- V3 on the real desk, still to check: library slot numbering (N vs N+1), whether writing `/-stat/tape/state` drives the recorder, FX P1A/P1A2 type strings (the doc has an extra `f`); which talkback `destmap` bit is which destination; whether the desk accepts OSC writes to scene/show safes; whether it pushes the copied settings after a channel link (the bridge re-reads both strips after 0.5 s).
- V2 on the real desk, still to check: names/faders/meters match; after an FX type change, does the desk push the new par values or is the bridge's re-read needed; after a scene recall, does `/xremote` push the changes; meter bank 4 offsets (outputs 40, P16 56, aux sends 72, AES 78, monitor 80) and bank 2 past 24 are unconfirmed; GEQ band centres and Master range; `/-show/prepos/current` may be a page cursor, not the loaded scene.
