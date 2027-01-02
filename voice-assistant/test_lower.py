"""Other programs go down while you talk with him and come back exactly; his own voice from the speakers is not taken for you.

.venv/Scripts/python.exe test_lower.py      (made-up programs, nothing is turned down)
"""
import json
import sys
import tempfile
import types
from pathlib import Path

import buddy
import lower

bad = total = 0


def check(name, got, want):
    global bad, total
    total += 1
    if got != want:
        bad += 1
        print(f"FAIL  {name}\n      got {got!r}\n      want {want!r}")


vol = {}
lower._get, lower._set = (lambda v: vol[v]), (lambda v, to: vol.__setitem__(v, round(to, 4)))
lower._call = lambda *a, **k: None
lower.time = types.SimpleNamespace(sleep=lambda s: None, time=lambda: 0)
now = []
kept = Path(tempfile.mkdtemp()) / "low.json"
new = lambda: lower.Lower(log=lambda *_: None, sessions=lambda: list(now), kept=kept)


def scene(**apps):
    vol.clear()
    now[:] = [(n, f"dev|{n}.exe%b0|1%b{pid}", pid, on) for n, (v, pid, on) in apps.items()]
    vol.update({n: v for n, (v, _, _) in apps.items()})


scene(chrome=(0.8, 11, True), spotify=(1.0, 12, True), zoom=(0.9, 13, True), word=(1.0, 14, False), muted=(0.0, 15, True), buddy=(1.0, lower.os.getpid(), True))
L = new()
L.down({13})
check("down: only what plays, not the call, not himself", vol, {"chrome": 0.04, "spotify": 0.05, "zoom": 0.9, "word": 1.0, "muted": 0.0, "buddy": 1.0})
L.down({13})
check("asked again: not lower still", vol["chrome"], 0.04)
check("noted in the file", sorted(json.loads(kept.read_text()).values()), [0.8, 1.0])
L.up()
check("back exactly", (vol["chrome"], vol["spotify"], vol["zoom"], vol["word"]), (0.8, 1.0, 0.9, 1.0))
check("note gone", kept.exists(), False)
scene(chrome=(0.8, 11, True), vlc=(0.5, 12, True))
L = new()
L.down()
vol["vlc"] = 0.7
L.up()
check("you moved it meanwhile: yours stays", vol, {"chrome": 0.8, "vlc": 0.7})
scene(chrome=(0.8, 11, True))
L = new()
L.down()
new().recover()
check("stopped in the middle: next start puts it back", (vol["chrome"], kept.exists()), (0.8, False))
scene(chrome=(0.8, 11, True))
L = new()
L.down()
gone = now[:]
now.clear()
L.up()
check("closed while low: remembered", kept.exists(), True)
now[:] = [("chrome", "dev|chrome.exe%b0|1%b99", 99, False)]
L.up(slowly=False)
check("back with a new number: put right", (vol["chrome"], kept.exists()), (0.8, False))

on = lambda **k: buddy.Buddy.talking_together(types.SimpleNamespace(**{**dict(cfg={}, turn=1, phone_turn=-1, mic_elsewhere=False, cap_by_hand=False, cap=None, state="idle", together=0.0,
                                                                              voice=types.SimpleNamespace(busy=lambda: False)), **k}))
t = buddy.time.time()
for name, got, want in (("resting", on(), False), ("listening", on(cap=[]), True), ("key held", on(state="hotkey"), True), ("just thinking", on(state="think", together=t - 2), True), ("long job", on(state="think", together=t - 20), False),
                        ("another app has the microphone", on(cap=[], mic_elsewhere=True), False), ("clicked meanwhile", on(cap=[], mic_elsewhere=True, cap_by_hand=True), True), ("on the phone", on(state="think", together=t, phone_turn=1), False),
                        ("talking", on(state="reply", voice=types.SimpleNamespace(busy=lambda: True)), True), ("switched off", on(cap=[], cfg={"lower_others": False}), False)):
    check(name, got, want)

DANCE = "i can't move, but i can keep the rhythm in my code. my dancing's limited to spinning up processes. that's as close as i get to a boogie."
BREAK = "sounds frustrating; maybe take a short break and revisit the project later. a fresh perspective often helps."
TABS = "you have three youtube tabs open. which number should i open?"
for heard, saying in (("my dog seems limited to the big up process", DANCE), ("if it sounds frustrating maybe take a short break and revisit the project", BREAK), ("that's as close as i get to a book", DANCE), ("a fresh respective often hells", BREAK), ("my dancing is limited to spinning a process", DANCE)):
    check(f"his own voice: {heard}", buddy.talking_over(heard, saying), False)
for heard, saying in (("open the calculator please", DANCE), ("tell me a joke", BREAK), ("what time is it", DANCE), ("no i said follow my face with the camera", BREAK), ("close all the chrome tabs", TABS), ("can you play some music", DANCE), ("show me my activity", BREAK), ("move to the other screen", DANCE)):
    check(f"you: {heard}", buddy.talking_over(heard, saying), True)
print(f"{total - bad}/{total} passed")
sys.exit(1 if bad else 0)
