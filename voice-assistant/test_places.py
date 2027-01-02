"""Buddy on the edges: dragged, let go, held, pulled off, sent home.      .venv/Scripts/python.exe test_places.py      (drawn off screen)"""
import ctypes
import queue
import random
import sys
import time
import types

import numpy as np

ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
import bubble
import extras
import goo
import notch
class L:
    def __init__(s, name, *a, **k): s.name, s.hwnd, s.shown, s.pic = name, 0, False, None
    def paint(s, im, x, y): s.pic, s.shown = (im.copy(), x, y), True
    def hide(s): s.shown = False
    def raise_top(s): pass
    def let_clicks_through(s, *a): pass
    def hide_from_recordings(s, *a): pass
mouse, clock, down = [960, 700], [time.time()], [0]
notch.Layer = L; notch.busy_screen = lambda: False
notch.GetCursorPos = lambda p: (setattr(p._obj, "x", int(mouse[0])), setattr(p._obj, "y", int(mouse[1])))
notch.SetCapture = notch.ReleaseCapture = lambda *a: 0
notch.GetAsyncKeyState = lambda k: 0                           # not the real mouse button and Ctrl of whoever works here meanwhile
notch.time = types.SimpleNamespace(time=lambda: clock[0], sleep=time.sleep)
SC = [{"full": (0, 0, 1920, 1080), "work": (0, 0, 1920, 1080), "primary": True}]
notch.screen.monitors = lambda: SC; notch.screen.real = lambda w: next(((m.get("real") or (m["full"][:2], 1.0)) for m in SC if m["full"][0] <= (w[0]+w[2])//2 < m["full"][2] and m["full"][1] <= (w[1]+w[3])//2 < m["full"][3]), (w[:2], 1.0))
b = types.SimpleNamespace(ui_q=queue.Queue(), jobs=queue.Queue(), state="idle", mem={}, pending=None, following=False, bars=(0,)*4, voice=types.SimpleNamespace(bars=(0,)*4), live=lambda: None, timer_now=lambda: None, phone_rows=lambda *_: None, poke=lambda: None,
  desk=types.SimpleNamespace(state={"net": 4}, song=lambda: None, lyric=lambda: None, lyrics_on=False))
n = notch.NotchWindow(b, {"recent_app": False, "side_notch": False, "left_notch": False}, lambda: (86, False))
n.reduced = False; n._taskbar = lambda: 0
n.set(mood="awake", bubble=None)
DT = 1 / 60
def tick(k=1, move=None):
    for i in range(k):
        clock[0] += DT
        if move: mouse[0] += move[0]; mouse[1] += move[1]; n._message(0x0200, 1, 0)
        n.tick()
def press():
    x0, y0, x1, y1 = n.box; mouse[:] = [(x0 + x1) // 2, (y0 + y1) // 2]; n._message(0x0201, 1, 0)
def release(): n._message(0x0202, 0, 0)
def to(x, y, frames):
    dx, dy = (x - mouse[0]) / frames, (y - mouse[1]) / frames
    tick(frames, (dx, dy))


bad = total = 0
logs = []
n.log = logs.append


def check(name, ok, detail=""):
    global bad, total
    total += 1
    if not ok:
        bad += 1
        print("FAIL ", name, detail)


def shape():
    f, x, y = n.layer.pic
    return np.asarray(f.getchannel("A"), dtype=np.int16), x, y


def drop(x, y, frames=20):
    press(); to(x, y, frames); release()


random.seed(5)
tick(60)
check("starts at the top middle", n.place == goo.HOME and not n.away and n.box[1] == 0 and abs((n.box[0] + n.box[2]) / 2 - 960) <= 1, n.box)

SPOTS = {"top": (700, 40, (0, -1)), "bottom": (900, 1050, (0, 1)), "left": (60, 500, (-1, 0)), "right": (1880, 600, (1, 0)), "top left": (60, 30, (-1, -1)),
         "top right": (1880, 30, (1, -1)), "bottom left": (60, 1060, (-1, 1)), "bottom right": (1880, 1060, (1, 1)), "air": (960, 520, (0, 0))}
for name, (x, y, want) in SPOTS.items():
    drop(x, y)
    mouse[:] = [960, 300] if y > 540 else [960, 900]
    check(f"{name}: takes it", n.place == want, n.place)
    worst, last, lengths = 0, None, 0
    for i in range(90):
        tick()
        lengths += n.goo.on
        if not n.goo.on and last is not None:
            a, ax, ay = last
            b_, bx, by = shape()
            if i and was_on:                                 # the liquid's last picture and the still one: the same
                full = [np.zeros((1120, 2000), np.int16) for _ in "ab"]
                for f_, (m, mx, my) in zip(full, ((a, ax, ay), (b_, bx, by))):
                    f_[my + 20:my + 20 + m.shape[0], mx + 20:mx + 20 + m.shape[1]] = m
                worst = max(worst, int(np.abs(full[0] - full[1]).max()))
        was_on, last = n.goo.on, shape()
    check(f"{name}: still after a second and a half", not n.goo.on and lengths < 70, lengths)
    check(f"{name}: no jump at the end", worst < 90, worst)
    x0, y0, x1, y1 = n.box
    check(f"{name}: on its edges", (want[0] >= 0 or x0 == 0) and (want[0] <= 0 or x1 == 1920) and (want[1] >= 0 or y0 == 0) and (want[1] <= 0 or y1 == 1080) and x0 >= 0 and y0 >= 0 and x1 <= 1920 and y1 <= 1080, n.box)
    check(f"{name}: standing strip only on the sides", (x1 - x0 < y1 - y0) == (want in ((-1, 0), (1, 0))), n.box)
    a, ax, ay = shape()
    check(f"{name}: one piece, black in the middle", a[a.shape[0] // 2, a.shape[1] // 2] == 255)

    for view, kw in (("words", {"mood": "listen", "bubble": None}), ("card", {"mood": "happy", "bubble": 'You: "what is new"\n\n' + "A long answer that needs more than one line to be read. " * 5}),
                     ("list", {"bubble": None, "mood": "happy", "sheet": {"title": "Results", "rows": [(f"Row {i}", lambda: 0, None) for i in range(6)], "buttons": [], "stay": 30}})):
        mouse[:] = [960, 300] if y > 540 else [960, 900]
        b.state = "reply" if view == "card" else "idle"
        n.set(**kw)
        tick(70)
        x0, y0, x1, y1 = n.box
        check(f"{name}, {view}: whole on the screen", x0 >= 0 and y0 >= 0 and x1 <= 1920 and y1 <= 1080 and n.place == want, n.box)
        check(f"{name}, {view}: has its size", (x1 - x0, y1 - y0) == (n.content["w"], n.content["h"]), (n.box, n.content["w"], n.content["h"]))
        f, fx, fy = n.layer.pic
        got = f.convert("RGB").crop((n.box[0] - fx, n.box[1] - fy, n.box[2] - fx, n.box[3] - fy))
        if view == "list":
            same = np.abs(np.asarray(got, np.int16)[130:] - np.asarray(n.content["img"], np.int16)[130:]).max()
            check(f"{name}, {view}: the picture is where it belongs", same == 0, same)
            box, act = next((h for h in n.hits if callable(h[1])))
            check(f"{name}, {view}: a click finds its row", n._hit(int((box[0] + box[2]) / 2) | int((box[1] + box[3]) / 2) << 16) is act)
    n.set(sheet=None, bubble=None, mood="awake")
    b.state = "idle"
    tick(60)

# the mouse: he makes way on the strip, and the button stays
drop(60, 500); tick(90)
x0, y0, x1, y1 = n.box
mouse[:] = [x0 + 40, y0 + 70]; tick(40)
a, ax, ay = shape()
check("strip: opens around the mouse", a[y0 + 70 - ay, x0 + 40 - ax] == 0 and n.through)
ring = n.content["ring"]
mouse[:] = [x0 + 48, y0 + int((ring[1] + ring[3]) / 2)]; tick(40)
check("strip: the Wi-Fi button takes the click", not n.through and n.on_ring)
mouse[:] = [900, 900]; tick(40)
cx, cy, *_ = n.beside(40, 10)
check("the last app's circle: under the strip", abs(cx - (x0 + x1) / 2) < 1 and cy > y1)
check("the left tab moves out of his way", n.clear(False, 200) != 540 and n.clear(True, 200) == 540, n.clear(False, 200))

# caught again in mid air, and quick hands
drop(900, 1050); tick(5); press(); check("caught in mid air", True); to(960, 500, 12); release(); tick(80)
check("caught again: stays where he is put", n.place == goo.AIR and abs((n.box[0] + n.box[2]) / 2 - 960) < 4 and abs((n.box[1] + n.box[3]) / 2 - 500) < 8, n.box)
for i in range(25):
    drop(random.randint(0, 1919), random.randint(0, 1079), random.randint(1, 12)); tick(random.randint(0, 30))
tick(100)
check("25 quick throws: still whole", not n.goo.on and 0 <= n.box[0] and n.box[2] <= 1920 and 0 <= n.box[1] and n.box[3] <= 1080 and not [x for x in logs if "error" in x], (n.box, logs[-2:]))
press(); clock[0] += 0.2; n._message(0x0202, 0, 0)
check("a click is still a click", n.grab is None and not n.goo.on)

# nothing is ever higher than the screen, and the news stays small whatever is added to it
import money
import whatsnew
from datetime import date, timedelta
mouse[:] = [200, 1070]
DAY = date(2027, 1, 28)
spent = [{"day": (DAY - timedelta(days=d)).isoformat(), "amount": 300 + d, "what": w, "kind": money.kind(w), "at": 0} for d, w in enumerate(("lunch", "petrol", "books", "shoes", "medicine", "gift", "wifi bill", "haircut") * 3)]
long = {"title": "Long", "rows": [(f"Point {i}: " + "many words in a row " * 9, None, None) for i in range(40)], "buttons": [], "stay": 60}
news = whatsnew.sheet(60)
for name, sheet, most in (("news", news, 540), ("twice the news", {**news, "guide": whatsnew.GUIDE * 2}, 540), ("one piece of news", {**news, "guide": whatsnew.GUIDE[:1]}, 540), ("ten", {**news, "guide": whatsnew.GUIDE * 2, "page": 1}, 540), ("three", {**news, "guide": whatsnew.GUIDE[:4]}, 540),
                          ("a long list", long, 1062), ("money", {"title": "Money", "rows": [], "buttons": [], "money": money.picture(spent, DAY, {"n": 9000, "per": "month"}), "do": {"add": lambda: 0}, "stay": 60}, 1062)):
    for tall in (1080, 720):                                 # yours, and a small laptop
        SC[0]["work"] = SC[0]["full"] = (0, 0, 1920, tall); clock[0] += 2
        n.content_key = None; n.set(sheet=sheet); tick(60)
        check(f"{name}: fits a screen {tall} high", n.box[3] <= tall and n.content["h"] <= min(most, tall - 18), (n.content["h"], n.box))
        check(f"{name}: every button is on the card", all(0 <= x0 < x1 <= n.content["w"] + 1 and 0 <= y0 < y1 <= n.content["h"] + 1 for (x0, y0, x1, y1), _ in n.content["hits"]))
    n.set(sheet=None); tick(30)
SC[0]["work"] = SC[0]["full"] = (0, 0, 1920, 1080); clock[0] += 2; tick(40)

# the hour
drop(1880, 1060); tick(90)
t = n.away_since
clock[0] = t + 3590; tick(30); check("59 minutes: stays", n.place == (1, 1), n.place)
b.state = "reply"; clock[0] = t + 3700; tick(30); check("not while you talk", n.place == (1, 1))
b.state = "idle"; n.hover = True; n.hover_t = clock[0]; tick(10); check("not under your mouse", n.place == (1, 1)); n.hover = n.panel = False
tick(140); check("then home", n.place == goo.HOME and not n.away and not n.goo.on and any("back home" in x for x in logs), (n.place, n.box))
drop(960, 500); tick(90); n.travel(goo.HOME); tick(100); check("from the open: home", not n.away and n.box[1] == 0 and not n.goo.on, n.box)

# the taskbar comes out
drop(900, 1050); tick(90); n._taskbar = lambda: 72; tick(60); check("steps up on the taskbar", n.box[3] == 1080 - 72, n.box); n._taskbar = lambda: 0; tick(60); check("and down", n.box[3] == 1080, n.box)

# a second screen: nothing spills over, and he goes where the mouse goes
SC.append({"full": (1920, 0, 3840, 1080), "work": (1920, 0, 3840, 1040), "primary": False})
clock[0] += 2
press(); to(1700, 500, 20); to(1840, 520, 8)
over = 0
release()
for _ in range(50):
    tick(); f, fx, fy = n.layer.pic; over = max(over, fx + f.width - 1920)
check("nothing on the screen next door", over <= 0 and n.place == (1, 0), (over, n.place))
press(); to(2900, 1000, 40); release(); tick(90)
check("on the second screen: above its taskbar", n.place == (0, 1) and n.box[3] == 1040 and n.box[0] > 1920, (n.place, n.box))
n.set(dock=True); tick(140); check("home is the top of that screen", n.place == goo.HOME and abs((n.box[0] + n.box[2]) / 2 - 2880) < 2, n.box)
SC.pop(); clock[0] += 3; tick(30); check("unplugged: back", n.box[2] <= 1920 and n.place == goo.HOME, n.box)

# to another screen: back, across, and hold on
for name, (ox, oy) in {"right": (1920, 0), "left": (-1920, 0), "above": (0, -1080), "below": (0, 1080), "right and lower": (1920, 400)}.items():
    SC.append({"full": (ox, oy, ox + 1920, oy + 1080), "work": (ox, oy, ox + 1920, oy + 1080), "primary": False}); n.screens_at = 0; tick(90)
    x0, y0 = (n.box[0] + n.box[2]) / 2, (n.box[1] + n.box[3]) / 2
    n.set(goto=SC[1]["work"]); way, modes, wild = [], [], 0
    for _ in range(140):
        tick(1); way.append((n.goo.x, n.goo.y)); modes.append(n.goo.mode); im, px, py = n.layer.pic
        wild = max(wild, im.getchannel("A").resize((im.width // 8 + 1, im.height // 8 + 1)).histogram()[255] * 64)
    back = [w for w, m in zip(way, modes) if m == "crouch"]
    away = (back[-1][0] - x0) * (1 if ox >= 0 else -1) if ox else (back[-1][1] - y0) * (1 if oy > 0 else -1)
    check(f"jump {name}: first back, away from it", away < -40 if (ox or oy < 0) else away <= 1, away)
    check(f"jump {name}: back, across, hold on", [m for m in dict.fromkeys(modes)] == ["crouch", "leap", "fly", None], list(dict.fromkeys(modes)))
    check(f"jump {name}: he is there", n.place == goo.HOME and n.box[1] == oy and abs((n.box[0] + n.box[2]) / 2 - ox - 960) < 2 and not n.away, n.box)
    check(f"jump {name}: no black sheet on the way", wild < 60000, wild)
    check(f"jump {name}: within a second and a half", modes.index(None) < 90, modes.index(None))
    n.set(goto=SC[0]["work"]); tick(10); n.set(goto=SC[1]["work"]); tick(30); n.set(goto=SC[0]["work"]); tick(160)
    check(f"jump {name}: called back on the way", n.box[1] == 0 and abs((n.box[0] + n.box[2]) / 2 - 960) < 2 and not n.goo.on, n.box)
    SC.pop(); n.screens_at = 0; tick(5)
SC.append({"full": (1920, 0, 3840, 1080), "work": (1920, 0, 3840, 1080), "primary": False}); n.screens_at = 0
n.travel((-1, 0)); tick(160); n.set(goto=SC[1]["work"]); tick(160); check("jump from the left edge", n.place == goo.HOME and n.box[0] > 1920 and n.box[1] == 0, n.box)
n.reduced = True; n.set(goto=SC[0]["work"]); tick(2); check("no animations: on the other screen at once", n.box[2] < 1920 and not n.goo.on, n.box); n.reduced = False
SC.pop(); n.screens_at = 0; tick(20)

# a screen with another scale: Windows shows him smaller there and leaves a gap between the two (laptop 150 %, second screen 100 %)
SMALL = {"full": (2880, 0, 5760, 1620), "work": (2880, 0, 5760, 1620), "primary": False, "real": ((1920, 0), 2 / 3)}
SC.append(SMALL); n.screens_at = 0; n.set(dock=True); tick(160)
def glassy():
    """(middle x, y, width against the one on the laptop) in real pixels, the way you see him"""
    if n.goo.mode == "leap": return (n.flight.at[0], n.flight.at[1], n.air_k * n.wsp.x / WAS)
    (rx, ry), k = notch.screen.real(n._work()); f = n._full_of(n._work())
    return rx + ((n.box[0] + n.box[2]) / 2 - f[0]) * k, ry + ((n.box[1] + n.box[3]) / 2 - f[1]) * k, k * n.wsp.x / WAS
WAS = n.wsp.x
air = n._paint_air
def spy(frame, x, y, now, dt):
    air(frame, x, y, now, dt); (rx, ry), nk, f = n.there; n.flight.at = rx + (n.goo.x - f[0]) * nk, ry + (n.goo.y - f[1]) * nk
n._paint_air = spy
for there, name, ends in ((SC[1], "to the smaller one", 1.0), (SC[0], "to the larger one", 1.0)):
    n.set(goto=there["work"]); seen, deep = [glassy()], []
    for _ in range(130):
        tick(1); seen.append(glassy())
        if n.goo.mode == "crouch": deep.append((n.goo.y - n.goo.start[1]) / n.s)
    sizes, steps = [s[2] for s in seen], [abs(b[0] - a[0]) for a, b in zip(seen, seen[1:])]
    check(f"{name}: ends at its size", abs(sizes[-1] - ends) < 0.03 and n.box[1] == 0, sizes[-1])
    check(f"{name}: never a jump in size", max(abs(b - a) for a, b in zip(sizes, sizes[1:])) < 0.04, max(abs(b - a) for a, b in zip(sizes, sizes[1:])))
    check(f"{name}: no hole on the way", max(steps) < 190, max(steps)); way = [s[0] for s in seen]
    turn = [b - a for a, b in zip(way, way[1:]) if abs(b - a) > 1.5]
    check(f"{name}: back once, then straight on", sum(a * b < 0 for a, b in zip(turn, turn[1:])) == 1, [round(x) for x in turn])
    check(f"{name}: only a little down", 15 < max(deep) < 25, max(deep))
    check(f"{name}: the flight window is gone", not n.flight.shown and n.layer.shown)
n._paint_air = air; SC.pop(); n.screens_at = 0; tick(20)

# no animations in Windows
n.reduced = True
drop(60, 30); tick(2); check("no animations: there at once", n.place == (-1, -1) and not n.goo.on and n.box[:2] == (0, 0), (n.place, n.box))
n.travel((0, 1)); tick(2); check("no animations: travels at once", n.place == (0, 1) and n.box[3] == 1080)
n.travel(goo.HOME); tick(2); n.reduced = False

# by voice
import commands
for text, what in {"stick to the left side": "stick", "attach yourself to the bottom right corner": "stick", "stick to the top left corner of my screen": "stick", "hold on to the right edge": "stick", "sit in the corner": None,
                   "back to the top": "dock", "go back to your place": "dock", "come back to the notch": "dock", "go home": "dock", "scroll to the top": None, "stick to the plan": None, "go to the bottom": None, "sit on the left": "stick"}.items():
    got = next((w for p, w in extras._COMPILED if p.fullmatch(commands.normalize(text))), None)
    check(f"voice: {text}", got == what or got not in ("stick", "dock") and what is None, got)
said = []
for text, want in {"stick to the left side": (-1, 0), "attach to the bottom right corner": (1, 1), "stick to the upper left corner": (-1, -1), "attach yourself to the lower edge": (0, 1)}.items():      # the whole way, as he does it
    p = next(p for p, w in extras._COMPILED if w == "stick").fullmatch(commands.normalize(text))
    g = [(p.groupdict().get(k) or "").strip(" ,.") or None for k in "abcd"]
    extras.Extras.stick(types.SimpleNamespace(ui=types.SimpleNamespace(set=lambda **k: said.append(k["stick"])), reply=lambda *a, **k: None), *g)
    check(f"voice, all the way: {text}", said[-1] == want, said[-1])
f = types.SimpleNamespace(ui=types.SimpleNamespace(set=lambda **k: said.append(k["stick"])), reply=lambda *a, **k: None)
for words, want in (("bottom right ", (1, 1)), ("left ", (-1, 0)), ("upper left", (-1, -1)), ("lower", (0, 1))):
    extras.Extras.stick(f, words); check(f"voice: {words}", said[-1] == want, said[-1])

start = time.perf_counter(); drop(200, 500, 30); tick(30); cost = (time.perf_counter() - start) / 60 * 1000
check("quick enough to stay smooth", cost < 16, round(cost, 1))
print(f"{total - bad}/{total} passed, {cost:.1f} ms a picture", flush=True)
sys.exit(1 if bad else 0)
