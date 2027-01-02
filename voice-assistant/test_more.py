"""Learning from corrections, where you left off, deadlines, the timetable, and nights.

.venv/Scripts/python.exe test_more.py      (a stand-in Buddy and made-up files: nothing on your laptop is opened or changed)
"""
import os
import re
import sqlite3
import tempfile
import threading
import time
import types
from datetime import date, datetime, timedelta
from pathlib import Path

import buddy
import commands
import duedates as d
import leftoff
import learn
import more
import proactive
import reminders

bad = total = 0
NOW = datetime(2027, 1, 2, 16, 0)                           # a Saturday


def check(name, got, want=True):
    global bad, total
    total += 1
    if got != want:
        bad += 1
        print(f"FAIL  {name}\n      got {got!r}\n      want {want!r}")


# ---------------------------------------------------------------- deadlines
def due(t):
    x = d.deadline(t, NOW)
    return x and ((x["what"], x["due"].strftime("%m-%d %H:%M")) if x["do"] == "add" else (x["do"], x["what"]))


for t, want in {
    "My lab is due on Friday": ("lab", "01-08 23:59"), "my lab nine report is due on Friday at 5 p.m.": ("lab nine report", "01-08 17:00"), "The assignment is due tomorrow.": ("assignment", "01-03 23:59"),
    "I have to submit the physics assignment by Monday": ("physics assignment", "01-04 23:59"), "deadline for the project proposal is 15 January": ("project proposal", "01-15 23:59"), "I have a quiz on Tuesday at 10": ("quiz", "01-05 10:00"),
    "add a deadline, database project, on the 20th": ("database project", "01-20 23:59"), "my essay is due in two weeks": ("essay", "01-16 23:59"), "remind me that my lab is due next Friday": ("lab", "01-08 23:59"),
    "we have a presentation on January the fifth": ("presentation", "01-05 23:59"), "math homework due Wednesday 11:59 pm": ("math homework", "01-06 23:59"), "the report is due on the twenty first": ("report", "01-21 23:59"), "my lab is due at 5": ("lab", "01-02 17:00"),
    "my thesis is due": ("ask", "thesis"), "what's due this week": ("list", ""), "when is my lab due": ("list", "lab"), "show my deadlines": ("list", ""), "what is due": ("list", ""), "do I have any deadlines": ("list", ""), "how many days until my lab is due": ("list", "lab"),
    "message Ali that the lab is due on Friday": None, "due to the rain I am late on Friday": None, "remind me in ten minutes to submit the form": None, "remind me at 5 to submit the form": None, "play the final countdown": None, "open the assignment folder": None,
    "what is the test score": None, "it was due yesterday": None, "write an essay about rain": None, "I submitted the form yesterday": None, "what did I submit": None, "take a screenshot": None, "open chrome": None,
}.items():
    check(t, due(t), want)
have = [d.new("lab 9 report", datetime(2027, 1, 8, 17, 0), True, NOW), d.new("database project", datetime(2027, 1, 20, 23, 59), False, NOW)]
for t, want in {"I submitted the lab nine": "lab 9 report", "I finished the database project": "database project", "the lab is done": "lab 9 report", "remove the lab deadline": "lab 9 report", "cancel the database project": "database project",
                "delete the lab folder": None, "I finished my food": None, "cancel": None, "delete that": None, "I'm done": None}.items():
    check(t, (d.finished(t, have) or {}).get("what"), want)
check("every weekday lands within a week", all(1 <= (d.day_in(x, NOW.date())[0] - NOW.date()).days <= 7 for x in d.DAYS))
check("29 February only when there is one", d.day_in("29 february", NOW.date())[0], None)

# the reminders over a whole week, minute by minute
one, heard = [d.new("lab", datetime(2027, 1, 8, 17, 0), True, NOW)], []
t = NOW
while t < datetime(2027, 1, 10, 0, 0):
    heard += [(t.strftime("%a %H:%M"), x) for x in d.remind(one, t)[0]]
    t += timedelta(minutes=10)
