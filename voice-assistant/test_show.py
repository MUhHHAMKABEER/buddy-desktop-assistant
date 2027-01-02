"""Show him once: what he keeps of a job, and how he does it again. No mouse, no keyboard, no window is touched."""
import json, sys, time, types
from datetime import datetime
import agent, showme, commands
from showme import Watcher, Player, dated, filled, match, clean, pick, TEACH, DONE, LIST, RUN, STEPS, FORGET, NEVER_MIND
ok = bad = 0
def check(what, got, want):
    global ok, bad
    if got == want: ok += 1
    else: bad += 1; print("FAIL ", what, "\n      got", got, "\n      want", want)

# ---- what you say
N = commands.normalize
for s, name in {"watch me": "", "Watch me do the monthly report": "monthly report", "watch this": None, "let me show you how to make an invoice": "invoice", "I'll show you once": "", "can you watch me": "",
                "learn a new job called weekly backup": "weekly backup", "let me show you something": None, "watch a movie": None, "watch how I do it": "", "record this task": "", "I want to show you a picture": None}.items():
    m = TEACH.fullmatch(N(s)); check("teach: " + s, clean(m["a"]) if m else None, name)
for s in ("done", "I'm done", "okay done", "that's it", "finished", "stop watching", "I am finished", "you can stop now", "that's all"): check("done: " + s, bool(DONE.fullmatch(N(s))), True)
for s in ("done with homework", "what have i done", "open chrome", "stop the music"): check("not done: " + s, bool(DONE.fullmatch(N(s))), False)
for s in ("cancel", "forget it", "never mind"): check("drop: " + s, bool(NEVER_MIND.fullmatch(N(s))), True)
for s in ("what jobs do you know", "show me my jobs", "which jobs did I teach you", "what did I teach you"): check("list: " + s, bool(LIST.fullmatch(N(s))), True)
J = {"monthly report": {"steps": []}, "invoice": {"steps": []}}
for s, want in {"do the monthly report": "monthly report", "please run monthly report": "monthly report", "do my monthly reports": "monthly report", "make the invoice": "invoice", "do the invoice for me": "invoice", "start chrome": None, "do the dishes": None, "run the job invoice": "invoice"}.items():
    m = RUN.fullmatch(N(s)); check("run: " + s, match(m["a"], J) if m else None, want)
check("steps of", match(STEPS.fullmatch("show me the steps of the monthly report")["a"], J), "monthly report")
check("forget", match([g for g in FORGET.fullmatch("forget the invoice job").groups() if g][0], J), "invoice")
for s, want in {"Call it monthly report.": "monthly report", "It's called Invoice": "Invoice", "weekly backup": "weekly backup", "name it the night job": "night job"}.items(): check("name: " + s, clean(s), want)

# ---- dates
d = datetime(2027, 1, 2); later = datetime(2027, 2, 5)
for s, want in {"Report 02/01/2027": "Report 05/02/2027", "January 2027 invoice": "February 2027 invoice", "2027-01-02": "2027-02-05", "room 2027": "room 2027"}.items(): check("date: " + s, filled(dated(s, d), later), want)

# ---- watching
class Eye:
    def __init__(s, item=None, box=None, page=""): s.item, s.box, s.page = item or {}, box, page
    def at(s, x, y): return s.item
    def focused(s):
        if s.box is None: raise OSError
        return s.box
    def address(s, h): return s.page
NOTE = {"hwnd": 1, "class": "Notepad", "title": "a - Notepad", "exe": "notepad", "mine": False, "app": "Notepad"}
CHR = {**NOTE, "exe": "chrome", "app": "Chrome", "title": "Bank - Google Chrome", "class": "Chrome_WidgetWin_1"}
TERM = {**NOTE, "exe": "windowsterminal", "app": "Terminal", "title": "PowerShell"}
showme._inside = lambda h, x, y: [0.5, 0.5]
def watch(events, eye=None):
    w = Watcher(eye or Eye({"type": "Button", "name": "New"}, {"type": "Edit", "password": False}), lambda *_: None)
    for e in events: w.note(e)
    w.flush(); return w.steps
