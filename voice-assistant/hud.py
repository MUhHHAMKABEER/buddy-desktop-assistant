"""The left notch: what you just changed with a key (volume, mute, brightness, microphone, camera, airplane mode, lock keys).
Rules: DESIGN.md."""

from __future__ import annotations

import time

from PIL import Image, ImageColor, ImageDraw

import edge
import notch

WIDE, HOLLOW, CORNER, STAY = 62, 14, 18, 1.6
TALL = {"level": 220, "switch": 156}
BLOCKS, BLOCK_W, BLOCK_H, STEP = 10, 36, 8.4, 11.4
TILE, EMPTY = 40, "#242426"
GREEN, RED = "#2FA37A", "#F26B5E"
# kind: (sign when True, sign when False, colour when True, colour when False (None: dark), words when True, words when False)
SWITCH = {"muted": ("\ue74f", "\ue767", RED, GREEN, ("Sound", "off"), ("Sound", "on")),
          "mic": ("\uf781", "\ue720", RED, GREEN, ("Mic", "off"), ("Mic", "on")),
          "camera": ("\ue722/", "\ue722", None, GREEN, ("Camera", "off"), ("Camera", "on")),
          "airplane": ("\ue709", "\ue709/", notch.WHITE, None, ("Airplane", "on"), ("Airplane", "off")),
          "caps": ("A", "a", notch.WHITE, None, ("Caps Lock", "on"), ("Caps Lock", "off")),
          "num": ("1", "1", notch.WHITE, None, ("Num Lock", "on"), ("Num Lock", "off"))}