check("reminders come in time, each once", heard, [("Tue 09:00", "Your lab is due in 3 days, on Friday."), ("Thu 18:00", "Your lab is due tomorrow at 5 PM. Is it ready?"), ("Fri 07:00", "Your lab is due today at 5 PM."), ("Fri 15:00", "Your lab is due in 2 hours.")])
check("gone a day later", one, [])
late = [d.new("quiz", datetime(2027, 1, 8, 10, 0), True, NOW)]
check("laptop was off: only the newest", d.remind(late, datetime(2027, 1, 8, 7, 30))[0], ["Your quiz is today at 10 AM."])
check("said this evening for tomorrow: not again at once", d.remind([d.new("lab", datetime(2027, 1, 3, 23, 59), False, NOW.replace(hour=20))], NOW.replace(hour=20, minute=1))[0], [])


# ---------------------------------------------------------------- timetable and nights
def cls(t):
    x = d.timetable(t, NOW)
    return x and {k: v for k, v in x.items() if v or k == "do"}


for t, want in {
    "I have a class on Monday at 9": {"do": "add", "what": "class", "days": [0], "at": ["09:00"]}, "I have classes from Monday to Friday at 8:30": {"do": "add", "what": "class", "days": [0, 1, 2, 3, 4], "at": ["08:30"]},
    "my networks class is on Tuesday and Thursday at 11 a.m.": {"do": "add", "what": "networks class", "days": [1, 3], "at": ["11:00"]}, "I have two classes on Wednesday at 9 and 11": {"do": "add", "what": "class", "days": [2], "at": ["09:00", "11:00"]},
    "I have a class tomorrow at nine thirty": {"do": "add", "what": "class", "date": "2027-01-03", "at": ["09:30"]}, "I have a database lecture every Monday at 2": {"do": "add", "what": "database lecture", "days": [0], "at": ["14:00"]},
    "what classes do I have tomorrow": {"do": "list", "day": date(2027, 1, 3)}, "show my timetable": {"do": "list"}, "no class on Friday": {"do": "remove", "days": [4]}, "clear my timetable": {"do": "remove"}, "I have a class on Monday": {"do": "ask", "what": "class", "days": [0]},
    "open the class folder": None, "I have work to do": None, "my office is at the corner": None, "explain what a class is in Python": None, "play music": None, "create a class in java": None,
}.items():
    check(t, cls(t), want)
nine = [(datetime(2027, 1, 4, 9, 0), "networks class")]
check("1 AM with a class", d.night(datetime(2027, 1, 4, 1, 3), nine, []), "It's 1 AM, and you have a networks class at 9 AM. That's 8 hours from now. Get some sleep.")
check("1 AM without", d.night(datetime(2027, 1, 4, 1, 3), [], []), None)
check("2:30 without", d.night(datetime(2027, 1, 4, 2, 30), [], []), "It's 2:30 AM. Time to get some sleep.")
check("not twice in a row", d.night(datetime(2027, 1, 4, 2, 0), nine, [datetime(2027, 1, 4, 1, 3).timestamp()]), None)
check("once more later", bool(d.night(datetime(2027, 1, 4, 2, 45), nine, [datetime(2027, 1, 4, 1, 3).timestamp()])))
check("not a third time", d.night(datetime(2027, 1, 4, 4, 45), nine, [datetime(2027, 1, 4, 1, 3).timestamp(), datetime(2027, 1, 4, 2, 45).timestamp()]), None)
check("by day nothing", d.night(datetime(2027, 1, 4, 14, 0), nine, []), None)
for t, want in {"remind me on Friday at 5 to call Ali": ("01-08 17:00", "call ali"), "remind me tomorrow to buy milk": ("01-03 09:00", "buy milk"), "remind me to call Ali on Monday at 10 am": ("01-04 10:00", "call ali"), "remind me in ten minutes to call Ali": None, "remind me at 5 to call Ali": None,
                "set a timer for ten minutes": None}.items():
    x = reminders.on_day(commands.normalize(t), NOW)
    check(t, x and (x[0].strftime("%m-%d %H:%M"), x[1]), want)

