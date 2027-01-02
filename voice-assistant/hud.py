"""The left notch: what you just changed with a key (volume, mute, brightness, microphone, camera, airplane mode, lock keys).
Rules: DESIGN.md."""

from __future__ import annotations

import time

from PIL import Image, ImageDraw, ImageFilter

import edge
import notch

WIDE, TALL, HOLLOW, CORNER, STAY = 25, 168, 14, 15, 1.6
BAR_W, BAR_H, BAR_R = 15, 118, 6
GREY, TRACK = "#C9CACF", "#3A3A3C"
# kind: (sign when on/True, sign when off, colour when True, colour when False, name when True, name when False)
SWITCH = {"muted": ("\ue74f", "\ue767", "#FF453A", GREY, "SILENT", "SOUND ON"),
          "mic": ("\uf781", "\ue720", "#FF453A", "#30D158", "MIC OFF", "MIC ON"),
          "camera": ("\ue722/", "\ue722", "#BF5AF2", "#30D158", "CAMERA OFF", "CAMERA ON"),
          "airplane": ("\ue709", "\ue709/", "#FF9F0A", GREY, "AIRPLANE MODE", "AIRPLANE MODE OFF"),
          "caps": ("A", "a", "#40C8E0", GREY, "CAPS LOCK", "CAPS LOCK OFF"),
          "num": ("1", "1", "#7D7AFF", GREY, "NUM LOCK", "NUM LOCK OFF")}


def sign(glyph: str, size: int, colour: str) -> Image.Image:
    """One sign with transparency; a "/" after it strikes it through."""
    k, struck = 4, len(glyph) > 1 and glyph.endswith("/")
    n = round(size * 1.3) * k
    mask = Image.new("L", (n, n), 0)
    d = ImageDraw.Draw(mask)
    face = notch.font("SegoeIcons.ttf", size * k) if ord(glyph[0]) > 0xE000 else notch.font("segoeuib.ttf", size * k)
    d.text((n / 2, n / 2), glyph[0], font=face, fill=255, anchor="mm")
    if struck:
        a, b, w = n * 0.17, n * 0.83, size * k * 0.085
        for wide, fill in ((w * 2.9, 0), (w, 255)):
            d.line((a, a, b, b), fill=fill, width=round(wide))
    out = Image.new("RGBA", (n // k, n // k), colour)
    out.putalpha(mask.resize((n // k, n // k), Image.LANCZOS))
    return out


class LeftNotch:
    """Lives in the top notch's thread and is ticked by it."""

    def __init__(self, top, on: bool = True) -> None:
        self.top, self.on = top, on
        self.layer = notch.Layer("BuddyLeft", None, through=True)
        self.kind, self.value, self.until, self.painted = None, None, 0.0, None
        self.open, self.fill, self.turn = edge.Ease(), edge.Ease(), edge.Ease()
        self.signs = {}

    def show(self, kind: str, value) -> None:
        if kind == "muted" and not value and self.kind == "volume" and time.time() < self.until:
            return                                               # turning the volume up also unmutes: keep the bar
        fresh = kind != self.kind or self.open.x < 0.05
        self.kind, self.value, self.until = kind, value, time.time() + STAY
        if kind in SWITCH:
            self.turn.x, self.turn.v, self.turn.to = 1.0, 0.0, 0.0     # the new state rolls up into the middle
        else:
            self.fill.to = value / 100
            if fresh:
                self.fill.x = self.fill.to
        self.open.to = 1

    def _sign(self, glyph: str, size: int, colour: str) -> Image.Image:
        key = (glyph, size, colour)
        if key not in self.signs:
            self.signs[key] = sign(*key)
        return self.signs[key]

    def tick(self, now: float, dt: float) -> None:
        if not self.on:
            return
        if time.time() > self.until:
            self.open.to = 0
        if self.open.to == 0 and self.open.x < 0.015:
            self.layer.hide()
            self.painted = None
            return
        for s in (self.open, self.fill, self.turn):
            if self.top.reduced:
                s.x = s.to
            else:
                s.step(dt)
        P = self.top.px
        x0, y0, x1, y1 = self.top._work()
        out, fill, turn = max(0.0, self.open.x), min(1.0, max(0.0, self.fill.x)), min(1.0, max(0.0, self.turn.x))
        mid = self.top.clear(False, P(TALL))
        state = (self.kind, self.value, round(out, 3), round(fill, 3), round(turn, 2), x0, mid)
        if state == self.painted and self.layer.shown:
            return
        if self.painted is None:
            self.layer.raise_top()
        self.painted = state
        frame = self.draw(out, fill, turn)
        self.layer.paint(frame, x0, mid - frame.height // 2)

    def draw(self, out: float, fill: float, turn: float) -> Image.Image:
        P = self.top.px
        w, h = P(WIDE), P(TALL)
        inner = Image.new("RGBA", (w, h), notch.BLACK)
        cx, cy, label = w / 2 - P(0.5), h / 2, None
        if self.kind in SWITCH:
            on, off, c_on, c_off, n_on, n_off = SWITCH[self.kind]
            this, other = ((on, c_on), (off, c_off)) if self.value else ((off, c_off), (on, c_on))
            label = n_on if self.value else n_off
            for (glyph, colour), place, seen in ((this, turn, 1 - 0.65 * turn), (other, 1 + turn * 0.35, 0.35)):
                s = self._sign(glyph, P(15), colour).copy()
                s.putalpha(s.getchannel("A").point(lambda v, much=seen: int(v * much)))
                place = cy - P(9) + P(30) * place
                inner.alpha_composite(s, (round(cx - s.width / 2), round(place - s.height / 2)))
        else:
            bw, bh = P(BAR_W), P(BAR_H)
            bx, by = round(cx - bw / 2), round(cy - bh / 2)
            bar, full = Image.new("RGBA", (bw, bh), TRACK), Image.new("RGBA", (bw, bh), notch.WHITE)
            glyph = "\ue706" if self.kind == "bright" else "\ue992" if not self.value else "\ue993" if self.value < 34 else "\ue994" if self.value < 67 else "\ue995"
            for layer, colour in ((bar, "#FFFFFF"), (full, "#55565C")):
                s = self._sign(glyph, P(10), colour)
                layer.alpha_composite(s, ((bw - s.width) // 2, bh - s.height - P(4)))
            white = Image.new("L", (bw, bh), 0)
            white.paste(255, (0, round(bh * (1 - fill)), bw, bh))
            bar.paste(full, (0, 0), white)
            bar.putalpha(notch._round_mask(bw, bh, P(BAR_R)))
            inner.alpha_composite(bar, (bx, by))
        part = edge.swell(inner, out, P(HOLLOW), P(CORNER))
        face = notch.font("segoeuib.ttf", P(13))
        frame = Image.new("RGBA", (w + P(6) + (P(14) + int(face.getlength(label)) + P(10) if label else 0), max(h, part.height)), 0)
        frame.paste(part, (0, (frame.height - part.height) // 2))
        h, now = frame.height, part.width
        if label:
            words = Image.new("L", frame.size, 0)
            ImageDraw.Draw(words).text((now + P(12), h / 2 - P(9)), label, font=face, fill=round(255 * edge.smooth((out - 0.5) / 0.5)), anchor="lm")
            dark = words.filter(ImageFilter.GaussianBlur(P(2))).point(lambda v: min(150, int(v * 1.5)))
            under = Image.new("RGBA", frame.size, "#000000")
            under.putalpha(dark)
            over = Image.new("RGBA", frame.size, notch.WHITE)
            over.putalpha(words)
            frame = Image.alpha_composite(Image.alpha_composite(frame, under), over)
        return frame
