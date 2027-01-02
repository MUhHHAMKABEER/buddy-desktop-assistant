"""World clock: the sums, summer time, what you can say, the card. At fixed moments; nothing of yours is changed."""
import sys, time, types
from datetime import datetime, timedelta
import cards, clocks as k, commands, home
ok = bad = 0
def check(what, got, want=True):
    global ok, bad
    if got == want: ok += 1
    else: bad += 1; print("FAIL ", what, "\n      got", got, "\n      want", want)
utc = lambda *a: datetime(*a, tzinfo=k.timezone.utc).timestamp(); hours = lambda c, at: k.offset(k.zone(c), at).total_seconds() / 3600
WINTER, SUMMER = utc(2027, 1, 2, 15, 30), utc(2027, 7, 2, 15, 30)
# ---- places
check("every zone in the list exists", [z for z in [*k.CITIES, *k.ZONES.values()] if z not in k.zones()], []); check("every land's city is known", [c for v in k.LANDS.values() for c in ([v] if isinstance(v, str) else v) if c not in k._places()], [])
check("all of them have a time", all(-12 <= hours(c, WINTER) <= 14 for c in k._places()))
for c, w, s in (("rawalpindi", 5, 5), ("london", 0, 1), ("new york", -5, -4), ("dubai", 4, 4), ("los angeles", -8, -7), ("delhi", 5.5, 5.5), ("kathmandu", 5.75, 5.75), ("sydney", 11, 10), ("tokyo", 9, 9), ("doha", 3, 3), ("riyadh", 3, 3), ("phoenix", -7, -7), ("moscow", 3, 3), ("istanbul", 3, 3), ("sao paulo", -3, -3), ("gmt", 0, 0)):
    check(f"{c}: winter and summer", (hours(c, WINTER), hours(c, SUMMER)), (w, s))
check("summer time begins in London at 1:00 UTC", (hours("london", utc(2027, 3, 28, 0, 59)), hours("london", utc(2027, 3, 28, 1, 1))), (0, 1))
for said, want in {"London": ["london"], "the UK": ["london"], "Saudi Arabia": ["riyadh"], "America": ["new york", "los angeles"], "São Paulo": ["sao paulo"], "Londen": ["london"], "Islambad": ["islamabad"], "new york right now": ["new york"], "Makkah": ["makkah"], "Narnia": [], "the kitchen": [], "": []}.items(): check(f"place: {said}", k.place(said), want)
check("back and forth", all(k.there(c, k.moment(c, datetime(2027, m, 5, 17, 30))) == datetime(2027, m, 5, 17, 30) for c in ("london", "new york", "kathmandu", "sydney") for m in (1, 4, 7, 11)))
# ---- what you can say, on 2 January, 8:30 PM in Pakistan
class B(k.Clocks):
    def __init__(s, clocks=None): s.mem = {} if clocks is None else {"clocks": clocks}; s.shown, s.out, s.pending, s.expect = [], [], None, None; s.ui = types.SimpleNamespace(set=lambda **q: s.shown.append(q)); s.started = []
    def remember(s, **q): s.mem.update(q)
    def reply(s, t, **q): s.out.append(t)
    def timer_start(s, n, others=None, card=True): s.started.append((n, card))
    def _others(s): return []
    def timer_stop(s): pass
    def timer_switch(s): pass
local = datetime.fromtimestamp(WINTER).astimezone().utcoffset() == timedelta(hours=5)
def ask(t, *c): b = B(*c); return b._clock_answer(commands.normalize(t), WINTER)
if local:
    for t, want in {"What time is it in London?": "It's 3:30 PM in London, 5 hours behind you.", "time in Tokyo": "It's 12:30 AM tomorrow in Tokyo, 4 hours ahead of you.", "what's the time in New York right now": "It's 10:30 AM in New York, 10 hours behind you.", "what time is it in America": "It's 10:30 AM in New York and 7:30 AM in Los Angeles.",
        "Dubai time": "It's 7:30 PM in Dubai, 1 hour behind you.", "what time is it in Lahore": "It's 8:30 PM in Lahore, the same time as here.", "is it late in Sydney": "It's 2:30 AM tomorrow in Sydney, 6 hours ahead of you.",
        "when it's 5 PM in London, what time is it here": "5:00 PM in London is 10:00 PM here.", "what time is it in New York when it's 5:30 p.m. here": "5:30 PM here is 7:30 AM in New York.", "5 pm London time": "5:00 PM in London is 10:00 PM here.", "What's 10:30 pm New York time": "10:30 PM in New York is 8:30 AM the next day here.",
        "convert 3 pm London time to Dubai": "3:00 PM in London is 7:00 PM in Dubai.", "if it's noon in Dubai what time is it in Tokyo": "12:00 PM in Dubai is 5:00 PM in Tokyo.", "when it's 5 in London what time is it here": "5:00 PM in London is 10:00 PM here.", "when it's 9 in London what time is it here": "9:00 AM in London is 2:00 PM here.",
        "what time is it in London when it's 2 am here": "2:00 AM here is 9:00 PM the day before in London.",
        "what's the time difference with Dubai": "Dubai is 1 hour behind you.", "time difference between London and Tokyo": "London is 9 hours behind Tokyo.", "how many hours ahead is Sydney": "Sydney is 6 hours ahead of you.", "how far behind is New York": "New York is 10 hours behind you.", "how many hours is London behind": "London is 5 hours behind you.",
        "time difference between here and Delhi": "Delhi is 30 minutes ahead of you.", "what time is it in Xyzzy": "I don't know where xyzzy is. Tell me a large city near it."}.items(): check(t, ask(t), want)
