"""Build an 8-angle turnaround sheet of the box-head robot as SVG (+ PNG via Chrome).

The robot is modelled as simple 3D solids (boxes, chamfered prisms, cylinders,
spheres) with flat decals (screen, eyes, dial...). Each view rotates the model and
draws it with the painter's algorithm, so all 8 angles stay consistent.

Run:  python make_sheet.py
"""

from __future__ import annotations

import math
import subprocess
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent

C = dict(
    cream="#EAE3D2", navy="#46536F", dnavy="#323C55", copper="#D9926F", bezel="#6F7E97",
    screen="#4E6C9E", steel="#C4CEE2", white="#F8F7F1", dial="#D3D9D8", line="#222A3A", vent="#3A4560",
)
LINE_W = 2.4


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def shade(h, f):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(c * f)))) for c in rgb(h))


# ------------------------------------------------------------------ geometry

def prism(profile, axis, a, b):
    """Extrude a convex 2D profile along an axis between a and b. Returns faces (n,3)."""
    def P(u, v, w):
        return np.array({"y": (u, w, v), "x": (w, u, v), "z": (u, v, w)}[axis], float)
    A = [P(u, v, a) for u, v in profile]
    B = [P(u, v, b) for u, v in profile]
    n = len(profile)
    return [np.array(A), np.array(B)] + [np.array([A[i], A[(i + 1) % n], B[(i + 1) % n], B[i]]) for i in range(n)]


def loft(prof_a, prof_b, a, b):
    """Vertical solid whose cross-section changes from prof_a at y=a to prof_b at y=b (same point count)."""
    A = [np.array((u, a, v), float) for u, v in prof_a]
    B = [np.array((u, b, v), float) for u, v in prof_b]
    n = len(prof_a)
    return [np.array(A), np.array(B)] + [np.array([A[i], A[(i + 1) % n], B[(i + 1) % n], B[i]]) for i in range(n)]


def rect(x0, x1, z0, z1):
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


def chamfer(cx, cz, w, d, c):
    return [(cx - w + c, cz - d), (cx + w - c, cz - d), (cx + w, cz - d + c), (cx + w, cz + d - c),
            (cx + w - c, cz + d), (cx - w + c, cz + d), (cx - w, cz + d - c), (cx - w, cz - d + c)]


