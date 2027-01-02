"""He only listens to you: reading the sentences, and who gets through.

.venv/Scripts/python.exe test_voice.py      (made-up voices; your own voice.json isn't touched)
"""
import glob
import os
import tempfile
import threading
import time
import types
import wave
from pathlib import Path

import numpy as np

import buddy
import commands
import voiceprint
import yourvoice

bad = total = 0
HERE = Path(__file__).parent


def check(name, got, want=True):
    global bad, total
    total += 1
    if got != want:
        bad += 1
        print(f"FAIL  {name}\n      got {got!r}\n      want {want!r}")


for t, want in {
    **dict.fromkeys(("learn my voice", "can you learn my voice", "recognize my voice", "set up my voice", "voice training", "I want to teach you my voice"), "learn"),
    **dict.fromkeys(("only listen to me", "listen only to me", "only listen to my voice", "listen to my voice only", "from now on only listen to me", "don't listen to other people", "stop listening to videos", "only answer to me", "I want you to only listen to me"), "only"),
    **dict.fromkeys(("listen to everyone", "listen to my friend", "you can listen to everyone again", "stop only listening to me", "answer to anyone"), "all"),
    **dict.fromkeys(("forget my voice", "delete my voice"), "forget"), **dict.fromkeys(("do you know my voice", "who is talking", "is this my voice", "are you only listening to me"), "know"),
    **dict.fromkeys(("change your voice", "listen to me", "listen to music", "listen to this song", "use the female voice", "what is a voice", "talk to me", "send a voice message", "play the voice", "who is that man", "turn up your voice", "remember my birthday"), None),
}.items():
    n = commands.normalize(t)
    got = next((k for k, p in (("forget", yourvoice._FORGET), ("all", yourvoice._ALL), ("know", yourvoice._KNOW), ("learn", yourvoice._LEARN), ("only", yourvoice._ONLY)) if p.fullmatch(n)), None)
    check(t, got, want)

# ---- a stand-in network: the first numbers of the sound say who it is, and how well
tmp = Path(tempfile.mkdtemp(prefix="buddytest"))
A, B = np.eye(256, dtype=np.float32)[0], np.eye(256, dtype=np.float32)[1]


def sound(who, like=1.0, long=3.0):
    return np.array([who, like, long], dtype=np.float32)


class Net:
    def ready(s): return True
    def of(s, a):
        side = np.eye(256, dtype=np.float32)[2 + int(a[2] * 10) % 50]
        return (A * a[1] + side * np.sqrt(1 - a[1] ** 2) if a[0] == 1 else B), float(a[2])


yourvoice.voiceprint = types.SimpleNamespace(Print=Net, FILE=tmp / "voice.json", RATE=16000, speech=lambda a: a[:0])
yourvoice.Known.__init__.__defaults__ = (tmp / "voice.json",)


def him():
    b = object.__new__(buddy.Buddy)
    b.told, b.cfg, b.mem, b.turn, b.state, b.gone = [], {}, {}, 1, "idle", 0
    b.local = threading.local()
    b.pending = b.expect = b.options = b.said = None
    b.ui = types.SimpleNamespace(sheet=None, bubble=None)
    b.ui.set = lambda **k: b.ui.__dict__.update(k)
    b.remember, b.on_phone = (lambda **k: b.mem.update(k)), (lambda: False)
    b.reply = lambda text, *a, **k: b.told.append(text)
    b.dismiss = lambda: setattr(b, "gone", b.gone + 1)
    b.ask_first = lambda q, do: (b.told.append(q), setattr(b, "pending", (do, time.time())))
    b.start_voice()
    return b


def speak(b, audio, text):
    """As the worker does it: first whose voice, then the words."""
    if b.someone_else(audio):
        return False
    if b.expect:
        fn, b.expect = b.expect[0], None
        b.ui.set(sheet=None)
        fn(text)
        return True
    return b.voice_request(commands.normalize(text)) or True


b = him()
check("unknown: listens to everyone", speak(b, sound(2), "hello there"), True)
speak(b, sound(1), "only listen to me")
check("starts with the first sentence", (b.ui.sheet["title"], b.ui.sheet["rows"][0][0]), ("Read this aloud (1 of 6)", yourvoice.READ[0][1]))
speak(b, sound(1), yourvoice.READ[0][1])
speak(b, sound(1), "something from a video about cats and dogs")
check("other words: once more", (b.told[-1], b.ui.sheet["title"]), ("Once more, please: read the sentence on the card.", "Read this aloud (2 of 6)"))
speak(b, sound(2), yourvoice.READ[1][1])
check("another voice: once more", b.told[-1].startswith("Once more"))
speak(b, sound(1, long=1.0), yourvoice.READ[1][1])
check("too short: once more", b.told[-1].startswith("Once more"))
for n in range(1, 6):
    speak(b, sound(1, 0.9, 3 + n / 10), yourvoice.READ[n][1])
