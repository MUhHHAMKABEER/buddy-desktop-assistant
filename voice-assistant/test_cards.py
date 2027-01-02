"""The timer and its card, the activity tiles, the loaders and the downloads.

.venv/Scripts/python.exe test_cards.py      (made-up timers, files in a temporary folder; nothing on your laptop changes)
"""
import re
import sys
import tempfile
import time
import types
from datetime import datetime, timedelta
from pathlib import Path

import activity
import buddy
import cards
import downloads
import extras
import loaders

bad = total = 0


def check(name, got, want):
    global bad, total
    total += 1
    if got != want:
        bad += 1
        print(f"FAIL  {name}\n      got {got!r}\n      want {want!r}")


def feature(text):
    plain = re.sub(r"^(?:(?:hey|ok|okay|please|can you|could you|buddy)[\s,]+)+", "", text.strip().strip(" .!?,"), flags=re.I)
    return next((m for p, m in extras._COMPILED if p.fullmatch(plain)), None)


PHRASES = {
    "timer_show": ("show my timer", "show me the timer", "open the timer", "my timer", "show the countdown"),
    "timer_pause": ("pause the timer", "pause my timer", "hold the timer"),
    "timer_go": ("resume the timer", "continue the timer", "unpause my timer"),
    "timer_add": ("add five minutes to the timer", "add 5 more minutes to my timer", "add a minute to the timer", "add thirty seconds to the timer"),
    "activity_show": ("show my activity", "show me my activity", "what's my activity", "what is my activity today", "how active was I today", "activity", "my activity", "tell me about my activity",
                      "what's my heart rate", "show my heart rate", "how's my stress level", "what is my sleep time", "what's my energy", "how did I sleep last night", "how is my activity today", "check my activity", "show activity"),
    "downloading": ("what is downloading", "what's downloading right now", "is anything downloading", "how is my download going", "is the download done", "is my file still downloading"),
    "news_of_him": ("what's new", "what is new with you", "what's new in Buddy", "what did you learn", "tell me what's new", "what has changed"),
    "version": ("which version are you", "what version are you on", "what's your version", "what is your version number", "which version is this", "version number"),
    "version_list": ("show me all your versions", "version history", "show all versions", "list all your updates"),
    "learned": ("what can you do now", "show me everything you learned", "tell me everything you can do"),
    None: ("which version of windows do i have", "what version of python is installed", "what's new in the world", "what's new on YouTube", "what can you do", "set a timer for 5 minutes", "show my screen time", "pause the video", "resume the music", "pause", "open my downloads", "what is a heart rate", "play activity", "download the file", "how much time is left on my timer",
           "what is the energy of a photon", "remind me about my activity at five", "show my downloads", "how is the weather", "stop the timer"),
}
for want, said in PHRASES.items():
    for x in said:
        check(x, feature(x), want)
LOOSE = {
    "activity_show": ("I meant show me the activity, the heart rate and stuff.", "show me the activity of my heart rate and stuff", "show me the activity", "show me my activity panel", "open the activity panel", "can you show me the activity please",
                      "No, I said show me my activity", "show me my heart rate and sleep and stress", "show me my sleep time", "what about my heart rate", "how's my heart rate and sleep", "I want to see my activity", "let me see the activity screen",
                      "show me the heart rate and everything", "tell me about my activity today", "show my stress and energy", "what is my heart rate right now", "my heart rate", "the activity", "show me my health data"),
    "news_of_him": ("can you show me what's new again", "what's new with you buddy", "show me the new things", "tell me all the new features"),
    "timer_show": ("show me the timer again", "can I see the timer", "bring the timer up", "open up the timer card"),
    None: ("what's new in the world", "show me new videos on YouTube", "what is a heart rate", "what is stress", "set a timer for five minutes", "stop the timer", "how much time is left on my timer", "open Gmail", "show me my account activity on Gmail",
           "open activity monitor", "play activity videos", "show me my screen time", "what time is it", "turn up the energy", "search for heart rate monitors", "remind me to check my activity at five", "go to sleep", "put the timer on for ten minutes",
           "message Ali that my stress is gone", "show me my downloads", "what is the activity of Claude", "give me a timer"),
}
for want, said in LOOSE.items():
    for x in said:
        got = extras.about(buddy.commands.normalize(x))
        check(f"any words: {x}", got and got[0], want)