def circ(cu, cv, r, n=18):
    return [(cu + r * math.cos(2 * math.pi * i / n), cv + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def box(x0, x1, y0, y1, z0, z1):
    return prism(rect(x0, x1, z0, z1), "y", y0, y1)


# 2D shapes for decals
def circle2d(r, n=32, ry=None):
    ry = r if ry is None else ry
    return [(r * math.cos(2 * math.pi * i / n), ry * math.sin(2 * math.pi * i / n)) for i in range(n)]


def rrect2d(w, h, r, n=5):
    pts = []
    for cx, cy, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90),
                       (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


class Decal:
    def __init__(self, normal, center, e1, e2, pts2d, fill, stroke=C["line"], sw=LINE_W, closed=True, lit=True,
                 opacity=1.0):
        c, e1, e2 = (np.array(v, float) for v in (center, e1, e2))
        self.normal = np.array(normal, float)
        self.pts = [c + u * e1 + v * e2 for u, v in pts2d]
        self.fill, self.stroke, self.sw, self.closed, self.lit = fill, stroke, sw, closed, lit
        self.opacity = opacity


class Decal3(Decal):
    """Decal from ready-made 3D points."""
    def __init__(self, normal, pts, fill, stroke=C["line"], sw=1.0, closed=True, lit=True, opacity=1.0):
        self.normal = np.array(normal, float)
        self.pts = [np.array(q, float) for q in pts]
        self.fill, self.stroke, self.sw, self.closed, self.lit, self.opacity = fill, stroke, sw, closed, lit, opacity


def circle3d(center, n, r, k=10):
    n = np.array(n, float)
    ref = np.array([0, 1, 0]) if abs(n[1]) < 0.9 else np.array([1, 0, 0])
    e1 = np.cross(n, ref); e1 /= np.linalg.norm(e1)
    e2 = np.cross(n, e1)
    return [center + r * (math.cos(2 * math.pi * i / k) * e1 + math.sin(2 * math.pi * i / k) * e2) for i in range(k)]


def add_texture(part, rng, rivets=False, seams=(), scratches=0, skip=()):
    """Panel seams, rivets and wear marks on the side faces of a vertical prism."""
    new = []
    for f, n in zip(part.faces, part.normals):
        if len(f) != 4 or abs(n[1]) > 0.9 or any(np.dot(n, s) > 0.9 for s in skip):
            continue
        A0, A1, B1, B0 = f  # bottom edge A0-A1, top edge B0-B1
        w, h = np.linalg.norm(A1 - A0), np.linalg.norm(B0 - A0)
        off = n * 0.35

        def at(u, v):
            return A0 + (A1 - A0) * u + (B0 - A0) * v + off
        for sv in seams:
            new.append(Decal3(n, [at(0.02, sv), at(0.98, sv)], "none", sw=1.0, closed=False, opacity=0.5))
            new.append(Decal3(n, [at(0.02, sv - 1.2 / h), at(0.98, sv - 1.2 / h)], "none", stroke="#ffffff",
                              sw=0.8, closed=False, lit=False, opacity=0.25))
        if rivets and w > 18 and h > 16:
            iu, iv = 5 / w, 5 / h
            for u, v in ((iu, iv), (1 - iu, iv), (iu, 1 - iv), (1 - iu, 1 - iv)):
                c = at(u, v)
                new.append(Decal3(n, circle3d(c, n, 2.0), shade(part.color, 0.78), sw=0.8))
                new.append(Decal3(n, circle3d(c + n * 0.1 + (B0 - A0) / h * 0.6, n, 0.8), "#ffffff",
                                  stroke="none", sw=0, lit=False, opacity=0.6))
        if w > 14 and h > 14:
            for _ in range(scratches):
                u, v = rng.uniform(0.12, 0.88), rng.uniform(0.12, 0.88)
                du, dv = rng.uniform(-0.14, 0.14), rng.uniform(-0.05, 0.05)
                bright = rng.random() < 0.6
                new.append(Decal3(n, [at(u, v), at(u + du, v + dv)], "none",
                                  stroke="#ffffff" if bright else "#000000", sw=0.9, closed=False, lit=False,
                                  opacity=0.45 if bright else 0.16))
            # grime along the bottom edge
            new.append(Decal3(n, [at(0, 0), at(1, 0), at(1, min(0.16, 6 / h)), at(0, min(0.16, 6 / h))],
                              "#000000", stroke="none", sw=0, lit=False, opacity=0.10))
    part.decals = new + part.decals


def texture_robot(parts):
    rng = __import__("random").Random(7)
    for p in parts:
        if p.sphere is not None or not p.faces:
            continue
        nf = len(p.faces)
        if p.color == C["cream"] and nf == 10:      # head
            add_texture(p, rng, rivets=True, seams=(0.1,), scratches=4, skip=[(0, 0, 1)])
        elif p.color == C["steel"] and nf == 10:    # steel arm armour: wear only
            add_texture(p, rng, scratches=3)
        elif p.color == C["steel"]:
            continue
        elif p.color == C["cream"]:                 # armour plates
            add_texture(p, rng, rivets=True, seams=(0.5,), scratches=2)
        elif nf > 10 and p.color != C["copper"]:    # cylinders: ring grooves (dark joints are ribbed)
            add_texture(p, rng, seams=(0.2, 0.4, 0.6, 0.8) if p.color == C["dnavy"] else (0.22, 0.78))
        elif p.color == C["dnavy"] and nf == 6:     # feet stripe
            add_texture(p, rng, seams=(0.55,), scratches=1)
        elif p.color == C["navy"] and nf == 6:      # body core
            add_texture(p, rng, seams=(0.5,))


class Part:
    def __init__(self, faces=None, color="#000", decals=(), sphere=None):
        self.faces = faces or []
        self.color = color
        self.decals = list(decals)
        self.sphere = sphere  # (center, r)
        if self.faces:
            allp = np.vstack(self.faces)
            self.center = allp.mean(axis=0)
            self.normals = []
            for f in self.faces:
                n = np.zeros(3)
                for i in range(len(f)):  # Newell's method
                    a, b = f[i], f[(i + 1) % len(f)]
                    n += np.array([(a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]),
                                   (a[0] - b[0]) * (a[1] + b[1])])
                n /= np.linalg.norm(n) or 1
                if np.dot(n, f.mean(axis=0) - self.center) < 0:
                    n = -n
                self.normals.append(n)
        else:
            self.center = np.array(sphere[0], float)


# ------------------------------------------------------------------ screen faces

def _arc(cx, cy, rx, ry, a0, a1, n=10):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


FACE_SCALE = 1.0  # the desktop buddy draws bigger faces


def face_decals(face, ft):
    """Eyes and mouth drawn on the screen (screen centre x=0, y=222)."""
    W = C["white"]

    def D(pts, fill="none", stroke=W, sw=1.6, closed=False, op=1.0, z=0.4, cy=222, fixed=False):
        k = 1.0 if fixed else FACE_SCALE
        return Decal((0, 0, 1), (0, cy, ft + z), (1, 0, 0), (0, 1, 0), [(x * k, y * k) for x, y in pts], fill,
                     stroke=stroke, sw=sw * (k ** 0.5),
                     closed=closed, lit=False, opacity=op)

    def eyes(rx=8, ry=11.5, dy=-2, glow=True):
        out = []
        for sx in (-1, 1):
            if glow:
                out.append(D([(sx * 22 + x, dy + y) for x, y in circle2d(rx + 5, ry=ry + 4.5)], "#ffffff", "none",
                             0, True, 0.12, 0.35))
            out.append(D([(sx * 22 + x, dy + y) for x, y in circle2d(rx, ry=ry)], W, W, 0.1, True))
        return out

    def pupils(dx, dy, r=2.6, ey=-2):
        return [D([(sx * 22 + dx + x, ey + dy + y) for x, y in circle2d(r)], C["screen"], "none", 0, True, 1, 0.45)
                for sx in (-1, 1)]

    w_mouth = D([(-5, -11.5), (-2.5, -14.5), (0, -12), (2.5, -14.5), (5, -11.5)])
    if face == "clock":   # blank screen: the buddy window writes the time on it
        return []
    if face == "awake":
        return eyes() + [w_mouth]
    if face == "blink":
        return [D([(sx * 22 - 8, -2), (sx * 22 + 8, -2)], sw=2.6) for sx in (-1, 1)] + [w_mouth]
    if face == "talk":
        return eyes() + [D([(x, -13 + y) for x, y in circle2d(4.5, ry=3.6)], W, W, 0.1, True)]
    if face == "listen":
        return eyes(9, 12.5) + pupils(2, 4, 2.8) + [D([(x, -14 + y) for x, y in circle2d(3.2, ry=2.6)], W, W, 0.1, True)]
    if face == "think":
        return eyes(8, 10, 0) + pupils(-3, 5, 2.6, 0) + \
            [D([(sx * 22 - 9, 14 + (3 if sx < 0 else 0)), (sx * 22 + 9, 14 + (0 if sx < 0 else 3))], sw=2.2)
             for sx in (-1, 1)] + [D([(-6, -14), (6, -12)], sw=1.8)]
    if face == "happy":
        return [D([(sx * 22 + x, -6 + y) for x, y in _arc(0, 0, 9, 10, 0, 180)], sw=3.2) for sx in (-1, 1)] + \
            [D(_arc(0, -9, 8, 7, 180, 360) + [(8, -9)], W, W, 0.1, True)]
    if face == "sad":
        return eyes(7, 9, -3, glow=False) + \
            [D([(sx * 22 - 9 * sx, 15), (sx * 22 + 9 * sx, 10)], sw=2.2) for sx in (-1, 1)] + \
            [D([(x, -19 + y) for x, y in _arc(0, 0, 7, 5, 20, 160)], sw=1.9)]
    if face == "sleep":
        return [D(rrect2d(132, 90, 13), "#000000", "none", 0, True, 0.32, 0.32, fixed=True)] + \
            [D([(sx * 22 + x, y) for x, y in _arc(0, 0, 8, 6, 200, 340)], sw=2.4, op=0.85) for sx in (-1, 1)] + \
            [D([(-3, -14), (3, -14)], sw=1.6, op=0.7)]
    raise ValueError(face)


# ------------------------------------------------------------------ arm gestures

def rot_between(a, b):
    """Rotation matrix turning unit vector a onto unit vector b (Rodrigues)."""
    a, b = np.array(a, float) / np.linalg.norm(a), np.array(b, float) / np.linalg.norm(b)
    v, c = np.cross(a, b), float(a @ b)
    if c < -0.9999:
        return np.diag([1.0, -1.0, -1.0])
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


def transform_part(part, fn, R):
    part.faces = [np.array([fn(v) for v in f]) for f in part.faces]
    part.normals = [R @ n for n in part.normals]
    for dec in part.decals:
        dec.pts = [fn(q) for q in dec.pts]
        dec.normal = R @ dec.normal
    part.center = np.vstack(part.faces).mean(axis=0)


def pose_arm(upper, lower, s, u, d):
    """Point the upper arm along u and the forearm along d (given for the left arm; mirrored for the right)."""
    u = np.array((u[0] * s, u[1], u[2]), float)
    d = np.array((d[0] * s, d[1], d[2]), float)
    S, E = np.array((60.0 * s, 142, 0)), np.array((60.0 * s, 118, 0))
    R1, R2 = rot_between((0, -1, 0), u), rot_between((0, -1, 0), d)
    E2 = S + R1 @ (E - S)
    for part in upper:
        transform_part(part, lambda v: S + R1 @ (v - S), R1)
    for part in lower:
        transform_part(part, lambda v: E2 + R2 @ (v - E), R2)


REST = ((0, -1, 0), (0, -1, 0))
POSES = {  # (upper-arm direction, forearm direction) per arm; +1 = robot's left (the arm nearer the viewer)
    "rest":   {},
    "hold":   {1: ((0.16, -1, 0.12), (-0.8, -0.05, 0.6)), -1: ((0.16, -1, 0.12), (-0.8, -0.05, 0.6))},  # little screen in both hands
    "sleep":  {1: ((0.08, -1, 0.12), (0.05, -1, 0.2)), -1: ((-0.08, -1, 0.12), (-0.05, -1, 0.2))},
    "listen": {1: ((0.91, 0.42, 0.05), (0.22, 0.97, 0.12))},                  # hand cupped at the ear
    "think":  {1: ((-0.55, -0.6, 0.6), (-0.75, 0.62, 0.25))},                 # hand on the chin
    "happy":  {1: ((0.8, 0.6, 0.1), (0.3, 0.95, 0.1)), -1: ((0.8, 0.6, 0.1), (0.3, 0.95, 0.1))},
    "happy2": {1: ((0.85, 0.5, 0.15), (0.62, 0.78, 0.1)), -1: ((0.85, 0.5, 0.15), (0.62, 0.78, 0.1))},
    "sad":    {1: ((-0.12, -0.97, 0.2), (-0.2, -0.9, 0.38)), -1: ((-0.12, -0.97, 0.2), (-0.2, -0.9, 0.38))},
    "talk":   {1: ((0.35, -0.92, 0.15), (0.8, 0.55, 0.1))},                  # open hand, explaining
    "wave":   {1: ((0.9, 0.35, 0.2), (0.25, 0.96, 0.1))},
    "wave2":  {1: ((0.9, 0.35, 0.2), (0.7, 0.7, 0.1))},
}


# ------------------------------------------------------------------ the robot
# Units ~ px. y up, +z toward the viewer in the front view, +x = robot's LEFT side.

TORSO_LIFT = 0


def lift_part(part, dy):
    d = np.array((0, dy, 0), float)
    part.faces = [f + d for f in part.faces]
    for dec in part.decals:
        dec.pts = [q + d for q in dec.pts]
    part.center = part.center + d


def build_robot(face: str = "awake", pose: dict | None = None, texture: bool = True) -> list[Part]:
    p: list[Part] = []
    HW, HD, HY0, HY1 = 82, 60, 164, 272  # head half-width, half-depth, bottom, top

    for s in (-1, 1):  # legs (s=+1 robot's left)
        x = 24 * s
        p.append(Part(box(x - 17, x + 17, 0, 14, -22, 28), C["dnavy"]))                     # foot
        p.append(Part(prism(circ(7, -13, 8, 12), "x", x + 17 * s, x + 23 * s) if s > 0 else
                      prism(circ(7, -13, 8, 12), "x", x - 23, x - 17), C["vent"]))            # heel wheel
        p.append(Part(box(x - 13, x + 13, 12, 56, -12, 10), C["navy"]))                       # shin core
        p.append(Part(box(x - 16, x + 16, 18, 48, 7, 17), C["cream"]))                        # shin guard
        p.append(Part(box(x - 17, x + 17, 54, 72, -12, 16), C["cream"]))                      # knee
        p.append(Part(prism(circ(x, 0, 13), "y", 70, 100), C["navy"]))                        # thigh

    p.append(Part(box(-42, 42, 94, 120, -19, 20), C["cream"],                                 # hips
                  [Decal((0, 0, 1), (0, 116, 20.4), (1, 0, 0), (0, 1, 0), rrect2d(82, 8, 2), "#000000",
                         stroke="none", sw=0, lit=False, opacity=0.2),    # shadow under the torso
                   Decal((0, 0, 1), (0, 107, 20.4), (1, 0, 0), (0, 1, 0), rrect2d(30, 12, 3), C["cream"], sw=1.6)]))
    p.append(Part(box(-37, 37, 116, 152, -20, 19), C["navy"]))                                # torso core
    p.append(Part(box(-44, 44, 126, 160, -8, 25), C["cream"],                                 # chest plate
                  [Decal((0, 0, 1), (0, 154.5, 25.4), (1, 0, 0), (0, 1, 0), rrect2d(86, 11, 2), "#000000",
                         stroke="none", sw=0, lit=False, opacity=0.24),   # shadow cast by the head
                   Decal((0, 0, 1), (-18, 146, 25.4), (1, 0, 0), (0, 1, 0), circle2d(4.5), C["bezel"], sw=1.8),
                   Decal((0, 0, 1), (14, 137, 25.4), (1, 0, 0), (0, 1, 0), rrect2d(22, 5, 2), C["vent"], sw=1.2)]))
    p.append(Part(box(-28, 28, 122, 154, -29, -20), C["cream"],                               # back battery
                  [Decal((0, 0, -1), (0, 144 - 7 * i, -29.4), (1, 0, 0), (0, 1, 0), rrect2d(30, 4, 2),
                         C["vent"], sw=1.0) for i in range(3)] +
                  [Decal((0, 0, -1), (0, 126.5, -29.4), (1, 0, 0), (0, 1, 0), circle2d(3), C["copper"], sw=1.2)]))
    n_lower = len(p)
    # neck: layered mechanical joint
    p.append(Part(prism(circ(0, 0, 20, 20), "y", 156, 162), C["dnavy"]))                       # collar base
    p.append(Part(prism(circ(0, 0, 12.5, 18), "y", 160, 172), C["navy"]))                      # ribbed column
    p.append(Part(prism(circ(0, 0, 14, 18), "y", 164, 167), C["copper"]))                      # copper band
    for px in (-18, 18):
        p.append(Part(prism(circ(px, -4, 3.2, 10), "y", 158, 172), C["steel"]))               # pistons

    arm_start = {}
    for s in (-1, 1):  # arms (s=+1 robot's left)
        arm_start[s] = len(p)
        x = 60 * s
        side = (s, 0, 0)
        p.append(Part(prism(circ(x, 0, 9.5, 16), "y", 118, 142), C["dnavy"]))                  # upper arm
        p.append(Part(prism(chamfer(52 * s, 0, 17, 18, 6), "y", 136, 162), C["steel"],          # shoulder pad
                      [Decal(side, (52 * s + 17.4 * s, 149, 0), (0, 0, -s), (0, 1, 0), rrect2d(18, 3, 1.4),
                             C["vent"], sw=0.8)]))
        p.append(Part(prism(circ(x, 0, 12.5, 18), "y", 112, 124), C["dnavy"]))                 # ribbed elbow
        p.append(Part(prism(circ(x, 0, 13.5, 18), "y", 117, 119), C["copper"]))                # elbow ring
        p.append(Part(prism(chamfer(x, 1, 16, 18.5, 5), "y", 76, 115), C["steel"], [           # big forearm
            Decal(side, (x + 16.4 * s, 84, 8 * s), (0, 0, -s), (0, 1, 0), rrect2d(11, 8, 1.5), C["line"], sw=0.6),
            Decal(side, (x + 16.5 * s, 84, 8 * s - 2.2 * s), (0, 0, -s), (0, 1, 0),
                  [(-2.5, 2), (0.5, 2), (0.5, 1.2), (-0.6, -2.6)], "none", stroke="#ffffff", sw=0.9,
                  closed=False, lit=False),
            Decal(side, (x + 16.5 * s, 84, 8 * s + 2.4 * s), (0, 0, -s), (0, 1, 0),
                  [(-1.6, 2), (1.6, 2), (1.6, -1.6), (-0.4, -2.4)], "none", stroke="#ffffff", sw=0.9,
                  closed=False, lit=False),
            Decal((0, 0, 1), (x + 9 * s, 111, 19.9), (1, 0, 0), (0, 1, 0), rrect2d(7, 4.5, 1.2), C["copper"],
                  sw=0.8),
        ]))
        p.append(Part(prism(circ(x, 2, 10, 16), "y", 70, 78), C["dnavy"]))                    # wrist
        p.append(Part(prism(chamfer(x, 3, 11.5, 12.5, 4), "y", 54, 72), C["steel"],            # fist
                      [Decal((0, 0, 1), (x + dx, 63, 15.9), (1, 0, 0), (0, 1, 0), [(0, -6), (0, 6)], "none",
                             sw=1.0, closed=False) for dx in (-4, 0, 4)] +
                      [Decal((0, 0, 1), (x, 70, 15.9), (1, 0, 0), (0, 1, 0), [(-9, 0), (9, 0)], "none",
                             sw=1.0, closed=False)]))

    # head with all its decals
    ft = HD + 0.4
    dec = [
        # front: bezel-less screen filling the face, eyes, mouth
        Decal((0, 0, 1), (0, 222, ft + 0.2), (1, 0, 0), (0, 1, 0), rrect2d(132, 90, 13), C["screen"], sw=2.2),
        # recessed-screen inner shadow (top + left), then a glass reflection
        Decal((0, 0, 1), (0, 261, ft + 0.25), (1, 0, 0), (0, 1, 0), rrect2d(126, 9, 4.5), "#000000",
              stroke="none", sw=0, lit=False, opacity=0.22),
        Decal((0, 0, 1), (-60.5, 222, ft + 0.25), (1, 0, 0), (0, 1, 0), rrect2d(7, 82, 3.5), "#000000",
              stroke="none", sw=0, lit=False, opacity=0.15),
        Decal((0, 0, 1), (0, 222, ft + 0.28), (1, 0, 0), (0, 1, 0),
              [(-53, 38), (-26, 38), (-60, 2), (-60, 24)], "#ffffff", stroke="none", sw=0, lit=False, opacity=0.13),
        Decal((0, 0, 1), (0, 222, ft + 0.28), (1, 0, 0), (0, 1, 0),
              [(-17, 38), (-10, 38), (-48, -5), (-53, 1)], "#ffffff", stroke="none", sw=0, lit=False, opacity=0.09),
    ] + [  # screen scan lines
        Decal((0, 0, 1), (0, 181 + 4 * i, ft + 0.3), (1, 0, 0), (0, 1, 0), [(-62, 0), (62, 0)], "none",
              stroke="#ffffff", sw=0.7, closed=False, lit=False, opacity=0.07) for i in range(21)
    ] + face_decals(face, ft) + [
        # top panel line + little hatch
        Decal((0, 1, 0), (0, HY1 + 0.4, 0), (1, 0, 0), (0, 0, -1), rrect2d(116, 78, 9), "none", sw=1.4, closed=True),
        Decal((0, 1, 0), (46, HY1 + 0.5, 34), (1, 0, 0), (0, 0, -1), rrect2d(16, 8, 2), C["dial"], sw=1.2),
        # back vents
    ] + [
        Decal((0, 0, -1), (0, 246 - 12 * i, -ft), (-1, 0, 0), (0, 1, 0), rrect2d(78, 7, 3.5), C["vent"], sw=1.2)
        for i in range(3)
    ] + [
        Decal((0, 0, -1), (0, 196, -ft), (-1, 0, 0), (0, 1, 0), rrect2d(30, 16, 3), "none", sw=1.4),
    ]
    for s in (-1, 1):  # side dials ("ears")
        xs = s * (HW + 0.4)
        e1 = (0, 0, -1) if s > 0 else (0, 0, 1)
        dec += [
            Decal((s, 0, 0), (xs, 222, 0), e1, (0, 1, 0), circle2d(31), C["copper"]),
            Decal((s, 0, 0), (xs + 0.2 * s, 222, 0), e1, (0, 1, 0), circle2d(24), C["dial"], sw=1.6),
            Decal((s, 0, 0), (xs + 0.3 * s, 222, 0), e1, (0, 1, 0), circle2d(9), "none", sw=1.0),
        ]
        for k in range(12):  # dial ticks
            a = 2 * math.pi * k / 12
            dec.append(Decal((s, 0, 0), (xs + 0.3 * s, 222, 0), e1, (0, 1, 0),
                             [(16 * math.cos(a), 16 * math.sin(a)), (22 * math.cos(a), 22 * math.sin(a))],
                             "none", sw=1.1, closed=False))
    p.append(Part(prism(chamfer(0, 0, HW, HD, 13), "y", HY0, HY1), C["cream"], dec))
    for s, (u, d) in (pose or {}).items():   # arm gesture
        i0 = arm_start[s]
        pose_arm(p[i0:i0 + 1], p[i0 + 2:i0 + 7], s, u, d)
    for part in p[n_lower:]:  # neck, arms and head sit on top of the taller torso
        lift_part(part, TORSO_LIFT)
    if texture:
        texture_robot(p)
    return p


# ------------------------------------------------------------------ rendering

LIGHT = np.array([-0.45, 0.65, 0.62])
LIGHT /= np.linalg.norm(LIGHT)


def poly(points, fill, stroke, sw, closed=True, opacity=1.0):
    d = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    tag = "polygon" if closed else "polyline"
    op = f' opacity="{opacity:.2f}"' if opacity < 1 else ""
    return (f'<{tag} points="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" '
            f'stroke-linejoin="round" stroke-linecap="round"{op}/>')


def light_of(nn):
    """Key light + a little top light; shadow side drops to ~55%."""
    key = max(0.0, float(nn @ LIGHT))
    top = max(0.0, float(nn[1])) * 0.08
    return min(1.06, 0.55 + 0.47 * key + top)


GRAD_DEFS = """<defs>
<radialGradient id="ballNavy" cx="35%" cy="32%" r="75%"><stop offset="0" stop-color="#7C89A6"/>
<stop offset="0.45" stop-color="#46536F"/><stop offset="1" stop-color="#232B3E"/></radialGradient>
<radialGradient id="ballDark" cx="35%" cy="32%" r="75%"><stop offset="0" stop-color="#5F6B87"/>
<stop offset="0.45" stop-color="#323C55"/><stop offset="1" stop-color="#1A2030"/></radialGradient>
<filter id="tex" x="-5%" y="-5%" width="110%" height="110%" color-interpolation-filters="sRGB">
<feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="7" result="n1"/>
<feColorMatrix in="n1" type="matrix" values="0.33 0.33 0.33 0 0 0.33 0.33 0.33 0 0 0.33 0.33 0.33 0 0 0 0 0 0 1" result="g1"/>
<feTurbulence type="fractalNoise" baseFrequency="0.035" numOctaves="3" seed="3" result="n2"/>
<feColorMatrix in="n2" type="matrix" values="0.33 0.33 0.33 0 0 0.33 0.33 0.33 0 0 0.33 0.33 0.33 0 0 0 0 0 0 1" result="g2"/>
<feComposite in="SourceGraphic" in2="g1" operator="arithmetic" k1="0" k2="1" k3="0.16" k4="-0.08" result="t1"/>
<feComposite in="t1" in2="g2" operator="arithmetic" k1="0" k2="1" k3="0.12" k4="-0.06" result="t2"/>
<feComposite in="t2" in2="SourceAlpha" operator="in"/>
</filter>
<radialGradient id="ground" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#1b2433" stop-opacity="0.32"/>
<stop offset="1" stop-color="#1b2433" stop-opacity="0"/></radialGradient>
</defs>"""
_GID = __import__("itertools").count()
BALL = {C["navy"]: "url(#ballNavy)", C["dnavy"]: "url(#ballDark)"}


def render_view(parts, theta_deg, ox, oy, scale=1.0, phi_deg=18, ground=True, flat=False):
    t, ph = math.radians(theta_deg), math.radians(phi_deg)
    yaw = np.array([[math.cos(t), 0, math.sin(t)], [0, 1, 0], [-math.sin(t), 0, math.cos(t)]])
    pitch = np.array([[1, 0, 0], [0, math.cos(ph), -math.sin(ph)], [0, math.sin(ph), math.cos(ph)]])
    M = pitch @ yaw  # -> (screen x, screen up, depth toward viewer)

    def proj(pt):
        q = M @ pt
        return ox + q[0] * scale, oy - q[1] * scale

    # soft ground shadow + darker contact shadow under the feet
    out = [] if not ground else [f'<ellipse cx="{ox}" cy="{oy + 3}" rx="{105 * scale:.1f}" ry="{20 * scale:.1f}" fill="url(#ground)"/>',
           f'<ellipse cx="{ox}" cy="{oy + 1}" rx="{58 * scale:.1f}" ry="{8 * scale:.1f}" fill="#1b2433" '
           f'opacity="0.22"/>']

    order = sorted(parts, key=lambda pt: (M @ pt.center)[2])
    depths = [(M @ p.center)[2] for p in order]
    dmin, dmax = min(depths), max(depths)

    def far_dim(part):  # parts further from the viewer are a touch darker (depth cue)
        d = ((M @ part.center)[2] - dmin) / ((dmax - dmin) or 1)
        return 0.84 + 0.16 * d

    # 1) silhouette: every visible face drawn fat in the line colour, underneath everything
    sil = []
    for part in order:
        if part.sphere is not None:
            (c, r) = part.sphere
            x, y = proj(np.array(c, float))
            sil.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r * scale:.1f}" fill="{C["line"]}" '
                       f'stroke="{C["line"]}" stroke-width="7"/>')
            continue
        for f, n in zip(part.faces, part.normals):
            if (M @ n)[2] > 1e-6:
                sil.append(poly([proj(v) for v in f], C["line"], C["line"], 3.2 if flat else 7))
    out.append("<g>" + "".join(sil) + "</g>")

    # 2) shaded solids + decals, back to front (inside the grain/mottle texture filter)
    defs = []
    out.append('<g>' if flat else '<g filter="url(#tex)">')
    for part in order:
        dim = 1.0 if flat else far_dim(part)
        if part.sphere is not None:
            (c, r) = part.sphere
            x, y = proj(np.array(c, float))
            fill = BALL.get(part.color, part.color)
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r * scale:.1f}" fill="{fill}" '
                       f'stroke="{C["line"]}" stroke-width="{LINE_W}"/>')
            out.append(f'<ellipse cx="{x - r * 0.38 * scale:.1f}" cy="{y - r * 0.42 * scale:.1f}" '
                       f'rx="{r * 0.28 * scale:.1f}" ry="{r * 0.18 * scale:.1f}" fill="#ffffff" opacity="0.35" '
                       f'transform="rotate(-30 {x - r * 0.38 * scale:.1f} {y - r * 0.42 * scale:.1f})"/>')
            continue
        for f, n in zip(part.faces, part.normals):
            nn = M @ n
            if nn[2] <= 1e-6:
                continue
            lv = (1.0 if nn[2] > 0.95 else 0.8) if flat else light_of(nn) * dim
            pts2 = [proj(v) for v in f]
            ys = [q[1] for q in pts2]
            gid = f"fg{next(_GID)}"
            defs.append(f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="0" y1="{min(ys):.1f}" '
                        f'x2="0" y2="{max(ys) + 0.1:.1f}"><stop offset="0" stop-color="{shade(part.color, lv * 1.1)}"/>'
                        f'<stop offset="0.55" stop-color="{shade(part.color, lv)}"/>'
                        f'<stop offset="1" stop-color="{shade(part.color, lv * 0.82)}"/></linearGradient>')
            out.append(poly(pts2, shade(part.color, lv) if flat else f"url(#{gid})", C["line"], 1.4 if flat else LINE_W))
            if flat:
                continue
            # thin highlight along the top edge of lit side faces (bevel feel)
            if abs(nn[1]) < 0.5 and float(nn @ LIGHT) > 0.15 and len(f) == 4:
                top = sorted(f, key=lambda v: -v[1])[:2]
                (x1, y1), (x2, y2) = proj(top[0]), proj(top[1])
                out.append(f'<line x1="{x1:.1f}" y1="{y1 + 2:.1f}" x2="{x2:.1f}" y2="{y2 + 2:.1f}" '
                           f'stroke="#ffffff" stroke-width="1.6" opacity="0.35" stroke-linecap="round"/>')
        for d in part.decals:
            nn = M @ d.normal
            if nn[2] <= 0.05:
                continue
            light = (1.0 if flat else light_of(nn) * dim) if d.lit else 1.0
            fill = d.fill if d.fill in ("none", "#000000", "#ffffff") else shade(d.fill, light)
            stroke = d.stroke if not d.lit else shade(d.stroke, 1.0)
            out.append(poly([proj(v) for v in d.pts], fill, stroke, d.sw, d.closed, d.opacity))
    out.append("</g>")
    return "<defs>" + "".join(defs) + "</defs>\n" + "\n".join(out)


