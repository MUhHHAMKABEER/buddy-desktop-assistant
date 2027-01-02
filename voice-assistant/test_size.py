"""He follows the size of the screen: the same share of each, in one movement, with everything that belongs to him. Drawn off screen."""
import ctypes, queue, random, sys, time, types
import numpy as np
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)); ctypes.windll.user32.GetDpiForSystem = lambda: 144
import goo, home, notch, screen
bad = total = 0
def check(name, ok, detail=""):
    global bad, total
    total += 1; bad += not ok
    if not ok: print("FAIL ", name, detail)
near = lambda a, b, by=0.011: abs(a - b) <= by
# ---- the sum: base is the main screen's scale; a screen as Windows tells it to us
for name, full, base, want in (("the laptop: as drawn", (0, 0, 1920, 1080), 1.5, 1.5), ("same pixels at 100 %", (1920, 0, 4800, 1620), 1.5, 2.25), ("the laptop at 125 %: the same size", (0, 0, 1920, 1080), 1.25, 1.5), ("a small old laptop", (0, 0, 1366, 768), 1.0, 1.067),
                               ("4K at 150 %", (0, 0, 3840, 2160), 1.5, 3.0), ("a huge one: no more than twice", (0, 0, 7680, 4320), 1.5, 3.0), ("very wide: its height counts", (0, 0, 5160, 2160), 1.5, 3.0), ("on its side: its width counts", (0, 0, 1620, 2880), 1.5, 1.275), ("tiny: not unreadable", (0, 0, 800, 600), 1.0, 0.85)):
    check(name, near(screen.fit(full, base), want), screen.fit(full, base))
# ---- the real notch on two screens: laptop 150 %, second 100 % (to us 2880 x 1620, shown at two thirds)
class L:
    def __init__(s, name, *a, **k): s.name, s.hwnd, s.shown, s.pic = name, 0, False, None
    def paint(s, im, x, y): s.pic, s.shown = (im.copy(), x, y), True
    def hide(s): s.shown = False
    def raise_top(s): pass
    def let_clicks_through(s, *a): pass
    def hide_from_recordings(s, *a): pass