press = lambda name, at=(5, 5), win=NOTE, t=0.0, type="Button", button="left": ("press", button, at, {"type": type, "name": name, "id": ""}, win, t)
def typed(s, win=NOTE, mods=()): return [("key", "space" if c == " " else None, None if c == " " else c, None, frozenset(mods), win) for c in s]
key = lambda n, win=NOTE, mods=(), vk=None, char=None: ("key", n, char, vk, frozenset(mods), win)
short = lambda st: [(s["do"], s.get("name", s.get("text", s.get("key", s.get("why")))), *([s["button"]] if s.get("button", "left") != "left" else [])) for s in st]
check("click, type, key", short(watch([press("New"), *typed("Hello you"), key("enter"), press("Save")])), [("click", "New"), ("type", "Hello you"), ("key", "enter"), ("click", "Save")])
check("double click", short(watch([press("a.txt", t=1.0), press("a.txt", t=1.2)])), [("click", "a.txt", "double")])
check("two clicks", short(watch([press("Next", t=1.0), press("Next", t=2.0)])), [("click", "Next"), ("click", "Next")])
check("right click", short(watch([press("a.txt", button="right")])), [("click", "a.txt", "right")])
check("a typing mistake", short(watch([*typed("Helko"), key("backspace"), key("backspace"), *typed("lo")])), [("type", "Hello")])
check("shortcut", short(watch([key(None, mods=("ctrl",), vk=0x53, char="\x13"), key(None, mods=("ctrl", "shift"), vk=0x4E)])), [("key", "ctrl+s"), ("key", "ctrl+shift+n")])
check("@ with AltGr", short(watch([*typed("a"), key(None, mods=("ctrl", "alt"), vk=0x51, char="@"), *typed("b")])), [("type", "a@b")])
pw = watch([press("Password", type="Edit", win=CHR), *typed("Secret99", CHR), key("enter", CHR)], Eye(box={"type": "Edit", "password": True}))
check("password: yours", short(pw), [("click", "Password"), ("you", "password"), ("key", "enter")]); check("password: nowhere", "Secret" in json.dumps(pw), False)
un = watch(typed("Secret99", CHR), Eye(box=None)); check("box unknown: nothing kept", (short(un), "Secret" in json.dumps(un)), ([("you", "password")], False))
check("box says nothing: nothing kept", short(watch(typed("x1"), Eye(box={}))), [("you", "password")])
check("terminal", short(watch(typed("del x", TERM))), [("you", "terminal")])
check("his own window, taskbar, start menu", watch([press("x", win={**NOTE, "mine": True}), press("Chrome", win={**NOTE, "class": "Shell_TrayWnd"}), *typed("note", {**NOTE, "exe": "searchhost"})]), [])
check("desktop icon", short(watch([press("Report", t=1.0, win={**NOTE, "class": "Progman"}), press("Report", t=1.2, win={**NOTE, "class": "Progman"})])), [("open", "Report")])
check("nothing known there", short(watch([("press", "left", (1, 1), {"type": "Group", "name": ""}, NOTE, 0.0)], Eye({"type": "Group", "name": ""}))), [("you", "unseen")])
check("drag", short(watch([press("a.txt", type="ListItem"), ("drag",)])), [("you", "drag")])
check("marking words", short(watch([press("Text", type="Edit"), ("drag",)])), [("click", "Text")])
for page, want in {"example.com/form?id=3": "example.com/form?id=3", "example.com/in?token=abc": "example.com/in"}.items():
    check("page", watch([press("Go", win=CHR)], Eye({"type": "Button", "name": "Go"}, {"password": False}, page))[0]["page"], want)
check("never endless", len(watch([press(str(i), t=i * 2.0) for i in range(200)])), showme.MOST)

# ---- finding it again
S = {"name": "Save", "id": "s1", "at": [0.9, 0.9]}
F = lambda name, rx=.5, ry=.5, id="": {"name": name, "id": id, "rx": rx, "ry": ry, "x": int(rx * 100), "y": int(ry * 100)}
check("nearest of two", pick([F("Save", .1, .1), F("Save", .8, .9)], S)["x"], 80)
check("numbers changed", pick([F("Inbox 12")], {"name": "Inbox 3", "at": [.5, .5]})["name"], "Inbox 12")
check("by id", pick([F("Sichern", id="s1")], S)["name"], "Sichern")
check("something else: no guess", pick([F("Delete"), F("Save as")], S), None)
check("other numbers only: no guess", pick([F("7")], {"name": "5", "at": [.5, .5]}), None)
check("no name, far away: no guess", pick([F("", .1, .1)], {"name": "", "at": [.9, .9]}), None)

# ---- doing it again
class Hands:
    def __init__(s): s.did = []
    def click(s, x, y, how="left"): s.did.append(("click", x, y, how))
    def type(s, t): s.did.append(("type", t))
    def press(s, k): s.did.append(("press", k))
    def focus_is_password(s): return False
    def remember_position(s): pass
