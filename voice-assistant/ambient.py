"""The colours of the video you are watching, as a glowing line round the notch. The notch itself stays black.

The idea comes from YouTube's Ambient Mode (a tiny copy of the picture is enough) and from notch apps that follow the album art.
The picture is taken from this screen, kept in memory for a moment, and never saved or sent anywhere.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import itertools
import math
import re
import threading
import time
import unicodedata
from collections import deque

import numpy as np
from PIL import Image, ImageChops, ImageFilter

import windows

SIZE = (160, 90)                                            # the window is looked at this small
COLOURS = 2                                                 # never more than two: three or four strong ones look like a rainbow
CALM = 0.46                                                 # how pure a colour may be, 0 grey to 1
PLAYERS = {"chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "arc", "zen", "vlc", "mpv", "mpc-hc64", "mpc-hc", "wmplayer",
           "potplayermini64", "microsoft.media.player", "applicationframehost"}
UNNAMED = re.compile(r"^(?:a site|a tab|.* is) playing media$", re.I)      # private windows don't say what is playing

_THING = (r"(?:the |your |my )?(?:(?:video|film|movie|youtube)(?:'?s)? (?:colou?rs?|palette|background|glow|effect)|colou?rs? (?:of|from) (?:the |my )?(?:video|film|movie|youtube).*"
          r"|ambient (?:mode|light|colou?rs?|glow)|colou?r (?:effect|glow))")
OFF = re.compile(rf"^(?:please |can you |could you )*(?:(?:stop|don'?t|do not|no more) (?:match(?:ing)?|us(?:e|ing)|show(?:ing)?|copy(?:ing)?|follow(?:ing)?|tak(?:e|ing))|(?:turn|switch) off|disable|remove|stop) {_THING}$"
                 rf"|^(?:please )?(?:turn|switch) {_THING} off$|^(?:please )?(?:stay|go back to|be) (?:plain )?black(?: again)?$")
ON = re.compile(rf"^(?:please |can you |could you )*(?:start )?(?:match(?:ing)?|us(?:e|ing)|show|copy|follow|take|(?:turn|switch) on|enable) {_THING}$|^(?:please )?(?:turn|switch) {_THING} on$")


def asked(t: str) -> bool | None:
    """"Turn off the video colours" -> False, "match the video colours" -> True, anything else -> None."""
    return False if OFF.search(t) else True if ON.search(t) else None


# ------------------------------------------------------------------ colour
def _linear(c):
    c = np.asarray(c, dtype=float) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _screen(c):
    c = np.clip(c, 0, 1)
    return 255 * np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def luminance(c) -> float:
    return float(_linear(c) @ np.array([0.2126, 0.7152, 0.0722]))


def palette(picture: Image.Image) -> list[tuple] | None:
    """The two main colours, the strongest first: what fills the picture counts, and what is colourful counts more. None if it is all black."""
    small = picture.convert("RGB").resize((48, 27), Image.BOX).quantize(12, Image.Quantize.MEDIANCUT)
    table = np.array(small.getpalette()[:36], dtype=float).reshape(-1, 3)
    share = np.bincount(np.asarray(small).ravel(), minlength=len(table))[:len(table)] / (48 * 27)
    score = share ** 0.45 * (0.06 + np.ptp(table, axis=1) / (table.max(axis=1) + 60)) * (table.max(axis=1) > 26) * (share > 0.004)       # black bars don't count
    picked: list[np.ndarray] = []
    for apart in (60, 30):                                  # two different ones if there are two
        for i in np.argsort(-score):
            if len(picked) < COLOURS and score[i] > 0 and all(np.abs(table[i] - p).sum() > apart for p in picked):
                picked.append(table[i])
    picked = [p for p in picked if np.ptp(p) > 0.18 * p.max()] or picked      # greys only count in a grey film
    return [tuple(picked[i % len(picked)]) for i in range(COLOURS)] if picked else None


def light(c) -> np.ndarray:
    """The same colour (hue) as a quiet light: never purer than CALM and never fully bright. What is grey stays grey."""
    c = np.asarray(c, dtype=float)
    top = max(c.max(), 1.0)
    pure = np.ptp(c) / top                                  # 0 grey, 1 as strong as it gets
    sure = min(1.0, max(0.0, (pure - 0.05) / 0.13))         # almost grey: more would only invent a colour
    want = pure + sure * (min(CALM, max(pure, 0.34)) - pure)
    return min(190.0, 120 + 0.35 * c.max()) * min(1.0, 8 * c.max() / 255) * (1 - (1 - c / top) * (want / pure if pure > 0 else 0))


def in_order(old: np.ndarray, new: np.ndarray) -> np.ndarray:
    """New colours in the places of the old ones they are nearest to, so they glide and don't swap."""
    best = min(itertools.permutations(range(len(new))), key=lambda p: float(((new[list(p)] - old) ** 2).sum()))
    return new[list(best)]


