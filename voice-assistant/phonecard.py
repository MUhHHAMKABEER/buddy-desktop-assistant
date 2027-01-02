"""The picture your iPhone's camera reads to connect: shown in the middle of the screen for three minutes, click to close."""

from __future__ import annotations

import time

from PIL import Image, ImageDraw

import notch


def draw(address: str, code: str, px) -> Image.Image:
    import segno
    rows = [list(r) for r in segno.make(f"{address}/#k={code}", error="m", micro=False).matrix]
    dot = max(2, px(232) // len(rows))
    side = dot * len(rows)
    rim = 4 * dot                                           # the white edge a camera needs
    w, h = px(320), side + 2 * rim + px(170)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    notch.rounded(im, (0, 0, w, h), px(26), notch.BLACK)
    im.putalpha(notch._round_mask(w, h, px(26)))
    d, x0, y0 = ImageDraw.Draw(im), (w - side) // 2, px(20) + rim
    notch.rounded(im, (x0 - rim, y0 - rim, x0 + side + rim, y0 + side + rim), px(14), notch.WHITE)
    for y, r in enumerate(rows):
        for x, on in enumerate(r):
            if on:
                d.rectangle((x0 + x * dot, y0 + y * dot, x0 + (x + 1) * dot - 1, y0 + (y + 1) * dot - 1), fill="#000000")
    for text, file, size, colour, y in (("Point your iPhone's camera here", "seguisb.ttf", 14, notch.WHITE, side + 2 * rim + px(38)),
                                        ("Tailscale must be on, on the phone too", "segoeui.ttf", 12, notch.SECOND, side + 2 * rim + px(64)),
                                        (" ".join(code[i:i + 4] for i in range(0, len(code), 4)), "consola.ttf", 14, notch.WHITE, side + 2 * rim + px(94)),
                                        ("Click to close", "segoeui.ttf", 12, notch.SECOND, side + 2 * rim + px(130))):
        d.text((w / 2, y), text, font=notch.font(file, px(size)), fill=colour, anchor="ma")
    return im


class PhoneCard:
    """Ticked by the notch's thread."""

    def __init__(self, top) -> None:
        self.top, self.want, self.until = top, None, 0.0
        self.layer = notch.Layer("BuddyPhone", self._message)
        self.layer.hide_from_recordings(True)                       # the picture holds the code

    def show(self, address: str, code: str) -> None:                # from any thread
        self.want = (address, code)

    def tick(self, now: float) -> None:
        if self.want:
            im = draw(*self.want, self.top.px)
            self.want, self.until = None, time.time() + 180
            work = self.top._work()
            self.layer.paint(im, (work[0] + work[2] - im.width) // 2, work[1] + self.top.px(120))
            self.layer.raise_top()
        elif self.layer.shown and time.time() > self.until:
            self.layer.hide()

    def _message(self, msg: int, wp: int, lp: int):
        if msg == 0x0021:
            return 3
        if msg == 0x0202:
            self.until = 0.0
            return 0
        return None
