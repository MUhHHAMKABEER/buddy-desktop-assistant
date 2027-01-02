"""The left notch: blocks, switches with the sign in the very middle, the motion, and Windows' own pop-up kept away."""
import sys, types
import numpy as np
import edge, hud, notch, osd
ok = bad = 0
def check(what, got, want=True):
    global ok, bad
    if got == want: ok += 1
    else: bad += 1; print("FAIL ", what, "\n      got", got, "\n      want", want)
clock, frames, hidden = [1000.0], [], []
hud.time = types.SimpleNamespace(time=lambda: clock[0])
notch.Layer = lambda *a, **k: types.SimpleNamespace(shown=True, hide=lambda: hidden.append(1), raise_top=lambda: None, paint=lambda f, x, y: frames.append((f, x, y)))
top = types.SimpleNamespace(px=lambda v: round(v * 1.5), reduced=False, _work=lambda: (0, 0, 1920, 1080), clear=lambda *a: 540)
def him(): frames.clear(); hidden.clear(); return hud.LeftNotch(top)
def run(L, secs):
    for _ in range(round(secs * 60)): clock[0] += 1 / 60; L.tick(clock[0], 1 / 60)
def px(f): return np.asarray(f.convert("RGB")).astype(int)
def lit(f): return int((px(f)[:, 40:50].min(axis=(1, 2)) > 240).sum())                     # white rows through the middle of the blocks, number and sign out

# ---- levels
L = him(); L.show("volume", 40); run(L, 0.06); early = frames[-1][0]; run(L, 0.6); f = frames[-1][0]
check("it grows out of the edge", early.width < f.width and f.width == 93, True)
four = lit(f); L.show("volume", 80); run(L, 0.05); mid = lit(frames[-1][0]); run(L, 0.6); eight = lit(frames[-1][0])
check("twice as loud: twice the white, and it glides there", (four > 30, abs(eight - 2 * four) <= 14, four <= mid < eight), (True, True, True))
L.show("bright", 0); run(L, 0.6); check("nothing at 0", lit(frames[-1][0]) < 12); n = len(frames); run(L, 0.3); check("still: not painted again", len(frames), n)
L = him(); L.show("volume", 100); run(L, 0.6); still = px(frames[-1][0]); L.show("volume", 100); run(L, 0.03); check("at the end: a small knock", bool((px(frames[-1][0]) != still).any())); run(L, 0.6); check("and back", int(abs(px(frames[-1][0]) - still).max()) == 0)
run(L, 1.5); check("gone 1.6 s after the last change", bool(hidden)); L.show("volume", 20); run(L, 0.3); check("and there again", len(frames) > 0 and L.painted is not None)
# ---- switches
for kind in hud.SWITCH:
    for value in (True, False):
        L = him(); L.show(kind, value); run(L, 0.8); f = frames[-1][0]; a = px(f); cx, cy = f.width // 2, f.height // 2
        tile = np.argwhere(a.max(axis=2) > 30); tile = tile[np.abs(tile[:, 0] - cy) <= 30]
        check(f"{kind} {value}: the tile is in the very middle", (abs((tile[:, 0].min() + tile[:, 0].max()) / 2 - cy) <= 1, abs((tile[:, 1].min() + tile[:, 1].max()) / 2 - cx) <= 1, tile[:, 0].max() - tile[:, 0].min() + 1), (True, True, 61))
        colour = hud.SWITCH[kind][2 if value else 3] or hud.EMPTY
        check(f"{kind} {value}: its colour", tuple(a[cy - 24, cx - 12]), hud.ImageColor.getrgb(colour))
        face = notch.font("seguisb.ttf", 15); check(f"{kind}: the name fits", max(face.getlength(w) for w in hud.SWITCH[kind][4 if value else 5]) <= 93 - 12)
L = him(); L.show("caps", True); run(L, 0.6); L.show("caps", False); run(L, 0.06); part = px(frames[-1][0]); cy, cx = part.shape[0] // 2, 46
check("off: the colour runs out from above", (part[cy - 20, cx - 20].max() < 60, part[cy + 18, cx - 14].min() > 230), (True, True))
L = him(); L.show("volume", 30); run(L, 0.5); tall = frames[-1][0].height; L.show("mic", True); run(L, 0.05); between = frames[-1][0].height; run(L, 0.6); check("glides to the height of a switch", tall > between > frames[-1][0].height)
L = him(); L.show("volume", 30); L.show("muted", False); check("turning it up also unmutes: the blocks stay", L.kind, "volume")
top.reduced = True; L = him(); L.show("volume", 50); run(L, 0.02); first = px(frames[0][0]); run(L, 0.5); check("less motion: there at once", bool((first == px(frames[-1][0])).all())); top.reduced = False
L = hud.LeftNotch(top, False); frames.clear(); L.show("volume", 5); run(L, 0.2); check("switched off: nothing", frames, [])
# ---- Windows' own pop-up
for what, got in (("the pop-up", ("XamlExplorerHostIslandWindow", 18, 352, 94)), ("the pop-up, first size", ("XamlExplorerHostIslandWindow", 18, 254, 91))): check(what, osd.is_popup(*got), True)
for what, got in (("Alt+Tab", ("XamlExplorerHostIslandWindow", 16, 1920, 1080)), ("same size, another layer", ("XamlExplorerHostIslandWindow", 7, 352, 94)), ("another window", ("Notepad", 18, 352, 94)), ("large", ("XamlExplorerHostIslandWindow", 18, 1920, 1080)), ("empty", ("XamlExplorerHostIslandWindow", 18, 0, 0))): check(f"left alone: {what}", osd.is_popup(*got), False)
print(f"{ok}/{ok + bad} passed"); sys.exit(bool(bad))
