"""Buddy comes to the screen your face is turned to.

The camera looks a few times a second. Where each screen stands comes from Windows' display settings, so a face turned to the
right means the screen on the right. While you use the mouse he also learns how your head stands for each screen, because you
look at the screen you are working on: that fits him to your chair and desk. Only those few numbers are kept, never a picture.

The camera is off while only one screen is connected, while the laptop is locked, when nobody is there, and when you say so.
"""

from __future__ import annotations

import ctypes
import re
import threading
import time
from collections import deque
from ctypes import wintypes as wt

import displays
import screen

EVERY = 0.25                                                # seconds between two looks
STEADY = 3                                                  # looks in a row before he moves
SIDE, UP = 0.35, 0.12                                       # how far a head turns to a neighbouring screen, before he has learned yours
LEVEL = 0.48                                                # a face straight in front of the camera
ENOUGH, KEEP = 15, 120                                      # looks needed to trust what was learned; looks kept
MARGIN = 0.05                                               # the new screen must fit this much better

_ME = r"(?:my |the )?(?:face|eyes?|head|gaze|look(?:ing)?)(?: movements?| direction)?"
OFF = re.compile(rf"(?:stop|don'?t|do not|quit|no more) (?:follow(?:ing)?|watch(?:ing)?|track(?:ing)?|look(?:ing)? at|check(?:ing)?)(?: me| {_ME})(?: around| between (?:the |my )?screens| any ?more| with (?:the|my|your) camera)*|"
                 rf"(?:turn|switch) off (?:the |your |my )?(?:camera|{_ME} (?:follow(?:ing)?|track(?:ing)?)|(?:face|eye|head)[ -](?:follow(?:ing)?|track(?:ing)?))|(?:turn|switch) (?:the |your |my )?camera off|"
                 rf"(?:stop|don'?t|do not) (?:us(?:e|ing) )?(?:the |your |my )?camera|(?:face|eye|head)[ -](?:follow(?:ing)?|track(?:ing)?) off|stay on (?:this|one) screen")
ON = re.compile(rf"(?:(?:start|keep|begin) )?(?:follow(?:ing)?|track(?:ing)?|watch(?:ing)?) (?:me|{_ME})(?: around| again| between (?:the |my )?screens| with (?:the|my|your) camera)*|"
                rf"(?:turn|switch) on (?:the |your |my )?(?:{_ME} (?:follow(?:ing)?|track(?:ing)?)|(?:face|eye|head)[ -](?:follow(?:ing)?|track(?:ing)?))|(?:face|eye|head)[ -](?:follow(?:ing)?|track(?:ing)?)(?: on)?|"
                r"(?:go|move|come|be|stay) (?:to |on )?(?:the |whichever |whatever )?(?:screen )?(?:where|wherever|that|which|i'm|i am)?(?: ?(?:i look|i'm looking|i am looking|i face|i'm facing))(?: at| to)?")
ASK = re.compile(r"(?:which|what) screen (?:am i|i'm|i am) (?:looking at|facing|on)|where am i looking|(?:are|can) you (?:still )?(?:follow(?:ing)?|track(?:ing)?|see(?:ing)?|watch(?:ing)?) (?:me$|my (?:face|eyes?|head)|(?:where|which screen) i(?:'m| am)? look(?:ing)?(?: at)?)|^see (?:where|which screen) i(?:'m| am)? look(?:ing)?(?: at)?$|"
                 r"(?:why (?:are|do|did|don't|aren't|didn't) you(?: not)?|you (?:are|'re) not) (?:follow(?:ing)?|track(?:ing)?) (?:me|my (?:face|eyes?|head))")


def asked(t: str) -> str | None:
    """"follow my face" -> on, "stop following me" -> off, "which screen am I looking at" -> ask"""
    t = re.sub(r"^(?:(?:please|now|okay|ok|hey|buddy|can you|could you|i want you to|you can) )+|(?: (?:please|now|buddy))+$", "", t.strip())
    return "off" if OFF.fullmatch(t) else "on" if ON.fullmatch(t) else "ask" if ASK.search(t) else None