# ------------------------------------------------------------------ looking
user32, gdi32, dwmapi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("dwmapi")
for _f in (user32.GetDC, user32.WindowFromPoint, user32.GetAncestor, gdi32.CreateCompatibleDC, gdi32.CreateDIBSection, gdi32.SelectObject):
    _f.restype = ctypes.c_void_p
_p, _i = ctypes.c_void_p, ctypes.c_int
user32.GetDC.argtypes, user32.ReleaseDC.argtypes, user32.GetAncestor.argtypes = [_p], [_p, _p], [_p, wt.UINT]
user32.WindowFromPoint.argtypes, user32.IsIconic.argtypes = [wt.POINT], [_p]
gdi32.CreateCompatibleDC.argtypes, gdi32.DeleteDC.argtypes, gdi32.DeleteObject.argtypes = [_p], [_p], [_p]
gdi32.CreateDIBSection.argtypes = [_p, _p, wt.UINT, ctypes.POINTER(_p), _p, wt.DWORD]
gdi32.SelectObject.argtypes, gdi32.SetStretchBltMode.argtypes = [_p, _p], [_p, _i]
gdi32.StretchBlt.argtypes = [_p, _i, _i, _i, _i, _p, _i, _i, _i, _i, wt.DWORD]


def grab(box: tuple, size: tuple = SIZE) -> np.ndarray | None:
    """This part of the screen, made tiny by Windows while it copies."""
    (x0, y0, x1, y1), (w, h) = box, size
    dc = user32.GetDC(None)
    mem, bits = gdi32.CreateCompatibleDC(dc), _p()
    head = ctypes.create_string_buffer(bytes(wt.DWORD(40)) + bytes(_i(w)) + bytes(_i(-h)) + bytes(wt.WORD(1)) + bytes(wt.WORD(32)) + bytes(24))
    bmp = gdi32.CreateDIBSection(dc, head, 0, ctypes.byref(bits), None, 0)
    old = gdi32.SelectObject(mem, bmp)
    try:
        gdi32.SetStretchBltMode(mem, 3)
        if not gdi32.StretchBlt(mem, 0, 0, w, h, dc, x0, y0, x1 - x0, y1 - y0, 0x00CC0020):
            return None
        return np.frombuffer(ctypes.string_at(bits, w * h * 4), np.uint8).reshape(h, w, 4)[:, :, 2::-1].copy()
    finally:
        gdi32.SelectObject(mem, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(None, dc)


def place(hwnd: int) -> tuple | None:
    r = wt.RECT()
    if user32.IsIconic(hwnd) or dwmapi.DwmGetWindowAttribute(wt.HWND(hwnd), 9, ctypes.byref(r), ctypes.sizeof(r)):
        return None
    return (r.left, r.top, r.right, r.bottom) if r.right - r.left > 200 and r.bottom - r.top > 150 else None


def in_sight(hwnd: int, box: tuple) -> bool:
    """Most of it is not behind another window."""
    x0, y0, x1, y1 = box
    spots = [(x0 + (x1 - x0) * a, y0 + (y1 - y0) * b) for a, b in ((.5, .5), (.2, .25), (.8, .25), (.2, .75), (.8, .75))]
    return sum(user32.GetAncestor(user32.WindowFromPoint(wt.POINT(int(x), int(y))), 2) == hwnd for x, y in spots) >= 3


def video_window(title: str, wins: list[dict]) -> dict | None:
    """The window that shows what is playing: its title holds the video's name."""
    players = [w for w in wins if w["exe"] in PLAYERS]
    if UNNAMED.match(title or ""):
        return next((w for w in players if w["active"]), None)
    squash = lambda s: re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", s)).lower()
    name = squash(title or "")[:40]
    return next((w for w in players if name in squash(w["title"])), None) if len(name) > 1 else None


def _run(counts: np.ndarray) -> tuple[int, int] | None:
    """The longest stretch that is busy, small gaps allowed."""
    busy = np.flatnonzero(counts > max(1, 0.2 * counts.max()))
    if not len(busy):
        return None
    parts = np.split(busy, np.flatnonzero(np.diff(busy) > 4) + 1)
    best = max(parts, key=lambda p: counts[p].sum())
    return int(best[0]), int(best[-1]) + 1


def usual(w: int, h: int) -> tuple:
    """Where a video page has its player."""
    return int(w * .04), int(h * .16), int(w * .64), int(h * .7)


def whole_player(part: tuple, w: int, h: int) -> tuple:
    """In a quiet scene only a little of the video moves: then the whole player counts, not that little bit."""
    x0, y0, x1, y1 = usual(w, h)
    inside = part[0] >= x0 - 8 and part[1] >= y0 - 5 and part[2] <= x1 + 8 and part[3] <= y1 + 5
    return (x0, y0, x1, y1) if inside and (part[2] - part[0]) * (part[3] - part[1]) < 0.25 * w * h else part


class Finder:
    """Where in the window the video is: the part that keeps moving."""

    def __init__(self) -> None:
        self.before, self.boxes = None, deque(maxlen=20)

    def look(self, now: np.ndarray) -> tuple | None:
        h, w = now.shape[:2]
        if self.before is not None:
            moved = np.abs(now.astype(int) - self.before).max(axis=2) > 10
            for _ in range(2):
                rows = _run(moved.sum(axis=1))
                cols = _run(moved[rows[0]:rows[1]].sum(axis=0)) if rows else None
                if not cols or cols[0] <= 0.62 * w:
                    break
                moved[:, cols[0]:] = False                  # the column on the right is live chat or other videos: look beside it
                cols = None
            if cols and (rows[1] - rows[0]) * (cols[1] - cols[0]) > 0.02 * w * h:
                self.boxes.append((cols[0], rows[0], cols[1], rows[1]))
        self.before = now.astype(int)
        whole = [(b[2] - b[0]) * (b[3] - b[1]) > 0.8 * w * h for b in self.boxes]
        some = [b for b, all_ in zip(self.boxes, whole) if not all_ or sum(whole) * 2 > len(whole)]      # a page you scrolled moves as a whole, once
        if not some:
            return None
        edges = np.array(some)
        return int(edges[:, 0].min()), int(edges[:, 1].min()), int(edges[:, 2].max()), int(edges[:, 3].max())


class Ambient:
    """Looks (its own thread) and glides (the notch's thread)."""

    def __init__(self, playing, on, log=print, reduced: bool = False) -> None:
        self.playing, self.on, self.log, self.reduced = playing, on, log, reduced          # playing() -> the names of what plays
        self.target: np.ndarray | None = None
        self.now = np.zeros((COLOURS, 3))
        self.strength, self.t, self.frame = 0.0, 0.0, 0.0
        self.finder, self.of, self.seen_at, self.last, self.size = Finder(), None, 0.0, None, 0

    def start(self) -> None:
        threading.Thread(target=self.run, daemon=True).start()

    def run(self) -> None:
        failed = 0
        while failed < 20:
            try:
                wait = self.look(time.time())
                failed = 0
            except Exception as e:                          # colours are only decoration: never in the way
                failed, wait = failed + 1, 5
                self.target = None
                self.log(f"Video colours: {type(e).__name__}: {e}")
            time.sleep(wait)

    def look(self, now: float) -> float:
        """One look. Returns how long to wait for the next one."""
        names = self.playing() if self.on() else []
        if not names:
            self.target = None
            return 0.7
        wins, win, box = windows.open_windows(), None, None
        for name in names:                                  # of several, the one you can see
            win = video_window(name, wins)
            box = win and place(win["hwnd"])
            if box and in_sight(win["hwnd"], box):
                break
            box = None
        if not box:
            if now - self.seen_at > 3:
                self.target = None
            return 1.0
        if self.of != (win["hwnd"], box, name):
            self.of, self.finder, self.last = (win["hwnd"], box, name), Finder(), None
        picture = grab(box)
        if picture is None:
            return 2.0
        part = self.finder.look(picture)
        if part is None:
            if self.waited(now):
                part = usual(*picture.shape[1::-1])          # a still picture with music
            else:
                return 0.4
        x0, y0, x1, y1 = whole_player(part, *picture.shape[1::-1])
        video = Image.fromarray(picture[y0:y1, x0:x1])
        h, w = picture.shape[:2]                            # the scene, without Buddy's own notch above and the chat beside it
        tiny = np.asarray(Image.fromarray(picture[int(h * .2):int(h * .7), :int(w * .64)]).resize((16, 9), Image.BOX), dtype=float)
        size = (x1 - x0) * (y1 - y0)
        self.seen_at = now
        if self.target is not None and self.last is not None and np.abs(tiny - self.last).mean() < 7 and size < 1.5 * self.size:
            return 1.0                                      # still the same scene: the same colours
        self.last, self.size = tiny, size
        found = palette(video)
        new = np.array(found if found else [(0, 0, 0)] * COLOURS, dtype=float)
        self.target = new if self.target is None else in_order(self.target, new)
        return 1.0

    def waited(self, now: float) -> bool:
        if getattr(self, "waiting_for", None) != self.of:
            self.waiting_for, self.waiting_since = self.of, now
        return now - self.waiting_since > 4

    def step(self, dt: float) -> int:
        """Glides on. The number changes when there is something new to paint; 0 is plain black."""
        target = self.target
        gliding = target is None or self.strength < 1 or np.abs(target - self.now).max() > 4
        if target is None:
            self.strength = max(0.0, self.strength - dt / 0.8)
        else:
            if self.strength == 0:
                self.now = target.copy()
            self.now += (target - self.now) * (1 - math.exp(-dt / 0.45))
            self.strength = min(1.0, self.strength + dt / 0.8)
        if self.strength <= 0:
            return 0
        self.t += dt
        self.frame += dt * (15 if gliding else 0 if self.reduced else 6)        # a slow drift needs few pictures
        return 1 + int(self.frame)

    # -------------------------------------------------------------- painting
    def colours(self, w: int, h: int, left: int = 0, above: int = 0, k: int = 1) -> Image.Image:
        """The colours side by side along the longer side of a notch of w x h, wandering slowly round it. Each keeps a part for itself and
        they pass into each other through a soft grey. `left` and `above`: how much further this picture reaches."""
        lying = w >= h
        n, more = (w, left) if lying else (h, above)
        u = (np.arange((n + 2 * more) // k + 1) * k + k / 2 - more) / n + (0 if self.reduced else self.t * 0.02)
        away = (u[:, None] - (np.arange(COLOURS) + 0.5) / COLOURS + 0.5) % 1 - 0.5
        share = np.exp(-(away / 0.24) ** 2)
        share, lit = share / share.sum(axis=1, keepdims=True), np.array([light(c) for c in self.now])
        mix = share @ lit
        apart = min(1.0, float(np.abs(lit[0] - lit[-1]).max()) / 60)       # alike: nothing to hide between them
        meet = (4 * share[:, :1] * share[:, 1:]) ** 0.5          # 0 where one is alone, 1 in the middle between them
        mix += (mix.mean(axis=1, keepdims=True) - mix) * 0.85 * meet * apart        # through a soft grey: red and blue would show a violet that isn't in the video
        strip = Image.fromarray(mix.clip(0, 255).astype(np.uint8)[None] if lying else mix.clip(0, 255).astype(np.uint8)[:, None], "RGB")
        return strip

    @staticmethod
    def edge(alpha: Image.Image, wide: float, held: tuple = (False, True, False, False)) -> Image.Image:
        """A line of this width, just inside the outline. `held`: the sides (left, top, right, bottom) where he is at the edge of the
        screen; there is no line there."""
        m, (w, h) = math.ceil(wide * 4), alpha.size
        a = np.pad(np.asarray(alpha), m, mode="edge")
        for on, side in zip(held, (np.s_[:, :m], np.s_[:m], np.s_[:, m + w:], np.s_[m + h:])):
            if not on:
                a[side] = 0
        inside = Image.fromarray(a).filter(ImageFilter.GaussianBlur(wide * 1.2)).crop((m, m, m + w, m + h))
        return inside.point([round(255 * max(0.0, min(1.0, (0.9 - v / 255) / 0.1))) for v in range(256)])

    def border(self, frame: Image.Image, wide: float, held: tuple = (False, True, False, False)) -> Image.Image:
        """The notch as it is, black, with its edge lit in the video's colours."""
        alpha = frame.getchannel("A")
        line = self.edge(alpha, wide, held)                    # (over the soft outermost pixels too, or a dark hairline stays)
        line = ImageChops.lighter(line, line.filter(ImageFilter.GaussianBlur(wide * 1.5)).point([v // 4 for v in range(256)]))      # a breath of it on the black
        out = frame.convert("RGB")
        out.paste(self.colours(*frame.size).resize(frame.size), (0, 0), line.point([round(v * self.strength) for v in range(256)]))
        out.putalpha(alpha)
        return out

    def glow(self, frame: Image.Image, wide: float, reach: int, above: int, much: float = 1.0, held: tuple = (False, True, False, False)) -> Image.Image:
        """The light that falls from that line onto the screen: strong close to it, soft further away. `above` is how far it may go up."""
        k = 2
        w, h = frame.width + 2 * reach, frame.height + reach + above
        alpha = frame.getchannel("A")
        line = ImageChops.multiply(alpha, self.edge(alpha, wide, held)).resize((max(1, frame.width // k), max(1, frame.height // k)), Image.BOX)
        small = Image.new("L", (w // k + 1, h // k + 1), 0)
        small.paste(line, (reach // k, above // k))
        close, far = (small.filter(ImageFilter.GaussianBlur(r / k)) for r in (reach / 9, reach / 3.2))
        soft = ImageChops.add(close.point([min(255, round(v * 0.9)) for v in range(256)]), far.point([min(255, round(v * 1.7)) for v in range(256)]))
        soft = soft.point([round(min(v, 170) * self.strength * much) for v in range(256)])
        lying = frame.width >= frame.height
        out = self.colours(*frame.size, reach, above if not lying else 0, k).resize(small.size)
        out.putalpha(soft)
        return out.resize((w, h), Image.BILINEAR)
