"""Whose face: the geometry, who is who, what you can say. Invented faces (numbers), own folder, no camera."""
import sys, tempfile, time, types
from datetime import date, datetime
from pathlib import Path
import numpy as np
from PIL import Image
import commands, faces, visits
ok = bad = 0
def check(what, got, want=True):
    global ok, bad
    if got == want: ok += 1
    else: bad += 1; print("FAIL ", what, "\n      got", got, "\n      want", want)
T = Path(tempfile.mkdtemp()); rng = np.random.default_rng(3); unit = lambda v: v / np.linalg.norm(v); quiet = lambda *_: None
# ---- a turned, larger face is set straight: five dots land where the model wants them
for turn, size in ((0, 2.0), (25, 1.5), (-40, 3.0)):
    r = np.radians(turn); M = size * np.array([[np.cos(r), -np.sin(r)], [np.sin(r), np.cos(r)]]); pts = faces.PLACES @ M.T; pts += 60 - pts.min(0)
    img = np.zeros((600, 600, 3), np.uint8); yy, xx = np.mgrid[:600, :600]
    for x, y in pts: img[(xx - x) ** 2 + (yy - y) ** 2 < (3 * size) ** 2] = 255
    out = faces.straight(img, pts)[:, :, 0]; check(f"turned {turn}", (out.shape, all(out[round(y), round(x)] > 200 for x, y in faces.PLACES)), ((112, 112), True))
# ---- who is who
base = {k: unit(rng.normal(size=128)) for k in ("me", "Ali", "stranger")}; near = lambda k, much=0.05: unit(base[k] + rng.normal(size=128) * much)
f = faces.Faces(T / "f.json", quiet); check("nobody known", f.who(near("me"))[0], ""); f.learn("me", [near("me") for _ in range(8)]); f.learn("Ali", [near("Ali")])
check("known, known, unknown, no face", [f.who(near(k))[0] for k in ("me", "Ali", "stranger")] + [f.who(None)[0]], ["me", "Ali", "", ""]); check("kept", faces.Faces(T / "f.json", quiet).who(near("Ali"))[0], "Ali")
f.learn("me", [near("me") for _ in range(40)]); check("not more than 24 looks", len(f.people["me"]), 24); check("only numbers in the book", set((T / "f.json").read_text()) <= set('0123456789.,-e[]{}": meAli'))
check("forget one", (f.forget("ali"), f.forget("ali"), sorted(f.people)), (1, 0, ["me"])); check("forget all", (f.forget(None), f.people), (1, {}))
if faces.MODEL.exists():
    real = faces.Faces(T / "g.json", quiet); check("a picture without a face", real.look(np.full((360, 640, 3), 120, np.uint8)), None); v = real.net.run(None, {real.net.get_inputs()[0].name: np.zeros((1, 3, 112, 112), np.float32)})[0]; check("the model gives 128 numbers", v.shape, (1, 128)); real.rest(); check("rest", real.net, None)
# ---- Buddy
class B(visits.Visitors):
    def __init__(s, name):
        s.cfg, s.mem, s.out, s.shown, s.do = {}, {}, [], [], None; s.visits = visits.Visits(T / name, quiet); s.ui = types.SimpleNamespace(set=lambda **k: s.shown.append(k))
        s.visits.faces.look = lambda rgb: {0: near("me"), 1: near("Ali"), 2: near("stranger")}.get(round(float(rgb.mean()) / 60))
    def reply(s, t, **k): s.out.append(t)
    def remember(s, **k): s.mem.update(k)
    def ask_first(s, q, do): s.out.append(q); s.do = do
    def background(s, w, work): s.out.append(w); work()
