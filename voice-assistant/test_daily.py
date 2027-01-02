"""Prayer times, alarm, money, packing, who you are, and the weekly list.

.venv/Scripts/python.exe test_daily.py      (nothing of yours is read or changed, nothing rings)
"""
import os
import sys
import tempfile
import threading
import time
import types
from datetime import date, datetime, timedelta
from pathlib import Path

os.environ["BUDDY_TEST"] = "1"
import aboutme
import alarm
import buddy
import commands
import daily
import missed
import money
import prayer
import trip

bad = total = 0
NOW = datetime(2027, 1, 2, 17, 30)                         # a Saturday
tmp = Path(tempfile.mkdtemp(prefix="buddytest"))


def check(name, got, want=True):
    global bad, total
    total += 1
    if got != want:
        bad += 1
        print(f"FAIL  {name}\n      got {got!r}\n      want {want!r}")


n = commands.normalize
# ---------------------------------------------------------------- prayer: against published times (Karachi method, Hanafi)
for where, day, want in (("islamabad", date(2027, 1, 5), "05:44 12:13 15:35 17:13 18:42"),):
    got = prayer.times(day, prayer.CITIES[where])
    check(f"times {where}", max(abs((v - datetime.combine(day, datetime.strptime(w, "%H:%M").time())).total_seconds()) for v, w in zip(got.values(), want.split())) <= 60)
day = date(2027, 1, 5); e, five = prayer.extra(day, prayer.CITIES["islamabad"]), prayer.times(day, prayer.CITIES["islamabad"])
rise = five["Dhuhr"] - (five["Maghrib"] - five["Dhuhr"]); check("ishraq: 20 minutes after sunrise, which mirrors sunset around noon", abs((e["Ishraq"] - rise).total_seconds() - 1200) <= 120)
check("in order", five["Fajr"] < e["Ishraq"] < e["Chasht"] < five["Dhuhr"] and e["Awwabin"] == five["Maghrib"] and list(five) == list(prayer.NAMES))
for s, want in {"when is ishraq": "Ishraq", "what time is chasht": "Chasht", "when is duha": "Chasht", "awwabeen time": "Awwabin", "when is awwabin prayer": "Awwabin", "when is isha": "Isha"}.items(): check(s, prayer.asked(n(s)), ("show", want))
check("friday", prayer.called("Dhuhr", datetime(2027, 1, 8, 12, 15)), "Jummah")
check("after isha comes fajr", prayer.next_one(datetime(2027, 1, 2, 23, 0), prayer.CITIES["multan"])[0], "Fajr")
for s, want in {"prayer times": ("show", None), "what are the prayer times today": ("show", None), "When is Maghrib?": ("show", "Maghrib"), "what time is fajar": ("show", "Fajr"), "when is the next prayer": ("show", None),
                "namaz timings": ("show", None), "how long until asar": ("show", "Asr"), "show me the prayer times": ("show", None), "when is jumma": ("show", "Dhuhr"), "stop prayer reminders": ("off", None), "remind me to pray": ("on", None),
                "turn on azan": ("on", None), "play azan on youtube": None, "open maghrib notes": None, "what time is it": None, "when is my exam": None, "search for prayer times": None}.items():
    check(f"prayer: {s}", prayer.asked(n(s)), want)

# ---------------------------------------------------------------- alarm
D = lambda s: date.fromisoformat(s).isoformat()
for s, want in {"Wake me up at 5 a.m. every day": ("set", "05:00", 7), "set an alarm for 5:30": ("set", "05:30", "2027-01-03"), "wake me at 6 tomorrow": ("set", "06:00", "2027-01-03"), "set an alarm for 6:15 am on weekdays": ("set", "06:15", 5),
                "wake me in 20 minutes": ("set", "17:50", "2027-01-02"), "set an alarm for 7 pm": ("set", "19:00", "2027-01-02"), "set an alarm": ("ask",), "cancel my alarm": ("off",), "turn off the alarm": ("off",), "when is my alarm": ("show",),
                "show my alarms": ("show",), "do I have an alarm set": ("show",), "set an alarm for 10 minutes": None, "remind me at 5 to call Ali": None, "set a timer for 5 minutes": None, "what does alarm mean": ("show",)}.items():
    g = alarm.asked(s, NOW)
    if s != "what does alarm mean":
        check(f"alarm: {s}", g and ((g["do"], g["at"], g.get("date") or len(g["days"])) if g["do"] == "set" else (g["do"],)), want)