# ---------------------------------------------------------------- learning
L = learn.Learned({})
check("sounds alike, made no sense: learned", L.corrected("Gmail activity", "show my activity", False))
check("used", L.meant("Gmail activity."), "show my activity")
check("nothing else is changed", [L.meant(x) for x in ("Gmail", "open Gmail", "show my activity", "activity")], [None] * 4)
check("a change of mind isn't learned", L.corrected("open Spotify", "open Discord", True), False)
check("said twice: learned", L.corrected("open Spotify", "open Discord", True))
for a, b in (("volume up", "volume down"), ("open tab 2", "open tab 3"), ("message Ali hello", "message Alia hello"), ("close this", "close that one"), ("type hello world", "type yellow world"), ("turn wifi on", "turn wifi off"), ("remind me on Monday", "remind me on Sunday")):
    L.corrected(a, b, False)
    check(f"never learned: {a} / {b}", L.corrected(a, b, False), False)

# ---------------------------------------------------------------- where you left off
win = lambda exe, app, title: {"hwnd": 1, "exe": exe, "app": app, "title": title, "active": False}
seen = leftoff.items([win("code", "VS Code", "buddy.py - voice-assistant - Visual Studio Code"), win("winword", "Word", "Lab 9.docx - Word"), win("explorer", "File Explorer", "Downloads - File Explorer"), win("discord", "Discord", "#general | Discord"), win("chrome", "Chrome", "x - Google Chrome"),
                      win("winword", "Word", "Document1 - Word"), win("keepass", "KeePass", "Passwords - KeePass"), win("systemsettings", "Settings", "Settings")], [{"name": "Lab 9 help", "app": "Chrome"}, {"name": "New Tab", "app": "Chrome"}], where=lambda h: "C:/x.exe")
check("what is noted", sorted(seen), ["app:discord", "app:winword", "file:lab 9.docx", "folder:downloads", "project:voice-assistant", "tab:lab 9 help"])
tmp = Path(tempfile.mkdtemp(prefix="buddytest"))
off = leftoff.LeftOff(tmp / "leftoff.json")
base = time.time()
old = {**seen, "app:spotify": {"kind": "app", "name": "Spotify", "exe": ""}}
off.note(old, base - 86400 - 7200)
for n in range(10):
    off.note(seen, base - 86400 - 5400 + n * 600)           # Spotify was closed long before the end
off.note({"app:discord": seen["app:discord"]}, base)
got, at = off.find({"app:discord": seen["app:discord"]})
check("brings back what was open at the end, not what is open now", sorted(x["name"] for x in got), ["Downloads", "Lab 9 help", "Lab 9.docx", "Word", "voice-assistant"])
check("only the lab", sorted(x["name"] for x in off.find({}, None, "lab")[0]), ["Lab 9 help", "Lab 9.docx"])
check("nothing of that name", off.find({}, None, "biology"), None)
check("kept on disk", leftoff.LeftOff(tmp / "leftoff.json").sittings, off.sittings)
check("just started: the last sitting is the one", len(leftoff.LeftOff(tmp / "leftoff.json").find({}, boot=base + 5)[0]), 1)
db = sqlite3.connect(tmp / "History")
db.execute("CREATE TABLE urls (url TEXT, title TEXT, last_visit_time INTEGER)")
stamp = lambda ago: int((time.time() - ago + 11644473600) * 1e6)
db.executemany("INSERT INTO urls VALUES (?,?,?)", [("https://a.example/new", "Lab 9 help", stamp(50)), ("https://a.example/old", "Lab 9 help", stamp(5000)), ("https://mail.example", "Inbox (4)", stamp(9)), ("file:///c:/x", "Local", stamp(9)), ("https://b.example", "Ancient", stamp(9e6))])
db.commit()
db.close()
check("addresses from the history, the newest", leftoff.addresses(["Lab 9 help", "Inbox (1)", "Local", "Ancient", "Nowhere", "my-site.com"], [tmp / "History"]), {"Lab 9 help": "https://a.example/new", "Inbox (1)": "https://mail.example", "my-site.com": "https://my-site.com"})
for t, want in {"continue where I left off": ("", None), "take me back to where I was": ("", None), "open my lab work from yesterday": ("lab", 1), "bring back the tabs from last night": ("", 1), "restore my last session": ("", None), "let's continue where we left off": ("", None),
                "what was I working on yesterday": None, "open chrome": None, "where was i": None, "open the pdf I downloaded yesterday": None, "continue the video": None, "continue": None, "open my whatsapp chat from yesterday": None}.items():
    x = leftoff.asked(commands.normalize(t))
    check(t, x and (x["words"], x["day"]), want)


