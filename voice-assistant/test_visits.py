"""Unlock photos: counting, keeping 7 days, what you can say. No real camera, no locking, own folder."""
import sys, tempfile, time, types
from datetime import date, datetime, timedelta
from pathlib import Path
import numpy as np
import cards, commands, home, visits
ok = bad = 0
def check(what, got, want=True):
    global ok, bad
    if got == want: ok += 1
    else: bad += 1; print("FAIL ", what, "\n      got", got, "\n      want", want)
T = Path(tempfile.mkdtemp()); now = time.time(); DAY = 86400
check("the photos are not in OneDrive", "onedrive" in str(visits.FOLDER).lower(), False)
s = visits.session(); check("Windows says: not locked, signed in before now", (s[0], 0 < s[1] < now), (False, True))
class B(visits.Visitors):
    def __init__(s, folder="a"):
        s.cfg, s.mem, s.out, s.shown, s.taken, s.calm = {}, {}, [], [], [], True
        s.visits = visits.Visits(T / folder, lambda *_: None); s.ui = types.SimpleNamespace(set=lambda **k: s.shown.append(k)); s.desk = types.SimpleNamespace(mic_taken=lambda: False)
    def _photo(s, one): s.taken.append(one)
    def reply(s, t, **k): s.out.append(t)
    def announce(s, t, *a): s.out.append(t)
    def remember(s, **k): s.mem.update(k)
    def ask_first(s, q, do): s.out.append(q); s.do = do
    def quiet_moment(s): return s.calm
    _busy_screen = staticmethod(lambda: False)
# ---- when it counts
b = B(); old = now - 5 * DAY
check("first time ever, signed in long ago: nothing", b.door(None, (False, old)), None)
check("nothing changes: nothing", [b.door((False, old), (False, old)) for _ in range(3)], [None] * 3)
check("locking is not a visit", b.door((False, old), (True, old)), None); check("still locked", b.door((True, old), (True, old)), None)
check("unlocked", b.door((True, old), (False, old)), "unlock"); time.sleep(0.1); check("one photo", len(b.taken), 1)
b2 = B(); check("he is restarted: no visit", b2.door(None, (False, old)), None); check("and remembers the last one", len(b2.visits.list), 1)
check("signed in again after a restart of the laptop", b2.door(None, (False, now - 20)), "sign in"); check("once", b2.door((False, now - 20), (False, now - 20)), None)
b3 = B(); check("started while locked", b3.door(None, (True, now - 20)), None); check("then unlocked", b3.door((True, now - 20), (False, now - 20)), "unlock")
b3.mem["unlock_photos"] = False; n = len(b3.visits.list); check("switched off: no photo, no count", (b3.door((True, now), (False, now)), len(b3.visits.list)), (None, n))
# ---- the photo
class Cam:
    def __init__(s, frames): s.f, s.i, s.closed = frames, 0, False
    def __call__(s, name): return s
    def read(s, *a, **k): s.i += 1; time.sleep(0.004); return s.f(s.i)
    def close(s): s.closed = True
light = np.full((360, 640, 3), 120, np.uint8); light[:, :, 0] = 200
face = lambda w: {"x": 200.0, "y": 90.0, "w": w, "h": w * 1.3, "sure": 0.9}
find = lambda f: types.SimpleNamespace(find=f)
c = Cam(lambda i: light); seen = iter([None, face(60.0), face(100.0)] + [face(80.0)] * 999); r = visits.photograph("x", print, 2, c, find(lambda g: next(seen)))
check("the nearest face wins, camera closed", (r[1], r[2], c.closed), ([200, 90, 100, 130], "", True))
c = Cam(lambda i: light); r = visits.photograph("x", print, 0.3, c, find(lambda g: None)); check("nobody: still a photo", (r[0] is not None, r[1], r[2], c.closed), (True, None, "", True))
c = Cam(lambda i: light * 0); r = visits.photograph("x", print, 0.3, c, find(lambda g: 1 / 0)); check("cover closed", (r[0], r[2], c.closed), (None, "camera covered", True))
def busy(name): raise OSError("camera: open")
check("another program has the camera", visits.photograph("x", lambda *_: None, 0.3, busy, 1)[2], "camera busy")
def breaks(i):
    if i > 20: raise OSError("camera: stopped")
    return light