every = [{"at": "05:00", "days": list(range(7))}]
check("next ring", alarm.next_ring(every, NOW), datetime(2027, 1, 3, 5, 0))
check("rang", alarm.rang(every, datetime(2027, 1, 3, 4, 59, 59), datetime(2027, 1, 3, 5, 0, 1)), datetime(2027, 1, 3, 5, 0))
check("not yet", alarm.rang(every, datetime(2027, 1, 3, 4, 59), datetime(2027, 1, 3, 4, 59, 59)), None)
for s, want in {"five more minutes": True, "snooze": True, "let me sleep": True, "I'm awake": False, "stop": False}.items():
    check(f"snooze: {s}", bool(alarm.SNOOZE.fullmatch(n(s))), want)

# ---------------------------------------------------------------- money
for s, want in {"I spent 500 on food and 200 on petrol": [(500, "food", "Food"), (200, "petrol", "Transport")], "I spent Rs. 1,500 on my internet package": [(1500, "internet package", "Phone and internet")], "I bought a shirt for 1500": [(1500, "shirt", "Shopping")],
                "i spent five hundred on a burger and two hundred and fifty on the bus": [(500, "burger", "Food"), (250, "bus", "Transport")], "I paid 3 thousand 500 for fees": [(3500, "fees", "Study")], "spent 2k on shoes": [(2000, "shoes", "Shopping")],
                "I just spent 90 rupees on chai today": [(90, "chai", "Food")], "I spent two hours on this": None, "how much did I spend": None, "open chrome": None, "set volume to 40": None, "I have spent 3 days on it": None}.items():
    g = money.spent(s)
    check(f"money: {s}", g and [(x["amount"], x["what"], money.kind(x["what"])) for x in g], want)
for s, want in {"500 food, 200 petrol": [(500, "food"), (200, "petrol")], "food 500 and chai 60": [(500, "food"), (60, "chai")], "two thousand": [(2000, "something")], "about 300 on lunch": [(300, "lunch")], "nothing": None, "no": None}.items():
    g = money.spent(s, True)
    check(f"answer: {s}", g and [(x["amount"], x["what"]) for x in g], want)
for s, want in {"nothing": True, "I spent nothing today": True, "no": True, "I didn't buy anything": True, "not a single rupee": True, "open chrome": False, "what time is it": False}.items():
    check(f"nothing: {s}", bool(money.NOTHING.fullmatch(n(s))), want)
for s, want in {"show my spending": "show", "how much did I spend this week": "show", "how much money have I spent on food this month": "show", "what did I spend today": "show", "remove the last expense": "drop", "add an expense": "ask", "my budget is 5000 a week": "limit",
                "set my budget to 20 thousand a month": "limit", "stop asking about money": "ask_off", "ask me about money": "ask_on", "how much time did I spend on youtube": None, "show my activity": None, "how much battery is left": None}.items():
    g = money.asked(n(s))
    check(f"money ask: {s}", g and g["do"], want)
check("limit", (money.asked("my budget is 20 thousand a month")["n"], money.asked("my budget is 5000 a week")["per"]), (20000, "week"))

# ---------------------------------------------------------------- who you are
ME = {"name": "Sam Example", "birthday": "11-23", "study": "a bachelor's in biology", "university": "PLAN", "work": "were a Java developer for 2 years", "now": "learning design", "exams": ["2027-01-05", "2027-01-19"], "city": "Multan"}
for s, want in {"What's my name?": "Your name is Sam Example.", "who am I": "You're Sam Example.", "when is my birthday": "Your birthday is 23 November. That's in 325 days.", "what do I study": "You're studying a bachelor's in biology at PLAN.",
                "when are my exams": "From 5 January to 19 January. Your exams start in 3 days, on Tuesday.", "where do I live": "You're in Multan.", "what was I": "You were a Java developer for 2 years, and now you're learning design.", "what's your name": None, "when is his birthday": None, "what do I have open": None}.items():
    check(f"me: {s}", aboutme.answer(n(s), ME, NOW), want)
