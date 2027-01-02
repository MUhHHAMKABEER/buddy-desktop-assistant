"""The shape and the motion both side notches share: a black tab that swells out of the screen's edge and sinks back."""

from __future__ import annotations

import functools
import math

import numpy as np
from PIL import Image


class Ease:
    """A spring from 0 to 1. Opening is lively with a trace of overshoot, closing is quicker and has none."""

    def __init__(self, value: float = 0.0) -> None:
        self.x = self.to = value
        self.v = 0.0

    def step(self, dt: float) -> None:
        speed, damping = (17.0, 0.74) if self.to >= self.x and self.to else (20.0, 1.0)
        for _ in range(4):
            self.v += (speed * speed * (self.to - self.x) - 2 * damping * speed * self.v) * dt / 4
            self.x += self.v * dt / 4
        if abs(self.to - self.x) < 0.002 and abs(self.v) < 0.03:
            self.x, self.v = self.to, 0.0


def smooth(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


@functools.lru_cache(160)
def shape(w: int, h: int, hollow: float, corner: float, right: bool = False) -> Image.Image:
    """The mask of a tab w wide and h high. It leaves the edge in a hollow curve and turns into a round corner; both are
    circles that touch, so there is no edge anywhere. Narrow (still opening), it is a soft bump."""
    k, both = 4, hollow + corner
    turn = math.acos(max(0.0, 1 - w / both))
    low, rise = hollow * math.sin(turn), both * math.sin(turn)
    if 2 * rise > h:                                            # too low for its curves: smaller ones
        return shape(w, h, hollow * h / (2 * rise) * 0.98, corner * h / (2 * rise) * 0.98, right)
    y = (np.arange(h * k) + 0.5) / k
    y = np.minimum(y, h - y)                                    # the same above and below
    first = hollow - np.sqrt(np.maximum(hollow ** 2 - np.minimum(y, hollow) ** 2, 0))
    second = w - corner + np.sqrt(np.maximum(corner ** 2 - np.clip(rise - y, 0, corner) ** 2, 0))
    out = np.where(y < low, first, np.where(y < rise, second, w))
    x = (np.arange(w * k) + 0.5) / k
    mask = (x[None, :] < out[:, None]).reshape(h, k, w, k).mean(axis=(1, 3))
    return Image.fromarray(((mask[:, ::-1] if right else mask) * 255).astype(np.uint8))


def swell(content: Image.Image, open_: float, hollow: float, corner: float, right: bool = False) -> Image.Image:
    """The tab at this moment of opening: it grows in both directions while what is on it comes in with the outer side."""
    w, h = content.size
    now, high = max(1, round(w * open_)), max(8, round(h * (0.5 + 0.5 * min(1.06, open_))))
    high += (h - high) % 2                                      # stays exactly centred
    seen = smooth((open_ - 0.35) / 0.55)
    part = Image.new("RGBA", (now, high), "#000000")
    if seen > 0:
        size = 0.86 + 0.14 * min(1.0, open_)
        small = content.convert("RGB")
        if size < 0.998:
            small = small.resize((max(1, round(w * size)), max(1, round(h * size))), Image.BILINEAR)
        if seen < 1:
            small = Image.blend(Image.new("RGB", small.size), small, seen)
        middle = now - w / 2 if not right else w / 2
        part.paste(small, (round(middle - small.width / 2), (high - small.height) // 2))
    part.putalpha(shape(now, high, hollow, corner, right))
    return part
