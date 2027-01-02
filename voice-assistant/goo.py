"""Buddy as a liquid: strands that reach for the edge of the screen, grip it, pull him over and snap when he is taken away.

Every shape is a distance (below zero = inside), so shapes flow together with a smooth minimum (Inigo Quilez,
iquilezles.org/articles/smin). The distances are worked out on every second pixel and then enlarged: they are smooth, so
the edge drawn from them stays sharp. Places: (x, y) with -1 left/top, 1 right/bottom, 0 neither; (0, 0) floats.
"""

from __future__ import annotations

import math
import random
from functools import lru_cache

import numpy as np
from PIL import Image

HOME, AIR = (0, -1), (0, 0)
REACH, HOLD, MIDDLE = 96, 84, 90                              # strands come from here / he takes the edge / the top's middle
FAR = 9000.0
BACK, DOWN, DEEP = 84, 23, 46                                # to another screen: how far he pulls back, lets himself down, and how low he arrives


def smin(a, b, k: float):
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h * h * k / 4


def pads(place: tuple, ear: int) -> tuple[int, int, int, int]:
    """Room the hollow curves need beside the body: left, top, right, bottom."""
    sx, sy = place
    return (ear if sy and sx >= 0 else 0, ear if sx and sy >= 0 else 0, ear if sy and sx <= 0 else 0, ear if sx and sy <= 0 else 0)


def _box(x, y, x0, y0, x1, y1, r):
    qx, qy = np.abs(x - (x0 + x1) / 2) - ((x1 - x0) / 2 - r), np.abs(y - (y0 + y1) / 2) - ((y1 - y0) / 2 - r)
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


def _flare(out, deep, ear):
    """The hollow curve between the body's side (`out` = how far from it) and the edge (`deep` = how far from that)."""
    curve = np.maximum(ear - np.hypot(ear - out, np.minimum(deep - ear, 0)), deep - ear)
    return np.where(out < 0, 1e3, np.where(out <= ear, curve, np.hypot(out - ear, np.maximum(deep, 0))))


def distance(x, y, box: tuple, r: float, ear: float, place: tuple, area: tuple | None = None):
    """The still shape: flat on its edges, round where it is free, a hollow curve at both ends. area: where the edges are, if he is not quite there."""
    (x0, y0, x1, y1), (sx, sy) = box, place
    a0, b0, a1, b1 = area or box
    d = _box(x, y, x0 - (FAR if sx < 0 else 0), y0 - (FAR if sy < 0 else 0), x1 + (FAR if sx > 0 else 0), y1 + (FAR if sy > 0 else 0), r)
    if ear > 0.5:
        if sy:
            deep = y - b0 if sy < 0 else b1 - y
            if sx >= 0:
                d = np.minimum(d, _flare(x0 - x, deep, ear))
            if sx <= 0:
                d = np.minimum(d, _flare(x - x1, deep, ear))
        if sx:
            deep = x - a0 if sx < 0 else a1 - x
            if sy >= 0:
                d = np.minimum(d, _flare(y0 - y, deep, ear))
            if sy <= 0:
                d = np.minimum(d, _flare(y - y1, deep, ear))
    return d


@lru_cache(maxsize=96)
def mask(w: int, h: int, ear: int, r: float, place: tuple) -> Image.Image:
    left, top, right, bottom = pads(place, ear)
    x = np.arange(w + left + right, dtype=np.float32)[None, :] + 0.5
    y = np.arange(h + top + bottom, dtype=np.float32)[:, None] + 0.5
    d = distance(x, y, (left, top, left + w, top + h), r, ear, place)
    return Image.fromarray((np.clip(0.5 - d, 0, 1) * 255).astype(np.uint8))


def near(box: tuple, area: tuple, within: float) -> tuple:
    """The edge or corner this box is close to."""
    (x0, y0, x1, y1), (a0, b0, a1, b1) = box, area
    left, right, top, bottom = x0 - a0, a1 - x1, y0 - b0, b1 - y1
    sx = 0 if min(left, right) >= within else -1 if left <= right else 1
    sy = 0 if min(top, bottom) >= within else -1 if top <= bottom else 1
    return sx, sy


def walls(place: tuple) -> list[tuple]:
    return [w for w in ((place[0], 0), (0, place[1])) if w != (0, 0)]