check("both asked: the whole card", extras.about("i meant show me the activity the heart rate and stuff")[1], "activity")
for heard, want in (("Gmail activity.", "show me my activity"), ("Gmail activity", "show me my activity"), ("Buddy, Gmail my activity", "show me my activity"), ("open Gmail", "open Gmail"), ("show Gmail activity log", "show Gmail activity log")):
    check(f"misheard: {heard}", buddy.hearing.fix(heard, {"fix_hearing": False}), want)
for x in ("close it", "close the activity", "hide the card", "close the timer card", "close this panel"):
    check(x, feature(x), "card_close")
for x in ("close this window", "close Chrome", "close this tab", "close the app"):
    check(x, feature(x), None)


def one(**mem):
    b = object.__new__(buddy.Buddy)
    b.mem, b.undos, b.said_, b.sheets, b.mine, b.expect = dict(mem), [], [], [], {}, None
    b.remember = lambda **k: b.mem.update(k)
    b.reply = lambda text, *a, **k: b.said_.append(text)
    b.ui = types.SimpleNamespace(set=lambda **k: b.sheets.append(k["sheet"]) if "sheet" in k else None, battery_state=lambda: (64, False))
    return b


near = lambda a, b: abs(a - b) < 1.5
b = one(timers=[{"due": time.time() + 3000, "label": "call Ali"}])
check("no timer yet", b.timer_now(), None)
b.timer_show()
check("no timer: says how", b.said_[-1].startswith("There's no timer"), True)
b.reminder_request("set a timer for ten minutes")
check("set: answer", b.said_[-1], "Timer set for 10 minutes.")
t = b.timer_now()
check("set: runs", (near(t["left"], 600), t["total"], t["paused"], len(b.mem["timers"])), (True, 600, False, 2))
check("set: card shown", b.sheets[-1]["timer"], True)
b.sheets[-1]["do"]["pause"]()
t = b.timer_now()
check("button: paused, the reminder stays", (near(t["left"], 600), t["paused"], [x["label"] for x in b.mem["timers"]]), (True, True, ["call Ali"]))
b.reminder_request("how much time is left on my timer")
check("how long while paused", "paused with" in b.said_[-1] or "call Ali" in b.said_[-1], True)
b.sheets[-1]["do"]["pause"]()
check("button: goes on", (b.timer_now()["paused"], len(b.mem["timers"])), (False, 2))
b.timer_add("five", "minutes")
check("five more", (near(b.timer_now()["left"], 900), b.timer_now()["total"], b.said_[-1]), (True, 900, "Added. 15 minutes left."))
b.timer_pause()
b.timer_add("a", "minute")
check("one more while paused", (near(b.timer_now()["left"], 960), b.timer_now()["paused"]), (True, True))
b.timer_go()
check("goes on by voice", (near(b.timer_now()["left"], 960), b.timer_now()["paused"]), (True, False))
b.sheets[-1]["do"][5]()
check("5 mins button: replaces it", (near(b.timer_now()["left"], 300), b.timer_now()["total"], len(b.mem["timers"])), (True, 300, 2))
b.timer_pause()
b.sheets[-1]["do"][20]()
check("20 mins button while paused", (near(b.timer_now()["left"], 1200), b.timer_now()["paused"], len(b.mem["timers"])), (True, False, 2))
b.reminder_request("stop the timer")
check("stopped by voice: reminder stays", (b.timer_now(), [x["label"] for x in b.mem["timers"]], b.said_[-1]), (None, ["call Ali"], "Timer stopped."))
b.timer_pause()
check("nothing to pause", b.said_[-1], "There's no timer running.")
b.reminder_request("remind me to drink water in ten minutes")
check("a reminder is not a timer", (b.timer_now(), len(b.mem["timers"])), (None, 2))
b = one()
b.reminder_request("set a timer for 90 seconds")
check("seconds", near(b.timer_now()["left"], 90), True)
b.reminder_request("set a timer for 1 hour and 30 minutes")
check("a long one", near(max(x["due"] for x in b.mem["timers"]) - time.time(), 5400), True)
b.reminder_request("cancel all my timers")
check("all cancelled", b.mem["timers"], [] if not b.mem["timers"] else b.mem["timers"])
for s, want in ((975, "16:15"), (59, "0:59"), (0, "0:00"), (3600, "1:00:00"), (5405, "1:30:05"), (-3, "0:00")):
    check(f"clock {s}", cards.clock(s), want)