check("exam lines", [aboutme.exam_line(ME, date(2027, 1, d)) for d in (4, 5, 11, 19, 20)], ["Your exams start tomorrow.", "Your exams start today. Good luck.", "8 days of exams left.", "Today is the last day of your exams.", ""])
check("sent to the AI only when it is about you", (aboutme.for_ai(ME, "what is the capital of France", NOW.date()), "Sam" in aboutme.for_ai(ME, "give me career advice for my job", NOW.date()), "23" in aboutme.for_ai(ME, "what should I study", NOW.date()), "Java" in aboutme.for_ai(ME, "give me career advice for my job", NOW.date())), ("", False, False, True))

# ---------------------------------------------------------------- packing
for s, want in {"I'm going to Lahore tomorrow": ("new", "Lahore", "2027-01-03"), "I'm going to sleep": None, "I'm going to the gym": None, "packing list": ("show",), "I'm leaving": ("leave",), "I have a flight to Dubai on Monday": ("new", "Dubai", "2027-01-04"),
                "add sunscreen to my packing list": ("add",), "I packed the charger": ("done",), "cancel my trip": ("off",), "add milk to my list": None, "go to Lahore folder": None, "I am going to Karachi on Friday": ("new", "Karachi", "2027-01-08")}.items():
    g = trip.asked(s, n(s), NOW.date())
    check(f"trip: {s}", g and ((g["do"], g["to"], g["date"].isoformat()) if g["do"] == "new" else (g["do"],)), want)
check("cold and wet", [x in trip.pack({"low": 5, "high": 15, "rain": 60}) for x in ("Jacket or sweater", "Umbrella", "Water bottle and a cap")], [True, True, False])

# ---------------------------------------------------------------- what he couldn't do
m = missed.Missed(tmp / "missed.json", tmp / "missed.md")
T = NOW.timestamp()
check("noted", m.answered("open my profile on GitHub", "Sorry, I can't do that yet.", "sad", False, T), "missed")
check("again counts", (m.answered("Open my profile on github please", "I couldn't find github profile on this laptop.", "sad", False, T + 9), len(m.open()), m.open()[0]["times"]), ("missed", 1, 2))
for s, r, mood in (("message Ali that I'm late", "I couldn't find a WhatsApp chat called Ali.", "sad"), ("open chrome", "Chrome is up.", "happy"), ("my password is 1234", "Sorry, I can't do that yet.", "sad"), ("open github", "I can't reach the internet right now.", "sad"),
                   ("hm", "Sorry, I can't do that yet.", "sad"), ("open a new tab and", "Sorry, I can't do that yet.", "sad"), ("you are useless", "Aw. I'm sorry. I'll try to do better.", "sad")):
    check(f"not noted: {s}", m.answered(s, r, mood, False, T), None)
check("private is never noted", m.answered("read my last mail", "Sorry, I can't do that yet.", "sad", True, T), None)
m.answered("water my plants", "Sorry, I can't do that yet.", "sad", False, T)
m.answered("book me a hotel", "Sorry, I can't do that yet.", "sad", False, T)
check("works later: off the list", (m.answered("open my profile on github", "Here is your GitHub profile.", "happy", False, T + 50), len(m.open())), ("works", 2))
check("a week", (m.due(0, T + 6 * 86400), m.due(0, T + 7 * 86400 + 1), m.due(T + 5 * 86400, T + 8 * 86400)), (False, True, False))
check("checked with his new code", (m.check(T + 99, lambda s: [{"do": "buddy"}] if "plants" in s else [{"do": "cannot"}], 0), len(m.open())), (1, 1))
check("not checked while his code is the same", m.check(T - 99, lambda s: [{"do": "buddy"}], 0), 0)
check("written", (m.write(NOW), "book me a hotel" in (tmp / "missed.md").read_text(encoding="utf-8"), "plants" in (tmp / "missed.md").read_text(encoding="utf-8")), (1, True, False))
for s, want in {"what couldn't you do": True, "what couldn't you do this week": True, "what weren't you able to do": True, "show the missed list": True, "what can you do": False, "what did you do": False}.items():
    check(f"list: {s}", bool(missed.ASKED.fullmatch(n(s))), want)
for s, want in {"send the list to claude": True, "send the list to the opinion chat": True, "send it": False, "send a message to claude": False}.items():
    check(f"send: {s}", bool(missed.SEND.fullmatch(n(s))), want)