def photo(b, who, h): one = b.visits.add("unlock", datetime.combine(date.today(), datetime.min.time()).timestamp() + h); b.visits.picture(one, np.full((90, 160, 3), {"me": 0, "Ali": 60, "stranger": 120}[who], np.uint8), [1, 1, 50, 50], ""); return one
N = lambda t: commands.normalize(t)
b = B("b"); shots = [photo(b, w, i + 1) for i, w in enumerate(("me", "me", "Ali", "stranger"))]
b.visits.name_all(); check("nobody taught: no names, old sentence", ([x["who"] for x in shots], visits.said(shots, date.today(), date.today()).endswith("I have a photo of the person each time.")), ([""] * 4, True))
b.visits.faces.learn("me", [near("me")] * 5); b.visits.name_all(); check("me and unknown", [x["who"] for x in shots], ["me", "me", "?", "?"])
check("said", visits.people(shots), "Twice it was you, twice somebody I don't know."); check("on the card", [x["name"] for x in b.visits_data()["visits"]["list"]], ["Unknown", "Unknown", "You", "You"])
check("nothing happens on other words", [b.visits_request(N(t)) for t in ("that's great", "that is so cool", "this is good", "that was funny", "that's right", "that was it", "what is that")], [False] * 7)
check("that was Ali: asks first", (b.visits_request(N("that was Ali")), b.out[-1].startswith("Is the person at"), b.out[-1].endswith("Ali?"), list(b.visits.faces.people)), (True, True, True, ["me"])); b.do()
check("the newest unknown one gets it", [x["who"] for x in shots], ["me", "me", "?", "Ali"]); check("forget", (b.visits_request(N("forget Ali's face")), b.out[-1], [x["who"] for x in shots]), (True, "Okay, forgotten.", ["me", "me", "?", "?"]))
b.visits_at = 0; check("no card open: 'that was Ali' is not about a photo", b.visits_request(N("that was Ali")), False)
check("forget mine", (b.visits_request(N("forget my face")), b.visits.faces.people, b.visits_request(N("forget Zain's face")), b.out[-1]), (True, {}, True, "I don't have that face."))
for t in ("remember my face", "learn my face", "this is my face", "recognize me", "save my face please"): check(f"learn: {t}", bool(faces.LEARN.fullmatch(N(t))))
for t in ("follow my face", "show my face", "remember my name", "remember this", "forget it", "delete the file"): check(f"not: {t}", bool(faces.LEARN.fullmatch(N(t)) or faces.FORGET.fullmatch(N(t))), False)
# ---- learning at the camera
import eye
class Cam:
    def __init__(s, level): s.level, s.closed = level, False
    def read(s, *_, **k): time.sleep(0.02); return np.full((90, 160, 3), s.level, np.uint8)
    def close(s): s.closed = True
q = B("q"); q.visits.faces.look = lambda rgb: near("me"); cam = Cam(120); q._learn_face("me", 2.5, lambda _: cam); check("learned", (len(q.visits.faces.people["me"]) >= 4, cam.closed, q.out[-1].startswith("Got it")), (True, True, True))
q = B("r"); cam = Cam(5); q._learn_face("me", 0.5, lambda _: cam); check("too dark", (q.visits.faces.people, cam.closed, q.out[-1].startswith("I couldn't see")), ({}, True, True))
q = B("s"); mix = iter([near("me"), near("me"), near("me"), near("stranger")] + [near("me")] * 99); q.visits.faces.look = lambda rgb: next(mix); q._learn_face("me", 2.5, lambda _: Cam(120)); check("someone walks past: not learned", all(np.array(v) @ base["me"] > 0.6 for v in q.visits.faces.people["me"]))
def busy(_): raise OSError("busy")
q = B("t"); q._learn_face("me", 0.3, busy); check("camera busy", q.out[-1].startswith("I can't reach the camera"))
w = lambda *a: [{"who": x, "at": 0} for x in a]
check("sentences", [visits.people(w(*x)) for x in (("me",), ("me", "me"), ("?", "?"), ("?",), ("me", "", "Ali"), ("", ""))], ["It was you.", "It was you every time.", "Each time it was somebody I don't know.", "It was somebody I don't know.", "Once it was you, once Ali, and once I couldn't tell.", ""])
print(f"{ok}/{ok + bad} passed"); sys.exit(bool(bad))
