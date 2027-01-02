"""Bluetooth: what it is, when he shows it, and what you can ask. Made-up devices; nothing is connected or changed."""
import sys
import commands, paired as p
ok = bad = 0
def check(what, got, want=True):
    global ok, bad
    if got == want: ok += 1
    else: bad += 1; print("FAIL ", what, "\n      got", got, "\n      want", want)
H = "Communication.Headset.Bluetooth"
for name, want in {"Birch Buds 3": "buds", "Galaxy Buds2 Pro": "buds", "AirPods Pro": "buds", "Sam's AirPods": "buds", "AirPods Max": "over", "WF-1000XM5": "buds", "WH-1000XM5": "over", "Maple AirDots 3": "buds", "Pixel Buds A-Series": "buds",
                   "Bose QC35 II": "over", "Bose QuietComfort Earbuds": "buds", "Beats Studio Buds": "buds", "Beats Studio3": None, "TWS i12": "buds", "Soundcore Liberty 4 earphones": "buds", "P47 Wireless Headphones": "over", "JBL Over-Ear": "over"}.items():
    if want: check("ear: " + name, p.kind(name, H, 0x240404), (want, True))
check("the name doesn't say: not sure", p.kind("SWAN 4", H, 0x340404), ("over", False))
check("told once", p.kind("SWAN 4", H, 0x340404, {"SWAN 4": "buds"}), ("buds", True))
for got, want in ((("M1", "Input.Mouse", 0), "mouse"), (("K", "Input.Keyboard", 0), "keyboard"), (("Budget Mouse", "Input.Mouse", 0), "mouse"), (("Phone", "", 0x5A020C), "phone"), (("Box", "", 0x240414), "speaker"), (("X", "", 0x2540), "keyboard"), (("X", "", 0x2580), "mouse"),
                  (("BT Mouse", "Unknown", 0), "mouse"), (("Thing", "Unknown", 0), "other"), (("Pad", "Input.Gaming", 0), "gamepad"), (("My Speaker", "", 0), "speaker")): check(f"{got}", p.kind(*got), (want, True))
# ---- noticing
devs = {"A": {"name": "Birch Buds 3", "category": H, "class": 0x240404}, "B": {"name": "SWAN 4", "category": H, "class": 0x340404}, "M": {"name": "M1", "category": "Input.Mouse", "class": 0}}
on, charge, came = {"A": False, "B": True, "M": False}, {"A": None, "B": 50, "M": 90}, []
name_of = lambda d: next(a for a, x in devs.items() if x is d)
logs = []
w = p.Watch(lambda *a: came.append(a), lambda: {}, logs.append, lambda: dict(devs), lambda d: on[name_of(d)], lambda a: charge[a])
w.look(0); w.look(1); check("already connected at the start: no news", came, [])
on["A"] = True; w.look(2); check("connects: shown at once", came, [("Birch Buds 3", "buds", True, None)])
w.look(3); check("once", len(came), 1)
charge["A"] = 80; w.look(4); w.look(5); check("battery a little later", came[1:], [("Birch Buds 3", "buds", True, 80)])
on["A"] = False; w.look(6); on["A"] = True; w.look(8); check("a short drop is no news", len(came), 2)
on["A"] = False; w.look(40); on["A"] = True; w.look(60); check("later again", came[-1], ("Birch Buds 3", "buds", True, 80))
n_ = len(came); on["M"] = True; w.look(61); on["M"] = False; w.look(300); on["M"] = True; w.look(301); check("a mouse that wakes up: not every time", len(came), n_ + 1)
charge["B"] = None; on["B"] = False; w.look(400); on["B"] = True; w.look(430); check("not sure: says so", came[-1], ("SWAN 4", "over", False, None))
w.look(440); charge["B"] = 10; w.look(441); check("battery much later: not any more", came[-1][3], None)
devs["N"] = {"name": "New Buds", "category": H, "class": 0}; on["N"], charge["N"] = True, 70; w.look(460); check("paired just now: shown", came[-1], ("New Buds", "buds", True, 70))
check("no names in the log", not any(d["name"] in l for l in logs for d in devs.values()))
check("now", sorted(w.now()), [("Birch Buds 3", "buds", 80), ("M1", "mouse", 90), ("New Buds", "buds", 70), ("SWAN 4", "over", 10)])
# ---- asking
N = commands.normalize
for s in ("what's connected?", "What is connected to Bluetooth?", "what's connected to my laptop", "show my bluetooth devices", "which headphones am I wearing?", "what headphones am I wearing", "What kind of headphones am I wearing right now?", "what bluetooth devices are connected", "what devices are connected"): check("asks: " + s, bool(p.NOW.fullmatch(N(s))))
for s in ("how much battery do my earbuds have?", "what's my headphone battery", "what is the battery of my mouse", "how much charge is left in my headphones", "my airpods battery", "headphones battery"): check("battery: " + s, bool(p.LEVEL.fullmatch(N(s))))
for s in ("how much battery do I have", "what's my battery", "open bluetooth settings", "what am I holding", "connect to the wifi", "what is connected to this idea", "play music on my headphones", "turn on bluetooth"): check("not: " + s, bool(p.NOW.fullmatch(N(s)) or p.LEVEL.fullmatch(N(s))), False)
for s, want in {"over my ears": "over", "they go over the ears": "over", "in my ears": "buds", "earbuds": "buds", "earphones": "buds", "full headphones": "over", "the big ones": "over", "in ear": "buds", "no idea": None}.items(): check("which: " + s, p.which(N(s)), want)
class B(p.Paired):
    def __init__(s, quiet=True): s.out, s.links, s.mem, s.expect, s.pending, s.q, s.paired = [], [], {}, None, None, quiet, w; s.ui = type("U", (), {"set": lambda _, **k: s.links.append(k.get("link"))})()
    def reply(s, t, **k): s.out.append(t)
    def quiet_moment(s): return s.q
    def expect_next(s, do, seconds=45, long=False): s.expect = do
    def remember(s, **k): s.mem.update(k)
    def background(s, _, do): do()
b = B(); b.paired_came("Birch Buds 3", "buds", True, 80); check("sure: only shown", (b.links, b.out), ([("buds", 80)], []))
b.paired_came("SWAN 4", "over", False, None); check("not sure: asks", (b.links[-1], "SWAN 4" in b.out[-1], b.expect is not None), (("over", None), True, True))
b.expect, do = None, b.expect; do("in my ears"); check("remembers", (b.mem["ear_kinds"], b.out[-1]), ({"SWAN 4": "buds"}, "Earbuds, got it."))
check("corrected later", (b.paired_request(N("these are headphones")), b.mem["ear_kinds"]), (True, {"SWAN 4": "over"}))
q = B(False); q.paired_came("SWAN 4", "over", False, None); check("busy: shown, not asked", (len(q.links), q.out), (1, []))
b.paired_request("what's my headphone battery"); check("battery said and shown", (b.out[-1], b.links[-1]), ("80 percent.", ("buds", 80)))
b.paired_request("show my bluetooth devices"); check("list", "Birch Buds 3, earbuds, 80 percent" in b.out[-1]); check("something else", b.paired_request("open chrome"), False)
check("earbuds are drawn", p.buds(32).getchannel("A").getextrema(), (0, 255))
real = p.devices(); check("the real list can be read", isinstance(real, dict)); [p.connected(d) for d in real.values()]
print(f"{ok}/{ok + bad} passed"); sys.exit(bool(bad))