def mix(a: str, b: str, part: float) -> tuple:
    (r, g, b_), (x, y, z) = ImageColor.getrgb(a), ImageColor.getrgb(b)
    return round(r + (x - r) * part), round(g + (y - g) * part), round(b_ + (z - b_) * part)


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
        self.kind, self.value, self.until, self.painted, self.born = None, None, 0.0, None, 0.0
        self.open, self.fill, self.turn, self.pop, self.bump, self.tall = (edge.Ease() for _ in range(6))
        self.signs = {}

    def show(self, kind: str, value) -> None:
        if kind == "muted" and not value and self.kind == "volume" and time.time() < self.until:
            return                                               # turning the volume up also unmutes: keep the blocks
        fresh = self.open.to == 0 or self.open.x < 0.05
        other = fresh or (kind in SWITCH) != (self.kind in SWITCH) or kind != self.kind
        end = not other and value == self.value and value in (0, 100)
        self.kind, self.value, self.until = kind, value, time.time() + STAY
        if other:
            self.born = time.time()                              # its parts come in one after the other
        if kind in SWITCH:
            self.turn.x, self.turn.v, self.turn.to = 0.0, 0.0, 1.0
            self.pop.x, self.pop.v, self.pop.to = 0.8, 0.0, 1.0
        else:
            self.fill.to = value / 100
            if other:
                self.fill.x, self.fill.v = self.fill.to, 0.0
            if end:                                              # already as far as it goes: a small knock
                self.bump.x, self.bump.v, self.bump.to = (1.0 if value else -1.0), 0.0, 0.0
        self.tall.to = TALL["switch" if kind in SWITCH else "level"]
        if fresh:
            self.tall.x, self.tall.v = self.tall.to, 0.0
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
        for s in (self.open, self.fill, self.turn, self.pop, self.bump, self.tall):
            if self.top.reduced:
                s.x = s.to
            else:
                s.step(dt)
        P = self.top.px
        x0, y0, x1, y1 = self.top._work()
        out, age = max(0.0, self.open.x), 9.0 if self.top.reduced else min(9.0, time.time() - self.born)
        mid = self.top.clear(False, P(TALL["level"]))
        state = (self.kind, self.value, round(out, 3), round(self.fill.x, 3), round(self.turn.x, 2), round(self.pop.x, 3), round(self.bump.x, 3), round(self.tall.x),
                 round(min(age, 0.5), 2), x0, mid, P(100))
        if state == self.painted and self.layer.shown:
            return
        if self.painted is None:
            self.layer.raise_top()
        self.painted = state
        frame = self.draw(out, age)
        self.layer.paint(frame, x0, mid - frame.height // 2)

    def draw(self, out: float, age: float = 9.0) -> Image.Image:
        P = self.top.px
        inner = Image.new("RGB", (P(WIDE), P(self.tall.x) // 2 * 2), notch.BLACK)
        (self._switch if self.kind in SWITCH else self._level)(inner, age)
        return edge.swell(inner, out, P(HOLLOW), P(CORNER))

    def _level(self, img: Image.Image, age: float) -> None:
        """Ten blocks that come in from below one by one and fill up as you turn it; the number counts along."""
        P, k = self.top.px, 3
        cx, cy, fill = img.width / 2, img.height / 2, min(1.0, max(0.0, self.fill.x))
        up, low = round(cy - P(64)), round(cy + P(68))           # only where the blocks are
        part = Image.new("RGB", (img.width * k, (low - up) * k), notch.BLACK)           # three times as large, so it glides between the pixels
        d, s = ImageDraw.Draw(part), P(100) / 100 * k
        wide, high, step = BLOCK_W * s, BLOCK_H * s, STEP * s
        foot = (cy + P(56) - up) * k - self.bump.x * 4 * s
        for i in range(BLOCKS):
            seen = edge.smooth((age - 0.05 - i * 0.018) / 0.16)
            if seen <= 0:
                continue
            y, lit = foot - i * step + (1 - seen) * 7 * s, min(1.0, max(0.0, fill * BLOCKS - i))
            x = cx * k - wide / 2
            d.rounded_rectangle((x, y - high, x + wide, y), 3 * s, fill=mix(notch.BLACK, EMPTY, seen))
            if lit > 0.03:
                d.rounded_rectangle((x, y - high, x + max(high, wide * lit), y), 3 * s, fill=mix(notch.BLACK, notch.WHITE, seen))
        img.paste(part.reduce(k), (0, up))
        seen = edge.smooth(age / 0.18)
        number = str(round(fill * 100) if abs(self.fill.to - self.fill.x) > 0.015 else self.value)
        ImageDraw.Draw(img).text((cx, cy - P(73)), number, font=notch.font("seguisb.ttf", P(17)), fill=mix(notch.BLACK, notch.WHITE, seen), anchor="mm")
        glyph = "\ue706" if self.kind == "bright" else "\ue992" if not self.value else "\ue993" if self.value < 34 else "\ue994" if self.value < 67 else "\ue995"
        s = self._sign(glyph, P(14), notch.WHITE)
        img.paste(s, (round(cx - s.width / 2), round(cy + P(77) - s.height / 2)), s.getchannel("A").point(lambda v: int(v * seen)))

    def _switch(self, img: Image.Image, age: float) -> None:
        """A tile in the very middle with the sign. On: its colour rises in it. Off: the colour runs out."""
        P = self.top.px
        on, off, c_on, c_off, n_on, n_off = SWITCH[self.kind]
        glyph, colour, before, words = (on, c_on, c_off, n_on) if self.value else (off, c_off, c_on, n_off)
        turn, k = min(1.0, max(0.0, self.turn.x)), 2
        n, r = P(TILE) * k, P(11) * k
        level = turn if colour else 1 - turn                     # how high the colour stands
        faces = []
        for ground, ink in ((EMPTY, notch.SECOND), (colour or before, notch.BLACK)):
            face, s = Image.new("RGB", (n, n), ground), self._sign(glyph, P(18) * k, ink)
            face.paste(s, ((n - s.width) // 2, (n - s.height) // 2), s)
            faces.append(face)
        tile = faces[0]
        top = round(n * (1 - level))
        if top < n:
            tile.paste(faces[1].crop((0, top, n, n)), (0, top))
        size = max(8, round(P(TILE) * self.pop.x))
        size += (size - img.width) % 2
        tile, mask = tile.resize((size, size), Image.LANCZOS), notch._round_mask(size, size, round(r / k * size / P(TILE)))
        cx, cy = img.width // 2, img.height // 2
        img.paste(tile, (cx - size // 2, cy - size // 2), mask)
        d, lit = ImageDraw.Draw(img), bool(colour) and colour != RED
        for i, (word, face, ink) in enumerate(((words[0], "seguisb.ttf", notch.WHITE), (words[1], "segoeui.ttf", notch.WHITE if lit else notch.SECOND))):
            seen = edge.smooth((age - 0.06 - i * 0.04) / 0.18)
            if seen > 0:
                d.text((img.width / 2, cy + P(32 + 13 * i) + (1 - seen) * P(4)), word, font=notch.font(face, P(10)), fill=mix(notch.BLACK, ink, seen), anchor="mm")