mouse, clock = [960, 900], [time.time()]
notch.Layer = L; notch.busy_screen = lambda: False
notch.GetCursorPos = lambda p: (setattr(p._obj, "x", int(mouse[0])), setattr(p._obj, "y", int(mouse[1])))
notch.SetCapture = notch.ReleaseCapture = lambda *a: 0; notch.GetAsyncKeyState = lambda k: 0
notch.time = types.SimpleNamespace(time=lambda: clock[0], sleep=time.sleep)
LAP, BIG = {"full": (0, 0, 1920, 1080), "work": (0, 0, 1920, 1080), "primary": True, "real": ((0, 0), 1.0)}, {"full": (2880, 0, 5760, 1620), "work": (2880, 0, 5760, 1620), "primary": False, "real": ((1920, 0), 2 / 3)}
SC = [LAP, BIG]; notch.screen.monitors = lambda: list(SC)
on = lambda w: next((m for m in SC if m["full"][0] <= (w[0] + w[2]) // 2 < m["full"][2]), SC[0])
notch.screen.real = lambda w: on(w)["real"]
def make(**cfg):
    b = types.SimpleNamespace(ui_q=queue.Queue(), jobs=queue.Queue(), state="idle", mem={}, pending=None, following=False, bars=(0,) * 4, voice=types.SimpleNamespace(bars=(0,) * 4), live=lambda: None, timer_now=lambda: None, phone_rows=lambda *_: None,
                              remember=lambda **k: None, desk=types.SimpleNamespace(state={"net": 4}, song=lambda: None, lyric=lambda: None, lyrics_on=False))
    n = notch.NotchWindow(b, {"recent_app": False, "side_notch": True, "left_notch": True, **cfg}, lambda: (86, False)); n.reduced = False; n._taskbar = lambda: 0; n.log = lambda *a: None; n.set(mood="awake", bubble=None); return n
n = make()
def tick(k=1):
    for _ in range(k): clock[0] += 1 / 60; n.tick()
def seen():
    """(middle, width, height) on the glass of the screen he is on, as a share of that screen"""
    (rx, _), k = notch.screen.real(n._work()); f = n._full_of(n._work()); W, H = (f[2] - f[0]), (f[3] - f[1]); x0, y0, x1, y1 = n.box
    return ((x0 + x1) / 2 - f[0]) / W, (x1 - x0) / W, (y1 - y0) / H
tick(30); first = seen(); home_box, wide0 = n.box, n.wsp.x; check("laptop: as before", n.s == 1.5 and home_box[1] == 0 and home_box[3] == 54 and near((home_box[0] + home_box[2]) / 2, 960, 1), n.box); pointer, reach = n.pointer_picture.size, n.reach
n.set(goto=BIG["work"]); tick(160); check("second screen: the same share", all(near(a, b, 0.002) for a, b in zip(seen(), first)), (seen(), first)); check("... really as many pixels there", near(n.wsp.x * 2 / 3, wide0, 4) and near(n.hsp.x * 2 / 3, 54, 1), (n.wsp.x, n.hsp.x)); check("the strands' size too", n.goo.s == n.s == 2.25, n.goo.s)
check("the pointer keeps its own size", n.pointer_picture.size == pointer and n.reach == reach)
for place in ((-1, 0), (1, 1), (0, 1), goo.HOME):
    n.travel(place); tick(160); check(f"second screen, edge {place}", n.place == place and n.s == 2.25 and not n.goo.on and n.box[0] >= 2880 and n.box[2] <= 5760 and 0 <= n.box[1] and n.box[3] <= 1620, n.box)
# the cards, and what can be clicked on them
sheet = {"title": "Files", "rows": [("One", "1", False), ("Two", "2", False)], "buttons": [("Open", lambda: None), ("Close", lambda: None)]}
sizes = {}
for m in (BIG, LAP):
    n.set(goto=m["work"]); tick(170); n.set(sheet=sheet); tick(60); W = m["full"][2] - m["full"][0]
    sizes[m["primary"]] = [round(v / W, 3) for v in (n.wsp.x, n.hsp.x)]; check("its buttons lie on it", len(n.hits) >= 2 and all(0 <= x0 < x1 <= n.layer.pic[0].width and 0 <= y0 < y1 <= n.layer.pic[0].height for (x0, y0, x1, y1), _ in n.hits), n.hits); n.set(sheet=None); tick(40)
check("a card: the same share too", all(near(a, b, 0.002) for a, b in zip(*sizes.values())), sizes)
# the script keeps its place when he changes screens
n.set(prompter="one two three four five six seven eight nine ten " * 20); tick(60); n.prompter["at"] = n.prompter["img"].height / 2; tall = n.prompter["img"].height
n.stand_at(BIG["work"]); check("a running script: larger letters, same place", near(n.prompter["img"].height / tall, 1.5, 0.15) and near(n.prompter["at"] / n.prompter["img"].height, 0.5), (tall, n.prompter["img"].height, n.prompter["at"])); tick(5); n.set(prompter=None); tick(40)
# dragged to the other screen: he grows with his spring, not in one jump
n.stand_at(LAP["work"]); tick(30); x0, y0, x1, y1 = n.box; mouse[:] = [(x0 + x1) // 2, 27]; n._message(0x0201, 1, 0)
for i in range(40): mouse[0] += 85; mouse[1] = 27 + i * 4; n._message(0x0200, 1, 0); tick()
mouse[:] = [4320, 20]; n._message(0x0200, 1, 0); tick(4); n._message(0x0202, 0, 0); wide = []
for _ in range(160): tick(); wide.append(n.wsp.x)
check("dragged over: his size there", n.s == 2.25 and near(wide[-1], wide0 * 1.5, 6), wide[-1]); check("... grown, not jumped", max(abs(b - a) for a, b in zip(wide, wide[1:])) < 30, max(abs(b - a) for a, b in zip(wide, wide[1:])))
mouse[:] = [960, 900]; n.stand_at(LAP["work"]); tick(30)
# on both at once
n.set(both=True); n.top_at = 0; tick(5); own, twin = n.layer.pic, n.twins[0].pic; check("both: each in its screen's size", near(twin[0].width / own[0].width, 1.5, 0.01) and near(twin[0].height / own[0].height, 1.5, 0.02) and twin[2] == 0, (own[0].size, twin[0].size)); check("... in its middle", abs(twin[1] + twin[0].width / 2 - 4320) < 2, twin[1])
mouse[:] = [4000, 900]; n.top_at = 0; tick(3); now = n.layer.pic; check("mouse goes over: the same picture size at the same place", n.anchor[0] == 4320 and abs(now[0].width - twin[0].width) <= 2 and abs(now[1] - twin[1]) <= 2, (now[0].size, twin[0].size)); mouse[:] = [960, 900]; tick(3); n.set(both=False); n.top_at = 0; tick(5)
# the screen's own resolution or scale is changed; a screen is pulled out
n.stand_at(LAP["work"]); LAP.update(full=(0, 0, 2880, 1620), work=(0, 0, 2880, 1620)); n.screens_at = n.top_at = 0; tick(40); check("resolution changed while he stands there", n.s == 2.25, n.s); LAP.update(full=(0, 0, 1920, 1080), work=(0, 0, 1920, 1080)); n.screens_at = n.top_at = 0; tick(40); check("... and back", n.s == 1.5 and near(n.wsp.x, wide0, 1), n.s)
n.stand_at(BIG["work"]); tick(20); SC.pop(); n.screens_at = n.top_at = 0; tick(40); check("the second one is unplugged: the laptop's size", n.s == 1.5 and n.box == home_box, (n.s, n.box)); SC.append(BIG); n.screens_at = 0
# what is beside him: the volume tab on the left, the one on the right
for m, want in ((LAP, 1.0), (BIG, 1.5)):
    n.stand_at(m["work"]); n.left.show("volume", 50); tick(40); pic = n.left.layer.pic; sizes[want] = pic[0].size; check("the volume tab stands at its edge", pic[1] == m["full"][0], pic[1:]); mouse[:] = [m["full"][2] - 3, (m["full"][3]) // 2]; tick(70); p = n.side.layer.pic; sizes["r", want] = p[0].size; check("the right tab too", p[1] + p[0].width == m["full"][2], p[1:]); mouse[:] = [960, 900]; tick(60)
for a, b_ in ((1.0, 1.5), (("r", 1.0), ("r", 1.5))): check("the tabs follow the screen", all(near(y / x, 1.5, 0.05) for x, y in zip(sizes[a], sizes[b_])), (sizes[a], sizes[b_]))
# the work it makes on the large screen
n.stand_at(BIG["work"]); tick(5); cost = time.process_time()
for i in range(120): n.painted = None; tick()
cost = (time.process_time() - cost) / 120 * 1000; check("quick enough there", cost < 16, cost)
n = make(fit_screen=False); tick(10); n.stand_at(BIG["work"]); tick(30); check("turned off in the settings: one size", n.s == 1.5 and near(n.wsp.x, wide0, 1), n.s)
print(f"{total - bad}/{total} passed, {cost:.1f} ms a picture on the large screen", flush=True)
import os; os._exit(bool(bad))
