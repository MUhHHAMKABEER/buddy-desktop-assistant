"""WhatsApp messages: counted, never read out.  Run: .venv\\Scripts\\python.exe -u test_messages.py"""
import time
import types

import commands
import messages as m

bad = total = 0


def check(name, got, want):
    global bad, total
    total += 1
    if got != want or type(got) is not type(want):
        bad += 1
        print(f"WRONG  {name}: got {got!r}, wanted {want!r}")


for texts, want in ((["Ali", "hello"], ("Ali", "hello")), (["Ali", "hello", "WhatsApp"], ("Ali", "hello")), (["WhatsApp", "Ali", "a", "b"], ("Ali", "a\nb")), (["Ali"], None), ([], None), ([None, "x"], None)):
    check(f"take {texts}", m.take(texts), want)
for chat, want in (("Ali", "Ali"), ("Ali Khan \U0001F60E", "Ali Khan"), ("~ noor", "noor"), ("Uni Group (3 messages)", "Uni Group"), ("+92 300 1234567", "a number you haven't saved"), ("\u0627\u0645\u06cc \u062c\u0627\u0646", "a chat with an Urdu name"), ("\U0001F602", "a chat without a name"), ("BSCS 5-A", "BSCS 5-A")):
    check(f"name {chat}", m.name_of(chat), want)
for counts, want in (({"Ali": 1}, "You got 1 WhatsApp message from Ali."), ({"Ali": 5}, "You got 5 WhatsApp messages from Ali."), ({"Ali": 1, "Uni Group": 4}, "You got 5 WhatsApp messages: 4 from Uni Group and 1 from Ali."),
                     ({"A": 1, "B": 2, "C": 3, "D": 4}, "You got 10 WhatsApp messages: 4 from D, 3 from C, 2 from B and 1 from A."),
                     ({"A": 9, "B": 5, "C": 4, "D": 2, "E": 1}, "You got 21 WhatsApp messages: 9 from A, 5 from B, 4 from C and 3 from 2 other chats.")):
    check(f"sentence {counts}", m.sentence(counts), want)

n = commands.normalize
for s in ("tell me when i get a whatsapp message", "notify me when a whatsapp message comes", "tell me about my messages", "tell me about my whatsapp messages again", "start reading my messages", "read my messages out loud", "turn on message updates"):
    check(f"on: {s}", m.asked(n(s)), True)
for s in ("stop reading my messages", "don't read my messages", "don't repeat my whatsapp messages", "stop telling me about whatsapp messages", "turn off message updates", "please stop checking my whatsapp messages", "stop notifying me about messages"):
    check(f"off: {s}", m.asked(n(s)), False)
for s, want in (("tell me about my whatsapp messages every hour", 60), ("tell me about my messages every 15 minutes", 15), ("check my whatsapp messages every thirty minutes", 30), ("tell me about my messages once an hour", 60), ("tell me about my whatsapp messages every half hour", 30),
                ("tell me about my messages every two hours", 120), ("every hour tell me about my whatsapp messages", 60), ("update me on my messages every 1 minute", 5)):
    check(f"how often: {s}", m.asked(n(s)), want)
for s in ("check my whatsapp messages", "any new messages", "message ali hello", "message ali that i will be there in 10 minutes", "tell ali i got his message", "tell ali i will message him in an hour", "read this aloud", "stop", "stop the music", "tell me about the latest news", "tell me when the download is finished",
          "remind me to drink water every 60 minutes", "set a timer for 30 minutes", "open whatsapp", "tell me a joke", "send a whatsapp message to ali", "don't send the message", "remind me to message ali in 30 minutes", "send ali a message saying see you in an hour"):
    check(f"neither: {s}", m.asked(n(s)), None)


class B:
    def __init__(s):
        s.hushed, s.state, s.cap, s.focus, s.mem, s.said, s.talked = False, "idle", None, None, {}, [], None
        s.voice = types.SimpleNamespace(busy=lambda: False)

    def announce(s, text, mood, private=False, silent=False): s.said.append((text, private, silent))


idle, full, lock = [5], [False], [False]
m.idle_seconds, m.busy_screen = lambda: idle[0], lambda: full[0]
SECRET = "the secret words of this message"


def run(change=lambda b: None, undo=lambda b: None, minutes=31, lots=(("Ali", SECRET), ("Ali", "Sara: " + SECRET), ("Sara", "ok"))):
    b = B()
    x = m.Messages(b, {}, lambda: lock[0], lambda *_: None)
    change(b)
    for t in lots:
        x.arrived(list(t))
    assert SECRET not in repr(vars(x)), "a message was kept"
    x.step(x.told + minutes * 60)
    first = list(b.said)
    undo(b)
    x.step(x.told + 31 * 60 if minutes > 30 and not first else x.told + 1)
    return first, b.said, sum(x.counts.values())


said = ("You got 3 WhatsApp messages: 2 from Ali and 1 from Sara.", True, False)
check("after 30 minutes, once", run(), ([said], [said], 0))
check("not before", run(minutes=29), ([], [], 3))
check("nothing came in: silent", run(lots=()), ([], [], 0))
check("a reaction is not a message", run(lots=(("G", 'Ali reacted \U0001F602 to "hi"'),)), ([], [], 0))
check("every hour when asked", run(lambda b: b.mem.update(message_minutes=60)), ([], [], 3))
for name, on, off in (("busy answering", lambda b: setattr(b, "state", "think"), lambda b: setattr(b, "state", "idle")), ("while you talk to him", lambda b: setattr(b, "cap", []), lambda b: setattr(b, "cap", None)),
                      ("focusing", lambda b: setattr(b, "focus", {"kind": "focus"}), lambda b: setattr(b, "focus", None)), ("locked", lambda b: lock.__setitem__(0, True), lambda b: lock.__setitem__(0, False)),
                      ("nobody there", lambda b: idle.__setitem__(0, 2000), lambda b: idle.__setitem__(0, 3))):
    check(f"held, then said: {name}", run(on, undo=off), ([], [said], 0))
for name, on in (("sent away", lambda b: setattr(b, "hushed", True)), ("quiet mode", lambda b: b.mem.update(quiet=True)), ("switched off", lambda b: b.mem.update(count_messages=False))):
    check(f"silent: {name}", run(on)[1:], ([], 0))
check("full screen: only shown", run(lambda b: full.__setitem__(0, True))[0], [(said[0], True, True)])
print(f"{total - bad}/{total} passed")