c = Cam(breaks); check("camera pulled out meanwhile: what he has counts", (visits.photograph("x", lambda *_: None, 2, c, find(lambda g: None))[0] is not None, c.closed), (True, True))
# ---- keeping, and deleting only his own
v = visits.Visits(T / "k", lambda *_: None)
for days in (0, 1, 6.9, 7.1, 12): v.picture(v.add("unlock", now - days * DAY), light, [200, 90, 100, 130], "")
(v.folder / "holiday.jpg").write_bytes(b"x"); check("older than 7 days: gone", (v.tidy(now), len(v.list), len(list(v.folder.glob("20*.jpg")))), (2, 3, 3))
check("a file of yours stays", (v.folder / "holiday.jpg").exists()); check("read again after a restart", len(visits.Visits(T / "k").list), 3)
check("all at your word", (v.tidy(everything=True), v.list, (v.folder / "holiday.jpg").exists()), (3, [], True))
one = v.add("unlock", now); v.tidy(everything=True); v.picture(one, light, None, ""); check("deleted while the photo was being taken: stays deleted", len(list(v.folder.glob("20*.jpg"))), 0)
# ---- telling
today = date.today(); at = lambda h, back=0: datetime(today.year, today.month, today.day, h, 5).timestamp() - back * DAY
x = lambda t, f=[1], tr="": {"at": t, "kind": "unlock", "photo": "", "face": f, "trouble": tr}
yes = today - timedelta(days=1); say = lambda g, d=yes: visits.said(g, d, today)
check("nine", say([x(at(h, 1)) for h in range(8, 17)]), "Yesterday your laptop was unlocked 9 times, from 8:05 AM to 4:05 PM. I have a photo of the person each time.")
check("once", say([x(at(8, 1))]), "Yesterday your laptop was unlocked once, at 8:05 AM. I have a photo of the person.")
check("some faces", "I saw a face once." in say([x(at(8, 1)), x(at(9, 1), None)])); check("cover", "cover was closed" in say([x(at(8, 1), None, "camera covered")])); check("none", "wasn't unlocked" in say([]))
d = B("d"); d.visits.list = [x(at(8, 1)), x(at(9, 1))]; noon = datetime(today.year, today.month, today.day, 12)
d.calm = False; d._visits_tick(noon); check("in the middle of something: waits", d.out, []); d.calm = True; d._visits_tick(noon.replace(hour=3)); check("not at night", d.out, [])
d._visits_tick(noon); d._visits_tick(noon); check("once a day, with the card", (len(d.out), "twice" in d.out[0], d.shown[0]["sheet"]["visits"]["day"]), (1, True, yes))
e = B("e"); e._visits_tick(noon); check("nothing happened: nothing said", e.out, [])
# ---- what you can say
def ask(t): d.out.clear(); d.shown.clear(); return d.visits_request(commands.normalize(t))
for t in ("Who used my laptop?", "who used my laptop yesterday", "who logged in", "who unlocked my laptop today", "who has used my laptop", "which person logged in to my laptop", "who opened my laptop", "how many times was my laptop used today", "how many times was my laptop unlocked yesterday",
          "how often did I unlock my laptop", "show me the login photos", "show the unlock photos from yesterday", "who signed in yesterday", "who else used my computer"):
    check("shows: " + t, (ask(t), bool(d.shown and d.shown[-1]["sheet"].get("visits")), d.visits.day), (True, True, yes if "yesterday" in t else today))
for t in ("who is the president", "how long was my laptop on today", "who am I", "what am i using my laptop for", "how many times did I pray today", "show me my photos", "take a screenshot", "take a photo", "lock my laptop", "how much battery does my laptop have", "don't take a screenshot", "who made you", "stop", "delete the photos", "open my laptop folder", "stop following me"):
    check("not this: " + t, ask(t), False)
for t, w in (("stop taking photos when I unlock", False), ("take a photo when I unlock my laptop", True), ("don't take my photo when I log in", False), ("take a picture of the person every time the laptop is unlocked", True), ("no more unlock photos", False), ("turn on the unlock photos", True)):
    check("switch: " + t, (ask(t), d.mem.get("unlock_photos")), (True, w))
ask("turn off the camera"); check("camera off means all of it", (d.mem["unlock_photos"], d.mem["follow_face"]), (False, False))
ask("delete the unlock photos"); check("asks before deleting", ("for good?" in d.out[0], len(d.visits.list)), (True, 2)); d.do(); check("then does", d.visits.list, [])
# ---- the card
P = lambda n: round(n * 1.5); g = B("g"); tod = [x(now - i) for i in range(11)]; g.visits.list = tod
for i, o in enumerate(tod[:9]):
    if i != 3: g.visits.picture(o, light, [200, 90, 100, 130], "")
    else: o["trouble"] = "camera covered"
data = g.visits_data(); c = cards.visits(P, data["visits"], None, None, home.WIDE); files = [a for _, a in c["hits"] if isinstance(a, tuple) and a[0] == "file"]
check("seven days and eight pictures at most", (len(data["visits"]["days"]), sum(callable(a) for _, a in c["hits"]), len(files)), (7, 8, 6))
W, H = c["img"].size; check("everything inside", all(0 <= a < q <= W and 0 <= z < r <= H for (a, z, q, r), _ in c["hits"]))
data["visits"]["days"][0][2](); check("another day", g.visits.day, today - timedelta(days=6)); c = cards.visits(P, g.visits_data()["visits"], None, None, home.WIDE); check("an empty day draws", c["img"].height < H)
check("the tabs fit", all(0 <= a[0] and a[2] <= P(home.WIDE) for a, _ in home.with_tabs(P, c, "visits", None, None, 0)["hits"]))
print(f"{ok}/{ok + bad} passed"); sys.exit(bool(bad))
