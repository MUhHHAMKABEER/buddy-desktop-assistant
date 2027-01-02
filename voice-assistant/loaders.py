"""Small moving signs for what is really going on (internet, download, search...), dot numbers and the timer's ring.
Rules and references: DESIGN.md, "Loaders", "Dot numbers" and "Timer"."""

from __future__ import annotations

import math
import re
from functools import lru_cache

from PIL import Image, ImageDraw

FPS = 20
DIM = "#3A3A3A"
ROUND = {"wifi": 1.8, "download": 1.2, "search": 1.6, "send": 1.4, "read": 1.6, "picture": 1.8, "scan": 1.4, "think": 1.4}   # seconds
WORDS = [(kind, re.compile(p, re.I)) for kind, p in (
    ("wifi", r"\b(?:internet|wi-?fi|network|connect)"),
    ("download", r"^download"),
    ("send", r"^(?:writing to|sending|replying|messag)"),
    ("search", r"^(?:finding|search|looking (?:for|up|into)|research|let me (?:look|check|find))"),
    ("picture", r"^(?:having a look|looking|showing you|one look)|\b(?:photo|picture|camera|screen)\b"),
    ("read", r"^(?:reading|checking|let me think back|turning it into text|summari)"),
)]
DOTS = {"0": "01110 10001 10001 10001 10001 10001 01110", "1": "00100 01100 00100 00100 00100 00100 01110", "2": "11110 00001 00001 01110 10000 10000 11111",
        "3": "11110 00001 00001 01110 00001 00001 11110", "4": "10001 10001 10001 11111 00001 00001 00001", "5": "11111 10000 10000 11110 00001 00001 11110",
        "6": "01110 10000 10000 11110 10001 10001 01110", "7": "11111 00001 00001 00010 00100 00100 00100", "8": "01110 10001 10001 01110 10001 10001 01110",
        "9": "01110 10001 10001 01111 00001 00001 01110", ":": "0 0 1 0 1 0 0", ".": "0 0 0 0 0 0 1", "-": "000 000 000 111 000 000 000", " ": "00 00 00 00 00 00 00"}


def which(words: str, state: str = "") -> str:
    """The loader that fits what he says he is doing."""
    for kind, pattern in WORDS:
        if pattern.search(words or ""):
            return kind
    return "scan" if state == "agent" else "think"


def frame(now: float) -> int:
    return int(now * FPS)


def draw(kind: str, size: int, n: int, colour: str = "#FFFFFF", back: str = "#000000") -> Image.Image:
    """Picture number `n` of a loader, `size` tall and 1.2 times as wide."""
    return _draw(kind, size, n % round(ROUND[kind] * FPS), colour, back)


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


