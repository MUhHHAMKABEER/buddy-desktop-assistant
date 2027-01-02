"""The video's colours: picking them, readable words, finding the video, and when to stay black.  Run: .venv\\Scripts\\python.exe -u test_ambient.py"""
import itertools

import numpy as np
from PIL import Image, ImageDraw

import ambient as a
import commands
import notch

bad = total = 0


def check(name, ok, got=""):
    global bad, total
    total += 1
    if not ok:
        bad += 1
        print("WRONG ", name, got)


def near(colours, want, d=40):
    return any(np.abs(np.array(c) - want).max() < d for c in colours)


# the palette
im = Image.new("RGB", (160, 90), (200, 30, 30))
d = ImageDraw.Draw(im)
d.rectangle((80, 0, 160, 50), fill=(20, 90, 210)); d.rectangle((80, 51, 160, 90), fill=(30, 160, 60)); d.rectangle((0, 0, 30, 30), fill=(240, 200, 40))
p = a.palette(im)
check("two at most, each one of the picture's", len(p) == 2 and all(near([c], w) or near([c], x) or near([c], y) or near([c], z) for c in p for w, x, y, z in [((200, 30, 30), (20, 90, 210), (30, 160, 60), (240, 200, 40))]), p)
check("two different ones", all(np.abs(np.array(x) - y).sum() > 60 for x, y in itertools.combinations(p, 2)), p)
check("all black: none", a.palette(Image.new("RGB", (160, 90))) is None)
check("one colour: only that", a.palette(Image.new("RGB", (160, 90), (90, 40, 160))) == [a.palette(Image.new("RGB", (160, 90), (90, 40, 160)))[0]] * 2)
bars = Image.new("RGB", (160, 90)); bars.paste((180, 90, 20), (0, 25, 160, 65))
check("black bars don't count", all(max(c) > 60 for c in a.palette(bars)), a.palette(bars))
dull = Image.new("RGB", (160, 90), (118, 116, 112)); dull.paste((44, 62, 66), (0, 0, 50, 90)); dull.paste((70, 50, 36), (50, 0, 80, 90))
check("greys left out when there is colour", all(np.ptp(c) > 0.18 * max(c) for c in a.palette(dull)) and near(a.palette(dull), (44, 62, 66), 12) and near(a.palette(dull), (70, 50, 36), 12), a.palette(dull))
check("grey film stays grey", all(np.ptp(a.light(c)) < 3 for c in ((40, 40, 40), (128, 128, 128), (230, 230, 230))))

import colorsys
hsv = lambda c: colorsys.rgb_to_hsv(*(np.array(c) / 255))
for c in ((60, 62, 48), (70, 58, 46), (44, 62, 66), (120, 100, 96), (30, 90, 200), (200, 40, 40), (88, 110, 90)):
    for how in (a.light,):
        got = hsv(how(c)); turn = abs(got[0] - hsv(c)[0])
        check(f"{how.__name__} {c}: same hue, quiet", min(turn, 1 - turn) < 0.03 and 0.2 < got[1] <= 0.47 and got[2] < 0.76, got)
check("greys stay grey", all(np.ptp(a.light(c)) < 12 for c in ((90, 90, 92), (200, 198, 196), (50, 51, 50))))

# words stay readable on black and charcoal
def contrast(x, y):
    x, y = sorted((a.luminance(x), a.luminance(y)))
    return (y + 0.05) / (x + 0.05)
rgb = lambda s: np.array([int(s[i:i + 2], 16) for i in (1, 3, 5)], dtype=float)
for word, surface, least in (("WHITE", "HOVER", 4.5), ("SECOND", "CARD", 4.5), ("SECOND", "CHIP", 4.5), ("WHITE", "BLUE", 4.5), ("GREEN", "BLACK", 3)):
    got = contrast(rgb(getattr(notch, word)), rgb(getattr(notch, surface)) + (0 if surface in ("BLACK", "BLUE") else 7))        # 7: the lightest of the grain
    check(f"{word} on {surface}", got >= least, round(got, 2))

# colours glide and keep their places
old = np.array([(200, 0, 0), (0, 0, 200)], dtype=float)
check("same colours in another order don't move", np.array_equal(a.in_order(old, old[[1, 0]]), old))
amb = a.Ambient(lambda: [], lambda: True)
check("nothing playing: black", amb.step(0.015) == 0)
amb.target = old
steps = [(amb.step(0.015), amb.strength)[1] for _ in range(80)]
check("comes in within a second, no jump", steps[-1] == 1 and max(np.diff(steps)) < 0.03)
amb.target = 255 - old
jumps = []
for _ in range(200):
    was = amb.now.copy(); amb.step(0.015); jumps.append(np.abs(amb.now - was).max())
