"""The internet is gone: what he says, which network you mean, waiting for one that isn't there yet.

.venv/Scripts/python.exe test_wifi.py      (made-up networks; your Wi-Fi isn't touched)
"""
import sys
import threading
import time
import types

import buddy
import internet
import wifi

bad = total = 0


def check(name, got, want=True):
    global bad, total
    total += 1
    if got != want:
        bad += 1
        print(f"FAIL  {name}\n      got {got!r}\n      want {want!r}")


net = lambda name, signal=50, known=True, here=False: {"name": name, "profile": name if known else "", "signal": signal, "locked": True, "here": here}
HERE = [net("SAMIR", 90), net("Office EXT", 83), net("Pixel 7 pro XL", 60), net("Garden House", 31, False), net("FARHAN", 29, False)]
KNOWN = ["SAMIR", "Office EXT", "Pixel 7 pro XL", "GREEN TREE 5G", "GREEN TREE", "Rivertown", "Nokia 10A", "Ali", "BLACK", "Bluebird", "Co-work", "Corner Cafe", "C1"]


def ask(t, active=True, here=HERE):
    w = wifi.asked(buddy.commands.normalize(t), here, KNOWN, active)
    return w and (w["do"], *([w["net"]["name"]] if "net" in w else []), *([w["name"], w["seconds"]] if w["do"] == "wait" else []))


for t, want in {
    "Samir": ("join", "SAMIR"), "Sameer.": ("join", "SAMIR"), "connect to Samir": ("join", "SAMIR"), "the first one": ("join", "SAMIR"), "number two": ("join", "Office EXT"), "two": ("join", "Office EXT"), "the third one please": ("join", "Pixel 7 pro XL"),
    "Connect me to Office ext": ("join", "Office EXT"), "Office": ("join", "Office EXT"), "pixel seven pro XL": ("join", "Pixel 7 pro XL"), "the pixel one": ("join", "Pixel 7 pro XL"), "I want to connect to the Pixel 7": ("join", "Pixel 7 pro XL"),
    "Farhan": ("join", "FARHAN"), "garden house": ("join", "Garden House"), "the strongest one": ("join", "SAMIR"), "the last one": ("join", "FARHAN"), "use the second one": ("join", "Office EXT"), "connect to the wifi named Samir": ("join", "SAMIR"),
    "wait": ("wait", "", None), "wait ten seconds": ("wait", "", 10), "refresh": ("wait", "", None), "refresh after 10 seconds": ("wait", "", 10), "wait for ten seconds and refresh": ("wait", "", 10), "ten seconds": ("wait", "", 10), "wait a minute": ("wait", "", 60),
    "wait half a minute": ("wait", "", 30), "wait for Rivertown": ("wait", "Rivertown", None), "wait for River town": ("wait", "Rivertown", None), "green tree 5G": ("wait", "GREEN TREE 5G", None), "connect to green tree": ("wait", "GREEN TREE", None),
    "wait 10 seconds, a new internet will appear and its name is Nokia 10A, connect to that": ("wait", "Nokia 10A", 10), "refresh after ten seconds and connect to Ali": ("wait", "Ali", 10), "when Bluebird appears connect to it": ("wait", "Bluebird", None),
    "a new internet will appear named Galaxy and connect to that": ("wait", "galaxy", None), "wait for the network called Bilal phone": ("wait", "bilal phone", None),
    "no": ("no",), "never mind": ("no",), "leave it": ("no",), "which ones are there": ("list",), "show me the networks": ("list",), "what are the names again": None,
    # something else altogether
    "open the calculator": None, "play some music": None, "what time is it": None, "show me my activity": None, "remind me in ten minutes to call Ali": None, "take a screenshot": None, "set a timer for ten minutes": None, "switch to Chrome": None,
    "tell me a joke": None, "volume up": None, "go to sleep": None,
}.items():
    if t != "what are the names again":
        check(t, ask(t), want)
for t, want in {
    "connect to Samir": ("join", "SAMIR"), "connect to the Office wifi": ("join", "Office EXT"), "switch to the wifi Samir": ("join", "SAMIR"), "wait for the Rivertown network and connect to it": ("wait", "Rivertown", None),
    "connect me to the home wifi": None, "connect my phone": None, "two": None, "yes": None, "no": None, "wait": None, "wait ten seconds": None, "Samir": None, "message Samir that the wifi is slow": None, "refresh": None, "call Ali": None, "switch to Black": None,
    "show me the available networks": None, "take a note that the wifi is slow": None, "what internet am I connected to": None, "open Claude": None, "join the meeting": None, "connect the speaker": None,
}.items():
    check(f"not asked before: {t}", ask(t, False), want)
check("one network: yes", ask("yes", here=HERE[:1]), ("join", "SAMIR"))
check("several: yes is no answer", ask("yes"), None)
check("number too high", ask("number nine"), None)

Q = internet.question
check("says it", Q("gone", internet.listing(HERE, True), "Sam"), "Sam, the internet is disconnected. These are here: Samir, Office EXT and Pixel 7 pro XL. Which one do you want?")
check("one known", Q("gone", HERE[:1]), "The internet is disconnected. I can connect to Samir. Shall I?")
check("none known", Q("gone", HERE[3:]), "The internet is disconnected. I can see Garden House and Farhan, but they need a password. Pick one, or tell me to wait for another.")
check("nothing", Q("gone", []), "The internet is disconnected. I can't see any Wi-Fi here. Tell me to refresh, or which one to wait for.")
check("switched off", Q("gone", [], "Sam", True), "Sam, the internet is disconnected, because Wi-Fi is switched off.")
check("connected without internet", Q("dead", HERE[1:2], "", False, "SAMIR"), "The internet stopped working. You're still on Samir. I can connect to Office EXT. Shall I?")
check("list: known first", [x["name"] for x in internet.listing([net("x", 99, False), net("a", 10), net("b", 20, here=True)], True)], ["a", "x"])


