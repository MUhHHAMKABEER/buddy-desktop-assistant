"""The side notch: a small black tab on the right edge that shows how much of your Claude plan is left. Rules: DESIGN.md."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import math
import threading
from functools import lru_cache

from PIL import Image, ImageDraw

import edge
import notch

WIDE, TALL, RING, LINE, SIGN, HOLLOW, CORNER = 29, 92, 21, 2.5, 11, 16, 17
NEAR, FAR = 80, 105                                       # comes out when the mouse is this close, goes back beyond the second
CARD_W, CARD_TALL = 190, 124
TRACK, GREEN, YELLOW, RED = "#2B2B2B", "#22C97A", "#E9E02F", "#F0532D"


def colour(left: float) -> str:
    return GREEN if left >= 50 else YELLOW if left >= 20 else RED


@lru_cache(maxsize=8)
def burst(size: int) -> Image.Image:
    """Claude's sign: uneven rays from the middle."""
    k = 8
    n, img = size * k, Image.new("L", (size * k, size * k), 0)
    d = ImageDraw.Draw(img)
    for i, long in enumerate((1, .9, .97, .88, 1, .92, .96, .9, 1, .87, .95, .93)):
        a, r, wide = math.radians(i * 30 + (4 if i % 2 else -3)), n / 2 * long * 0.96, n * 0.036
        out, side = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
        point = lambda along, across: (n / 2 + out[0] * along + side[0] * across, n / 2 + out[1] * along + side[1] * across)
        d.polygon([point(0, -wide * .7), point(r, -wide * 1.15), point(r, wide * 1.15), point(0, wide * .7)], fill=255)
    return img.resize((size, size), Image.LANCZOS)


def ring(size: int, line: int, left: float | None) -> Image.Image:
    k = 6
    n, w = size * k, line * k
    img = Image.new("RGB", (n, n), notch.BLACK)
    d = ImageDraw.Draw(img)
    d.ellipse((0, 0, n - 1, n - 1), outline=TRACK, width=w)
    if left:
        c, r = colour(left), (n - w) / 2
        d.arc((0, 0, n - 1, n - 1), -90, -90 + 3.6 * min(100, left), fill=c, width=w)
        for a in ((-90, -90 + 3.6 * left) if left < 100 else ()):
            x, y = n / 2 + r * math.cos(math.radians(a)), n / 2 + r * math.sin(math.radians(a))
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=c)
    return img.resize((size, size), Image.LANCZOS)


