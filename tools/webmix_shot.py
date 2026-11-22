"""Headless-Edge screenshots of webmix, plus a JS-error and sideways-scroll check.

Stdlib only; drives Edge over the DevTools protocol. Point it at a bridge running
against fakedesk.py (never the real desk), e.g. a second bridge on its own port:
    python webmix.py --ip 127.0.0.1 --http-port 8044 --pin 4242
    python tools/webmix_shot.py http://127.0.0.1:8044 home --pin 4242 --view home
    python tools/webmix_shot.py http://127.0.0.1:8044 detail-eq --pin 4242 --view detail --sub eq
Without --pin the page stays in the musician view. Prints, per size, the page's
scrollWidth vs clientWidth (equal = no sideways scroll) and finally any JS errors.
"""
import argparse, base64, json, os, socket, struct, subprocess, tempfile, time, urllib.request

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("url")
ap.add_argument("tag", help="file name prefix, e.g. home -> home-375.png")
ap.add_argument("--pin", default="", help="engineer PIN of the bridge (stored in localStorage wm.pin)")
ap.add_argument("--view", default="home", help="tab to open (localStorage wm.view)")
ap.add_argument("--sub", default="", help="Detail sub-section (localStorage wm.detsub), e.g. eq, dyn, tools")
ap.add_argument("--sizes", default="375x812,768x1024,1024x768")
ap.add_argument("--out", default="shots", help="output folder (default ./shots)")
ap.add_argument("--port", type=int, default=9333, help="DevTools port for Edge")
a = ap.parse_args()
sizes = [tuple(int(v) for v in s.split("x")) for s in a.sizes.split(",")]
os.makedirs(a.out, exist_ok=True)
prof = tempfile.mkdtemp(prefix="webmix-edge-")
p = subprocess.Popen([EDGE, "--headless=new", "--disable-gpu", f"--remote-debugging-port={a.port}",
                      f"--user-data-dir={prof}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(50):
        try:
            tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{a.port}/json")); break
        except Exception:
            time.sleep(.3)
    ws = [t for t in tabs if t["type"] == "page"][0]["webSocketDebuggerUrl"]
    s = socket.create_connection(("127.0.0.1", a.port)); path = ws.split(str(a.port), 1)[1]
    s.sendall((f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{a.port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
    buf = b""
    while b"\r\n\r\n" not in buf:
        buf += s.recv(4096)
    buf = buf.split(b"\r\n\r\n", 1)[1]

    def send(o):
        d = json.dumps(o).encode(); h = bytearray([0x81]); n = len(d)
        if n < 126: h.append(0x80 | n)
        elif n < 65536: h.append(0x80 | 126); h += struct.pack(">H", n)
        else: h.append(0x80 | 127); h += struct.pack(">Q", n)
        m = b"\x01\x02\x03\x04"; s.sendall(bytes(h) + m + bytes(b ^ m[i % 4] for i, b in enumerate(d)))

    def rd(n):
        global buf
        while len(buf) < n:
            buf += s.recv(65536)
        r, buf = buf[:n], buf[n:]; return r

    def recv():
        data = b""
        while True:
            b0, b1 = rd(2); n = b1 & 127
            if n == 126: n = struct.unpack(">H", rd(2))[0]
            elif n == 127: n = struct.unpack(">Q", rd(8))[0]
            data += rd(n)
            if b0 & 0x80: return json.loads(data)

    nid = [0]; errs = []

    def call(m, **pr):
        nid[0] += 1; i = nid[0]; send({"id": i, "method": m, "params": pr})
        while True:
            r = recv()
            if r.get("method") == "Runtime.exceptionThrown":
                errs.append(r["params"]["exceptionDetails"].get("exception", {}).get("description", "exc"))
            if r.get("method") == "Runtime.consoleAPICalled" and r["params"]["type"] == "error":
                errs.append(str(r["params"]["args"])[:200])
            if r.get("id") == i: return r.get("result", {})

    call("Runtime.enable"); call("Page.enable")
    setls = ('localStorage.setItem("wm.view",%s);localStorage.setItem("wm.detsub",%s);' % (json.dumps(a.view), json.dumps(a.sub))
             + ('localStorage.setItem("wm.pin",%s)' % json.dumps(a.pin) if a.pin else 'localStorage.removeItem("wm.pin")'))
    for w, h in sizes:
        call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=2, mobile=(w < 500))
        call("Page.navigate", url=a.url); time.sleep(1.5)
        call("Runtime.evaluate", expression=setls); call("Page.navigate", url=a.url); time.sleep(3.5)
        r = call("Runtime.evaluate", returnByValue=True, expression=
                 "JSON.stringify({sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth})")
        print(w, h, r["result"].get("value"))
        shot = call("Page.captureScreenshot", format="png")
        fn = os.path.join(a.out, f"{a.tag}-{w}.png")
        open(fn, "wb").write(base64.b64decode(shot["data"])); print("  ->", fn)
    print("errors:", errs or "none")
finally:
    p.terminate()
