"""Network speed: counting, the card, what you can say. No internet needed: the speed test talks to a small server here."""
import http.server, json, sys, tempfile, threading, time, types
from datetime import date, datetime, timedelta
from pathlib import Path
import cards, home, netspeed as n
ok = bad = 0
def check(what, got, want=True):
    global ok, bad
    if got == want: ok += 1
    else: bad += 1; print("FAIL ", what, "\n      got", got, "\n      want", want)
T = Path(tempfile.mkdtemp()); check("the book is not in OneDrive", "onedrive" in str(n.BOOK).lower(), False)
a = n.counters(); time.sleep(0.2); b = n.counters()
check("Windows' counters only grow", a is None or (b[0] == a[0] and b[1] >= a[1] and b[2] >= a[2]))
# ---- counting
noon = datetime.combine(date.today(), datetime.min.time()).timestamp() + 43200; feed = []
m = n.Meter(T / "a.json", lambda: feed.pop(0), lambda *_: None); m.saved = noon
def see(c, at): feed.append(c); m.look(noon + at); return m.down[-1], m.up[-1]
check("first look: no speed", see((1, 1000, 100), 0), (0, 0)); check("one second", see((1, 501000, 50100), 1), (500000, 50000)); check("two seconds", see((1, 1501000, 50100), 3), (500000, 0))
check("another adapter: no jump", see((2, 9e9, 9e9), 4), (0, 0)); check("counters start again: nothing", see((2, 5, 5), 5), (0, 0)); check("slept: no speed", see((2, 1000005, 5), 3000), (0, 0))
check("but counted for the day", m.days[date.today().isoformat()], [500000 + 1000000 + 1000000, 50000]); see(None, 3001); check("no internet", (m.now()["on"], m.now()["down"]), (False, 0.0))
see((2, 1000005, 5), 3002); check("back again: no jump", m.down[-1], 0.0); check("always a minute", (len(m.now()["downs"]), len(m.now()["ups"])), (60, 60))
m.days["2020-01-01"] = [1, 1]; m.last = {"down": 1e7, "up": 1e6, "ping": 20, "at": noon}; m.save(noon); k = n.Meter(T / "a.json", lambda: None); check("kept, old days not", (k.days, k.last["ping"]), ({date.today().isoformat(): [2500000, 50000]}, 20))
(T / "b.json").write_text("{broken"); check("a broken book", n.Meter(T / "b.json").days, {})
# ---- words
check("short", [n.short(x) for x in (0, 1500, 999_400, 999_600, 2.43e6, 99.94e6, 123e6)], [("0", "KB/s"), ("2", "KB/s"), ("999", "KB/s"), ("1.0", "MB/s"), ("2.4", "MB/s"), ("99.9", "MB/s"), ("123", "MB/s")])
check("size", [n.size(x) for x in (0, 290e6, 999.6e6, 1.5e9, 120e9)], [("0", "MB"), ("290", "MB"), ("1.0", "GB"), ("1.5", "GB"), ("120", "GB")]); check("aloud", n.aloud(2.43e6), "2.4 megabytes a second")
check("verdict", n.verdict({"down": 12.7e6, "up": 6.9e6, "ping": 40}), "13 megabits a second down, 6.9 up. Good for HD video and calls."); check("late answers", "stutter" in n.verdict({"down": 9e7, "up": 1e7, "ping": 400}))
class B(n.NetSpeed):
    def __init__(s): s.meter = n.Meter(T / "c.json", lambda: (1, 0, 0), lambda *_: None); s.meter.look(); s.out, s.shown, s.tests = [], [], []; s.ui = types.SimpleNamespace(set=lambda **k: s.shown.append(k))
    def reply(s, t, **k): s.out.append(t)
    def speed_test(s, aloud_=False): s.tests.append(aloud_)
for t in ("how fast is my internet", "how slow is the wifi", "test my internet speed", "run a speed test", "speed test", "internet speed test", "what is the speed of my internet", "why is my internet so slow", "check my internet speed", "how good is my connection right now"):
    b = B(); check(f"test: {t}", (b.speed_request(t), b.tests), (True, [True]))
for t in ("network speed", "show my network speed", "what's my internet speed", "internet usage", "show me the network traffic", "show the current internet speed"):
    b = B(); check(f"show: {t}", (b.speed_request(t), b.tests, bool(b.shown and b.shown[0]["sheet"]["net"])), (True, [], True))