class SideNotch:
    """Lives in the top notch's thread and is ticked by it."""

    def __init__(self, top, usage, on: bool = True) -> None:
        self.top, self.usage, self.on = top, usage, on
        self.layer = notch.Layer("BuddySide", self._message)
        self.through, self.painted, self.content, self.key, self.button, self.since = False, None, None, None, None, None
        self.open, self.card = edge.Ease(), edge.Ease()

    # ------------------------------------------------------------- picture
    def _draw(self, key: tuple) -> Image.Image:
        """The tab without its shape, as large as it is right now open."""
        limits, state, card, lit, _ = key
        P, f = self.top.px, notch.font
        w, h = P(WIDE) + round(P(CARD_W) * card), P(TALL) + round(P(CARD_TALL - TALL) * card)
        img = Image.new("RGB", (w, h), notch.BLACK)
        d, cx, size = ImageDraw.Draw(img), w - P(WIDE) / 2, P(RING)
        tight, y = min(limits, key=lambda x: x[1]) if limits else None, h // 2 - P(20)
        img.paste(ring(size, P(LINE), tight and tight[1]), (round(cx - size / 2), y))
        sign = P(SIGN)
        img.paste(Image.new("RGB", (sign, sign), notch.WHITE), (round(cx - sign / 2), round(y + size / 2 - sign / 2)), burst(sign))
        d.text((cx, y + size + P(11)), f"{tight[1]}%" if tight else "\u2013", font=f("seguisb.ttf", P(10)),
               fill=notch.WHITE if tight else notch.SECOND, anchor="mm")
        self.button = None
        if card > 0.4:                                          # the card with both limits
            left, right, row = P(16), w - P(WIDE) - P(6), (h - P(76)) // 2
            if not limits:
                line = {"signin": "Claude is signed out here", "missing": "Claude command not found"}.get(state, "Not known right now")
                d.text((left, h / 2 - (P(14) if state == "signin" else 0)), line, font=f("segoeui.ttf", P(12)), fill=notch.SECOND, anchor="lm")
                if state == "signin":
                    self.button = (left, h // 2 + P(2), left + P(64), h // 2 + P(28))
                    notch.rounded(img, self.button, P(13), notch.HOVER if lit else notch.CHIP)
                    d.text((left + P(32), h // 2 + P(15)), "Sign in", font=f("seguisb.ttf", P(12)), fill=notch.WHITE, anchor="mm")
            for name, much, resets in limits:
                d.text((left, row + P(7)), {"5 hours": "5-hour limit", "week": "This week"}.get(name, name), font=f("seguisb.ttf", P(11)), fill=notch.WHITE, anchor="lm")
                d.text((right, row + P(7)), f"{much}% left", font=f("seguisb.ttf", P(11)), fill=notch.WHITE, anchor="rm")
                bar = (left, row + P(16), right, row + P(20))
                notch.rounded(img, bar, P(2), TRACK)
                if much:
                    notch.rounded(img, (bar[0], bar[1], bar[0] + max(P(4), round((bar[2] - bar[0]) * much / 100)), bar[3]), P(2), colour(much))
                if resets:
                    d.text((left, row + P(29)), notch.clip(f"Starts again {resets}", f("segoeui.ttf", P(10)), right - left), font=f("segoeui.ttf", P(10)), fill=notch.SECOND, anchor="lm")
                row += P(40)
        if 0.4 < card < 0.95:                                   # the words come in softly while the card is still growing
            part = img.crop((0, 0, w - P(WIDE), h))
            img.paste(Image.blend(Image.new("RGB", part.size), part, edge.smooth((card - 0.4) / 0.55)), (0, 0))
        return img

    # ------------------------------------------------------------- one frame
    def tick(self, now: float, dt: float) -> None:
        top = self.top
        P, (x0, y0, x1, y1) = top.px, top._work()
        at = ctypes.wintypes.POINT()
        notch.GetCursorPos(ctypes.byref(at))
        w, h = P(WIDE) + round(P(CARD_W) * self.card.x), P(TALL) + round(P(CARD_TALL - TALL) * self.card.x)
        mid = top.clear(True, h)                                    # he may be standing there himself
        y = mid - h // 2
        away = math.hypot(max(x1 - w - at.x, 0, at.x - x1), max(y - at.y, at.y - y - h, 0))
        self.open.to = int(self.on and not top.full_screen and away < P(FAR if self.open.to else NEAR))
        inside = away == 0 and bool(self.open.to)
        self.since = (self.since or now) if inside else None
        self.card.to = int(inside and now - self.since > 0.45)     # rest on it for the details
        for spring in (self.open, self.card):
            if top.reduced:
                spring.x = spring.to
            else:
                spring.step(dt)
            spring.x = max(0.0, spring.x)
        if not self.open.to and self.open.x < 0.02:
            self.layer.hide()
            self.painted, self.card.x = None, 0.0
            return

        limits = tuple((v["name"], v["left"], v["resets"]) for v in self.usage.limits)
        b = self.button
        lit = bool(b) and inside and b[0] <= at.x - (x1 - w) < b[2] and b[1] <= at.y - y < b[3]
        if lit == self.through:                                    # only the button takes clicks; scroll bars under it keep working
            self.through = not lit
            self.layer.let_clicks_through(not lit)
        key = (limits, self.usage.state, round(self.card.x, 2), lit, P(100))
        shown = round(self.open.x, 3)
        if (key, shown, x1, mid) == self.painted and self.layer.shown:
            return
        if self.painted is None:
            self.layer.raise_top()
        self.painted = (key, shown, x1, mid)
        if key != self.key:
            self.key, self.content = key, self._draw(key)
        frame = edge.swell(self.content, self.open.x, P(HOLLOW), P(CORNER), right=True)
        self.layer.paint(frame, x1 - frame.width, mid - frame.height // 2)

    # ------------------------------------------------------------- mouse
    def _message(self, msg: int, wp: int, lp: int):
        if msg == 0x0021:                                        # never take the focus
            return 3
        if msg == 0x0202 and self.usage.state == "signin":
            threading.Thread(target=self.usage.sign_in, daemon=True).start()
            return 0
        return None
