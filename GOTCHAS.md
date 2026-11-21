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