class Strand:
    """One thread from the body to an edge."""

    def __init__(self, wall: tuple, u: float, s: float) -> None:
        self.wall, self.u, self.s = wall, u, s
        self.reach = REACH * s * random.uniform(0.62, 1.0)
        self.limit = REACH * s * random.uniform(1.15, 1.75)
        self.speed = random.uniform(5.5, 9.5)                  # lengths per second
        self.curl = random.choice((-1, 1)) * random.uniform(0.5, 1.0)
        self.phase = random.uniform(0, 6.28)
        self.out = 0.0                                         # how far it has come, 0 to 1
        self.tip = None                                        # the spot it holds
        self.foot = self.left = 0.0                            # the foot's size / what stays on the edge after a snap
        self.wait = random.uniform(0, 0.06)
        self.stub = None

    def root(self, box) -> tuple:
        x0, y0, x1, y1 = box
        cx, cy, hw, hh = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
        wx, wy = self.wall
        return (cx + self.u * hw * 0.74, cy + wy * hh * 0.55) if wy else (cx + wx * (hw - min(hw, hh) * 0.5), cy + self.u * hh * 0.6)

    def aim(self, box, area) -> tuple:
        x, y = self.root(box)
        a0, b0, a1, b1 = area
        fan = self.u * 30 * self.s
        return (min(a1, max(a0, x + fan)), b0 if self.wall[1] < 0 else b1) if self.wall[1] else (a0 if self.wall[0] < 0 else a1, min(b1, max(b0, y + fan * 1.3)))

    def step(self, dt: float, box, area, wanted: bool, hurry: bool) -> None:
        (rx, ry), aim = self.root(box), self.aim(box, area)
        self.left = max(0.0, self.left - dt / 0.2)
        self.wait = max(0.0, self.wait - dt)
        if self.tip:
            self.foot = min(1.0, self.foot + dt / 0.14)
            if math.hypot(self.tip[0] - rx, self.tip[1] - ry) > self.limit and not hurry or not wanted:
                self.stub, self.left = (self.tip, (rx, ry)), 1.0                 # it snaps: both ends go back
                self.tip, self.foot, self.out, self.wait = None, 0.0, 0.5, 0.1
            return
        gap = abs(aim[1] - ry) if self.wall[1] else abs(aim[0] - rx)
        if wanted and not self.wait and (hurry or gap < self.reach):
            self.out += self.speed * (1.8 if hurry else 1) * dt
            if self.out >= 1:
                self.out, self.tip = 1.0, aim
        else:
            self.out = max(0.0, self.out - dt / 0.13)

    def alive(self) -> bool:
        return self.out > 0.02 or self.left > 0

    def lines(self, box, area, now: float, lag: tuple) -> list[tuple]:
        """Pieces (x, y, r, x, y, r) of it at this moment."""
        s, out = self.s, []
        rx, ry = self.root(box)
        if self.out > 0.02:
            tx, ty = self.tip or self.aim(box, area)
            tx, ty = rx + (tx - rx) * self.out, ry + (ty - ry) * self.out
            long = math.hypot(tx - rx, ty - ry) or 1.0
            sway = self.curl * (0.16 * long + 3 * s) * (0.8 + 0.35 * math.sin(now * 5 + self.phase))
            mx = (rx + tx) / 2 - (ty - ry) / long * sway - lag[0] * 0.5
            my = (ry + ty) / 2 + (tx - rx) / long * sway - lag[1] * 0.5
            full = max(0.35, min(1.5, 1.5 - long / self.limit))     # the same liquid in a longer thread: thinner
            thick, thin = 6.0 * s * full, 1.5 * s * max(0.6, full)
            end = (1.4 + 2.6 * self.foot) * s if self.tip else 2.5 * s
            before, n = None, 7
            for i in range(n + 1):
                t = i / n
                a, b, c = (1 - t) ** 2, 2 * t * (1 - t), t * t
                r = thin + (thick - thin) * (1 - t) ** 3 + max(0.0, end - thin) * max(0.0, (t - 0.72) / 0.28) ** 2
                point = (a * rx + b * mx + c * tx, a * ry + b * my + c * ty, r)
                if before:
                    out.append((*before, *point))
                before = point
        if self.left > 0 and self.stub:                        # what is left on the edge shrinks into it
            (x, y), (bx, by) = self.stub
            k = 0.42 * self.left ** 1.5
            out.append((x, y, 3.4 * s * self.left, x + (bx - x) * k, y + (by - y) * k, 1.6 * s * self.left))
        return out