# ---------------------------------------------------------------- the conversation
def fresh():
    b = object.__new__(buddy.Buddy)
    b.told, b.cfg, b.mem, b.turn, b.state, b.cap = [], {}, {}, 1, "idle", None
    b.local, b.undos, b.to_say = threading.local(), [], []
    b.pending = b.expect = b.options = None
    b.tabs = types.SimpleNamespace(list=lambda: [{"name": "Lab 9 help", "app": "Chrome"}])
    b.ui = types.SimpleNamespace(sheet=None)
    b.ui.set = lambda **k: b.ui.__dict__.update(sheet=k["sheet"]) if "sheet" in k else None
    b.remember, b.keep_mine, b.background = (lambda **k: b.mem.update(k)), (lambda: None), (lambda words, work: work())
    b.reply = lambda text, *a, **k: b.told.append(text)
    b.mine = {}
    b.start_more()
    b.left_off = leftoff.LeftOff(tmp / f"{time.time_ns()}.json")
    return b


def say(b, text):
    """As task() does it."""
    text = b.put_right(text, lambda rest: re.match(buddy.REQUEST, commands.normalize(rest)) is not None)
    if b.expect:
        fn, b.expect = b.expect[0], None
        fn(text)
        return True
    return b.more_request(text, commands.normalize(text))


b = fresh()
say(b, "My lab is due on Friday at 5")
check("noted", b.told[-1].startswith("Noted: lab, ") and b.told[-1].endswith("on the day."))
say(b, "my lab is due on Monday")
check("said again: moved, not doubled", (len(b.mine["deadlines"]), datetime.fromisoformat(b.mine["deadlines"][0]["due"]).weekday()), (1, 0))
say(b, "my thesis is due")
say(b, "on Friday at five")
check("asks for the day", (b.told[-2], [x["what"] for x in b.mine["deadlines"]].count("thesis")), ("When is it due?", 1))
say(b, "what's due")
check("list", (b.told[-1].startswith("2 deadlines: "), len(b.ui.sheet["rows"])), (True, 2))
b.ui.sheet["rows"][0][1]()
check("click: done", (len(b.mine["deadlines"]), b.told[-1].startswith("Well done. ")), (1, True))
b.undos.pop()()
check("undo", len(b.mine["deadlines"]), 2)
say(b, "I submitted the lab")
check("done", [x["what"] for x in b.mine["deadlines"]], ["thesis"])
say(b, "I have a class on Monday")
say(b, "at nine")
check("asks for the time", (b.told[-2], b.mine["classes"]), ("At what time?", [{"what": "class", "at": "09:00", "days": [0]}]))
say(b, "I have a networks class on Monday and Tuesday at 9")
check("same time: the newer one", sorted((x["what"], tuple(x["days"])) for x in b.mine["classes"]), [("networks class", (0, 1))])
say(b, "no class on Tuesday")
check("removed", b.mine["classes"], [{"what": "networks class", "at": "09:00", "days": [0]}])
more.idle_seconds, more.brief = (lambda: 5), types.SimpleNamespace(calendar_today=lambda: None)
check("class soon, once", ([x[0] for x in b.speak_up(datetime(2027, 1, 4, 8, 50))], b.speak_up(datetime(2027, 1, 4, 8, 51))), (["Your networks class starts in 10 minutes."], []))
check("night", [x[0][:40] for x in b.speak_up(datetime(2027, 1, 11, 1, 0))], ["It's 1 AM, and you have a networks class"])
say(b, "stop telling me to sleep")
check("switched off", (b.mem["care"], b.speak_up(datetime(2027, 1, 18, 2, 30))), (False, []))
w = proactive.Watcher(b, {"break_after_minutes": 0}, lambda: None)
w.working_since = 0
w._breaks()
check("and no breaks", list(w.queue), [])
b.mine["deadlines"] = [d.new("lab", datetime(2027, 1, 5, 17, 0), True, NOW)]
check("in the morning briefing", b.day_ahead(datetime(2027, 1, 4, 7, 30)), "Classes: networks class at 9 AM. Coming up: lab tomorrow at 5 PM.")

