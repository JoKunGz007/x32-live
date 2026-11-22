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
- After every navigate/reload: helpers you injected (e.g. a drag helper) and the prompt stub are gone, and the page is back to Musician. Stub `prompt`, wait until `#mode` starts with "Musician" (it reads "Musician · writes on"), then click `#rolebtn`; an earlier click does nothing. `nav#tabs` stays hidden until Engineer.
- Faders have a non-linear curve (0.5 → 0.7 of the track is -2 → +6.6 dB): use small drags. The same PointerEvent drag works on `.knob` (vertical).
- `javascript_tool`: no top-level `return`; make the last expression the result.
- Meter fills grow in width on phones and in height from 700 px up; measure both when checking movement. Aux meters stay at 0 on fakedesk (it only animates named channels in banks 0/1).
- Scene save and overwrite show the same toast: check the scene list or desk state, not the toast.

## webmix bind owned by a box that gets redrawn
- Symptom: a part of the page stops following the desk after its first redraw (seen in FX: after a type change and back, the knobs stayed generic).
- Cause: `C.dispose(box)` also releases binds owned by `box` itself, not only its children.
- Avoid: own a bind on an element that outlives the redraw (fx.js owns the type bind on `top`, detail.js owns the source bind on `ha` and redraws `inner`).

## webmix load stalls on an address the desk doesn't have
- Symptom: "Reading the desk…" never finishes; the bridge keeps retrying a few addresses.
- Cause: the X32 ignores queries for unknown addresses (see "The desk never says error"), so a core address that doesn't exist never gets a reply.
- Avoid: the bridge's core set may only contain addresses `x32map.py` lists (e.g. `/main/m/mix/pan` and `mtx` pan don't exist).
- Verify: the bridge log prints "ready" within ~5 s against `fakedesk.py`.

## Long heredocs in the Bash tool break on quotes
- Symptom: a subagent's `cat <<'EOF'` with many quotes fails with a shell parse error.
- Avoid: write the file with the Write tool, then run it.

## webmix serves only known static files
- Symptom: a new page file returns 404.
- Cause: `webmix.py` `STATIC_RE` serves only `webmix/index.html`, `css/*.css`, `js/*.js` with lower-case names (path-traversal guard).
- Avoid: keep new files in those folders and name patterns, or widen `STATIC_RE` with a test.

## webmix `get` is refused whole for one unknown address
- Symptom: a tab stays empty; the page shows an `err` toast.
- Cause: the bridge refuses a `{t:"get"}` if any address isn't in `x32map.py`.
- Avoid: `want()` only x32map addresses.

## webmix page waits for the bridge's bus reply
- Symptom: changing the bus on the page doesn't redraw.
- Cause: the remount is triggered by the bridge's `hello` reply; setting `bus` locally first hides the change.

## webmix FX parameter writes depend on the slot's type
- Symptom: an FX enum setting (e.g. DLY Mode) is refused with an `err` toast.
- Cause: `x32map.coerce` types `/fx/N/par/PP` by the slot's `/fx/N/type` from bridge state; only DLY's int pars are listed (`FX_INT_PARS`), everything else is float 0..1. If the type was never read, an int par is refused; on undocumented types an enum par would get a float.
- Also: FX type numbers differ between slots 1–4 and 5–8 (`FX_TYPES_1_4` / `FX_TYPES_5_8`), so type 0 on slots 5–8 is Dual GEQ, not Hall.

## webmix gain-reduction bars read 0 on the practice desk
- Cause: a GR value of -90 dB means "no reading" (fakedesk sends zeros, or the bank hasn't arrived), and is drawn as no reduction.


## Headless Edge pauses redraws
- Symptom: graphs don't update in a headless smoke check.
- Avoid: the Detail graphs also redraw on a 60 ms timer; don't take a frozen headless screenshot as a page bug.

## OSC doc text uses a typographic hyphen in link addresses
- Symptom: a link address copied from the PDF text never matches.
- Cause: the PDF text prints U+2010 in `/config/buslink/1-2` etc.; the wire uses an ASCII hyphen (p.76 trace).

## The desk's TALK buttons are not `/config/talk/enable`
- The TALK A/B buttons are `/-stat/talk/A|B` (0/1, p.65); `/config/talk/enable` is a separate setting.

## Library slot numbers are off by one between list and load (unverified)
- `/-libs/<kind>/001..100` lists presets; `/load`, `/save`, `/delete` take 000..099. webmix assumes slot N = `/-libs/<kind>/N+1`.
- Verify on the real desk before the first library load: compare `/-libs/ch/001/pos` and a loaded preset.

## USB recorder transport is driven by writing `/-stat/tape/state` (unverified)
- The doc doesn't say a write to it drives the recorder. Try it with a spare stick, not during a show.

## sed eats `\u` in replacements
- Symptom: a JS escape like `·` turns into `U00b7` after a `sed` edit.
- Avoid: make edits containing JS escapes with Python (raw strings) or the Edit tool, not `sed`.

## webmix page doesn't get its own USB transport write back
- The bridge doesn't echo a page's own write to that page, so `usb.js` sets `/-stat/tape/state` locally after a transport press.

## Smoke-test ports shared between agents
- Symptom: a test page writes to someone else's practice desk.
- Cause: a busy UDP port makes `fakedesk.py` quit silently, and the bridge then talks to whatever desk owns that port.
- Avoid: give each parallel agent its own ports and check they are free before starting.

## CDP `Runtime.evaluate` keeps top-level `const`
- Symptom: a second snippet with `const i` throws "already declared".
- Avoid: wrap test snippets in `{ }` or an async IIFE.

## Browser pane: no `prompt()`, so no engineer PIN
- Symptom: the ENGINEER button does nothing in the browser pane; the console says "prompt() is not supported".
- Avoid: run `localStorage.setItem("wm.pin","1234")` (the bridge's PIN) and reload; `removeItem` afterwards.

## Browser pane: click coordinates are not CSS pixels
- Symptom: a tap at a phone-size viewport hits the button next to the one meant (MON tapped TALK B).
- Cause: screenshots report their own coordinate frame (e.g. 469x1015 for a 375x812 viewport).
- Avoid: click by `ref`, or scale by frame/viewport. The pane's "desktop" preset is ~400 px wide; use a custom 1280x800 for laptop.

## webmix CSS: `main.view` beats `.home`
- Symptom: a Home layout rule has no effect.
- Cause: `main.view { display: flex }` is more specific than `.home`.
- Avoid: write `main.view.home`. Also: `webmix/css/*` are CRLF; multi-line replace scripts fail silently on them.
