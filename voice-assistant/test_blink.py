"""The notch must not flash while a number on it changes: timers, stopwatch, recording, volume, battery.

.venv/Scripts/python.exe test_blink.py      (draws off screen, nothing is shown)
"""

import ctypes
import os
import queue
import time
import types

ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
import numpy as np  # noqa: E402

import extras  # noqa: E402
import notch  # noqa: E402


class Paper:
    """Stands in for a window: keeps the brightest point of every picture it is given."""
    def __init__(self, name, *a, **k):
        self.hwnd, self.shown, self.seen = 0, False, []

    def paint(self, im, x, y):
        self.shown = True
        self.seen.append((im.width, int(np.asarray(im.convert("L")).max())))

    def hide(self): self.shown = False
    def raise_top(self): pass
    def let_clicks_through(self, *a): pass
    def hide_from_recordings(self, *a): pass


notch.Layer = Paper
notch.GetCursorPos = lambda p: (setattr(p._obj, "x", 0), setattr(p._obj, "y", 900))
notch.busy_screen = lambda: False
running = [None]
b = types.SimpleNamespace(ui_q=queue.Queue(), state="idle", mem={}, phone_rows=lambda *_: None, following=False, bars=(0.0,) * 4,
                          desk=types.SimpleNamespace(state={"net": 4}, song=lambda: None, lyric=lambda: None, lyrics_on=False),
                          voice=types.SimpleNamespace(bars=(0.0,) * 4), live=lambda: running[0])
n = notch.NotchWindow(b, {"recent_app": False, "side_notch": False, "left_notch": False}, lambda: (80, False))
bad = 0


def draw(seconds):
    end = time.time() + seconds
    while time.time() < end:
        n.tick()
        time.sleep(0.012)


def check(label, change, times=6):
    """Show it, let it settle, then change only the number."""
    global bad
    change(0)
    draw(0.9)
    n.layer.seen.clear()
    for i in range(1, times):
        change(i)
        draw(0.25)
    dark = sum(top < 200 for _, top in n.layer.seen)
    ok = n.layer.seen and not dark
    bad += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {label}: {dark} dark of {len(n.layer.seen)} pictures", flush=True)


n.set(mood="awake", bubble=None)
draw(0.5)
for label, icon, red in (("timer", extras.TIMER, False), ("stopwatch", extras.STOPWATCH, False), ("recording", extras.RECORD, True)):
    check(label, lambda i: running.__setitem__(0, (icon, f"4:{59 - i:02d}", red)))
check("focus session", lambda i: running.__setitem__(0, (extras.TARGET, f"Break 4:{59 - i:02d}", False)))
check("timer going from 10:00 to 9:59", lambda i: running.__setitem__(0, (extras.TIMER, extras.clock(602 - i), False)))
running[0] = None
check("volume", lambda i: n.set(level=("Brightness of the lamp", 20 + i)))
print("all passed" if not bad else f"{bad} failed", flush=True)
os._exit(1 if bad else 0)