b = fresh()
check("misheard", say(b, "Jim mail activity"), False)
say(b, "No, I meant show my activity")
check("learned, and says so", (list(b.mine["learned"]["known"].items()), b.to_say), ([("jim mail activity", "show my activity")], [("Got it. I'll know that next time.", "happy")]))
check("next time", b.put_right("Jim mail activity.", None), "show my activity")
say(b, "show what I taught you")
check("shown", b.ui.sheet["rows"][0][0], "\u201cjim mail activity\u201d is \u201cshow my activity\u201d")
say(b, "forget that")
check("forgotten", b.mine["learned"]["known"], {})
say(b, "hello there friend")
say(b, "I mean it is nice")
check("only talking: nothing learned", b.mine["learned"]["once"], {})

b = fresh()
opened = []
b._open_one = lambda x: opened.append(x["name"]) or x["name"] != "Discord"
more.webbrowser = types.SimpleNamespace(open=lambda url: opened.append(url) or True)
more.windows = types.SimpleNamespace(open_windows=lambda: [win("winword", "Word", "Lab 9.docx - Word")])
real = leftoff.addresses
leftoff.addresses = lambda names: real(names, [tmp / "History"])
more.started = lambda: 0.0
more.time = types.SimpleNamespace(time=time.time, sleep=lambda s: None)
say(b, "continue where I left off")
check("nothing known yet", b.told[-1].startswith("I don't know what you had open then."))
b.tabs.list = lambda: []
b.left_off.note(seen, time.time() - 86400)
b.left_off.note({"file:lab 9.docx": seen["file:lab 9.docx"]}, time.time())
say(b, "continue where I left off")
check("brought back", sorted(opened), ["Discord", "Downloads", "Word", "https://a.example/new", "voice-assistant"])
check("says what", re.sub(r"Back to .+?:", "Back to then:", b.told[-1]), "Back to then: Word, the folder Downloads, VS Code with voice-assistant and 1 tab. 1 thing I couldn't open again.")
check("only some of it", (say(b, "open my biology work from yesterday")), False)
say(b, "stop remembering what I have open")
check("forgets it all", (b.left_off.path.exists(), b.mem["note_open"]), (False, False))
# ---------------------------------------------------------------- through the whole of task(): does nothing else take the sentence first?
def whole(text, **given):
    b = fresh()
    b.cfg = {**CFG, "wake_words": ["buddy"]}
    b.wake_words, b.following, b.flip, b.talked, b.last_said, b.said, b.old_sheet, b.awaiting_folder, b.recall, b.in_routine = ["buddy"], False, None, None, None, None, None, None, None, False
    b.desk = types.SimpleNamespace(mic_taken=lambda: False, state={"net": 4, "online": True}, playing=lambda: [])
    b.aware = types.SimpleNamespace(sessions=[], names=[])
    b.start_net()
    b.wifi = None
    b.mine.update(routines={}, look={})
    b.mine["deadlines"] = [d.new("lab 9 report", datetime.now() + timedelta(days=5), False, datetime.now())]
    b.mine["classes"] = [{"what": "class", "at": "09:00", "days": [0]}]
    b.took = None
    b.meter, b.visits = buddy.netspeed.Meter(tmp / "net.json", lambda: None, lambda *_: None), buddy.visits.Visits(Path(tempfile.gettempdir()) / "buddytest_visits", lambda *_: None)
    b.speed_test = b._learn_face = b.background = lambda *a: None
    for name in ("find_place", "tab_request", "face_asked", "phone_asked", "whatsapp_news", "remembering", "whats_up", "claude_status", "extra", "plan_and_do", "rules", "leave_you_alone", "undo", "dismiss", "tell_session", "do_steps"):
        real_one = getattr(buddy.Buddy, name)

        def spy(*a, name=name, real_one=real_one):
            if name in ("find_place", "tab_request", "face_asked", "phone_asked"):
                try:
                    got = real_one(b, *a)
                except Exception:
                    got = True
                if got:
                    b.took = b.took or name
                return got
            b.took = b.took or name
            return True
        setattr(b, name, spy)
    b.clips, b._paste = __import__("clips").Clips(), lambda x: None      # an empty list, and never a key pressed
    b.same_tab = lambda text, t: text
    b.on_phone = lambda: False
    b.ask_ai = b.planning = lambda *a: True
    b.print_, b.known = types.SimpleNamespace(ready=lambda: True), types.SimpleNamespace(read=[])
    for name in ("_left_request", "_class_request", "_due_request", "voice_request", "speed_request", "visits_request", "clock_request", "clip_request"):
        def mine(*a, name=name):
            got = getattr(buddy.Buddy, name)(b, *a)
            if got:
                b.took = b.took or name
            return got
        setattr(b, name, mine)
    b.left_off.note(seen, time.time() - 86400)
    b.left_off.note(seen, time.time())
    b.task(text)
    return b.took