for t, w in (("how much data did i use today", "0 megabytes so far today"), ("how much internet have i used", "0 megabytes so far today"), ("how much data did i use yesterday", "0 megabytes yesterday")):
    b = B(); check(f"used: {t}", (b.speed_request(t), b.out and b.out[0].startswith(w)), (True, True))
for t in ("connect to the wifi", "is the internet working", "what networks are available", "speak faster", "make the video faster", "turn off wifi", "test my microphone", "how fast is a cheetah", "what is the internet", "show my data folder", "how much money did i use today", "check my email", "how much data is on my disk"):
    b = B(); check(f"not for him: {t}", (b.speed_request(t), b.out, b.tests), (False, [], []))
# ---- the real test, against a server here
class S(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"; bad = False
    def handle(s):
        try: super().handle()
        except OSError: pass
    def log_message(s, *_): pass
    def do_GET(s):
        size_ = min(int(s.path.split("=")[1]), 2_000_000); s.send_response(500 if S.bad and size_ else 200); s.send_header("Content-Length", str(size_)); s.end_headers()
        try: s.wfile.write(bytes(size_))
        except OSError: pass
    def do_POST(s): s.rfile.read(int(s.headers["Content-Length"])); s.send_response(200); s.send_header("Content-Length", "0"); s.end_headers()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), S); threading.Thread(target=srv.serve_forever, daemon=True).start()
n.http.client.HTTPSConnection = n.http.client.HTTPConnection; host = f"127.0.0.1:{srv.server_port}"
check("down", n._rate(False, 1.6, 10**12, host) > 1e6); check("up", n._rate(True, 1.6, 10**12, host) > 1e6)
t = time.time(); n._rate(False, 30, 5_000_000, host); check("stops at the most it may use", time.time() - t < 5)
S.bad = True; check("refused: nothing measured", n._rate(False, 1.2, 10**9, host), 0.0); srv.shutdown(); srv.server_close()
try: n.measure(host="127.0.0.1:9"); check("nobody there", False)
except OSError: check("nobody there", True)
class R(B):
    speed_test = n.NetSpeed.speed_test
    def background(s, w, work): s.out.append(w); work()
keep, n.measure = n.measure, lambda say: (say("down"), {"down": 2e7, "up": 5e6, "ping": 30, "at": noon})[1]
r = R(); r.speed_test(True); check("asked: measured, kept, shown, said", (r.meter.last["down"], r.meter.testing, bool(r.shown[-1]["sheet"]["net"]), r.out[-1]), (2e7, "", True, "20 megabits a second down, 5.0 up. Good for HD video and calls."))
r = R(); r.meter.testing = "up"; r.speed_test(True); check("one at a time", r.out, [])
def no(say): raise OSError("x")
n.measure = no; r = R(); r.speed_test(True); check("offline", (r.meter.testing, r.out[-1]), ("", "I can't reach the speed test. Is the internet working?"))
# ---- the card
for s in (1.0, 1.5):
    P = lambda v: round(v * s); base = {"n": 1, "on": True, "down": 2.43e6, "up": 184e3, "downs": [1e6] * 60, "ups": [0.0] * 60, "today": [99e9, 99e9], "last": {"down": 912e6, "up": 940e6, "ping": 160, "at": noon}, "testing": ""}
    for name, now in (("full", base), ("first time", {**base, "last": None}), ("testing", {**base, "testing": "down"}), ("offline", {**base, "on": False}), ("nothing", None)):
        do = lambda: None; c = cards.net(P, now, do, None, None, home.WIDE); W, H = c["img"].size
        check(f"{name} at {s}: button inside", (len(c["hits"]), all(0 <= x0 < x1 <= W and 0 <= y0 < y1 <= H for (x0, y0, x1, y1), _ in c["hits"])), (0 if name == "testing" else 1, True))
    check("quick to draw", min((lambda t: (cards.net(P, base, do, None, None, home.WIDE), time.perf_counter() - t)[1])(time.perf_counter()) for _ in range(5)) < 0.06)
    tabs = [x for x, a in home.with_tabs(P, c, "net", None, None, 0)["hits"] if isinstance(a, tuple) and a[0] == "tab"]
    check("nine tabs, none over another, all inside", (len(tabs), all(x[2] <= y[0] for x, y in zip(tabs, tabs[1:])), tabs[0][0] >= 0 and tabs[-1][2] <= P(home.WIDE)), (9, True, True))
print(f"{ok}/{ok + bad} passed"); sys.exit(bool(bad))