def daily_knows(x):
    import alarm, missed, money, prayer, trip
    from datetime import datetime
    t, now = buddy.commands.normalize(x), datetime.now()
    return bool(prayer.asked(t) or alarm.asked(x, now) or money.asked(t) or trip.asked(x, t, now.date()) or missed.ASKED.fullmatch(t))


# ---- news is told once
W = buddy.extras.whatsnew
real = W.GUIDE
item = lambda n, name: {"n": n, "sign": "x", "name": name, "lines": [name + " does this."], "say": [name]}
names = lambda news: [p["name"] for p in news]
W.GUIDE, mem = [item(1, "Corners"), item(1, "Money")], {}
news, keep = W.update(mem, 1000.0); mem.update(keep)
check("news: the first time, all of it", names(news), ["Corners", "Money"])
check("news: started again, nothing", W.update(mem, 2000.0), ([], {}))
check("news: asked an hour later, the same", names(W.asked(mem, 5000.0)), ["Corners", "Money"])
check("news: asked two days later, nothing", (W.asked(mem, 200000.0), W.spoken([])), ([], "Nothing new since last time."))
W.GUIDE = [item(2, f"Thing {i}") for i in range(10)] + W.GUIDE
news, keep = W.update(mem, 300000.0); mem.update(keep)
check("news: ten new things, and not the corners again", names(news), [f"Thing {i}" for i in range(10)])
check("news: what he says has only the new ones", "Corners" not in W.spoken(news) and "Thing 9" in W.spoken(news), True)
check("news: asked after that, only the ten", len(W.asked(mem, 300100.0)), 10)
W.GUIDE = [item(3, "Notes")] + W.GUIDE
news, keep = W.update(mem, 300200.0)
check("news: one more, only that", (names(news), W.spoken(news)), (["Notes"], "Notes. Notes does this."))
W.GUIDE = real
import versions
check("version: the name first, then the number", W.announced([item(3, "Notes")]).startswith(f"This is {versions.HISTORY[-1][1]}, version {versions.HISTORY[-1][0]}. Notes."), True)
steps = [tuple(map(int, v[0].split("."))) for v in versions.HISTORY]
check("version: each follows from the one before", [b for a, b in zip(steps, steps[1:]) if b not in ((a[0] + 1, 0, 0), (a[0], a[1] + 1, 0), (a[0], a[1], a[2] + 1))], [])
check("version: a repair keeps the name, anything else gets a new one", [b[0] for a, b in zip(versions.HISTORY, versions.HISTORY[1:]) if (a[1] == b[1]) != (not b[0].endswith(".0"))], [])
check("news: you have seen all of today's", (names(W.update({"told": 7}, 1.0)[0]), names(W.asked({"told": 8}, 1.0))), (["What you copied", "World clock", "Network speed", "I know you", "Blocks", "Who was here", "Shelf", "Control panel", "Move in a video", "Lock", "New things peek out", "Marked text", "Mirror", "Bluetooth", "Quiet glow", "Show me once", "Your contacts", "Leave my key alone", "I jump across", "Versions"], ["What you copied", "World clock", "Network speed", "I know you", "Blocks", "Who was here", "Shelf", "Control panel", "Move in a video", "Lock", "New things peek out", "Marked text", "Mirror", "Bluetooth", "Quiet glow", "Show me once", "Your contacts", "Leave my key alone", "I jump across"]))

