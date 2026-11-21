# GOTCHAS

_Repeatable, non-obvious traps only. Each: symptom / cause / avoidance / verification._

Network setup traps (subnet clash with hotel Wi-Fi, hotel Wi-Fi client isolation, USB being audio-only) live in `NOTES.md` § Connecting the laptop.

## The desk never says "error"
- Symptom: you query or set a wrong address (typo, wrong zero-padding like `/ch/5` instead of `/ch/05`, `/dca/01` instead of `/dca/1`), and nothing happens. The tool shows `?` or times out.
- Cause: the X32 silently ignores OSC addresses it doesn't know.
- Avoid: copy the address format from `x32peek.py`. `set` reads the address first and refuses if it gets no answer.
- Verify: `python x32peek.py --ip <ip> ch N` shows real values, not `?`.

## Windows UDP ConnectionResetError
- Symptom: `recvfrom` raises `ConnectionResetError` (WinError 10054) on a UDP socket.
- Cause: Windows reports an ICMP "port unreachable" from an earlier send, for example when nothing is listening or the desk is off.
- Avoid: catch the error and keep reading. `X32._recv` and `cmd_scan` already do this.
- Verify: `tests/test_x32peek.py` `test_no_desk` passes.

## Meter subscription expires after 10 s
- Symptom: `meters` shows levels, then stops updating.
- Cause: X32 `/meters` (and `/xremote`) subscriptions only last about 10 s.
- Avoid: resend the subscription every 9 s (`METER_RENEW_S`).
- Verify: on the real desk, `meters` keeps updating for more than 30 s. Not yet checked on hardware.

## Meter blobs are little-endian
- Symptom: meter levels come out as huge or garbage numbers.
- Cause: OSC numbers are big-endian, but the float array inside an X32 meter blob (a count, then float32 values) is little-endian.
- Avoid: decode with `parse_meter_blob` (`<i` / `<f`).
- Verify: `test_meters` (0 dBFS on ch 1 shows as CLIP, 0.1 shows as -20).

## scan finds nothing although the desk is connected
- Symptom: `scan` prints "No X32 answered", but X32-Edit connects.
- Cause: Windows Firewall blocks Python's incoming UDP replies, or a broadcast went out on the wrong network adapter (Wi-Fi instead of Ethernet).
- Avoid: allow Python when Windows asks about the firewall, use `--subnet 192.168.0`, or skip scan and pass `--ip`.
- Verify: `python x32peek.py --ip <desk-ip> status` prints the desk name and firmware.

## Sync direction in X32-Edit
- Symptom: after connecting, the desk's mix is replaced by X32-Edit's (blank or old) settings.
- Cause: Setup → Connection → Sync Direction set to **PC -> Mixer**. With Auto Sync ticked, the sync runs on every connect in the selected direction.
- Avoid: always keep **Mixer -> PC** before Connect or Synchronize, above all on the real desk. Save a scene on the desk before connecting.
- Verify: after the sync, X32-Edit's channel names and faders match the desk.

## X32-Edit sends writes back even when syncing Mixer -> PC
- Symptom: `watch` (and `fakedesk.log`) shows a burst of a few hundred changes (trim, low cut, EQ on, faders) while X32-Edit syncs, though nobody touched anything.
- Cause: seen against `fakedesk.py` on 2026-11-21. X32-Edit wrote back the same values it had just read. Not confirmed on a real desk; it may be caused by the practice desk's incomplete `/node` replies.
- Avoid: ignore a burst at sync time. If it happens on the real desk, compare values before and after with `x32peek status`.
- Verify: on the real desk, run `status` before and after a sync and compare.

## X32-Edit stuck at "Transferring parameters... 0%"
- Symptom: the progress bar stays at 0% after Connect.
- Cause: X32-Edit syncs one `/node` request at a time and waits for each answer. A desk (or the practice desk) that doesn't answer one stalls the whole sync. On the real desk this usually means packets are being lost (network).
- Avoid: practice desk: it answers every `/node` (fixed 2026-11-21). Real desk: check the cable and the laptop IP, then Cancel and Connect again.
- Verify: the progress bar reaches 100% and the title bar shows the desk's name and IP.

## Screenshots of X32-Edit capture the wrong window
- Symptom: a PowerShell `CopyFromScreen` screenshot of X32-Edit shows the Claude app (or another window) instead.
- Cause: Windows blocks `SetForegroundWindow` from a background process, so X32-Edit stays behind other windows. X32-Edit also opens Setup as a separate top-level window, so the process's `MainWindowHandle` may point at Setup, not the mixer.
- Avoid: list the process's visible windows with `EnumWindows` and capture each one with `PrintWindow(hwnd, hdc, 2)` (PW_RENDERFULLCONTENT). This works even when the window is covered. Call `SetProcessDPIAware` first so the sizes are right. Ask the user to close Setup to see the mixer.
- Verify: the PNG shows the window title `X32 EDIT [<desk name>, IP: …]`.

## webmix page remembers its last bus, view and lock
- Symptom: a phone opens webmix on a different bus or view than expected, or stays "Musician (locked)" after a reload.
- Cause: the page keeps `wm.bus`, `wm.view`, `wm.locked` (and the PIN while engineer) in the browser's localStorage, by design, so a locked musician page survives a reload.
- Avoid: to free a locked page tap Unlock and enter the PIN, then Exit.
- Verify: the header mode reads "Engineer" or "Musician" (not "(locked)").

## Testing webmix in the browser pane
- Symptom: a `left_click_drag` on a fader doesn't change the value; clicking Engineer or Lock to bus hangs the tool.
- Cause: the pane's drag coordinates shift after a viewport resize; Engineer and Lock use blocking `prompt()` / `confirm()`.
- Avoid: move faders with scripted PointerEvents (pointerdown / pointermove / pointerup, pointerId 1) on the `.fader`; stub `window.prompt = () => "1234"` and `window.confirm = () => true` before those buttons, again after every reload.
- Verify: `S[fader.dataset.a]` changes and `python x32peek.py --ip 127.0.0.1 ch N` shows the new level.