check("a cut in the film glides", max(jumps) < 12 and np.abs(amb.now - amb.target).max() < 5, max(jumps))
amb.target = None
for _ in range(80): last = amb.step(0.015)
check("goes back to black", last == 0)

# painting: the notch stays black, its edge is lit
amb.target, amb.strength, amb.now, amb.t = old, 1.0, old.copy(), 0.0
f = Image.new("RGB", (348, 54), "#000000"); ImageDraw.Draw(f).rectangle((100, 10, 120, 40), fill="white"); f.putalpha(notch.shape_mask(312, 54, 18, 27))
out = amb.border(f, 3); px = np.asarray(out)[:, :, :3].astype(int)
check("white stays white", out.getpixel((110, 20))[:3] == (255, 255, 255))
check("black stays black inside", px[:40, 125:300].max() == 0 and px[:40, 45:95].max() == 0, px[:40, 125:300].max())
check("the bottom edge is lit all along", px[52, 60:290].max(axis=1).min() > 90, px[52, 60:290].max(axis=1).min())
check("both sides too", px[20, 18:22].max() > 90 and px[20, 326:330].max() > 90, (px[20, 18:22].max(), px[20, 326:330].max()))
check("no line along the edge of the screen", px[0, 60:95].max() == 0 and px[0, 130:290].max() == 0)
check("same outline", out.getchannel("A").tobytes() == f.getchannel("A").tobytes())
hues = {round(colorsys.rgb_to_hsv(*(c / 255))[0] * 12) % 12 for c in px[52, 60:290] if c.max() > 200}
check("red into blue: no violet on the way", all(not 0.72 < colorsys.rgb_to_hsv(*(c / 255))[0] < 0.93 or np.ptp(c) < 0.25 * c.max() for c in px[52, 60:290] if c.max() > 60), hues)
check("quiet: nowhere more than half pure or glaring", max(np.ptp(c) / c.max() for c in px[52, 60:290]) < 0.5 and px[52, 60:290].max() < 200, px[52, 60:290].max())
amb.now = np.array([(200, 0, 0)] * 2, dtype=float)
only = np.asarray(amb.border(f, 3))[52, 60:290, :3]
check("one colour: nothing but that", np.abs(only[:, 1].astype(int) - only[:, 2]).max() < 4 and only[:, 0].min() > 110 and (only[:, 0] > only[:, 1] * 1.25).all(), only.max(axis=0))
amb.now = old.copy()
free = np.asarray(amb.border(Image.merge("RGBA", (*Image.new("RGB", (200, 60)).split(), Image.new("L", (200, 60), 255))), 3, (False,) * 4))
check("in the open: all four sides", min(free[0, 50, :3].max(), free[-1, 50, :3].max(), free[30, 0, :3].max(), free[30, -1, :3].max()) > 90)
g = amb.glow(f, 3, 39, 0); ga = np.asarray(g)[:, :, 3]
check("glow size and strength", g.size == (426, 93) and 70 < ga.max() <= 175 and ga[-1].max() < 12, (g.size, ga.max(), ga[-1].max()))
check("strong close by, softer further away", ga[56, 213] > 2 * ga[66, 213] > 4 * ga[80, 213], [ga[y, 213] for y in (56, 66, 80)])
amb.strength = 0.5
check("fades in", np.asarray(amb.border(f, 3))[52, 60:290, :3].max() < 110)

# finding the video in the page
rng = np.random.default_rng(1)
def film(box, n, page=240, scroll=()):
    finder, got = a.Finder(), None
    for k in range(n):
        im = np.full((90, 160, 3), page, np.uint8); im[::7, 110:150] = 90
        if k in scroll: im = np.roll(im, 3, axis=0); im[:, :] = rng.integers(0, 255, (90, 160, 3))
        x0, y0, x1, y1 = box
        im[y0:y1, x0:x1] = rng.integers(0, 255, (y1 - y0, x1 - x0, 3))
        got = finder.look(im)
    return got
close = lambda got, want: got and all(abs(x - y) <= 2 for x, y in zip(got, want))
for box in ((6, 14, 100, 66), (0, 0, 160, 90), (40, 20, 120, 65)):
    got = film(box, 6)
    check(f"finds {box}", close(got, box), got)
got = film((6, 14, 100, 66), 12, scroll=(5,))
check("a scroll in between doesn't confuse it", close(got, (6, 14, 100, 66)), got)
check("the chat column is not the video", film((112, 10, 158, 88), 5) is None)
check("little moves in the player: all of it", a.whole_player((40, 30, 60, 50), 160, 90) == a.usual(160, 90))
check("a large video stays as found", a.whole_player((0, 0, 160, 90), 160, 90) == (0, 0, 160, 90))
check("nothing moves: no place", film((0, 0, 0, 0), 5) is None)