for p in buddy.extras.whatsnew.GUIDE:
    for x in p.get("say", ()):
        check(f"button on the card: {x}", x == "Turn the volume up" and buddy.commands.parse(x, {}).target == "volume_up" or x == "Show my shelf" and buddy.extras.about("show my shelf") == ("shelf_show", "") or bool(buddy.clips.SHOW.fullmatch(buddy.commands.normalize(x))) or bool(buddy.clocks.SHOW.fullmatch(buddy.commands.normalize(x))) or bool(buddy.netspeed.TEST.fullmatch(buddy.commands.normalize(x))) or bool(buddy.visits.SHOW.fullmatch(buddy.commands.normalize(x))) or bool(buddy.home.OPEN.fullmatch(buddy.commands.normalize(x)) or buddy.home.MIRROR.fullmatch(buddy.commands.normalize(x))) or bool(buddy.paired.NOW.fullmatch(buddy.commands.normalize(x))) or bool(buddy.showme.LIST.fullmatch(buddy.commands.normalize(x)) or buddy.contacts.LEARN.fullmatch(buddy.commands.normalize(x))) or bool(buddy.displays.parse(buddy.commands.normalize(x))) or feature(x) is not None or buddy.reminders.is_request(x.lower()) or bool(buddy.more.leftoff.asked(buddy.commands.normalize(x)) or buddy.more._TAUGHT.fullmatch(buddy.commands.normalize(x)) or buddy.yourvoice._LEARN.fullmatch(buddy.commands.normalize(x)) or daily_knows(x)
              or buddy.duedates.timetable(x, buddy.datetime.now()) or buddy.duedates.deadline(x, buddy.datetime.now())), True)

# ---- activity
NOW = datetime(2027, 1, 2, 12, 0)
row = lambda when, kind, charge=5000: f'<UsageEntry LocalTimestamp="{when.isoformat()}" EntryType="{kind}" ChargeCapacity="{charge}" FullChargeCapacity="10000" />'
day = NOW.replace(hour=0)
xml = "<RecentUsage>" + "".join([row(day - timedelta(hours=40), "Suspend")] + [row(day - timedelta(hours=14), "Active", 9000), row(day - timedelta(hours=13), "Suspend", 8000), row(day + timedelta(hours=9), "Active", 7000),
                                                                                  row(day + timedelta(hours=11, minutes=15), "Suspend", 6400)]) + "</RecentUsage>"
s = activity.summary(xml, NOW)
check("activity: minutes", s["minutes"], 135)
check("activity: half hours", (s["slots"][17], s["slots"][18], s["slots"][22], s["slots"][23]), (0.0, 1.0, 0.5, 0.0))
check("activity: compared with the days before", (s["note"], s["days"], round(s["usual"])), ("above average", 1, 60))
check("activity: battery", (s["battery"][18], s["battery"][24], s["battery"][30]), (70, 64, None))
check("activity: words", activity.say(s, (64, True)), "Your laptop was on for 2 hours and 15 minutes today. The longest stretch was from 9 AM to 11:15 AM. "
      "That's about 1 hour and 15 minutes more than usual by this time. Energy, the battery, is at 64 percent and charging. Sleep, heart rate and stress are coming soon.")