import json
CFG = json.loads(Path(__file__).with_name("config.json").read_text(encoding="utf-8"))
for t, want in {
    "Buddy, learn my voice.": "voice_request", "Only listen to me": "voice_request", "Buddy, listen to everyone": "voice_request", "do you know my voice": "voice_request", "Forget my voice": "voice_request", "change your voice": "other",
    "Buddy, continue where I left off.": "_left_request", "Hey Buddy, open my lab work from yesterday": "_left_request", "Buddy, open where I left off yesterday": "_left_request",
    "Buddy, my lab is due on Friday at 5": "_due_request", "My lab nine report is due on Monday.": "_due_request", "What's due?": "_due_request", "Buddy, what is due this week?": "_due_request", "I submitted the lab nine report": "_due_request", "I have a quiz on Tuesday at 10 a.m.": "_due_request",
    "I have to submit my assignment by Wednesday": "_due_request", "when is my lab report due": "_due_request", "show my deadlines": "_due_request", "Buddy, I have a class on Monday at 9": "_class_request", "I have classes from Monday to Friday at 8:30": "_class_request", "Show my timetable": "_class_request",
    "what classes do I have tomorrow": "_class_request", "no class on Monday": "_class_request", "Buddy, open Chrome and search for lab reports": "other", "Open my lab folder": "other", "What time is it?": "other", "Remind me in ten minutes to submit the form": "other", "tell me a joke": "other", "Show my activity": "other",
    "what was I working on yesterday": "other", "close the YouTube tab": "other",
    "Buddy, how fast is my internet?": "speed_request", "Test my internet speed.": "speed_request", "Network speed": "speed_request", "Buddy, how much data did I use today?": "speed_request", "Is my internet working?": "other",
    "Buddy, remember my face.": "visits_request", "Forget my face": "visits_request", "Who used my laptop today?": "visits_request", "remember my exam is on Monday": "other", "follow my face": "other",
    "Buddy, show my clipboard": "clip_request", "Paste the second one.": "clip_request", "Find the link I copied from Chrome": "clip_request", "What did I copy?": "other",
    "Buddy, what time is it in London?": "clock_request", "When it's 5 PM in New York, what time is it here?": "clock_request", "Show my clocks": "clock_request", "Add Tokyo to my clocks.": "clock_request", "When is the next prayer?": "other", "set an alarm for 5 am": "other",
}.items():
    got = whole(t)
    check(f"task: {t}", got if got in ("_left_request", "_class_request", "_due_request", "voice_request", "speed_request", "visits_request", "clock_request", "clip_request") else "other", want)
# ---------------------------------------------------------------- his parts are put together from several files: no name may be used twice
parts, twice = [c for c in buddy.Buddy.__mro__ if c not in (object, buddy.Buddy)], []
for n, c in enumerate(parts):
    for name in vars(c):
        if not name.startswith("__") and callable(vars(c)[name]) and any(name in vars(o) for o in parts[n + 1:]):
            twice.append(name)
check("no feature hides another", twice, [])
for p in tmp.iterdir():
    p.unlink()
tmp.rmdir()
print(f"{total - bad}/{total} passed")
os._exit(1 if bad else 0)
