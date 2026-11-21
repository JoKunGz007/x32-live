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

## x32peek on the real desk (untested so far)
- Meter layout assumed: `/meters/1` blob, first 32 values = input channels. If levels look wrong at the venue, check this first.
- If `scan` finds nothing but X32-Edit connects, allow Python through Windows Firewall or pass `--ip` directly.
