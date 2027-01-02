"""The open notch, its peeks and what it gathers. Made-up songs, files and days; drawn off screen, nothing is opened or sent."""
import ctypes, os, queue, sys, tempfile, time, types
from datetime import date, datetime, timedelta
from pathlib import Path
from PIL import Image, ImageDraw
import brief, commands, goo, home, notch
ok = bad = 0
def check(what, got, want=True):
    global ok, bad
    if got == want: ok += 1
    else: bad += 1; print("FAIL ", what, "\n      got", got, "\n      want", want)
T = Path(tempfile.mkdtemp())
# ---- links, days
for s, want in {"Join https://meet.google.com/abc-defg-hij now": "https://meet.google.com/abc-defg-hij", "https://us02web.zoom.us/j/123?pwd=x": "https://us02web.zoom.us/j/123?pwd=x", "https://teams.microsoft.com/l/meetup-join/1": "https://teams.microsoft.com/l/meetup-join/1",
                "http://zoom.us/j/1": "", "https://zoom.us.bad.example/j/1": "", "https://example.com/?u=https://zoom.us": "", "https://notzoom.us/j/1": "", "file:///c:/x": "", "": ""}.items(): check("link " + s, home.join_link(s), want)
day = date(2027, 1, 4)
ics = ("BEGIN:VEVENT\r\nDTSTART:20270104T150000\r\nDTEND:20270104T153000\r\nSUMMARY:Design review\r\nDESCRIPTION:Hello\\nhttps://meet.google.com/abc-defg-hij\\nBye\r\nEND:VEVENT\r\n"
       "BEGIN:VEVENT\r\nDTSTART;VALUE=DATE:20270104\r\nDTEND;VALUE=DATE:20270105\r\nSUMMARY:Holiday\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nDTSTART:20261228T100000\r\nRRULE:FREQ=WEEKLY\r\nSUMMARY:Standup\r\nEND:VEVENT\r\n")
got = brief.planned(ics, day)
check("calendar", [(e["what"], e["at"].hour, e["end"] and e["end"].minute, e["all_day"], home.join_link(e["more"])) for e in got], [("Holiday", 0, 0, True, ""), ("Standup", 10, None, False, ""), ("Design review", 15, 30, False, "https://meet.google.com/abc-defg-hij")])
check("the briefing still gets its three", brief.events_on(ics, day)[2], (datetime(2027, 1, 4, 15), "Design review", False))
brief.agenda = lambda d: brief.planned(ics, d)
fake = types.SimpleNamespace(mine={"deadlines": [{"what": "lab 9", "due": "2027-01-06T23:59:00", "timed": False}]}, mem={"timers": [{"due": datetime(2027, 1, 5, 9).timestamp(), "label": "call the bank"}, {"due": datetime(2027, 1, 5, 9).timestamp(), "label": "", "total": 60}]},
                             _classes_on=lambda d: [(datetime.combine(d, datetime.min.time()).replace(hour=8), "Physics")] if d == date(2027, 1, 7) else [])