def draw(size: tuple, origin: tuple, body: tuple, r: float, ear: float, place: tuple, still: float, lines: list, neck: float,
         wobble: float, now: float, area: tuple, edges: list, s: float, step: int = 2) -> tuple[Image.Image, Image.Image]:
    """(mask, light) of the liquid. size, origin: the picture and where it lies on the screen; still: 1 = the shape it has at rest."""
    w, h = size
    cols, rows = w // step + 2, h // step + 2
    x = (np.arange(cols, dtype=np.float32) * step + origin[0])[None, :]
    y = (np.arange(rows, dtype=np.float32) * step + origin[1])[:, None]
    d = np.full((rows, cols), 1e3, np.float32)
    if still < 0.999 or place == AIR:
        d = _box(x, y, *body, r).astype(np.float32)
        if lines:
            threads, room = np.full_like(d, 1e3), 14 * s
            for ax, ay, ar, bx, by, br in lines:
                i0, i1 = int((min(ax, bx) - room - origin[0]) / step), int((max(ax, bx) + room - origin[0]) / step) + 2
                j0, j1 = int((min(ay, by) - room - origin[1]) / step), int((max(ay, by) + room - origin[1]) / step) + 2
                i0, j0 = max(0, i0), max(0, j0)
                if i0 >= min(i1, cols) or j0 >= min(j1, rows):
                    continue
                px, py, vx, vy = x[:, i0:i1] - ax, y[j0:j1] - ay, bx - ax, by - ay
                t = np.clip((px * vx + py * vy) / max(1e-3, vx * vx + vy * vy), 0, 1)
                part = threads[j0:j1, i0:i1]
                np.minimum(part, np.hypot(px - t * vx, py - t * vy) - (ar + (br - ar) * t), out=part)
            d = smin(d, threads, 9 * s)
        a0, b0, a1, b1 = area
        for wx, wy in edges:
            deep = (y - b0 if wy < 0 else b1 - y) if wy else (x - a0 if wx < 0 else a1 - x)
            d = smin(d, np.broadcast_to(deep + 0.6, d.shape), neck)
    if still > 0.001 and place != AIR:
        full = distance(x, y, body, r, ear, place, area)
        d = d * (1 - still) + full * still if still < 0.999 else full
    d = np.broadcast_to(d, (rows, cols)).astype(np.float32)
    if wobble > 0.05:
        d = d + wobble * (np.sin(x * (0.045 / s) + now * 17) + np.sin(y * (0.06 / s) - now * 15 + x * (0.02 / s))).astype(np.float32) * 0.5
    gy, gx = np.gradient(d, step)
    light = np.clip(-0.45 * gx - 0.89 * gy, 0, 1) ** 2 * np.exp(-((d + 2.6 * s) / (1.3 * s)) ** 2)
    box = (0, 0, w / step, h / step)
    half = (0.5 / step,) * 2                                   # the samples lie on pixel corners, not in their middles
    grow = lambda a: np.asarray(Image.fromarray(a.astype(np.float32)).resize((w, h), Image.BILINEAR, box=(half[0], half[1], box[2] + half[0], box[3] + half[1])))
    alpha = np.clip(0.5 - grow(d), 0, 1)
    return Image.fromarray((alpha * 255).astype(np.uint8)), Image.fromarray((np.clip(grow(light), 0, 1) * 255).astype(np.uint8))


def drops(strands: list, place: tuple, area: tuple, screen: tuple, now: float, s: float) -> tuple | None:
    """(picture, x, y) of what is left on an edge after he has jumped off it, or None."""
    lines = [p for t in strands for p in t.lines((0, 0, 1, 1), area, now, (0, 0))]
    if not lines:
        return None
    room = 16 * s
    x0, y0 = (int(max(screen[i], min(min(p[i], p[i + 3]) for p in lines) - room)) for i in (0, 1))
    x1, y1 = (int(min(screen[i + 2], max(max(p[i], p[i + 3]) for p in lines) + room)) for i in (0, 1))
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    shape, _ = draw((x1 - x0, y1 - y0), (x0, y0), (-FAR, -FAR, 1 - FAR, 1 - FAR), 0.5, 0, place, 0.0, lines, 10 * s, 0.0, now, area, walls(place), s)
    picture = Image.new("RGBA", shape.size, "#000000")
    picture.putalpha(shape)
    return picture, x0, y0


