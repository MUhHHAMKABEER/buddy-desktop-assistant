"""Buddy on both screens: the same picture at the top centre of each, and the clickable one where the mouse is.  Draws off screen."""
import contextlib
import io
import os

leave, os._exit = os._exit, lambda code: None                     # the blink test ends the program when it is done

with contextlib.redirect_stdout(io.StringIO()):
    import test_blink as t                                       # the same stand-in windows
n, notch = t.n, t.notch
SCREENS = [{"full": (0, 0, 1920, 1080), "work": (0, 0, 1920, 1040), "primary": True}, {"full": (1920, 0, 3840, 1080), "work": (1920, 0, 3840, 1040), "primary": False}]
notch.screen.monitors = lambda: SCREENS
bad = 0


def check(name, ok, detail=""):
    global bad
    bad += not ok
    print("PASS " if ok else "FAIL ", name, detail if not ok else "")


def mouse(x, y):
    notch.GetCursorPos = lambda p: (setattr(p._obj, "x", x), setattr(p._obj, "y", y))


def look():
    """Where each picture was painted last."""
    at = []
    for layer in (n.layer, *n.twins):
        old = layer.paint
        layer.paint = lambda im, x, y, o=old: (at.append((x + im.width // 2, y, im.width)), o(im, x, y))
    n.painted = None
    n.tick()
    for layer in (n.layer, *n.twins):
        del layer.paint
    return at


mouse(500, 900)
t.running[0] = None
n.stand_at(SCREENS[0]["work"])
n.set(both=True)
t.draw(0.6)
at = look()
check("one on each screen", sorted(a[0] for a in at) == [960, 2880] and len({a[2] for a in at}) == 1, at)
check("yours is on the mouse's screen", n.anchor[0] == 960, n.anchor)
mouse(2500, 900)
t.draw(0.2)
at = look()
check("mouse goes over: the other one takes the clicks", n.anchor[0] == 2880 and sorted(a[0] for a in at) == [960, 2880], (n.anchor, at))
n.set(both=False)
t.draw(0.2)
check("back to one", len(look()) == 1 and not any(w.shown for w in n.twins))
n.set(both=True)
t.draw(0.2)
SCREENS.pop()
n.top_at = 0
t.draw(0.2)
check("a screen is unplugged", len(look()) == 1 and n.anchor[0] == 960, n.anchor)
print("all passed" if not bad else f"{bad} failed", flush=True)
leave(1 if bad else 0)