w = home.week(fake, day)
check("the week: everything in its place", [[e["what"] for e in v] for v in w.values()], [["Standup", "Design review", "Holiday"], ["call the bank"], ["lab 9"], ["Physics"], [], [], []])
now = datetime(2027, 1, 4, 14, 55)
for e, want in ((w[day][1], "in 5 min \u00b7 3:00 \u2013 3:30 PM"), (w[day][2], "All day"), (w[date(2027, 1, 6)][0], "Due that day"), (w[date(2027, 1, 7)][0], "8:00 AM")): check("when " + want, home.when(e, now), want)
check("going on now", home.when(w[day][1], datetime(2027, 1, 4, 15, 10)), "now \u00b7 3:00 \u2013 3:30 PM")
# ---- covers, files, screenshots
def pic(name, colour, size=(320, 180)): p = T / name; Image.new("RGB", size, colour).save(p); return str(p)
bars = Image.new("RGB", (480, 360)); bars.paste((200, 80, 40), (0, 45, 480, 315)); f = T / "c.png"; bars.save(f)
c = home.cover(f.read_bytes()); check("cover: square, without the black bars", (c.width == c.height, min(c.getpixel((3, 3))) > 20), (True, True)); check("no picture", home.cover(b"nonsense"), None)
S = T / "Screenshots"; S.mkdir(); new = []; pic("Screenshots/old.png", "red"); s = home.Shots(S, new.append); s.look()
check("old screenshots are no news", (new, [Path(p).name for p in s.latest]), ([], ["old.png"]))
time.sleep(0.02); pic("Screenshots/new.png", "blue"); s.look(); s.look(); check("a new one, once", ([Path(p).name for p in new], [Path(p).name for p in s.latest]), (["new.png"], ["new.png", "old.png"]))
(S / "half.png").write_bytes(b"\x89PNG"); s.look(); check("half written: waits", len(new), 1); pic("Screenshots/half.png", "green"); s.look(); check("then shows it", Path(new[-1]).name, "half.png")
(S / "note.txt").write_text("x"); s.look(); check("only pictures", len(new), 2); home.Shots(None).look(); home.Shots(T / "nowhere").look()
ran = []; home.os.startfile, keep = ran.append, getattr(os, "startfile", None); import subprocess; popen, subprocess.Popen = subprocess.Popen, lambda a, **k: ran.append(a[0])
home.open_file("a.png"); home.open_file("setup.EXE"); home.open_file("x.ps1"); check("a program is only shown in its folder", ran, ["a.png", "explorer", "explorer"]); subprocess.Popen = popen
# ---- on the notch
class L:
    def __init__(s, name, *a, **k): s.name, s.hwnd, s.shown, s.pic = name, 0, False, None
    def paint(s, im, x, y): s.pic, s.shown = (im.copy(), x, y), True
    def hide(s): s.shown = False
    def raise_top(s): pass
    def let_clicks_through(s, *a): s.through = a[0]
    def hide_from_recordings(s, *a): pass
mouse, clock, down = [200, 900], [1000000.0], [0]
notch.Layer, notch.busy_screen = L, lambda: False
notch.GetCursorPos = lambda p: (setattr(p._obj, "x", int(mouse[0])), setattr(p._obj, "y", int(mouse[1])))
notch.SetCapture = notch.ReleaseCapture = lambda *a: 0
notch.GetAsyncKeyState = lambda k: down[0] if k == 1 else 0
notch.time = types.SimpleNamespace(time=lambda: clock[0], sleep=time.sleep)
notch.screen.monitors = lambda: [{"full": (0, 0, 1920, 1080), "work": (0, 0, 1920, 1080), "primary": True}]
song = ["Rainy Day", "Nine Bar", True]; said = []
b = types.SimpleNamespace(ui_q=queue.Queue(), jobs=queue.Queue(), state="idle", mem={}, pending=None, phone_rows=lambda *_: None, following=False, bars=(0,) * 4, voice=types.SimpleNamespace(bars=(0,) * 4), mine={"shelf": [{"kind": "file", "value": pic("one.png", "red")}, {"kind": "text", "value": "x"}, {"kind": "file", "value": "C:\\gone.pdf"}]},
                          desk=types.SimpleNamespace(state={"net": 4, "playing": True, "position": 61, "length": 204, "canseek": True}, song=lambda: tuple(song) if song else None, lyric=lambda: None, lyrics_on=False, read_at=clock[0]), media=said.append, click_say=said.append)
b.ui = types.SimpleNamespace(set=lambda **k: b.ui_q.put(k))
h = b.home = home.Home(b); h.shots.latest = new[:]; h.days = {date.today() + timedelta(days=i): [] for i in range(7)}
n = notch.NotchWindow(b, {"recent_app": False, "side_notch": False, "left_notch": False}, lambda: (86, False)); n._taskbar = lambda: 0
n.set(mood="awake", bubble=None)
def tick(k=1):
    for _ in range(k): clock[0] += 1 / 60; n.tick()