# ---------------------------------------------------------------- the whole of him, with stand-ins for the screen, the voice and Windows
class Ui:
    sheet = bubble = None
    def set(s, **k): s.__dict__.update(k)
    def battery_state(s): return s.power
    power = (80, True)


def him():
    b = object.__new__(buddy.Buddy)
    b.told, b.cfg, b.mem, b.turn, b.state, b.cap, b.hushed, b.focus = [], {}, {"call_me": "Sam"}, 1, "idle", None, False, None
    b.mine = {"facts": [], "me": dict(ME), "routines": {}}
    b.local, b.undos, b.ui, b.desk = threading.local(), [], Ui(), types.SimpleNamespace(state={"volume": 30, "muted": False}, asked=[], song=lambda: None, mic_taken=lambda: False)
    b.desk.ask = b.desk.asked.append
    b.pending = b.expect = b.options = b.said = None
    b.voice = types.SimpleNamespace(busy=lambda: False)
    b.remember, b.keep_mine, b.on_phone = (lambda **k: b.mem.update(k)), (lambda: None), (lambda: False)
    b.reply = lambda text, *a, **k: (b.note_missed(text, k.get("mood", "happy"), k.get("private", False)), b.told.append(text))
    b.announce = lambda text, mood, *a, **k: b.told.append(text)
    b.later = lambda text, mood="happy": b.told.append(text)
    b.background = lambda words, work: work()
    b.day_ahead = lambda now: ""
    b.start_daily()
    b.missed = missed.Missed(tmp / "m2.json", tmp / "m2.md")
    return b


daily.idle_seconds, daily.busy_screen, daily.log = (lambda: 1), (lambda: False), (lambda *a: None)
trip.weather = lambda *a: {"low": 6, "high": 17, "rain": 70}
played = []
alarm.sound(Path(daily.HERE) / 'sounds' / 'alarm.wav')
daily.winsound = types.SimpleNamespace(PlaySound=lambda *a: played.append(a[0]), SND_FILENAME=0, SND_ASYNC=0, SND_NODEFAULT=0)
daily.brief.compose = lambda *a, **k: "Good morning. It's Sunday."
daily.ctypes = types.SimpleNamespace(windll=types.SimpleNamespace(kernel32=types.SimpleNamespace(SetThreadExecutionState=lambda x: None)))
say = lambda b, s: b.daily_request(s, n(s))

b = him()
say(b, "I spent 500 on food and 200 on petrol")
check("noted", (b.told[-1], b.ui.sheet["money"]["today"], b.ui.sheet["money"]["kinds"]), ("Noted: 500 on food and 200 on petrol.", 700, [("Food", 500), ("Transport", 200)]))
say(b, "I spent 100 on chai")
check("adds up", b.told[-1], "Noted: 100 on chai. That's 800 today.")
say(b, "how much did I spend on food today")
check("one kind", b.told[-1], "You spent 600 rupees on food today.")
say(b, "my budget is 1000 a week")
say(b, "I spent 50 on a pen")
check("near the limit", b.told[-1].endswith("That's 850 today.") or "left this week" in b.told[-1])
say(b, "I spent 400 on books")
check("over the limit", b.told[-1].endswith("That's over your limit of 1,000 for this week."))
b.undos.pop()()
check("undo", money.total(b.mine["money"]), 850)
say(b, "remove the last expense")
check("the last one goes", (b.told[-1], money.total(b.mine["money"])), ("Removed: 50 on pen.", 800))

b = him()
late = datetime.combine(date.today(), datetime.min.time()) + timedelta(hours=21, minutes=31)
b._money_tick(late - timedelta(hours=1))
check("not before the evening", b.told, [])
b._money_tick(late)
check("asks in the evening", (b.told, bool(b.expect)), (["How much money did you spend today, and on what?"], True))
fn, b.expect = b.expect[0], None
fn("well 300 on lunch and 50 on the rickshaw")
check("your answer", (b.told[-1], money.total(b.mine["money"])), ("Noted: 300 on lunch and 50 on rickshaw.", 350))
b._money_tick(late)
check("asked once", len(b.told), 2)
b = him()
b._money_tick(late); b.expect[0]("nothing"); b.expect = None
check("nothing spent", (b.told[-1], b.mine["money"][0]["amount"]), ("Nothing spent. Noted.", 0))
b = him()
b._money_tick(late); b.expect[0]("hmm let me think"); 
check("didn't get it: asks again", b.told[-1], "I didn't get the amount. Say it like: 500 on food, 200 on petrol.")
b = him(); b.task = lambda s: b.told.append(f"task {s}")
b._money_tick(late); b.expect[0]("open chrome")
check("something else instead", b.told[-1], "task open chrome")
b = him(); b.mem["ask_money"] = False; b._money_tick(late)
check("switched off", b.told, [])