for t in ("what time is it", "lunch time", "what time is it in ten minutes", "what time will it be in 2 hours", "prayer time", "next prayer time", "screen time", "play time by pink floyd", "time in total", "set a timer for 5 minutes", "wake me at 5 am in the morning", "remind me at 5 pm to call Ali", "what time is the match in Lahore",
          "what time is my class", "5 pm", "at 5 pm in the office", "how far is London", "how far is the moon", "what time is sunset in london", "add milk to my list", "remove milk from my list", "open the clock", "what's the weather in London", "dinner time", "summer time", "what time is it in the video", "show my week", "5 london bridges", "message London office", "how much is the ticket"):
    check(f"not for him: {t}", ask(t), None)
b = B(); check("the first four", b.clock_cities(), list(k.FIRST)); b.clock_request("add tokyo to my clocks"); check("add", (b.mem["clocks"][-1], b.out[-1].startswith("Added. It's "), b.shown[-1]["sheet"]["title"]), ("tokyo", True, "Clock"))
b.clock_request("add japan to my clocks"); check("twice", b.out[-1], "Tokyo is already there."); b.clock_request("add cairo to my clocks"); b.clock_request("add paris to my clocks"); check("six at most", (len(b.mem["clocks"]), b.out[-1].startswith("There is room for 6")), (6, True))
b.clock_request("remove dubai from my clocks"); check("remove", ("dubai" in b.mem["clocks"], b.out[-1]), (False, "Okay, Dubai is gone.")); b.clock_request("remove berlin from my clocks"); check("not there", b.out[-1], "That city isn't on your clocks.")
b = B([]); b.clock_request("world clock"); check("none left: says how", b.out[-1], "There is no city yet. Say: add Tokyo to my clocks."); b = B(); b.pending = 1; check("a question of his is open", b.clock_request("world clock"), False)
b = B(); d = b.clock_data()["clocks"]; d["timer"][5](); check("a timer from the tab: no other card", (b.started, b.shown[-1]["sheet"]["title"]), ([(300, False)], "Clock")); d["off"]["london"](); check("the cross", b.mem["clocks"], [c for c in k.FIRST if c != "london"])
def broken(*_): raise OSError("old Windows")
keep, k.offset = k.offset, broken; b._clock_log = lambda e: None; check("no zones: silent, nothing breaks", (b.clock_rows(), b.clock_request("time in tokyo")), ([], False)); k.offset = keep
# ---- the card
for s in (1.0, 1.5):
    P = lambda v: round(v * s)
    for n in range(7):
        b = B(["rawalpindi", "london", "new york", "dubai", "ho chi minh city", "los angeles"][:n]); data = b.clock_data()["clocks"]
        for t in (None, {"left": 35999, "total": 36000, "label": "a very long name for a timer", "paused": False}):
            c = cards.clocks(P, b.clock_rows(WINTER), t, data, None, None, home.WIDE); W, H = c["img"].size; boxes = [x for x, _ in c["hits"]]
            check(f"{n} cities at {s}, timer {bool(t)}", (len(boxes), all(0 <= x0 < x1 <= W and 0 <= y0 < y1 <= H for x0, y0, x1, y1 in boxes)), (n + (2 if t else 3), True))
    at = time.process_time()                                    # his own work only, however busy the laptop is
    for _ in range(12): cards.clocks(P, b.clock_rows(WINTER), t, data, None, None, home.WIDE)
    cost = (time.process_time() - at) / 12; check("quick to draw", cost < 0.06, True)
print(f"{ok}/{ok + bad} passed, {cost * 1000:.0f} ms a card"); sys.exit(bool(bad))
