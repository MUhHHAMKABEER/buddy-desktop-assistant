"""Buddy's lantern-keeper look: a little hooded traveller, dark inside the hood, holding a lantern.

Original artwork drawn in code. Writes one PNG per face into sprites/keeper, plus meta.json saying where the
buddy window should write the time (inside the hood) and the battery level (on the lantern glass).
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent / "sprites" / "keeper"
W, H, S = 360, 560, 3                       # logical canvas, drawn 3x larger then shrunk for smooth edges

LINE = "#222A3A"
CLOAK, SHADE, LIGHT = "#56616F", "#424B59", "#6B7788"
VOID, VOID2 = "#121827", "#1B2338"
EYE, EYE_RIM = "#FFE45C", "#8A7A2E"
SKIN, SKIN_SHADE = "#EDBFA2", "#D29E83"
STRAP, STRAP_SHADE = "#AE7450", "#8A5A3D"
METAL, METAL_SHADE = "#EFE8D0", "#C9BF9F"
GLASS, GLASS_HOT, GLASS_DIM = "#FFE677", "#FFF6B8", "#D8C469"

FACE = (192, 134)                           # middle of the dark face
FACE_W = 126
GLASS_BOX = (60, 374, 148, 462)


def curve(pts, sharp=(), steps=10):
    """Smooth closed outline through the points (Catmull-Rom); indexes in `sharp` stay pointed."""
    out, n = [], len(pts)
    for i in range(n):
        p1, p2 = pts[i], pts[(i + 1) % n]
        p0 = p1 if i in sharp else pts[i - 1]
        p3 = p2 if (i + 1) % n in sharp else pts[(i + 2) % n]
        for k in range(steps):
            t = k / steps
            out.append(tuple(0.5 * (2 * p1[a] + (-p0[a] + p2[a]) * t + (2 * p0[a] - 5 * p1[a] + 4 * p2[a] - p3[a]) * t * t
                                    + (-p0[a] + 3 * p1[a] - 3 * p2[a] + p3[a]) * t ** 3) for a in (0, 1)))
    return out


class Art:
    def __init__(self) -> None:
        self.im = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def shape(self, pts, fill, line=5, sharp=(), smooth=True):
        p = curve(pts, sharp) if smooth else pts
        p = [(x * S, y * S) for x, y in p]
        self.d.polygon(p, fill=fill)
        if line:
            self.d.line(p + p[:2], fill=LINE, width=line * S, joint="curve")

    def stroke(self, pts, colour=LINE, width=4):
        p = [(x * S, y * S) for x, y in pts]
        self.d.line(p, fill=colour, width=width * S, joint="curve")
        r = width * S / 2
        for x, y in (p[0], p[-1]):
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=colour)

    def oval(self, cx, cy, rx, ry, fill, line=0):
        self.d.ellipse(((cx - rx) * S, (cy - ry) * S, (cx + rx) * S, (cy + ry) * S), fill=fill,
                       outline=LINE if line else None, width=line * S)

    def box(self, x0, y0, x1, y1, fill, r=6, line=4):
        self.d.rounded_rectangle((x0 * S, y0 * S, x1 * S, y1 * S), radius=r * S, fill=fill, outline=LINE,
                                 width=line * S)

    def limb(self, pts, width, fill):
        """A sleeve: a thick rounded line with an outline."""
        for w, colour in ((width + 10, LINE), (width, fill)):
            self.stroke(pts, colour, w)

    def hand(self, x, y, side=1, open_palm=False):
        if open_palm:                                    # raised hand with fingers up
            for dx, top in ((-12, -26), (-4, -31), (4, -30), (12, -24)):
                self.limb([(x + dx, y - 4), (x + dx * 1.25, y + top)], 7, SKIN)
            self.limb([(x - 13 * side, y + 8), (x - 25 * side, y - 4)], 8, SKIN)
        else:
            for dx in (-11, -3, 5, 13):
                self.limb([(x + dx, y), (x + dx + 1, y + 17)], 6, SKIN)
        self.shape([(x - 18, y - 9), (x, y - 15), (x + 18, y - 7), (x + 15, y + 10), (x - 15, y + 10)], SKIN, line=4)


FREE_ARM = {                                 # the arm on the right: (elbow, hand, open palm)
    "down": ((300, 318), (306, 404), False),
    "wave": ((322, 280), (320, 190), True),
    "wave2": ((324, 278), (336, 200), True),
    "up": ((322, 262), (314, 162), True),
    "up2": ((326, 268), (328, 178), True),
    "ear": ((322, 262), (288, 172), True),
    "chin": ((288, 310), (232, 224), False),
    "explain": ((308, 310), (318, 296), True),
}


def draw(eyes: str, arm: str, mouth: bool | str = False, blush: bool = False) -> Image.Image:
    a = Art()
    # boots
    for x in (138, 232):
        a.shape([(x - 26, 502), (x + 22, 502), (x + 30, 532), (x + 16, 546), (x - 30, 544), (x - 34, 528)], SHADE)
    # hood, behind the face
    a.shape([(222, 12), (262, 42), (288, 104), (296, 178), (282, 224), (192, 240), (100, 222), (88, 172), (100, 92),
             (142, 40)], CLOAK, sharp=(0,))
    a.shape([(222, 12), (258, 46), (280, 108), (283, 182), (270, 214), (262, 150), (246, 86), (220, 44)], SHADE, line=0)
    # cloak
    a.shape([(120, 212), (192, 200), (268, 214), (298, 268), (312, 380), (326, 508), (286, 498), (262, 522),
             (224, 506), (190, 524), (152, 508), (112, 522), (88, 500), (58, 510), (70, 396), (86, 272)],
            CLOAK, sharp=(5, 6, 7, 8, 9, 10, 11, 12, 13))
    for fold in ([(152, 300), (146, 400), (130, 500)], [(208, 312), (214, 420), (226, 494)],
                 [(268, 290), (282, 390), (296, 488)]):
        a.stroke(fold, SHADE, 9)
    a.stroke([(176, 268), (180, 350), (172, 470)], LIGHT, 5)
    # strap across the chest, with a buckle
    a.shape([(272, 218), (292, 238), (132, 330), (118, 308)], STRAP, smooth=False)
    a.stroke([(278, 232), (130, 318)], STRAP_SHADE, 4)
    a.box(226, 250, 248, 272, METAL, r=4)
    # the dark inside the hood
    a.shape([(194, 56), (242, 76), (258, 128), (246, 178), (192, 204), (138, 180), (126, 130), (142, 78)], VOID)
    a.shape([(194, 66), (232, 84), (248, 126), (238, 110), (196, 82), (152, 96), (138, 122), (150, 84)], VOID2, line=0)
    cx, cy = FACE
    if eyes != "none":
        for dx in (-27, 27):
            x, y = cx + dx, cy - 2
            if eyes == "open":
                a.oval(x, y, 14, 14, EYE_RIM); a.oval(x, y, 11, 11, EYE); a.oval(x - 3, y - 3, 4, 4, GLASS_HOT)
            elif eyes == "wide":
                a.oval(x, y, 17, 18, EYE_RIM); a.oval(x, y, 14, 15, EYE); a.oval(x - 4, y - 5, 5, 5, GLASS_HOT)
            elif eyes == "shut":
                a.stroke([(x - 12, y), (x - 5, y + 4), (x + 5, y + 4), (x + 12, y)], EYE_RIM, 5)
            elif eyes == "happy":
                a.stroke([(x - 13, y + 5), (x - 6, y - 7), (x, y - 9), (x + 6, y - 7), (x + 13, y + 5)], EYE, 7)
            elif eyes == "sad":
                s = 1 if dx < 0 else -1
                a.oval(x, y + 3, 11, 11, EYE)
                a.shape([(x - 16, y - 2 + 8 * s), (x + 16, y - 2 - 8 * s), (x + 16, y - 24), (x - 16, y - 24)],
                        VOID, line=0, smooth=False)
            elif eyes == "love":                          # heart eyes
                for ox in (-6, 6):
                    a.oval(x + ox, y - 4, 8, 8, "#FF7A9C")
                a.shape([(x - 14, y - 2), (x + 14, y - 2), (x, y + 16)], "#FF7A9C", line=0, smooth=False)
            elif eyes == "up":
                a.oval(x + 6, y - 9, 10, 10, EYE)
    if mouth is True:                                    # a small glow while he talks
        a.oval(cx, cy + 30, 12, 8, EYE_RIM); a.oval(cx, cy + 30, 8, 5, EYE)
    if mouth == "laugh":                                 # wide open, laughing
        a.shape([(cx - 24, cy + 20), (cx + 24, cy + 20), (cx + 14, cy + 40), (cx, cy + 45), (cx - 14, cy + 40)], EYE, line=3)
    elif mouth == "o":
        a.oval(cx, cy + 34, 10, 13, EYE_RIM); a.oval(cx, cy + 34, 6, 9, EYE)
    if blush:
        for dx in (-46, 46):
            a.oval(cx + dx, cy + 20, 11, 7, "#E86F8A")
    # scarf
    a.shape([(122, 182), (160, 206), (196, 210), (232, 198), (262, 176), (282, 212), (252, 248), (194, 262),
             (136, 248), (108, 214)], CLOAK)
    a.stroke([(132, 214), (170, 232), (214, 232), (256, 208)], SHADE, 8)
    a.stroke([(146, 236), (190, 248), (240, 236)], LIGHT, 4)
    # arm with the lantern
    a.limb([(122, 248), (80, 300), (106, 270)], 44, CLOAK)
    lx, gx0, gy0, gx1, gy1 = 104, *GLASS_BOX
    a.stroke([(lx - 52, 360), (lx - 50, 318), (lx - 22, 284), (lx + 6, 276), (lx + 34, 290), (lx + 52, 324),
              (lx + 54, 360)], LINE, 11)
    a.stroke([(lx - 52, 360), (lx - 50, 318), (lx - 22, 284), (lx + 6, 276), (lx + 34, 290), (lx + 52, 324),
              (lx + 54, 360)], METAL, 5)
    for x0, x1 in ((gx0 - 18, gx0 - 2), (gx1 + 2, gx1 + 18)):           # side tubes
        a.box(x0, 352, x1, 478, METAL, r=8)
    a.box(lx - 22, 338, lx + 22, 356, METAL, r=4)
    a.shape([(lx - 34, 354), (lx + 34, 354), (lx + 48, 376), (lx - 48, 376)], METAL, smooth=False, line=4)
    glass = GLASS_DIM if eyes == "shut" else GLASS
    a.box(gx0, gy0, gx1, gy1, glass, r=18)
    if eyes != "shut":
        a.oval(lx, (gy0 + gy1) / 2, 28, 34, GLASS_HOT)
    a.stroke([(gx0 + 11, gy0 + 16), (gx0 + 11, gy1 - 20)], GLASS_HOT, 5)
    a.shape([(lx - 48, 460), (lx + 48, 460), (lx + 58, 488), (lx - 58, 488)], METAL, smooth=False, line=4)
    a.box(lx - 64, 484, lx + 64, 502, METAL_SHADE, r=7)
    a.hand(110, 276)
    # the free arm
    elbow, hand, open_palm = FREE_ARM[arm]
    a.limb([(266, 244), elbow, hand], 40, CLOAK)
    a.hand(*hand, side=1, open_palm=open_palm)
    return a.im.resize((W, H), Image.LANCZOS)


# sprite name -> (eyes, free arm, talking glow)
FRAMES = {
    "clock": ("none", "down", False), "sleep": ("shut", "down", False), "awake": ("open", "down", False),
    "blink": ("shut", "down", False), "listen": ("wide", "ear", False), "think": ("up", "chin", False),
    "happy": ("happy", "up", False), "happy2": ("happy", "up2", False), "sad": ("sad", "down", False),
    "talk": ("open", "explain", True), "talk2": ("open", "explain", False),
    "wave": ("happy", "wave", False), "wave2": ("happy", "wave2", False),
    "laugh": ("happy", "explain", "laugh"), "laugh2": ("happy", "up2", "laugh"),
    "love": ("love", "chin", False, True), "surprised": ("wide", "up", "o"), "shy": ("happy", "chin", False, True),
}


def render(out: Path = OUT) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    for name, spec in FRAMES.items():
        draw(*spec).save(out / f"{name}.png")
    (out / "meta.json").write_text(json.dumps({"face": [*FACE, FACE_W], "lantern": list(GLASS_BOX),
                                               "clock": "#FFE9A6", "ampm": "#E8CF86"}), encoding="utf-8")
    return out


if __name__ == "__main__":
    print(render())