b = him()
here = prayer.CITIES["multan"]
at = prayer.times(NOW.date(), here)["Maghrib"]
b._prayer_tick(at - timedelta(minutes=8)); b._prayer_tick(at - timedelta(minutes=7)); b._prayer_tick(at + timedelta(seconds=20)); b._prayer_tick(at + timedelta(seconds=50))
check("prayer: before and at the time, once each", b.told, ["Maghrib is in 8 minutes.", "It's time for Maghrib."])
b = him(); b.desk.song = lambda: ("Song", "", True); b.desk.pause = lambda: b.desk.asked.append("pause")
b._prayer_tick(at + timedelta(seconds=20))
check("a video is paused", b.desk.asked, ["pause"])
b = him(); b.state = "reply"; b._prayer_tick(at + timedelta(seconds=20)); b.state = "idle"; b._prayer_tick(at + timedelta(seconds=90))
check("busy: a minute later", b.told, ["It's time for Maghrib."])
b = him(); x = prayer.extra(NOW.date(), here); b._prayer_tick(x["Chasht"] + timedelta(seconds=20)); b._prayer_tick(x["Chasht"] + timedelta(seconds=60)); b._prayer_tick(x["Awwabin"] + timedelta(minutes=16))
check("the optional ones: once each", b.told, ["Chasht can be prayed now, until before noon.", "Awwabin can be prayed now, until Isha."])
b = him(); say(b, "when is ishraq"); check("ishraq asked", ("Ishraq" in str(b.told), len(b.ui.sheet["prayers"]["extra"])), (True, 3))
b = him(); say(b, "stop prayer reminders"); b._prayer_tick(at + timedelta(seconds=20))
check("prayer switched off", b.told, ["Okay, no more prayer reminders. Ask me for the times whenever you like."])
b = him(); say(b, "prayer times")
check("prayer card", (len(b.ui.sheet["prayers"]["times"]), b.ui.sheet["prayers"]["city"]), (5, "Multan"))
say(b, "I'm in Lahore")
check("another city", (b.mine["me"]["city"], say(b, "I'm in trouble")), ("Lahore", False))

b = him()
say(b, "wake me at 5 every day")
check("alarm set", (b.told[-1], b.mine["alarms"]), ("Alarm set for 5 AM every day. Keep the charger in and the lid open, so I'm awake to ring.", every))
t0 = datetime(2027, 1, 3, 5, 0)
b._alarm_tick(t0 - timedelta(seconds=1), t0)
time.sleep(0.5)
check("rings", (bool(b.ringing), b.ui.sheet["title"], b.desk.asked, bool(played)), (True, "Wake up", ["vol 70"], True))
b.enrolling, b.by_hand, b.only_me = None, False, lambda: True
check("any voice may stop it", b.someone_else(None), False)
check("five more minutes", (b.ring_request("five more minutes"), b.ringing, b.told[-1], b.desk.asked[-1], 290 < b.snooze[0] - time.time() <= 300), (True, None, "Okay, five more minutes.", "vol 30", True))
b.snooze = (time.time() - 1, 1)
b._alarm_tick(t0, t0 + timedelta(minutes=5)); time.sleep(0.3)
check("rings again", bool(b.ringing))
check("I'm awake", (b.ring_request("i'm awake"), b.ringing, b.told[-1], b.ui.sheet), (True, None, "Good morning, Sam. It's Sunday.", None))
b._alarm_tick(t0 - timedelta(seconds=1), t0)
check("not twice for the same time", b.ringing, None)
b = him(); b.mine["alarms"] = [dict(every[0])]
b._alarm_tick(t0 - timedelta(seconds=1), t0 + timedelta(hours=3))
check("slept through", (b.ringing, b.told[-1]), (None, "I missed your 5 AM alarm: the laptop was asleep."))
b = him(); b.mine["alarms"] = [{"at": "05:00", "date": "2027-01-03"}]; b._alarm_tick(t0 - timedelta(seconds=1), t0); time.sleep(.3); b.ui.sheet = None; time.sleep(6.2)
check("closing the card is an answer; a single alarm is gone", (b.ringing, b.mine["alarms"], b.told[-1]), (None, [], "Good morning, Sam. It's Sunday."))
b = him(); b.mine["alarms"] = [dict(every[0])]; b.ui.power = (60, False); b._alarm_tick(datetime(2027, 1, 2, 22, 0), datetime(2027, 1, 2, 22, 0, 1)); b._alarm_tick(datetime(2027, 1, 2, 22, 0), datetime(2027, 1, 2, 22, 0, 1))
check("not plugged in: says so once", b.told, ["Your alarm is at 5 AM. Plug in the charger and leave the lid open, or I'll be asleep too."])