class Goo:
    """What is liquid about him right now. The notch tells it where the body is; it answers with the picture's shape."""

    def __init__(self, s: float) -> None:
        self.s, self.strands, self.mode = s, [], None          # mode: None still, "hand", "fly", "sink", "crouch", "leap"
        self.still, self.splash, self.splash_v, self.wobble, self.calm = 1.0, 0.0, 0.0, 0.0, 0.0
        self.x = self.y = self.vx = self.vy = 0.0              # the body's middle, when it isn't simply at its place
        self.lag, self.place, self.sunk, self.then = (0.0, 0.0), HOME, 0.0, None
        self.start, self.back, self.coil = (0.0, 0.0), (0.0, 0.0), 0.0          # where a jump begins, which way he pulls back, how tight he is

    @property
    def on(self) -> bool:
        return self.mode is not None or bool(self.strands) or self.still < 1 or self.wobble > 0.05 or abs(self.splash) > 0.01

    def rest(self) -> None:
        self.mode, self.strands, self.still, self.splash, self.splash_v, self.wobble, self.sunk, self.then, self.coil = None, [], 1.0, 0.0, 0.0, 0.0, 0.0, None, 0.0

    def take(self, place: tuple, box: tuple, area: tuple) -> None:
        """Into the hand. What he held on to still holds him."""
        self.mode, self.place, self.sunk, self.then = "hand", place if place != AIR else self.place, 0.0, None
        self.still = self.still if place != AIR else 0.0
        self.strands = [] if place != AIR else self.strands
        self.want(place)
        for t in self.strands:
            if place != AIR:
                t.out, t.tip, t.foot = 1.0, t.aim(box, area), 1.0

    def crouch(self, place: tuple, box: tuple, area: tuple, to: tuple, then: tuple) -> None:
        """Before a jump to another screen: away from it, like a spring, while the strands still hold on. to: where he is going."""
        self.take(place, box, area)
        self.x, self.y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        dx, dy = to[0] - self.x, to[1] - self.y
        self.back = (-math.copysign(BACK * self.s, dx), -place[1] * DOWN * self.s) if abs(dx) >= abs(dy) else (0.0, -math.copysign(BACK * self.s, dy))
        self.mode, self.start, self.sunk, self.then = "crouch", (self.x, self.y), 0.0, then

    def leap(self) -> None:
        """Off he goes: whatever held him snaps and runs back into the edge."""
        for t in self.strands:
            if t.tip:
                t.stub, t.left = (t.tip, (self.x, self.y)), 1.0
            t.tip, t.foot, t.out, t.wait = None, 0.0, 0.0, 0.0
        self.mode, self.start, self.sunk, self.then, self.still = "leap", (self.x, self.y), 0.0, None, 0.0

    def want(self, place: tuple) -> None:
        """Strands for these edges."""
        have = {t.wall for t in self.strands}
        edges = walls(place)
        for wall in edges:
            if wall not in have:
                n = 4 if len(edges) > 1 else 7 if wall[1] else 5
                for i in range(n):
                    self.strands.append(Strand(wall, max(-1, min(1, -1 + 2 * (i + 0.5) / n + random.uniform(-0.1, 0.1))), self.s))

    def moved(self, x: float, y: float, dt: float) -> None:
        """Where the hand has the body now."""
        if dt > 0:
            give = 1 - math.exp(-dt / 0.05)
            self.vx += ((x - self.x) / dt - self.vx) * give
            self.vy += ((y - self.y) / dt - self.vy) * give
        self.x, self.y = x, y

    def step(self, dt: float, now: float, size: tuple, goal: tuple, place: tuple, area: tuple) -> tuple:
        """One moment on. size: of the body, goal: the middle it belongs to. Returns the body's box."""
        s, (w, h) = self.s, size
        if self.mode == "fly":
            for _ in range(4):
                self.vx += (190 * (goal[0] - self.x) - 19.5 * self.vx) * dt / 4
                self.vy += (190 * (goal[1] - self.y) - 19.5 * self.vy) * dt / 4
                self.x, self.y = self.x + self.vx * dt / 4, self.y + self.vy * dt / 4
            if math.hypot(goal[0] - self.x, goal[1] - self.y) < 0.6 and math.hypot(self.vx, self.vy) < 14 * s:
                self.mode, self.x, self.y, self.vx, self.vy = None, *goal, 0.0, 0.0
        elif self.mode == "sink":
            self.sunk = min(1.0, self.sunk + dt / 0.24)
            t = self.sunk
            t = 4 * t ** 3 if t < 0.5 else 1 - (2 - 2 * t) ** 3 / 2
            self.x, self.y = goal[0] + place[0] * (w + 4 * s) * t * (0 if place[1] else 1), goal[1] + place[1] * (h + 4 * s) * t
        elif self.mode == "crouch":
            self.sunk = min(1.0, self.sunk + dt / 0.34)
            t = 1 - (1 - min(1.0, self.sunk / 0.85)) ** 3         # quickly back, a blink of stillness, then off
            self.coil = t
            a0, b0, a1, b1 = area
            x, y = self.start[0] + self.back[0] * t, self.start[1] + self.back[1] * t
            self.x, self.y = max(min(a0 + w / 2, self.start[0]), min(max(a1 - w / 2, self.start[0]), x)), max(min(b0 + h / 2, self.start[1]), min(max(b1 - h / 2, self.start[1]), y))
        elif self.mode == "leap":
            far = math.hypot(goal[0] - self.start[0], goal[1] - self.start[1])
            self.sunk = min(1.0, self.sunk + dt / (0.34 + min(0.22, far / (9000 * s))))
            self.coil *= math.exp(-dt / 0.03)
            t = 1 - (1 - self.sunk) ** 2.4
            x = self.start[0] + (goal[0] - place[0] * DEEP * s - self.start[0]) * t
            y = self.start[1] + (goal[1] - place[1] * DEEP * s - self.start[1]) * t
            self.vx, self.vy = (x - self.x) / max(dt, 1e-3), (y - self.y) / max(dt, 1e-3)
            self.x, self.y = x, y
            if self.sunk >= 0.84:
                self.want(place)
                self.mode, self.vx, self.vy = "fly", self.vx * 0.5, self.vy * 0.5                  # now the strands take him
        elif self.mode is None:
            self.x, self.y = goal
        speed = math.hypot(self.vx, self.vy)
        give = 1 - math.exp(-dt / 0.06)
        self.lag = tuple(a + (v * 0.03 - a) * give for a, v in zip(self.lag, (self.vx, self.vy)))
        if self.mode == "hand":
            self.vx, self.vy = self.vx * math.exp(-dt / 0.12), self.vy * math.exp(-dt / 0.12)      # a hand that stops
        # a little longer the way it moves, a little thinner across
        ex, ey = min(0.34 if self.mode == "leap" else 0.10, abs(self.vx) / (16000 * s)), min(0.22, abs(self.vy) / (6000 * s))
        if self.coil > 0.01:                                       # pressed together like a spring
            flat = -0.16 * self.coil
            ex, ey = (ex + flat, ey - flat * 0.9) if abs(self.back[0]) >= abs(self.back[1]) else (ex - flat * 0.5, ey + flat)
        bw, bh = w * (1 + ex - ey * 0.35), h * (1 + ey - ex * 0.5)
        box = (self.x - bw / 2, self.y - bh / 2, self.x + bw / 2, self.y + bh / 2) if self.mode in ("hand", "fly", "crouch", "leap") else (self.x - w / 2, self.y - h / 2, self.x + w / 2, self.y + h / 2)

        close = near(box, area, REACH * s) if self.mode == "hand" else place
        if self.mode == "hand":
            self.want(close)
        landed = self.mode not in ("hand", "crouch", "leap") and place != AIR and all(
            (abs(goal[0] - self.x) if wx else abs(goal[1] - self.y)) < 7 * s for wx, wy in walls(place))
        edges = walls(close)
        for t in self.strands:
            if landed:
                t.tip, t.foot, t.wait = None, 0.0, 1.0
                t.out, t.left = max(0.0, t.out - dt / 0.1), 0.0
            else:
                t.step(dt, box, area, self.mode != "leap" and t.wall in edges or bool(t.tip) and self.mode == "hand", self.mode == "fly")
        self.strands = [t for t in self.strands if t.alive() or t.wall in edges and self.mode in ("hand", "fly", "crouch", "leap") and not landed]
        if self.mode != "hand":
            self.place = place
        before = self.still
        goal_still = 1.0 if landed or self.mode == "sink" or self.mode is None else 0.0
        self.still += (goal_still - self.still) * (1 - math.exp(-dt / 0.055))
        self.still = goal_still if abs(goal_still - self.still) < 0.01 else self.still
        if self.mode == "fly" and landed and before < 0.06 <= self.still:          # touches down
            self.splash_v, self.wobble = 17.0, min(3.0, 1.2 + speed / (900 * s)) * s
        for _ in range(3):
            self.splash_v += (-420 * self.splash - 21 * self.splash_v) * dt / 3
            self.splash += self.splash_v * dt / 3
        if abs(self.splash) < 0.01 and abs(self.splash_v) < 0.3:
            self.splash = self.splash_v = 0.0
        self.wobble *= math.exp(-dt / 0.13)
        if self.wobble < 0.05 and self.mode is None:
            self.wobble = 0.0
        return box

    def let_go(self) -> None:
        self.mode = "fly"
        self.wobble = max(self.wobble, 1.0 * self.s)

    def neck(self, box: tuple, area: tuple, edges: list) -> float:
        """How wide the curve between body and edge is: more the closer they are."""
        gap = min([(box[1] - area[1] if wy < 0 else area[3] - box[3]) if wy else (box[0] - area[0] if wx < 0 else area[2] - box[2]) for wx, wy in edges] or [999])
        return (10 + 26 * max(0.0, 1 - max(0.0, gap) / (34 * self.s))) * self.s

    def paint(self, box: tuple, r: float, ear: float, place: tuple, area: tuple, screen: tuple, now: float) -> tuple:
        """(mask, light, x, y): the whole liquid and where its picture belongs."""
        s = self.s
        place = self.place if self.mode == "hand" else place
        lines = [p for t in self.strands for p in t.lines(box, area, now, self.lag)]
        if self.mode == "leap":                                # what flies behind him
            speed = math.hypot(self.vx, self.vy) or 1.0
            long, thick = min(150 * s, speed * 0.034), (box[3] - box[1]) * 0.33
            ux, uy, half = self.vx / speed, self.vy / speed, abs(self.vx) / speed * (box[2] - box[0]) / 2
            bx, by = self.x - ux * (half - thick), self.y - uy * (half - thick)
            sway = math.sin(now * 23) * 5 * s
            before = None
            for i in range(10):
                t = i / 9
                side = sway * math.sin(t * 5.2) * t
                point = (bx - ux * long * t - uy * side, by - uy * long * t + ux * side, 1.1 * s + thick * (1 - t) ** 2.2)
                if before:
                    lines.append((*before, *point))
                before = point
        edges = walls(near(box, area, REACH * 1.8 * s)) if self.still < 0.999 and self.mode != "leap" else []      # in the middle of a jump there is no edge to hold
        ear = ear * (1 + 1.5 * max(-0.4, self.splash))
        seen = 1.0
        for wx, wy in walls(place):                            # sinking: the hollow curves go with the body
            size = box[3] - box[1] if wy else box[2] - box[0]
            inside = (box[3] - area[1] if wy < 0 else area[3] - box[1]) if wy else (box[2] - area[0] if wx < 0 else area[2] - box[0])
            if not (place[0] and place[1] and wx):
                seen = min(seen, max(0.0, inside / max(1, size)))
        ear *= min(1.0, seen * 1.6)
        room = max(16 * s, ear + 4 * s)
        x0, y0, x1, y1 = box[0] - room, box[1] - room, box[2] + room, box[3] + room
        for p in lines:
            x0, y0, x1, y1 = min(x0, p[0] - room, p[3] - room), min(y0, p[1] - room, p[4] - room), max(x1, p[0] + room, p[3] + room), max(y1, p[1] + room, p[4] + room)
        x0, y0, x1, y1 = (int(v) for v in (max(screen[0], x0), max(screen[1], y0), min(screen[2], x1), min(screen[3], y1)))
        x1, y1 = max(x0 + 2, x1), max(y0 + 2, y1)
        shape, light = draw((x1 - x0, y1 - y0), (x0, y0), box, r, ear, place, self.still, lines, self.neck(box, area, edges), self.wobble, now, area, edges, s)
        return shape, light, x0, y0