def laptop_screen(screens: list[dict]) -> int:
    """The built-in screen: the camera sits on top of it."""
    main = next((i for i, s in enumerate(screens) if s["primary"]), 0)
    u = ctypes.windll.user32
    paths, modes = ctypes.c_uint32(), ctypes.c_uint32()
    try:
        if u.GetDisplayConfigBufferSizes(2, ctypes.byref(paths), ctypes.byref(modes)):
            return main
        p, m = (ctypes.c_uint32 * 18 * paths.value)(), (ctypes.c_uint32 * 16 * modes.value)()
        if u.QueryDisplayConfig(2, ctypes.byref(paths), p, ctypes.byref(modes), m, None):
            return main
        for path in list(p)[:paths.value]:
            if path[9] in (0x80000000, 11, 6, 13) and path[3] < modes.value:      # built in, or its usual cables
                mode = m[path[3]]
                x, y = ctypes.c_int32(mode[7]).value, ctypes.c_int32(mode[8]).value
                return min(range(len(screens)), key=lambda i: abs(screens[i]["full"][0] - x) + abs(screens[i]["full"][1] - y))
    except OSError:
        pass
    return main


def expected(screens: list[dict], camera: int) -> list[tuple[float, float]]:
    """How a head should stand for each screen, going by the display settings alone."""
    x0, y0, x1, y1 = screens[camera]["full"]
    out = []
    for s in screens:
        a0, b0, a1, b1 = s["full"]
        dy = ((b0 + b1) - (y0 + y1)) / 2 / (y1 - y0)
        side = 1 if a0 >= x1 - 60 else -1 if a1 <= x0 + 60 else 0
        next_to = (a0 - x1 if side > 0 else x0 - a1) / (x1 - x0) < 0.9      # else another screen stands in between
        out.append((SIDE * side * (1.0 if next_to else 1.6), LEVEL + (UP * (1 if dy > 0 else -1) if not side and abs(dy) > 0.5 else 0)))
    return out