def play(steps, there=None, box=None, win=NOTE, yours=lambda w: "click", stop=lambda: False, opened=None):
    eye = types.SimpleNamespace(seek=lambda h, s: [f for f in (there if there is not None else [F(s["name"])])], focused=lambda: box or {"type": "Edit", "password": False}, address=lambda h: "")
    h, asked, op = Hands(), [], opened if opened is not None else []
    clock = [0.0]; real = showme.time; showme.time = types.SimpleNamespace(time=lambda: clock[0], sleep=lambda s: None)
    def nap(s): clock[0] += s
    p = Player(eye, h, lambda a: None, lambda w: None, stop, lambda n: op.append(n) or True, lambda w: asked.append(w) or yours(w), lambda *_: None, find=lambda: [win], focus=lambda w: True, front=lambda: win, page=op.append, nap=nap)
    try: return (*p.run("job", steps), h.did, asked)
    finally: showme.time = real
job = watch([press("New"), *typed("Hello"), key("enter"), press("a.txt", t=5.0), press("a.txt", t=5.2)])
done, said, did, asked = play(job)
check("does it all", (done, said, did, asked), (True, "Done: job.", [("click", 50, 50, "left"), ("type", "Hello"), ("press", "enter"), ("click", 50, 50, "double")], []))
for b in ("Send", "Delete", "Pay now", "Submit"):
    done, _, did, asked = play(watch([press(b)])); check("yours: " + b, (done, did, len(asked)), (True, [], 1))
check("not there: yours", play(watch([press("New")]), there=[])[2:], ([], ["I can't find New. Click it yourself"]))
check("you don't: stops", play(watch([press("Send")]), yours=lambda w: None)[0], False)
check("password box now", play(watch(typed("Hello")), box={"password": True})[2], [])
check("box unknown now", play(watch(typed("Hello")), box={"type": "Edit"})[2], [])
check("password and your Enter: once", play(pw, win=CHR, yours=lambda w: "key")[2], [("click", 50, 50, "left")])
check("enter in a chat is yours", play(watch([key("enter", {**CHR, "title": "WhatsApp"})]), win={**CHR, "title": "WhatsApp"})[2], [])
check("delete key is yours", play(watch([key("delete")]))[2], [])
check("terminal is yours", play(watch(typed("dir")), win={**NOTE, "title": "Windows PowerShell"})[2], [])
n = [0]
def stop(): n[0] += 1; return n[0] > 3
check("Esc", (lambda r: (r[0], len(r[2]) < 3))(play(job, stop=stop)), (False, True))
check("lines", showme.lines(job)[:2], ["1. Notepad: Click New", "2. Type \u201cHello\u201d"])

# ---- somebody plays with Right Ctrl
import queue, buddy
def keys(times, hold=0.1, other=()):
    """Presses at these moments; gives what reached him."""
    b = types.SimpleNamespace(command_vk=0xA3, held=None, presses=[], key_off=0.0, scolded=(0.0, 0), taps=(0, 0.0), jobs=queue.Queue(), scold="scold")
    through = []
    for t in times:
        if not buddy.Buddy.pestering(b, True, t):
            b.held = 0xA3; through.append(t)
            if t in other: b.presses.pop()
        if not buddy.Buddy.pestering(b, False, t + hold): b.held = None
    return b, through, [x[2] for x in list(b.jobs.queue)]
b, went, said = keys([i * 0.5 for i in range(12)]); check("toggling: told once, then nothing", (len(went), said), (4, ["scold"]))
check("toggling: off until it is left alone", (buddy.Buddy.pestering(b, True, 24.0), buddy.Buddy.pestering(b, False, 30.0), buddy.Buddy.pestering(b, True, 50.0)), (True, True, False))
check("slow toggling", keys([i * 3.0 for i in range(9)])[2], ["scold"])
check("two taps (keep listening), twice", keys([0, .3, 4, 4.3])[2], [])
check("five questions in two minutes", keys([i * 25.0 for i in range(5)], hold=3)[2], [])
check("Ctrl+C eight times", keys([i * 0.6 for i in range(8)], other={i * 0.6 for i in range(8)})[2], [])
b.scolded = (40.0, 1); b.key_off = 0
for i in range(5): buddy.Buddy.pestering(b, True, 100 + i * .4)
check("again soon after: off for a minute", (b.scolded[1], round(b.key_off - 101.6)), (2, 60))
r = []; f = types.SimpleNamespace(voice=types.SimpleNamespace(stop=lambda: None), reply=lambda s, **k: r.append((s, k)), scolded=(1, 1)); buddy.Buddy.scold(f)
check("what he says", ("annoying" in r[0][0], r[0][1]["then_sleep"]), (True, True))

print(f"{ok}/{ok + bad} passed"); sys.exit(bool(bad))