b = him()
say(b, "I'm going to Lahore tomorrow")
check("packing", (b.told[-1], "Umbrella" in [x["text"] for x in b.mine["trip"]["items"]], b.ui.sheet["title"]), ("Lahore tomorrow. 6 to 17 degrees, 70 percent chance of rain. Here's what to pack. Click what's in the bag.", True, "Packing for Lahore"))
b.ui.sheet["rows"][0][1]()
check("click ticks it", (b.mine["trip"]["items"][0]["done"], b.ui.sheet["rows"][0][2]), (True, True))
say(b, "I packed everything")
check("all packed", b.told[-1], "Everything is packed.")
b._trip_tick(datetime.combine(date.today(), datetime.min.time()) + timedelta(hours=20))
check("the evening before", b.told[-1], "You leave for Lahore tomorrow. Everything is packed. And charge your phone and laptop tonight.")
check("no trip: not about this", him().daily_request("I'm back", "i'm back"), False)
say(b, "what do you know about me")
check("about you", (b.ui.sheet["rows"][0][0], b.told[-1]), ("You're Sam Example", "You're Sam Example, and I know 6 things about you."))

b = him(); b.asked_now = (time.time(), "water my plants"); b.reply("Sorry, I can't do that yet.", mood="sad")
check("every answer is looked at", [x["said"] for x in b.missed.open()], ["water my plants"])
b.reply("Reminder: call Ali.")
check("later words of his own don't count", len(b.missed.open()), 1)
sent = []
b.make_agent = lambda: None
b.agent = types.SimpleNamespace(stop=threading.Event(), write_to_session=lambda name, words: sent.append((name, words)), send_to_session=lambda name: True)
b.report_session = lambda: "opinion"
b.missed.items[0]["at"] -= 8 * 86400
daily.planner = types.SimpleNamespace(plan=lambda *a: [{"do": "cannot"}])
b.know = types.SimpleNamespace(facts=lambda s: "")
daily.missed.Missed.check.__defaults__ = (0,)
b._missed_tick(datetime.combine(date.today(), datetime.min.time()) + timedelta(hours=12)); time.sleep(.5)
check("after a week he asks", b.told[-1], "There is 1 thing I couldn't do this week. Shall I send the list to the opinion chat?")
b.pending[0](); time.sleep(.3)
check("yes: sent there", (sent, b.told[-1], bool(b.mem.get("missed_sent"))), ([("opinion", "Weekly list from Buddy: 1 thing I couldn't do is in voice-assistant/missed.md. Please check each one and fix what you can.")], "Sent.", True))

# ---------------------------------------------------------------- nothing that worked before is taken away
b = him()
for s in ("open chrome", "what time is it", "set a timer for 5 minutes", "remind me at 5 to call Ali", "add milk to my list", "show my activity", "what's due", "my lab is due on Friday", "I have a class on Monday at nine", "continue where I left off", "play some music",
          "what is open", "how are you", "what's your name", "who are you", "close tab 2", "volume 40", "go to sleep", "stop", "remember that my sister likes tea", "what can you do", "search for prayer", "message Ali I spent 500 on food", "show my list", "I finished the lab",
          "how much claude usage is left", "what did I ask you yesterday", "open the folder called money", "I'm tired", "I'm hungry", "send it", "turn off the wifi", "who made you", "what's new", "good morning"):
    if say(b, s):
        check(f"left alone: {s}", b.told[-1], None)
    total += 1
for p in tmp.iterdir():
    p.unlink()
tmp.rmdir()
print(f"{total - bad}/{total} passed")
os._exit(1 if bad else 0)