class Choice:
    """Which screen a head position belongs to. No camera and no clock in here, so it can be tested."""

    def __init__(self, learned: dict | None = None) -> None:
        self.seen: dict[str, dict[str, deque]] = {}
        for desk, per in (learned or {}).items():
            self.seen[desk] = {k: deque([tuple(x) for x in v], KEEP) for k, v in per.items()}
        self.at: int | None = None
        self.streak: tuple[int | None, int] = (None, 0)

    @staticmethod
    def desk(screens: list[dict]) -> str:
        """This arrangement of screens: each has its own learned numbers."""
        return "|".join(",".join(map(str, s["full"])) for s in screens)

    def learn(self, screens: list[dict], i: int, head: tuple[float, float]) -> None:
        self.seen.setdefault(self.desk(screens), {}).setdefault(str(i), deque(maxlen=KEEP)).append((round(head[0], 3), round(head[1], 3)))

    def centres(self, screens: list[dict], camera: int) -> list[tuple[float, float]]:
        guess, mine = expected(screens, camera), self.seen.get(self.desk(screens), {})
        mid = lambda v: sorted(v)[len(v) // 2]
        known = {int(k): (mid([x[0] for x in v]), mid([x[1] for x in v])) for k, v in mine.items() if len(v) >= ENOUGH and int(k) < len(screens)}
        # a screen not learned yet stands as far from a learned one as the settings say
        out = [known.get(i) or (next(((known[j][0] + guess[i][0] - guess[j][0], known[j][1] + guess[i][1] - guess[j][1]) for j in known), guess[i])) for i in range(len(screens))]
        for i, a in enumerate(out):                              # you work on one screen while facing another: go by the settings
            for j, b in enumerate(out[:i]):
                if self._far(a, b) < 0.1 or len(known) < len(screens) and (a[0] - b[0]) * (guess[i][0] - guess[j][0]) < 0:
                    return guess
        return out

    @staticmethod
    def _far(a, b) -> float:
        return ((a[0] - b[0]) ** 2 + (1.2 * (a[1] - b[1])) ** 2) ** 0.5

    def look(self, screens: list[dict], camera: int, head: tuple[float, float]) -> int | None:
        """A new look. Returns the screen when you turned to another one and stayed there, else None."""
        far = [self._far(head, c) for c in self.centres(screens, camera)]
        best = min(range(len(far)), key=far.__getitem__)
        if self.at is not None and self.at < len(far) and far[self.at] - far[best] < MARGIN:
            best = self.at                                       # in between: nothing changes
        self.streak = (best, self.streak[1] + 1 if self.streak[0] == best else 1)
        if best != self.at and self.streak[1] >= STEADY:
            self.at = best
            return best
        return None


class Follow(threading.Thread):
    """Watches, and calls go(screen number, screens) when you turned to another screen."""

    def __init__(self, buddy, cfg: dict, locked, log=print) -> None:
        super().__init__(daemon=True)
        self.b, self.cfg, self.locked, self.log = buddy, cfg, locked, log
        self.choice = Choice(buddy.mem.get("head"))
        self.state = "off"                                       # off, one screen, dark, nobody, watching, no camera
        self.seen_at = self.saved_at = 0.0
        self.learned = 0

    def wanted(self) -> bool:
        return bool(self.cfg.get("follow_face", True) and self.b.mem.get("follow_face", True))

    def run(self) -> None:
        told = None
        while True:
            try:
                self._watch()
                told = None
            except Exception as e:                               # unplugged, taken away, or Windows said no
                self.state = "no camera"
                if str(e) != told:
                    told = str(e)
                    self.log(f"Following your face stopped: {type(e).__name__}: {e}")
            time.sleep(10)

    def _may(self, screens: list[dict]) -> str | None:
        """Why the camera stays off right now."""
        if not self.wanted():
            return "off"
        if len(screens) < 2:
            return "one screen"
        if self.locked():
            return "locked"
        return None

    def _watch(self) -> None:
        import eye
        finder = None
        while True:
            screens = screen.monitors()
            why = self._may(screens)
            if not why and self.state == "nobody" and idle() > 3:
                why = "nobody"                                   # the camera stays off until you touch the laptop
            if why:
                self.state = why
                time.sleep(1)
                continue
            finder = finder or eye.Finder()
            camera = eye.Camera(self.cfg.get("camera", ""))
            self.log("Following your face: camera on")
            try:
                self._look(camera, finder)
            finally:
                camera.close()
                self.log(f"Following your face: camera off ({self.state})")

    def _look(self, camera, finder) -> None:
        import eye
        at, checked, looked = wt.POINT(), 0.0, 0.0
        mouse, mouse_moved, mouse_on = None, 0.0, (None, 0.0)
        began = self.seen_at = time.time()
        self.state, black = "watching", 0
        while True:
            now = time.time()
            if now - checked > 1:
                checked, screens = now, screen.monitors()
                why = self._may(screens)
                if not why and now - self.seen_at > 180 and idle() > 180:
                    why = "nobody"
                if why:
                    self.state = why
                    self._save()
                    return
                built_in = laptop_screen(screens)
            picture = camera.read(now - looked >= EVERY)
            if picture is None:
                continue
            looked = now
            ctypes.windll.user32.GetCursorPos(ctypes.byref(at))
            on = screen.index_at(screens, at.x, at.y)
            if mouse and abs(at.x - mouse[0]) + abs(at.y - mouse[1]) > 3:
                mouse_moved = now
            mouse = (at.x, at.y)
            if on != mouse_on[0]:
                mouse_on = (on, now)
            face = finder.find(picture)
            if not face:
                black = black + 1 if int(picture[::16, ::16].max()) < 45 else 0
                self.state = "dark" if black * EVERY > 5 else "watching"
                continue
            black, self.state, self.seen_at = 0, "watching", now
            head = eye.turned(face)
            # the mouse in use on a screen for a while: that is the one you look at
            if on is not None and now - mouse_moved < 0.6 and now - mouse_on[1] > 1.5 and getattr(self.b, "state", "") != "agent" and now - began > 2:
                self.choice.learn(screens, on, head)
                self.learned += 1
                if now - self.saved_at > 300 and self.learned > ENOUGH:
                    self._save()
            to = self.choice.look(screens, built_in, head)
            if to is not None:
                if self.b.face_went(to, screens) is False:       # you are using the notch: a moment later
                    self.choice.at = None

    def _save(self) -> None:
        if self.learned:
            self.learned, self.saved_at = 0, time.time()
            self.b.remember(head={d: {k: [list(x) for x in list(v)[-40:]] for k, v in per.items()} for d, per in list(self.choice.seen.items())[-4:]})

    def spoken(self, screens: list[dict]) -> str:
        """How it is going, in one sentence."""
        if self.state == "watching":
            if self.choice.at is None or time.time() - self.seen_at > 5:
                return "My camera is on, but I can't see your face right now."
            return f"You're looking at {displays.name(screens, min(self.choice.at, len(screens) - 1))}."
        return {"off": "I'm not following your face. Say follow my face to turn it on.", "one screen": "You only have one screen on, so there is nowhere to follow you to.",
                "dark": "My camera only sees black. Please slide its cover open.", "no camera": "I can't open the camera right now."}.get(self.state, "I'm just starting to look.")


def idle() -> float:
    """Seconds since the mouse or keyboard was used."""
    class Last(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("at", ctypes.c_uint)]
    last = Last(ctypes.sizeof(Last))
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last))
    return ((ctypes.windll.kernel32.GetTickCount() - last.at) & 0xffffffff) / 1000