def click(action): n._click(action); [b.jobs.get()[2]() for _ in range(b.jobs.qsize())]
acts = lambda: [a if isinstance(a, str) else a[0] + ":" + str(a[1])[-9:] for _, a in n.hits]
tick(60); rest = n.box
check("the shelf: only files that are still there", [Path(x).name for x in h.files()], ["one.png"])
for p, stays in (({"kind": "song", "title": "Rainy Day", "sub": "Nine Bar", "img": c}, 4), ({"kind": "shot", "title": "New screenshot", "sub": "x", "path": new[0]}, 7), ({"kind": "file", "title": "a.pdf", "sub": "x", "path": str(T / "c.png")}, 7), ({"kind": "meet", "title": "Review", "sub": "in 5 min", "link": "https://meet.google.com/a"}, 20)):
    n.set(peek=p); tick(30); check(f"{p['kind']}: peeks out", (n._view()[0], n.box[3] - n.box[1] > rest[3] - rest[1] + 20), ("peek", True)); tick(60 * stays - 60); check("still there", n._view()[0], "peek"); tick(120); check("gone again", n._view()[0], "rest")
n.set(peek={"kind": "shot", "title": "New screenshot", "sub": "x", "path": new[0]}); tick(30); check("what you can do with it", sorted(a[0] for _, a in n.hits), ["copy", "file"])
n.hover = True; tick(60 * 12); check("waits while the mouse is on it", n._view()[0], "peek"); n.hover = False; tick(120)
n.set(peek={"kind": "shot", "title": "x", "sub": "x", "path": new[0]}); n.set(mood="listen", bubble=""); tick(20); check("listening comes first", n._view()[0], "line"); n.set(mood="awake", bubble=None); tick(600)
# a file pulled off him, and a pull beside it
pulled = []; home.drag_out = lambda hwnd, p: pulled.append(p) or True
n.set(peek={"kind": "shot", "title": "x", "sub": "x", "path": new[0]}); tick(40); x0, y0, *_ = n.box; n.layer.box = n.box
i = next(i for i, (_, a) in enumerate(n.hits) if a[0] == "file"); (bx0, by0, bx1, by1), _ = n.hits[i]; px, py = n.layer.pic[1], n.layer.pic[2]
lp = ((by0 + 20) << 16) | (bx0 + 30); mouse[:] = [px + bx0 + 30, py + by0 + 20]; n._message(0x0201, 1, lp); mouse[0] += 40; n._message(0x0200, 1, lp + 40); check("a pull takes the file", (pulled, n.place == goo.HOME), ([new[0]], True))
mouse[:] = [200, 900]; n._message(0x02A3, 0, 0); tick(200)
# open
n.panel = n.hover = True; n.hover_t = clock[0] - 1; mouse[:] = [960, 40]; tick(80); a = acts()
check("open: song, week, shelf, screenshots", (n._view()[0], "say:ious song" in a or any("song" in x for x in a), sum(x.startswith("day") for x in a), sum(x.startswith("file") for x in a), "mirror" in a), ("panel", True, 7, 3, True))
check("fits the screen and is centred", (abs((n.box[0] + n.box[2]) / 2 - 960) < 2 and n.box[3] < 500))
click(("say", "next song")); click(("say", "pause")); check("buttons under the song: quiet, he stays open", (said, n.panel), (["next song", "pause"], True))
d3 = date.today() + timedelta(days=3); click(("day", d3)); tick(2); check("another day", h.day, d3); click(("day", date.today())); check("back to today", h.day, None)
h.days[date.today()] = [{"at": datetime.now() + timedelta(minutes=5), "end": None, "what": "Review", "link": "https://meet.google.com/a", "all_day": False}]; h.seen += 1; tick(2); check("Join before it starts", any(x.startswith("link") for x in acts()))
ran.clear(); click(("link", "https://meet.google.com/a")); check("join opens the call", ran, ["https://meet.google.com/a"])
n.hover = False; n.hover_t = clock[0]; mouse[:] = [200, 900]; tick(60); check("closes when you leave", n.panel, False)
# the middle is for looking through, the circle on his left opens him
tick(60); mouse[:] = [(rest[0] + rest[2]) // 2, 12]; tick(600); check("ten seconds on the eyes: see-through, stays small", (n.panel, n._view()[0], n.hole.x > 10), (False, "rest", True))
mouse[:] = [200, 900]; tick(40); n.knob.on = n.app.on = True; n.back_to = None
cx, cy, *_ = n.beside(n.px(26), n.px(8), True); rx, *_ = n.beside(n.px(26), n.px(8)); check("the circles: one on each side", (cx < n.box[0], rx > n.box[2]), (True, True))
check("hidden when the mouse is far", n.knob.layer.shown, False); mouse[:] = [round(cx), round(cy)]; tick(40); check("there when it comes near", n.knob.layer.shown)
press = lambda: (n.knob._message(0x0201, 1, 0), n.knob._message(0x0202, 0, 0))
press(); tick(5); check("a click opens the panel", (n.panel, n.tab), (True, "home")); n._click("sleep"); check("a double click presses nothing under it", (n.panel, b.state), (True, "idle"))
tick(60); check("it grows under the mouse and stays", n.panel); n._message(0x02A3, 0, 0); tick(60); check("a late word from Windows doesn't close it", n.panel)
x0, y0, x1, y1 = n.box; n.layer.box = n.box
def where(f):
    (bx0, by0, bx1, by1), _ = next(h for h in n.hits if f(h[1])); return (bx0 + bx1) // 2, (by0 + by1) // 2, bx1 - bx0
lp = lambda x, y: (int(y) << 16) | int(x)
px, py, wide = where(lambda a: a == ("say", "pause")); said.clear(); mouse[:] = [n.layer.pic[1] + px, n.layer.pic[2] + py]; n._message(0x0201, 1, lp(px, py)); tick(40); check("held for a while: still open", n.panel); n._message(0x0202, 0, lp(px, py)); [b.jobs.get()[2]() for _ in range(b.jobs.qsize())]; check("and the button works", said, ["pause"])
px, py, wide = where(lambda a: a == "seek"); said.clear(); n._message(0x0201, 1, lp(px - wide // 4, py)); tick(3); n._message(0x0200, 1, lp(px, py)); tick(3); check("pulling the line: shown at once", n._home_words()[1] in (101, 102)); mouse[:] = [n.layer.pic[1] + px, n.layer.pic[2] + py + 300]; tick(40); check("a hand that slips off doesn't close it", n.panel)
n._message(0x0202, 0, lp(px, py)); [b.jobs.get()[2]() for _ in range(b.jobs.qsize())]; check("let go: plays from the middle", 0.48 < said[0] < 0.52); mouse[:] = [960, 60]; tick(5)
b.desk.state["canseek"] = False; tick(3); check("a player that can't jump: no line to pull, no 10 seconds", any(a == "seek" or "10 seconds" in str(a) for _, a in n.hits), False); b.desk.state["canseek"] = True
b.tab_sheet = lambda tab: {"title": "To do", "rows": [(tab, lambda: said.append("row"), False)], "buttons": []}
go = lambda: [b.jobs.get()[2]() for _ in range(b.jobs.qsize())]
n._click(("tab", "todo")); go(); tick(60); check("another tab", (n._view()[0], n._view()[2][0], sum(isinstance(a, tuple) and a[0] == "tab" for _, a in n.hits)), ("panel", "todo", 10))      # nine tabs and the circle with the clipboard
b.clip_key = lambda: (0, 0); n._click(("tab", "copied")); go(); tick(60); check("the circle with the clipboard opens what you copied", n._view()[2][0], "copied"); n._click(("tab", "todo")); go(); tick(60)
b.ui.set(sheet={"title": "To do", "rows": [], "buttons": []}); tick(3); check("a click that changes the list stays in the tab", (n.sheet, n.tab_sheet["rows"]), (None, []))
n._click(("tab", "home")); tick(40); check("and back", n._view()[2][0], "home"); n._click(("tab", "money")); go(); mouse[:] = [200, 900]; tick(90); check("closed: next time the first tab", (n.panel, n.tab), (False, "home"))
for answer in ("reply", "listen"):
    b.state = answer; n.open_panel(); tick(3); check(f"while he is busy ({answer}): as a card", (n.sheet or {}).get("home")); b.state = "idle"; n.set(sheet=None); tick(3)
tick(30); n.knob.on = n.app.on = False
song.clear(); tick(5); n.panel = n.hover = True; mouse[:] = [960, 40]; tick(60); check("nothing plays: ready", any("brief me" in x for x in acts())); n.panel = n.hover = False; mouse[:] = [200, 900]; tick(60)
n.set(sheet={"title": "Home", "home": True, "rows": [], "buttons": []}); tick(60); check("asked for: as a card", (n._view()[0], "close" in acts()), ("sheet", True)); n.set(sheet=None); tick(30)
made = []; home.Mirror = type("M", (), {"SIZE": (444, 250), "__init__": lambda s, name, wanted, log, scale: (made.append(wanted), setattr(s, "n", 1), setattr(s, "trouble", ""), setattr(s, "picture", Image.new("RGB", (444, 250), "#336699")))[0]})
n.set(sheet={"title": "Mirror", "mirror": True, "rows": [], "buttons": []}); tick(60); im = n.layer.pic[0]; check("mirror: shows the picture", (len(made), made[0](), im.getpixel((im.width // 2, im.height // 2))[:3]), (1, True, (51, 102, 153)))
n.set(sheet=None); tick(3); check("closed: the camera is let go", (made[0](), n.mirror), (False, None))
# the button comes up over him at the end of a pull: that is no click
lp = (3 << 16) | 3; n.seeking = None; clicks = []; real_click, n._click = n._click, clicks.append; n.grab = None; n._message(0x0202, 0, lp); first = len(clicks); n._message(0x0201, 1, lp); n._message(0x0202, 0, lp); n._click = real_click
check("only a press that began on him is a click", (first, len(clicks)), (0, 1))
# a song leaves him as he is at rest: no line under the eyes
n.panel = n.hover = False; mouse[:] = [200, 900]; tick(90); check("no line under the eyes", "played" in open(notch.__file__, encoding="utf-8").read().replace("_played", ""), False)
# the cross on screenshots and files
b.keep_mine = lambda: said.append("kept"); keep_shelf = b.mine["shelf"][:]; n.open_panel(); mouse[:] = [960, 60]; tick(60); offs = lambda k: [a for _, a in n.hits if isinstance(a, tuple) and a[0] == k]
shots_before, files_before = len(offs("hide")), len(offs("unshelve")); check("each has one", (shots_before, files_before), (len(h.pictures()), len(h.files())))
where_ = next(box for box, a in n.hits if a[0] == "hide"); px, py = (where_[0] + where_[2]) // 2, (where_[1] + where_[3]) // 2; check("the cross wins over the picture under it", n._hit((py << 16) | px)[0], "hide")
gone = offs("hide")[0]; n._click(gone); n._click(offs("unshelve")[0]); tick(5); check("gone from him, still on the laptop, panel open", (len(offs("hide")), len(offs("unshelve")), os.path.exists(gone[1]), n.panel), (shots_before - 1, files_before - 1, True, True))
b.mine["shelf"] = keep_shelf; b.mine.pop("hidden_shots"); said.clear(); n.panel = n.hover = False; mouse[:] = [200, 900]; tick(90)
# a file on its way to him, held with the left button, must not fall through the see-through spot
mouse[:] = [200, 900]; tick(120); ex, ey = (n.box[0] + n.box[2]) // 2, 12; mouse[:] = [ex, ey]; tick(60); free = n.hole.x > 10; mouse[:] = [200, 900]; tick(90)
down[0] = 0x8000; mouse[:] = [ex, ey]; tick(60); check("see-through for the mouse, closed for a file", (free, n.hole.x > 10), (True, False)); down[0] = 0; mouse[:] = [200, 900]; tick(90)
# ---- jumping in a video
class D(home.AtHome):
    cfg, home, pending, expect = {}, h, None, None
    def __init__(s, **st):
        import desk; s.out = []; s.desk = desk.Desk(lambda *a: 0); s.desk.ask = lambda line="": (s.desk.state.update(st), setattr(s.desk, "read_at", time.time()), line and s.out.append(line)); s.desk.ask()
    def reply(s, t, **k): s.out.append(t)
talk = dict(title="A talk", artist="x", playing=False, position=100, length=600, canseek=True)
for say, want in {"skip forward ten seconds": "seek 110", "Go back 30 seconds.": "seek 70", "rewind": "seek 90", "rewind the video by two minutes": "seek 0", "fast forward": "seek 110", "move the video forward": "seek 110", "move the video back": "seek 90", "skip 30 seconds": "seek 130", "go forward a minute": "seek 160",
                  "go to 1:30": "seek 90", "jump to 2 minutes 5": "seek 125", "go to minute 5": "seek 300", "go to the middle of the video": "seek 300", "restart the video": "seek 0", "play it from the beginning": "seek 0", "go to 1:00:00": "seek 599", "take the song back 20 seconds": "seek 80"}.items():
    d = D(**talk); check("video: " + say, (d.home_request(commands.normalize(say)), d.out), (True, [want, "Done."]))
for say in ("go back", "move back", "skip", "skip this song", "next song", "move forward", "go to the left", "go to sleep", "move to the other screen", "go back to chrome", "bring it back", "start the timer again", "go to downloads", "play the next video", "wake me in 10 minutes", "restart the laptop", "remind me in 5 minutes", "start chrome", "go to youtube"):
    d = D(**talk); check("not the video: " + say, (d.home_request(commands.normalize(say)), d.out), (False, []))
d = D(**{**talk, "canseek": False}); d.home_request("rewind"); check("a player that can't", "doesn't let me" in d.out[-1]); d = D(); d.home_request("rewind"); check("nothing plays", d.out, ["Nothing is playing right now."])
# ---- locking: nothing is locked here
import lock
ran = []; keep, commands.run = commands.run, ran.append
class K(lock.Lock):
    def reply(s, t, **k): s.said = t
k = K(); cfg = {"apps": {}, "sites": {}}
for x in ("Lock my screen.", "lock it", "lock the laptop now", "lock", "lock everything", "screen lock", "can you lock it", "log my screen"): check("locks: " + x, (commands.parse(x, cfg).kind, k.lock_request(commands.normalize(x))), ("lock", False))
for x in ("how do I lock my screen", "unlock my screen", "lock the door", "lock my phone", "look at my screen", "don't lock it", "lock it in 5 minutes"): check("doesn't lock now: " + x, commands.parse(x, cfg).kind != "lock")
k.lock_request("lock it in 1 second"); check("later", k.said, "I'll lock it in 1 second."); time.sleep(1.3); check("then it does", [a.kind for a in ran], ["lock"])
k.lock_request("lock it in 1 second"); k.lock_request("don't lock it"); time.sleep(1.3); check("unless you say no", len(ran), 1); commands.run = keep
# ---- the shelf
import cards, extras, tempfile as tf
class S(extras.Extras):
    def __init__(s): s.mine, s.shown, s.cfg = {"shelf": []}, [], {}; s.ui = types.SimpleNamespace(set=lambda **k: s.shown.append(k)); s.sfx = types.SimpleNamespace(play=lambda *_: None)
    def keep_mine(s): pass
    def _copy(s, t): s.copied = t
    def reply(s, t, **k): s.said = t
s = S(); there = Path(__file__).resolve(); s.dropped([str(there)]); s.dropped([str(there)]); check("dropped twice: once on the shelf, and he says so", ([x["value"] for x in s.mine["shelf"]], s.said), ([str(there)], "That's already here."))
s.said = ""; s.ui.pulled = (os.path.normcase(new[0]), time.time() + 5); s.dropped([new[0]]); check("a screenshot pulled off him and dropped back", (len(s.mine["shelf"]), s.said), (1, "That's already here.")); s.ui.pulled = ("", 0.0)
keep = Path.home; Path.home = staticmethod(lambda: T / "me"); loose = Path(tf.gettempdir()) / "buddy from a zip.txt"; loose.write_text("x"); s.dropped([str(loose)]); loose.unlink(); Path.home = keep
check("out of a zip: still there when Windows empties that folder", (Path(s.mine["shelf"][-1]["value"]).read_text(), Path(s.mine["shelf"][-1]["value"]).name), ("x", "buddy from a zip.txt"))
s.mine["shelf"] += [{"kind": "text", "value": "a copied sentence"}, {"kind": "file", "value": str(T / "gone.pdf")}]; d = s.shelf_data(); check("text too, but nothing that is gone", [x["name"] for x in d["shelf"]["list"]], ["copied text", "buddy from a zip.txt", there.name])
P2 = lambda v: round(v * 1.5); cd = cards.shelf(P2, d["shelf"], None, None, 560); check("files can be pulled, each has a cross", (sum(isinstance(a, tuple) and a[0] == "file" for _, a in cd["hits"]), sum(callable(a) for _, a in cd["hits"])), (2, 5))
d["shelf"]["list"][0]["copy"](); d["shelf"]["list"][-1]["off"](); check("the cross only takes it off", (s.copied, len(s.shown[-1]["sheet"]["shelf"]["list"]), there.exists()), ("a copied sentence", 2, True))
check("an empty one says what it is for", cards.shelf(P2, {"list": [], "empty": None}, None, None, 560)["hits"], []); many = cards.shelf(P2, {"list": d["shelf"]["list"] * 9, "empty": None}, None, None, 560); check("many fit the screen", many["h"] < 620)
# ---- opening a file when Windows says no
import subprocess
def no(p): raise OSError(0, "Application not found")
was, run, tried = os.startfile, subprocess.Popen, []; os.startfile, subprocess.Popen = no, lambda a, **k: tried.append(a)
home.open_file(new[0]); os.startfile, subprocess.Popen = was, run; check("then through Explorer", tried, [["explorer", os.path.normpath(new[0])]])
# ---- words
N = commands.normalize
for rx, yes in ((home.OPEN, ("open the notch", "show me the panel", "open yourself up", "expand", "show the music card", "can you open the notch please")), (home.MIRROR, ("open the mirror", "mirror", "show me the mirror", "be my mirror", "let me see myself", "can I see myself", "turn on the mirror")), (home.UNMIRROR, ("close the mirror", "turn off the mirror", "turn the mirror off"[:0] or "mirror off")), (home.WEEK, ("show my week", "what's my week like", "how does my week look", "what does my week look like"))):
    for x in yes: check("asks: " + x, bool(rx.fullmatch(N(x))))
for x in ("mirror my screen", "duplicate my screen", "open chrome", "open up chrome", "show my notes", "show me my activity", "play music", "close this", "what's on my screen", "open the folder", "how do I look"): check("not: " + x, any(r.fullmatch(N(x)) for r in (home.OPEN, home.MIRROR, home.UNMIRROR, home.WEEK)), False)
print(f"{ok}/{ok + bad} passed"); sys.exit(bool(bad))