@lru_cache(maxsize=600)
def _draw(kind: str, size: int, n: int, colour: str, back: str) -> Image.Image:
    k = 6
    w, h = round(size * 1.2) * k, size * k
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    t = n / round(ROUND[kind] * FPS)                            # 0 to 1, how far this round is
    u, cx, cy = h / 20, w / 2, h / 2                            # drawn on a field 24 x 20
    X, Y = lambda x: cx + (x - 12) * u, lambda y: y * u

    def dot(x, y, r, lit=1.0):
        if lit > 0.02 and r > 0:
            d.ellipse((X(x) - r * u, Y(y) - r * u, X(x) + r * u, Y(y) + r * u), fill=round(255 * min(1, lit)))

    def line(points, wide=1.8, lit=1.0):
        p = [(X(x), Y(y)) for x, y in points]
        d.line(p, fill=round(255 * lit), width=round(wide * u), joint="curve")
        for x, y in (points[0], points[-1]):
            dot(x, y, wide / 2, lit)

    if kind == "wifi":                                          # the dot stays; the waves come from inside out and go together
        dot(12, 16.6, 1.5)
        for i, r in enumerate((5.0, 9.0, 13.0)):
            lit = _ease((t - 0.10 - 0.16 * i) / 0.14) * (1 - _ease((t - 0.74) / 0.2))
            if lit > 0.02:
                line([(12 + r * math.sin(a), 16.6 - r * math.cos(a)) for a in (math.radians(-44 + 88 * j / 16) for j in range(17))], 1.9, lit)
    elif kind == "download":
        line(((5.5, 17.6), (18.5, 17.6)))
        y = -6 + 20 * _ease(t / 0.55) - 1.2 * math.sin(math.pi * _ease((t - 0.55) / 0.2)) if t < 0.8 else 14.0
        lit = _ease(t / 0.25) * (1 - _ease((t - 0.82) / 0.18))
        if lit > 0.02:
            line(((12, y - 9.5), (12, y)), 1.9, lit)
            line(((8.2, y - 3.9), (12, y), (15.8, y - 3.9)), 1.9, lit)
    elif kind == "search":
        a = 2 * math.pi * t
        x, y = 11 + 2.6 * math.cos(a), 8.6 + 2.2 * math.sin(a)
        d.ellipse((X(x - 5), Y(y) - 5 * u, X(x + 5), Y(y) + 5 * u), outline=255, width=round(1.9 * u))
        line(((x + 3.9, y + 3.9), (x + 7.0, y + 7.0)), 2.1)
    elif kind == "send":
        shift = 0.9 * math.sin(2 * math.pi * t)
        x0, x1, y0, y1 = 8 + shift, 22 + shift, 5, 15.4
        d.rounded_rectangle((X(x0), Y(y0), X(x1), Y(y1)), 1.8 * u, outline=255, width=round(1.7 * u))
        line(((x0 + 1.4, y0 + 1.5), ((x0 + x1) / 2, y0 + 6.2), (x1 - 1.4, y0 + 1.5)), 1.6)
        for i, y in enumerate((7.2, 10.4, 13.4)):
            go = (t * 2 + i * 0.37) % 1
            long, right = 2.0 + 1.6 * (i == 1), 6.6 - 4.5 * go
            line(((right - long, y), (right, y)), 1.4, math.sin(math.pi * go))
    elif kind == "read":
        for side in (-1, 1):
            line(((12, 5), (12 + side * 8.6, 3.6), (12 + side * 8.6, 15.4), (12, 16.8)), 1.6)
        line(((12, 5), (12, 16.8)), 1.6)
        turn = _ease((t - 0.15) / 0.6)                          # a page goes from right to left
        if 0 < turn < 1:
            a = math.pi * turn
            x, lift = 12 + 7.2 * math.cos(a), 2.4 * math.sin(a)
            line(((12, 5), (x, 4.2 - lift), (x, 14.6 - lift), (12, 16.8)), 1.3, 0.85)
    elif kind == "picture":
        def card(angle, dx, dy, lit, cut):
            c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            at = lambda x, y: (12 + dx + x * c - y * s, 10 + dy + x * s + y * c)
            box = [at(*p) for p in ((-7, -5.6), (7, -5.6), (7, 5.6), (-7, 5.6))]
            if cut:
                d.polygon([(X(x), Y(y)) for x, y in box], fill=0)
            line(box + box[:2], 1.5, lit)
            if cut:
                line([at(*p) for p in ((-5, 3.4), (-1.6, -0.6), (1.0, 2.0), (2.8, 0.2), (5, 3.0))], 1.3)
                dot(*at(3.2, -2.6), 1.1)
        swing = math.sin(2 * math.pi * t)
        card(11 + 3 * swing, 1.6, -1.0, 0.55, False)
        card(-7 * swing, -0.8, 1.0, 1.0, True)
    elif kind == "scan":
        at = -1.5 + 9 * (0.5 - 0.5 * math.cos(2 * math.pi * t))
        for col in range(7):
            for row in range(4):
                dot(3 + 3 * col, 5.5 + 3 * row, 1.05, 0.22 + 0.78 * max(0.0, 1 - abs(col - at) / 1.6))
    else:                                                       # think: a wave of dots
        for col in range(7):
            y = 1.5 + 1.5 * math.sin(2 * math.pi * (t - col / 7))
            for row in range(4):
                dot(3 + 3 * col, 5.5 + 3 * row, 1.05, 0.16 + 0.84 * max(0.0, 1 - abs(row - y) / 0.95))
    out = Image.new("RGB", (w, h), back)
    out.paste(Image.new("RGB", (w, h), colour), (0, 0), mask)
    return out.resize((w // k, size), Image.LANCZOS)


@lru_cache(maxsize=200)
def number(text: str, step: float, colour: str = "#FFFFFF", back: str = "#000000") -> Image.Image:
    """Digits made of round dots, 7 dots tall, `step` from one dot to the next."""
    k, r = 4, 0.42
    signs = [DOTS[c].split() for c in text]
    cols = sum(len(s[0]) for s in signs) + len(signs) - 1
    img = Image.new("RGB", (max(1, round(cols * step * k)), round(7 * step * k)), back)
    d, x = ImageDraw.Draw(img), 0
    for s in signs:
        for row, bits in enumerate(s):
            for col, bit in enumerate(bits):
                if bit == "1":
                    mx, my = (x + col + 0.5) * step * k, (row + 0.5) * step * k
                    d.ellipse((mx - r * step * k, my - r * step * k, mx + r * step * k, my + r * step * k), fill=colour)
        x += len(s[0]) + 1
    return img.resize((img.width // k, img.height // k), Image.LANCZOS)


@lru_cache(maxsize=64)
def ring(size: int, part: float, wide: float, colour: str, track: str, back: str) -> Image.Image:
    """What is left, as an arc from the top clockwise, with round ends."""
    k = 4
    n, o = size * k, wide * k
    img = Image.new("RGB", (n, n), back)
    d = ImageDraw.Draw(img)
    d.ellipse((0, 0, n - 1, n - 1), outline=track, width=round(o))
    if part > 0:
        end = -90 + 360 * min(1.0, part)
        d.arc((0, 0, n - 1, n - 1), -90, end, fill=colour, width=round(o))
        for a in (math.radians(-90), math.radians(end)):
            x, y = n / 2 + (n - o) / 2 * math.cos(a), n / 2 + (n - o) / 2 * math.sin(a)
            d.ellipse((x - o / 2, y - o / 2, x + o / 2, y + o / 2), fill=colour)
    return img.resize((size, size), Image.LANCZOS)
