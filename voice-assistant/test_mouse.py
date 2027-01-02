"""The notch and your mouse: what is only to read lets the mouse through, buttons take the click.

.venv/Scripts/python.exe test_mouse.py      (drawn off screen; your mouse isn't touched)
"""
import queue
import sys
import time
import types

import activity
import notch
import whatsnew

bad = total = 0


def check(name, got, want=True):
    global bad, total
    total += 1
    if got != want:
        bad += 1
        print(f"FAIL  {name}\n      got {got!r}\n      want {want!r}")


class L:
    def __init__(s, name, *a, **k): s.name, s.hwnd, s.shown, s.pic, s.through = name, 0, False, None, False
    def paint(s, im, x, y): s.pic, s.shown = (im.copy(), x, y), True
    def hide(s): s.shown = False
    def raise_top(s): pass
    def let_clicks_through(s, t): s.through = t
    def hide_from_recordings(s, *a): pass


mouse, clock = [0, 900], [time.time()]
notch.Layer, notch.busy_screen = L, lambda: False
notch.GetCursorPos = lambda p: (setattr(p._obj, "x", int(mouse[0])), setattr(p._obj, "y", int(mouse[1])))
notch.GetAsyncKeyState = lambda k: 0
notch.time = types.SimpleNamespace(time=lambda: clock[0], sleep=time.sleep)
T = {"left": 500, "total": 600, "label": "", "paused": False}
said = []
b = types.SimpleNamespace(ui_q=queue.Queue(), jobs=queue.Queue(), state="idle", mem={}, pending=None, following=False, desk=types.SimpleNamespace(state={"net": 4}, song=lambda: None, lyric=lambda: None, lyrics_on=False), phone_rows=lambda *_: None,
                          bars=(0,) * 4, live=lambda: None, timer_now=lambda: T, click_say=said.append, poke=lambda: said.append("poke"), dismiss=lambda: said.append("dismiss"))
n = notch.NotchWindow(b, {"recent_app": False, "side_notch": False, "left_notch": False}, lambda: (80, False))


def run(sec=0.8):
    for _ in range(int(sec / 0.016)):
        clock[0] += 0.016
        n.tick()


def at(x, y):
    """Mouse to this place on the notch."""
    left = n.layer.pic[1]
    mouse[:] = [left + x, n.layer.pic[2] + y]
    run()


def solid(box):
    """The middle line of a button is all there, nothing bitten off."""
    im = n.layer.pic[0]
    y = int(box[1] + box[3]) // 2
    return all(im.getpixel((x, y))[3] > 250 for x in range(int(box[0]) + 2, int(box[2]) - 2, 3))


def button(action):
    return next(box for box, a in n.hits if a == action)


do = {5: lambda: 0, 10: lambda: 1, 20: lambda: 2, "stop": lambda: 3, "pause": lambda: 4}
act = activity.summary("", activity.datetime(2027, 1, 2, 12))
row = lambda: 7
CARDS = {
    "what's new": (lambda: whatsnew.sheet(900), (200, 130), [("say", x) for p in whatsnew.GUIDE[:5] for x in p.get("say", ())[:1]] + (["more"] if len(whatsnew.GUIDE) > 5 else []) + ["close"]),
    "timer": (lambda: {"title": "Timer", "rows": [], "buttons": [], "timer": True, "do": do, "stay": 900}, (150, 200), [*do.values(), "close"]),
    "activity": (lambda: {"title": "Activity", "rows": [], "buttons": [], "activity": act, "stay": 900}, (300, 400), ["close"]),
    "text": (lambda: {"title": "Summary", "rows": [("One thing to read here.", None, None), ("And another one.", None, None)], "buttons": [("Copy", row)], "stay": 900}, (200, 140), ["close", row]),
    "list": (lambda: {"title": "Files", "rows": [("first.pdf", row, None), ("second.pdf", do["stop"], None)], "buttons": [], "stay": 900}, (300, 60), ["close", row, do["stop"]]),
}
for name, (make, empty, buttons) in CARDS.items():
    mouse[:] = [0, 900]
    n.set(mood="awake", bubble=None, sheet=make())
    run(1.5)
    check(f"{name}: has its buttons", [a for a in buttons if not any(x is a or x == a for _, x in n.hits)], [])
    check(f"{name}: nothing else is pressed", len([a for _, a in n.hits if a != "wifi"]), len(buttons))
    at(*empty)
    im = n.layer.pic[0]
    check(f"{name}: mouse on the text goes through", (n.layer.through, n.hole.x > 10), (True, True))
    check(f"{name}: what is behind is seen", im.getpixel((int(empty[0] + 0.2 * n.arrow_h), int(empty[1] + 0.3 * n.arrow_h)))[3] < 30)
    check(f"{name}: still open", n.sheet is not None)
    for a in buttons:
        box = button(a)
        at((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
        check(f"{name}: {a} takes the click", (n.layer.through, n.hole.x < 1, solid(box)), (False, True, True))
        for side, place in (("left", (box[0] - 30, (box[1] + box[3]) // 2)), ("below", ((box[0] + box[2]) // 2, box[3] + 30))):        # coming closer
            if 0 < place[0] < im.width and place[1] < im.height:
                at(*place)
                check(f"{name}: {a} whole with the mouse {side} of it", solid(box))
    lp = (empty[1] << 16) | empty[0]
    said.clear()
    n._click(n._hit(lp))
    check(f"{name}: a click that lands beside a button does nothing", (said, n.sheet is not None), ([], True))
    n._click("close")
    run()
    check(f"{name}: closes", n._view()[0], "rest")
mouse[:] = [0, 900]
b.pending = (None, clock[0])
n.set(mood="happy", bubble="Shall I close all the windows?")
run(1)
at(200, 80)
check("a question: words let the mouse through", n.layer.through)
box = button(("say", "yes"))
at((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
check("a question: Yes takes the click", (n.layer.through, solid(box)), (False, True))
print(f"{total - bad}/{total} passed")
sys.exit(1 if bad else 0)