# ---- the whole conversation, with a stand-in Wi-Fi and a fast clock
class Air:
    def __init__(s): s.near, s.joined, s.works, s.switched_off = list(HERE), [], True, False
    def look(s, fresh=True): return s.near
    def known(s): return KNOWN
    def off(s): return s.switched_off
    def join(s, profile):
        s.joined.append(profile)
        if s.works:
            b.desk.state = {"net": 4, "online": True, "netname": profile}
        return s.works


real_sleep = time.sleep
SPEED = 40
start = time.time()
fast = types.SimpleNamespace(time=lambda: start + (time.time() - start) * SPEED, sleep=lambda s: real_sleep(s / SPEED))
internet.time = fast
opened = []
internet.os = types.SimpleNamespace(startfile=opened.append)


def fresh():
    global b
    b = object.__new__(buddy.Buddy)
    b.told, b.cfg, b.mem, b.turn, b.state, b.cap = [], {}, {"call_me": "Sam"}, 1, "idle", None
    b.local = threading.local()
    b.pending = b.expect = b.options = None
    b.voice = types.SimpleNamespace(busy=lambda: False)
    b.desk = types.SimpleNamespace(state={"net": 4, "online": True})
    b.ui = types.SimpleNamespace(sheet=None)
    b.ui.set = lambda **k: b.ui.__dict__.update(sheet=k["sheet"]) if "sheet" in k else None
    b.on_phone = lambda: False
    b.start_net()
    b.wifi = Air()

    def speak(text, *a, **k):
        b.told.append(text)
        b.state = "idle"
    b.announce = b.reply = speak


def until(what, seconds=400):
    end = fast.time() + seconds
    while fast.time() < end:
        if what():
            return True
        real_sleep(0.01)
    return False


fresh()
threading.Thread(target=b.net_watch, daemon=True).start()
fast.sleep(25)
check("all fine: says nothing", b.told, [])
b.desk.state = {"net": -1, "online": False}
fast.sleep(2)
b.desk.state = {"net": 4, "online": True}
fast.sleep(10)
check("gone for a moment only: says nothing", b.told, [])
b.desk.state = {"net": -1, "online": False}
check("gone: tells you", until(lambda: b.told), True)
check("gone: your name and the networks", b.told[:1], ["Sam, the internet is disconnected. These are here: Samir, Office EXT and Pixel 7 pro XL. Which one do you want?"])
check("gone: on the card", [r[:2] for r in b.ui.sheet["networks"]], [("Samir", True), ("Office EXT", True), ("Pixel 7 pro XL", True), ("Garden House", False), ("Farhan", False)])
fast.sleep(200)
check("gone: only once", len(b.told), 1)
b.net_talk = (fast.time(), b.net_talk[1])
check("you answer", b.net_request("the second one"), True)
check("joined", until(lambda: len(b.told) > 1) and (b.wifi.joined, b.told[-1]), (["Office EXT"], "Connected to Office EXT. The internet is back."))
check("card gone", b.ui.sheet, None)
check("settled: numbers mean other things again", b.net_request("the second one"), False)

fresh()
b.desk.state = {"net": -1, "online": False}
b.wifi.near = HERE[3:]
b.net_offer("gone")
b.net_request("wait ten seconds a new internet will appear and its name is rivertown connect to that")
check("waits for a name", (b.told[-1], b.ui.sheet["note"]), ("Okay, I'm waiting for Rivertown. I'll connect as soon as it shows up.", "Waiting for Rivertown\u2026"))
fast.sleep(15)
check("not there yet: joins nothing", b.wifi.joined, [])
b.wifi.near = HERE[3:] + [net("Rivertown", 70)]
check("appears: joined", until(lambda: "Connected to Rivertown. The internet is back." in b.told) and b.wifi.joined, ["Rivertown"])

fresh()
b.desk.state = {"net": -1, "online": False}
b.wifi.near = HERE[3:]
b.net_offer("gone")
b.net_request("refresh after 10 seconds")
check("looks again later", b.told[-1], "Okay, I'll look again in 10 seconds.")
b.wifi.near = HERE[2:]
check("tells what is new", until(lambda: len(b.told) > 2) and b.told[-1], "New here: Pixel 7 pro XL. Which one do you want?")
b.net_request("wait for Bluebird")
b.net_request("number one")
check("changed your mind while waiting", until(lambda: b.told[-1].startswith("Connected")) and b.wifi.joined, ["Pixel 7 pro XL"])

fresh()
b.desk.state = {"net": -1, "online": False}
b.net_offer("gone")
b.net_request("wait for Bluebird")
check("never appears: asks", until(lambda: "didn't show up" in b.told[-1]), True)
b.net_request("garden house")
check("unknown network: you type the password", (opened, b.told[-1], b.wifi.joined), (["ms-availablenetworks:"], "Garden House needs its password. Type it in the list I opened. I never handle passwords.", []))
b.wifi.works = False
b.net_request("Samir")
check("can't get in: asks again", until(lambda: "couldn't get into Samir" in b.told[-1]) and b.told[-1].endswith("Which one do you want?"), True)
b.net_request("never mind")
check("leave it", (b.told[-1], b.ui.sheet), ("Okay, staying offline.", None))
b.pending = (lambda: None, time.time())
b.net_talk = (fast.time(), HERE[:1])
check("another question waits for your yes", b.net_request("yes"), False)
print(f"{total - bad}/{total} passed")
sys.stdout.flush()
buddy.os._exit(1 if bad else 0)