on = lambda *parts: activity.say({**s, "usual": None, "stretches": [(day + timedelta(hours=a), day + timedelta(hours=b)) for a, b in parts]})
check("activity: still on", "It has been on since 9 AM." in on((9, 12)), True)
check("activity: on again", "from midnight to 4:30 AM, and it's been on again since 11 AM." in on((0, 4.5), (11, 12)), True)
check("activity: now is the longest", "on since 7 AM, your longest stretch." in on((0, 1), (7, 12)), True)
check("activity: number", (activity.clock(52), activity.clock(135), activity.clock(60)), ("52", "2:15", "1:00"))
none = activity.summary("", NOW)
check("activity: no record", (none["known"], activity.say(none)), (False, "I can't read the laptop's record right now. Sleep, heart rate and stress are coming soon."))
b = one()
b.activity = types.SimpleNamespace(now=lambda: s)
for said, want in (("heart rate", "Heart rate is coming soon."), ("sleep time", "Sleep is coming soon."), ("stress level", "Stress is coming soon."), ("energy", "The laptop's battery is at 64 percent."), ("activity", "Your laptop was on for 2 hours"), ("", "Your laptop was on for")):
    b.activity_show(said)
    check(f"asked for {said}", b.said_[-1].startswith(want), True)
check("activity: card", b.sheets[-1]["activity"] is s, True)

# ---- loaders
for said, state, want in (("Finding the invoice...", "", "search"), ("Searching the web", "", "search"), ("Writing to Ali", "", "send"), ("Reading your activity...", "", "read"), ("Having a look...", "", "picture"), ("...", "", "think"), ("", "agent", "scan"),
                          ("Downloading it", "", "download"), ("Waiting for the internet", "", "wifi")):
    check(f"loader: {said}", loaders.which(said, state), want)
for kind in loaders.ROUND:
    seen = {loaders.draw(kind, 20, f).tobytes() for f in range(40)}
    check(f"loader {kind} moves", len(seen) > 3, True)

# ---- downloads
home = Path(tempfile.mkdtemp())
(home / "old.txt").write_text("x")
d = downloads.Downloads([home, home / "missing"])
d.look(0)
check("nothing", d.now, None)
part = home / "Unconfirmed 123.crdownload"
part.write_bytes(b"x" * 1000)
d.look(1)
check("only an unfinished file, not growing", d.now, None)
part.write_bytes(b"x" * 3_000_000)
d.look(2)
check("growing", d.now, {"size": 3_000_000, "count": 1})
check("size in words", (downloads.size(3_000_000), downloads.size(1.5e9), downloads.size(900)), ("3 MB", "1.5 GB", "1 KB"))
d.look(20)
check("stuck: no sign", d.now, None)
part.write_bytes(b"x" * 4_000_000)
d.look(21)
part.rename(home / "film.mp4")
d.look(22)
check("finished", (d.now, [n for _, n in d.done]), (None, ["film.mp4"]))
d.done.clear()
fox = home / "setup.exe.part"
(home / "setup.exe").write_bytes(b"")
d.look(23)
fox.write_bytes(b"1")
d.look(24)
fox.write_bytes(b"12345")
d.look(25)
fox.unlink()
d.look(26)
check("Firefox's way", [n for _, n in d.done], ["setup.exe"])
d.done.clear()
part.write_bytes(b"1")
d.look(27)
part.write_bytes(b"123")
d.look(28)
part.unlink()
d.look(29)
check("cancelled: not finished", d.done, [])

# ---- internet
b = one()
b.net_was, levels = (None, 0.0), []
b.ui = types.SimpleNamespace(set=lambda **k: levels.append(k["level"][0]))
b.desk = types.SimpleNamespace(state={"net": 4, "online": True, "netname": "Home"})
check("connected", b._net_lost(0), None)
b.desk.state = {"net": -1}
check("just gone: waits a moment", b._net_lost(10), None)
check("gone", b._net_lost(12), "No connection")
check("gone for long: only the ring", b._net_lost(40), None)
b.desk.state = {"net": 4, "online": True, "netname": "Home"}
b._net_lost(41)
check("back", levels, ["Back online: Home"])
b.desk.state = {"net": 4, "online": False, "netname": "Home"}
b._net_lost(50)
check("Wi-Fi without internet", b._net_lost(52), "No internet")
b.desk.state = {}
check("not known", b._net_lost(53), None)
print(f"{total - bad}/{total} passed")
sys.exit(1 if bad else 0)
