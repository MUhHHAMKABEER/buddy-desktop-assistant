"""The separate circle right of the top notch: the window you were in before this one. Rules: DESIGN.md."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import math
import threading

from PIL import Image, ImageDraw

import edge
import notch
import windows

SIZE, GAP, SIGN = 26, 8, 14                               # smaller than the notch: 5 free above it and below it
NEAR, FAR = 60, 85                                       # comes when the mouse is this close to it, goes beyond the second


class AppBubble:
    """Lives in the top notch's thread and is ticked by it."""
    NAME, LEFT = "BuddyApp", False

    def __init__(self, top, on: bool = True) -> None:
        self.top, self.on = top, on
        self.layer = notch.Layer(self.NAME, self._message)
        self.open, self.push = edge.Ease(), edge.Ease()
        self.win, self.painted, self.down, self.disc = None, None, False, {}

    def _disc(self, size: int, fill: str) -> Image.Image:
        if (size, fill) not in self.disc:
            if len(self.disc) > 200:
                self.disc.clear()
            big = Image.new("L", (size * 4, size * 4), 0)
            ImageDraw.Draw(big).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
            out = Image.new("RGBA", (size, size), fill)
            out.putalpha(big.resize((size, size), Image.LANCZOS))
            self.disc[size, fill] = out
        return self.disc[size, fill]

    def tick(self, now: float, dt: float) -> None:
        top, P = self.top, self.top.px
        size, sign_at = P(SIZE), P(SIGN)
        size += (P(notch.REST[1]) - size) % 2                 # the same number of pixels free above and below
        sign_at += (size - sign_at) % 2
        # its place follows the notch, whatever that is showing
        cx, cy, way_x, way_y = top.beside(size, P(GAP), self.LEFT)         # beside the notch on its middle line, or under the standing strip
        at = ctypes.wintypes.POINT()
        notch.GetCursorPos(ctypes.byref(at))
        away = max(0.0, math.hypot(at.x - cx, at.y - cy) - size / 2)
        wanted = self.on and not top.full_screen and not top.grab and not top.goo.on and self._there() and away < P(FAR if self.open.to else NEAR)
        self.open.to, over = int(bool(wanted)), away == 0
        if not over:
            self.down = False
        self.push.to = int(self.down)
        for s in (self.open, self.push):
            if top.reduced:
                s.x = s.to
            else:
                s.step(dt)
        out = max(0.0, self.open.x)
        picture = self._sign(sign_at) if out > 0.02 else None
        if picture is None or not self.open.to and out < 0.02:
            self.layer.hide()
            self.painted = None
            return
        # it slides out from under the notch's end while it grows, and goes back the same way
        d = max(2, round(size * (0.3 + 0.7 * out) * (1 - 0.06 * self.push.x)))
        back = (1 - min(1.0, out)) * (size * 0.5 + P(GAP))
        x, cy = cx - way_x * back, cy - way_y * back
        look = (d, round(x, 1), round(cy, 1), over, id(picture), round(out, 2))
        if look == self.painted and self.layer.shown:
            return
        if self.painted is None:
            self.layer.raise_top()
        self.painted = look
        img = self._disc(d, notch.CHIP if over else notch.BLACK).copy()
        seen, sign = edge.smooth((out - 0.35) / 0.5), max(1, round(sign_at * d / size))
        if seen > 0:
            mask = picture if sign == picture.width else picture.resize((sign, sign), Image.LANCZOS)
            white = Image.new("RGBA", (sign, sign), notch.WHITE)
            white.putalpha(mask.point(lambda v: int(v * seen)))
            img.alpha_composite(white, ((d - sign) // 2, (d - sign) // 2))
        self.layer.paint(img, round(x - d / 2), round(cy - d / 2))

    def _there(self) -> bool:
        if self.top.back_to:
            self.win = self.top.back_to
            return True
        return False

    def _sign(self, size: int) -> Image.Image | None:
        return windows.icon(self.win, size) if self.win else None

    def _clicked(self) -> None:
        if self.win:
            threading.Thread(target=windows.focus, args=(dict(self.win),), daemon=True).start()

    def _message(self, msg: int, wp: int, lp: int):
        if msg == 0x0021:                                        # never take the focus
            return 3
        if msg == 0x0020:
            notch.SetCursor(notch.LoadCursor(None, ctypes.c_void_p(32649)))
            return 1
        if msg == 0x0201:
            self.down = True
            return 0
        if msg == 0x0202:
            if self.down:
                self.down = False
                self._clicked()
            return 0
        return None


class PanelBubble(AppBubble):
    """The same circle on his left: the control panel."""
    NAME, LEFT = "BuddyPanel", True
    signs: dict = {}

    def _there(self) -> bool:
        return not self.top.panel

    def _sign(self, size: int) -> Image.Image:
        """Three sliders."""
        if size not in self.signs:
            n = size * 4
            im = Image.new("L", (n, n), 0)
            d = ImageDraw.Draw(im)
            for y, knob in ((0.2, 0.68), (0.5, 0.32), (0.8, 0.6)):
                d.line((n * 0.06, n * y, n * 0.94, n * y), fill=255, width=round(n * 0.085))
                x, r = n * knob, n * 0.135
                d.ellipse((x - r - n * 0.06, n * y - r - n * 0.06, x + r + n * 0.06, n * y + r + n * 0.06), fill=0)
                d.ellipse((x - r, n * y - r, x + r, n * y + r), fill=255)
            self.signs[size] = im.resize((size, size), Image.LANCZOS)
        return self.signs[size]

    def _clicked(self) -> None:
        self.top.open_panel()