def face_icon(cx, cy, mood):
    """Flat front-of-head expression sample (for the desktop buddy states)."""
    s = []
    s.append(f'<rect x="{cx - 60}" y="{cy - 46}" width="120" height="92" rx="16" fill="{C["cream"]}" '
             f'stroke="{C["line"]}" stroke-width="{LINE_W}"/>')
    scr = C["screen"] if mood != "sleep" else shade(C["screen"], 0.72)
    s.append(f'<rect x="{cx - 50}" y="{cy - 38}" width="100" height="76" rx="11" fill="{scr}" '
             f'stroke="{C["line"]}" stroke-width="{LINE_W}"/>')
    w = C["white"]
    if mood == "awake":
        for ex in (-17, 17):
            s.append(f'<ellipse cx="{cx + ex}" cy="{cy}" rx="6.5" ry="9.5" fill="{w}"/>')
        s.append(f'<polyline points="{cx - 5},{cy + 9} {cx - 2.5},{cy + 12} {cx},{cy + 9.5} {cx + 2.5},{cy + 12} '
                 f'{cx + 5},{cy + 9}" fill="none" stroke="{w}" stroke-width="1.6" stroke-linecap="round"/>')
    elif mood == "sleep":
        for ex in (-17, 17):
            s.append(f'<path d="M {cx + ex - 8} {cy + 1} Q {cx + ex} {cy + 8} {cx + ex + 8} {cy + 1}" fill="none" '
                     f'stroke="{w}" stroke-width="2.4" stroke-linecap="round" opacity="0.85"/>')
        for i, (dx, dy, fs) in enumerate(((66, -40, 14), (80, -56, 18), (96, -74, 23))):
            s.append(f'<text x="{cx + dx}" y="{cy + dy}" font-family="Segoe UI, Arial" font-weight="700" '
                     f'font-size="{fs}" fill="{C["bezel"]}">z</text>')
    elif mood == "listen":
        for ex in (-17, 17):
            s.append(f'<ellipse cx="{cx + ex}" cy="{cy - 1}" rx="8" ry="11.5" fill="{w}"/>')
            s.append(f'<circle cx="{cx + ex + 2}" cy="{cy - 5}" r="2.4" fill="{C["screen"]}"/>')
        s.append(f'<ellipse cx="{cx}" cy="{cy + 13}" rx="3.2" ry="2.6" fill="{w}"/>')
        for i, r in enumerate((10, 17, 24)):
            s.append(f'<path d="M {cx + 66 + i * 2} {cy - r} A {r} {r} 0 0 1 {cx + 66 + i * 2} {cy + r}" '
                     f'fill="none" stroke="{C["copper"]}" stroke-width="3" stroke-linecap="round" '
                     f'opacity="{0.9 - i * 0.25:.2f}"/>')
    return "\n".join(s)


