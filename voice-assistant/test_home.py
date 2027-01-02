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
                          desk=types.SimpleNamespace(state={"net": 4, "playing": True, "position": 61, "length": 204}, song=lambda: tuple(song) if song else None, lyric=lambda: None, lyrics_on=False, read_at=clock[0]), media=said.append, click_say=said.append)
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
# resting on him
tick(60); mouse[:] = [(rest[0] + rest[2]) // 2, 12]; tick(60); check("one second: not yet", n.panel, False); tick(90); check("two seconds of rest: opens", n.panel)
mouse[:] = [200, 900]; tick(60); check("and closes", n.panel, False)
mouse[:] = [(rest[0] + rest[2]) // 2, 12]; tick(5); down[0] = -32768; tick(3); down[0] = 0; tick(300); check("a click behind him: stays small", n.panel, False); mouse[:] = [200, 900]; tick(30)
song.clear(); tick(5); n.panel = n.hover = True; mouse[:] = [960, 40]; tick(60); check("nothing plays: ready", any("brief me" in x for x in acts())); n.panel = n.hover = False; mouse[:] = [200, 900]; tick(60)
n.set(sheet={"title": "Home", "home": True, "rows": [], "buttons": []}); tick(60); check("asked for: as a card", (n._view()[0], "close" in acts()), ("sheet", True)); n.set(sheet=None); tick(30)
made = []; home.Mirror = type("M", (), {"SIZE": (444, 250), "__init__": lambda s, name, wanted, log, scale: (made.append(wanted), setattr(s, "n", 1), setattr(s, "trouble", ""), setattr(s, "picture", Image.new("RGB", (444, 250), "#336699")))[0]})
n.set(sheet={"title": "Mirror", "mirror": True, "rows": [], "buttons": []}); tick(60); im = n.layer.pic[0]; check("mirror: shows the picture", (len(made), made[0](), im.getpixel((im.width // 2, im.height // 2))[:3]), (1, True, (51, 102, 153)))
n.set(sheet=None); tick(3); check("closed: the camera is let go", (made[0](), n.mirror), (False, None))
# ---- words
N = commands.normalize
for rx, yes in ((home.OPEN, ("open the notch", "show me the panel", "open yourself up", "expand", "show the music card", "can you open the notch please")), (home.MIRROR, ("open the mirror", "mirror", "show me the mirror", "be my mirror", "let me see myself", "can I see myself", "turn on the mirror")), (home.UNMIRROR, ("close the mirror", "turn off the mirror", "turn the mirror off"[:0] or "mirror off")), (home.WEEK, ("show my week", "what's my week like", "how does my week look", "what does my week look like"))):
    for x in yes: check("asks: " + x, bool(rx.fullmatch(N(x))))
for x in ("mirror my screen", "duplicate my screen", "open chrome", "open up chrome", "show my notes", "show me my activity", "play music", "close this", "what's on my screen", "open the folder", "how do I look"): check("not: " + x, any(r.fullmatch(N(x)) for r in (home.OPEN, home.MIRROR, home.UNMIRROR, home.WEEK)), False)
print(f"{ok}/{ok + bad} passed"); sys.exit(bool(bad))