wins = [{"hwnd": 1, "exe": "claude", "title": "Lofi beats to study to", "active": True}, {"hwnd": 2, "exe": "chrome", "title": "(3) Lofi beats – to study to - YouTube - Google Chrome", "active": False}]
check("right window", a.video_window("Lofi beats - to study to", wins)["hwnd"] == 2)
check("another tab in front: none", a.video_window("Cooking rice", wins) is None)
check("private window in front", a.video_window("A site is playing media", [{**wins[1], "active": True}])["hwnd"] == 2)
check("private window behind: none", a.video_window("A site is playing media", wins) is None)
fancy = "".join(chr(0x1D400 + ord(c) - 65) if c.isupper() else chr(0x1D41A + ord(c) - 97) if c.islower() else c for c in "Iron Man Soundtrack")
check("fancy letters", a.video_window("Iron Man Soundtrack", [{"hwnd": 5, "exe": "chrome", "title": fancy + " - YouTube", "active": True}])["hwnd"] == 5)
import desk
dk = desk.Desk(lambda *_: None)
dk.state = {"title": fancy, "artist": "X", "playing": True, "playingall": ["Other", fancy]}
check("song in plain letters", dk.song()[0] == "Iron Man Soundtrack", dk.song())
check("everything that plays, main one first", dk.playing() == ["Iron Man Soundtrack", "Other"], dk.playing())
dk.state = {"title": "A", "playing": False, "playingall": "B"}
check("main one paused, another plays", dk.playing() == ["B"], dk.playing())
dk.state = {}
check("nothing", dk.playing() == [])
# of two videos the one in sight is used, and it goes black when none is
seen = {7}
a.windows.open_windows = lambda: [{"hwnd": h, "exe": "chrome", "title": t, "active": False} for h, t in ((6, "One video - YouTube"), (7, "Two video - YouTube"))]
a.place, a.in_sight = lambda h: (0, 0, 900, 600), lambda h, box: h in seen
a.grab = lambda box: rng.integers(0, 255, (90, 160, 3)).astype(np.uint8)
two = a.Ambient(lambda: ["One video", "Two video"], lambda: on[0]); on = [True]
two.look(100); two.look(101)
check("the one you can see", two.of[0] == 7 and two.target is not None, two.of)
# a quiet scene with a chat next to it keeps its colours, a new scene changes them
base = np.zeros((90, 160, 3), np.uint8); base[14:63, 5:60] = (40, 70, 150); base[14:63, 60:104] = (150, 80, 30); cut = [False]
def quiet(box):
    im = base.copy(); im[10:88, 112:158] = rng.integers(0, 255, (78, 46, 3)); im[30:45, 30:50] = rng.integers(0, 90, (15, 20, 3))
    if cut[0]: im[14:63, 5:104] = (30, 150, 50); im[30:45, 30:50] = rng.integers(0, 90, (15, 20, 3))
    return im
keep, a.grab = a.grab, quiet
still = a.Ambient(lambda: ["Two video"], lambda: True); kept = []
for k in range(30): still.look(200 + k); kept.append(None if still.target is None else still.target.copy())
check("same scene, same colours", kept[3] is not None and all(x is not None and np.array_equal(x, kept[3]) for x in kept[3:]), [k is not None for k in kept])
check("they are the scene's colours", near(kept[3], (40, 70, 150), 15) and near(kept[3], (150, 80, 30), 15), kept[3])
cut[0] = True; still.look(240); still.look(241)
check("new scene, new colours", near(still.target, (30, 150, 50), 20), still.target)
a.grab = keep
seen.clear(); two.look(102); held = two.target is not None; two.look(105)
check("covered: a moment later black", held and two.target is None)
seen.add(7); two.look(106); on[0] = False; two.look(107)
check("switched off: black", two.target is None)
check("no title: none", a.video_window("", wins) is None)

n = commands.normalize
for s in ("match the video colours", "use the video colors", "turn on the video colours", "turn on ambient mode", "use the colors of the video", "turn the video colors on", "start matching the video colors", "take the colours from the video"):
    check(f"on: {s}", a.asked(n(s)) is True, a.asked(n(s)))
for s in ("stop matching the video colours", "turn off the video colors", "turn off ambient mode", "don't use the video colours", "turn the video colors off", "go back to black", "stay black", "turn off the color effect", "stop the video glow"):
    check(f"off: {s}", a.asked(n(s)) is False, a.asked(n(s)))
for s in ("play a video about colors", "stop the video", "turn off the lights", "open youtube", "what color is the sky", "make your eyes blue", "turn on dark mode", "show me a video", "play back to black", "play back to black on youtube", "use the youtube app", "stop", "turn off the video"):
    check(f"neither: {s}", a.asked(n(s)) is None, a.asked(n(s)))
print(f"{total - bad}/{total} passed")