check("done", (b.told[-1].startswith("Thank you. From now on I only listen to you."), b.expect, b.ui.sheet, len(b.known.read)), (True, None, None, 6))
check("kept: numbers only", (sorted(yourvoice.json.loads((tmp / "voice.json").read_text())), (tmp / "voice.json").stat().st_size < 40000), (["more", "read"], True))
b = him()                                                   # after a restart
check("after a restart: you", speak(b, sound(1, 0.7), "what time is it"), True)
check("after a restart: someone else", (speak(b, sound(2), "open chrome"), b.gone), (False, 1))
check("no word to a video", b.ui.bubble, None)
b.by_name = True
check("someone called his name: says how to get through", (speak(b, sound(2), "open chrome"), b.ui.bubble), (False, "That didn't sound like you. Click me or hold Right Ctrl to talk."))
check("called by name, a bit unlike you: fine", speak(b, sound(1, 0.4), "open chrome"), True)
b.by_name = False
check("without his name: no", speak(b, sound(1, 0.15), "open chrome"), False)
check("a short yes is let through", speak(b, sound(2, long=0.5), "yes"), True)
b.by_hand = True
check("clicked: anyone", speak(b, sound(2), "open chrome"), True)
b.by_hand = False
check("video while he talks: goes on", b.not_over_him([sound(2)]), True)
check("you while he talks", b.not_over_him([sound(1, 0.8)]), False)
before = len(b.known.more)
speak(b, sound(1, 0.4), "hm")
check("learns only from what is clearly you", len(b.known.more), before)
speak(b, sound(1, 0.9), "listen to everyone")
check("everyone", (speak(b, sound(2), "hello"), b.told[-1].startswith("Okay, I listen to everyone.")), (True, True))
speak(b, sound(1), "only listen to me")
check("only you again, without reading", (b.expect, speak(b, sound(2), "hello")), (None, False))
speak(b, sound(1, 0.9), "do you know my voice")
check("knows you", b.told[-1], "That's you. I only listen to you.")
speak(b, sound(1, 0.9), "learn my voice")
speak(b, sound(1, 0.9), "stop")
check("broken off: the old one stays", (b.enrolling, len(b.known.read), speak(b, sound(2), "hello")), (None, 6, False))
speak(b, sound(1, 0.9), "learn my voice")
b.expect = None                                             # five seconds of silence
check("silence during the reading: not open to everyone", speak(b, sound(2), "hello"), False)
speak(b, sound(1, 0.9), "forget my voice")
b.pending[0]()
check("forgotten", ((tmp / "voice.json").exists(), speak(b, sound(2), "hello")), (False, True))
tmp.rmdir()

# ---- the real network, with the sample voices on this laptop
clips = {}
for p in glob.glob(str(HERE / "voice-samples" / "pocket" / "*.wav")) + glob.glob(str(HERE / "voice-samples" / "1-*.wav")):
    w = wave.open(p)
    a = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, w.getnchannels()).mean(1) / 32768
    a = voiceprint.speech(np.interp(np.arange(0, len(a), w.getframerate() / 16000), np.arange(len(a)), a).astype(np.float32))
    clips[p] = [a[i:i + 40000] for i in range(0, len(a) - 30000, 40000)][:5]
clips = {k: v for k, v in clips.items() if len(v) >= 2}
if voiceprint.MODEL.is_file() and len(clips) > 2:
    net = voiceprint.Print()
    got = {k: [net.of(0.05 * x)[0] for x in v] for k, v in clips.items()}
    check("real: quiet or loud is the same voice", float(net.of(clips[p][0] * 0.02)[0] @ net.of(clips[p][0])[0]) > 0.9)
    wrong = missed = tried = mine_ = 0
    for k, v in got.items():                                # each voice in turn is "you"
        you = yourvoice.Known(tmp / "none.json")
        for i, e in enumerate(v):
            you.read = v[:i] + v[i + 1:]
            missed, mine_ = missed + (you.like(e) < you.limit()), mine_ + 1
        you.read = v
        others = [x for k2, v2 in got.items() if k2 != k for x in v2]
        wrong, tried = wrong + sum(you.like(x) >= you.limit() for x in others), tried + len(others)
    check(f"real: others get in {wrong} of {tried} times", wrong / tried <= 0.05)
    check(f"real: you are missed {missed} of {mine_} times", missed / mine_ <= 0.1)
    check("real: silence is nobody", net.of(np.zeros(32000, dtype=np.float32))[1] < yourvoice.SHORT)
print(f"{total - bad}/{total} passed")
os._exit(1 if bad else 0)