def main():
    parts = build_robot()
    views = [(0, "FRONT"), (-45, "FRONT ¾ · LEFT"), (-90, "LEFT SIDE"), (-135, "BACK ¾ · LEFT"),
             (180, "BACK"), (135, "BACK ¾ · RIGHT"), (90, "RIGHT SIDE"), (45, "FRONT ¾ · RIGHT")]
    col_w, W = 230, 230 * 8 + 80
    H = 860
    base_y = 400
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
           GRAD_DEFS,
           f'<rect width="{W}" height="{H}" fill="#E6EBF0"/>',
           f'<rect x="20" y="20" width="{W - 40}" height="{H - 40}" rx="18" fill="#F3F5F8" stroke="#C9D2DC"/>',
           f'<text x="56" y="76" font-family="Segoe UI, Arial" font-size="30" font-weight="700" fill="{C["line"]}">'
           f'Box-Head Robot — Character Turnaround</text>',
           f'<text x="56" y="104" font-family="Segoe UI, Arial" font-size="15" fill="#5B6577">'
           f'8 angles · 45° steps · left/right = the robot\'s own left/right</text>']
    for i, (ang, label) in enumerate(views):
        cx = 40 + col_w * i + col_w / 2
        svg.append(f'<line x1="{cx - 92}" y1="{base_y + 4}" x2="{cx + 92}" y2="{base_y + 4}" stroke="#D3DAE2" '
                   f'stroke-width="1.5"/>')
        svg.append(render_view(parts, ang, cx, base_y, scale=0.78))
        svg.append(f'<text x="{cx}" y="{base_y + 44}" text-anchor="middle" font-family="Segoe UI, Arial" '
                   f'font-size="15" font-weight="700" letter-spacing="1.5" fill="{C["line"]}">{label}</text>')
        svg.append(f'<text x="{cx}" y="{base_y + 64}" text-anchor="middle" font-family="Segoe UI, Arial" '
                   f'font-size="12" fill="#7A8494">{abs(ang)}°</text>')

    # bottom band: expressions + palette
    y0 = 520
    svg.append(f'<line x1="56" y1="{y0 - 20}" x2="{W - 56}" y2="{y0 - 20}" stroke="#D3DAE2" stroke-width="1.5"/>')
    svg.append(f'<text x="56" y="{y0 + 14}" font-family="Segoe UI, Arial" font-size="18" font-weight="700" '
               f'fill="{C["line"]}">Screen faces</text>')
    for i, (mood, lab) in enumerate((("awake", "Awake"), ("sleep", "Sleeping"), ("listen", "Listening"))):
        cx, cy = 130 + i * 260, y0 + 120
        svg.append(face_icon(cx, cy, mood))
        svg.append(f'<text x="{cx}" y="{cy + 80}" text-anchor="middle" font-family="Segoe UI, Arial" '
                   f'font-size="14" font-weight="600" fill="#4A5466">{lab}</text>')

    px = 980
    svg.append(f'<text x="{px}" y="{y0 + 14}" font-family="Segoe UI, Arial" font-size="18" font-weight="700" '
               f'fill="{C["line"]}">Colour palette</text>')
    pal = [("Shell", "cream"), ("Body", "navy"), ("Joints", "dnavy"), ("Accent", "copper"),
           ("Trim", "bezel"), ("Screen", "screen"), ("Steel", "steel"), ("Line", "line")]
    for i, (lab, key) in enumerate(pal):
        x = px + (i % 4) * 200
        y = y0 + 44 + (i // 4) * 120
        svg.append(f'<rect x="{x}" y="{y}" width="64" height="64" rx="12" fill="{C[key]}" stroke="{C["line"]}" '
                   f'stroke-width="2"/>')
        svg.append(f'<text x="{x + 78}" y="{y + 28}" font-family="Segoe UI, Arial" font-size="15" font-weight="600" '
                   f'fill="{C["line"]}">{lab}</text>')
        svg.append(f'<text x="{x + 78}" y="{y + 48}" font-family="Consolas, monospace" font-size="13" '
                   f'fill="#6B7586">{C[key]}</text>')
    svg.append("</svg>")

    out = HERE / "robot_turnaround.svg"
    out.write_text("\n".join(svg), encoding="utf-8")
    print("wrote", out)

    chrome = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    if chrome.exists():
        png = HERE / "robot_turnaround.png"
        subprocess.run([str(chrome), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                        f"--window-size={W},{H}", f"--screenshot={png}", out.as_uri()],
                       check=False, capture_output=True, timeout=60)
        print("wrote", png, png.exists())


if __name__ == "__main__":
    main()
