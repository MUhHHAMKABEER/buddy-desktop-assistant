"""Play made-up speech into the listening code, faster than real time.

Run both parts:  .venv/Scripts/python.exe test_listening.py 1   and   ... test_listening.py 2

Checks that a whole sentence is kept, and that he stops after listen_seconds with no words, even in a noisy room.
"""

import json
import os
import queue
import sys
import threading
import time
from pathlib import Path

import numpy as np

import buddy
import tts
from assistant import TARGET_RATE as RATE

cfg = json.loads((Path(__file__).parent / "config.json").read_text(encoding="utf-8"))
voice = tts.Voice({"voice_name": "alan"}, None, None)
while voice.engine is None:
    time.sleep(0.1)
rng = np.random.default_rng(1)


def say(text):
    a, r = voice.make(text)
    n = int(len(a) * RATE / r)
    return np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32) * 0.6


def room(seconds, level=0.0008):
    return rng.normal(0, level, int(RATE * seconds)).astype(np.float32)


from vosk import KaldiRecognizer, Model, SetLogLevel  # noqa: E402
SetLogLevel(-1)
model = Model(str(buddy.VOSK_MODEL))


def listen(audio, follow=False, state="", dictating=False, thinks=0.0):
    """(seconds from start until he stopped, audio he kept or None)"""
    b = buddy.Buddy.__new__(buddy.Buddy)
    b.cfg, b.state, b.mem, b.cap, b.tape, b.clap, b.claps, b.expect, b.keep = cfg, "idle", {}, None, None, False, [], None, False
    b.gate, b.gate_max, b.listen_seconds, b.wake_words, b.saying = cfg["mic_gate"], cfg["mic_gate_max"], cfg["listen_seconds"], ["buddy"], ""
    b.mic_q, b.jobs, b.level = queue.Queue(), queue.Queue(), 0
    b.rec, b.stopper = KaldiRecognizer(model, RATE), KaldiRecognizer(model, RATE)
    b.greeting, b.strays, b.turn, b.pending, b.leak, b.last_said, b.talked, b.bars, b.hearing = False, 0, 0, None, 0.0, None, None, (0.0,) * 4, buddy.Bars()
    b.over, b.over_at, b.over_from, b.over_loud = buddy.deque(maxlen=80), 0.0, 0.0, 0.0
    b.ear, b.pace, b.cut, b.over_text = buddy.ear.Ear(model, RATE, ["buddy"]), buddy.pace.Pace(), None, ""
    b.mic_again = sys.exit                                    # the recording is over
    b.say_timer, b.follow_up, b.sleep_after, b.hushed, b.following, b.announcing, b.agent = None, False, False, False, False, False, None
    at = [0.0]                                                # dictating: True, or how many seconds of the recording another app has the microphone
    b.desk = type("D", (), {"mic_taken": lambda s: dictating if isinstance(dictating, bool) else at[0] < dictating})()
    if state:
        b.state, b.saying = state, "here is the weather for today"
    b.ui = type("U", (), {"set": lambda s, **k: None})()
    b.sfx = type("S", (), {"play": lambda s, n: None})()
    b.voice = type("V", (), {"busy": lambda s: b.state == "reply", "hush": lambda s: None, "stop": lambda s: None})()
    ended, start, stopped = threading.Event(), time.time(), []
    b.rest = lambda: (stopped.append("quiet"), setattr(b, "state", "off"), ended.set())
    if thinks:                                                # stays busy with it, as in real life: you may go on talking
        b.jobs.put = lambda job: stopped.insert(0, job[2])
        threading.Timer(len(audio) / RATE / 20 + 4, ended.set)
    else:
        b.jobs.put = lambda job: (stopped.append(job[2]), setattr(b, "state", "off"), ended.set())
    if follow:
        b.start_capture(follow=True)
        b.chirp_until = start
    real, clock = b.capture_block, []
    b.capture_block = lambda a, now, loud: (clock.append(now - start), real(a, now, loud))
    class Sound(queue.Queue):
        def get(self, *a, **k):
            got = super().get(*a, **k)
            at[0] = got[0] - start
            return got
    b.mic_q = Sound()
    for i in range(0, len(audio), 800):
        b.mic_q.put((start + i / RATE, audio[i:i + 800]))
    threading.Thread(target=b.wake_loop, daemon=True).start()
    while not ended.wait(0.3) and not b.mic_q.empty():        # until he decides, or the recording is used up
        pass
    ended.wait(0.5)
    return (clock[-1] if clock else None), (stopped[0] if stopped else None)


bad = 0


def check(label, ok, detail):
    global bad
    bad += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {label}: {detail}", flush=True)


def sentences():
    rest = say("what is happening in Claude right now")
    for label, audio, at_least in (
            ("name and command in one breath", [say("Buddy, what is happening in Claude right now?")], 2.0),
            ("a pause after the name", [say("Buddy"), room(1.0), rest], len(rest) / RATE),
            ("a pause in the middle", [say("Buddy, open Chrome"), room(0.5), say("and search for cats")], 2.4)):
        end, kept = listen(np.concatenate([room(1.5), *audio, room(4)]))
        secs = len(kept) / RATE if isinstance(kept, np.ndarray) else 0
        check(label, secs >= at_least, f"kept {secs:.1f}s, needed {at_least:.1f}s")
    end, kept = listen(np.concatenate([room(1), say("the weather is nice today"), room(2)]))
    check("talking without his name", kept is None and end is None, "ignored" if kept is None else "woke up")


def words(*parts, gap, speed=1.0):
    """The parts with a pause between each. speed: 1.4 = said that much faster."""
    out = []
    for p in parts:
        x = say(p)
        loud = np.flatnonzero(np.abs(x) > 0.02)
        x = x[max(0, loud[0] - 400):loud[-1] + 400]
        if speed != 1.0:
            x = np.interp(np.arange(0, len(x), speed), np.arange(len(x)), x).astype(np.float32)
        out += [x, room(gap)]
    return np.concatenate(out[:-1])


def pace_of_speech():
    for label, audio in (("slow, a second between the words", words("Buddy", "open", "the", "downloads", "folder", gap=1.0)),
                         ("slow, half a second", words("Buddy", "remind", "me", "to", "call", "my", "brother", "tomorrow", gap=0.5)),
                         ("thinks in the middle", words("Buddy, set a timer", "for twenty minutes", gap=1.7)),
                         ("thinks after a small word", words("Buddy, search YouTube for", "funny cat videos", gap=2.0)),
                         ("fast", words("Buddy, open GitHub and show me my profile", gap=0, speed=1.35)),
                         ("fast, no breath after the name", words("Buddy bring Chrome back to my original screen", gap=0, speed=1.25))):
        end, kept = listen(np.concatenate([room(1.5), audio, room(5)]))
        secs = len(kept) / RATE if isinstance(kept, np.ndarray) else 0
        wait = (end - 1.5 - len(audio) / RATE) if end else 0
        check(label, secs >= len(audio) / RATE - 0.25 and wait < 3.0, f"kept {secs:.1f}s of {len(audio) / RATE:.1f}s, done {wait:.1f}s after the last word")
    whole = words("Buddy, open the downloads folder", "and then open the calculator", gap=1.7)
    end, kept = listen(np.concatenate([room(1.5), whole, room(5)]), thinks=1)
    secs = len(kept) / RATE if isinstance(kept, np.ndarray) else 0
    check("goes on after he thought it was over", secs >= len(whole) / RATE - 0.25, f"kept {secs:.1f}s of {len(whole) / RATE:.1f}s")


def knock():
    return np.concatenate([rng.normal(0, 0.6, 130), np.zeros(1470)]).astype(np.float32)


def called_any_time():
    for _ in range(4):                                       # the made-up voice sometimes swallows the name: then another take
        me = words("Buddy, what time is it", gap=0)
        if isinstance(listen(np.concatenate([room(1.5), me, room(4)]))[1], np.ndarray):
            break
    for label, state in (("while he talks", "reply"), ("while he thinks", "think"), ("while he works", "agent")):
        end, kept = listen(np.concatenate([room(1.5), me, room(4)]), state=state)
        check(f"called {label}", isinstance(kept, np.ndarray), "listens" if isinstance(kept, np.ndarray) else "did not hear it")
    for label, text, want in (("spoken about, in a dictation", "and then it should move buddy to the other screen when I look at it", False), ("called during a dictation", "hey buddy, what time is it", False)):
        end, kept = listen(np.concatenate([room(1.5), words(text, gap=0), room(4)]), dictating=True)
        check(label, isinstance(kept, np.ndarray) == want, "listens" if isinstance(kept, np.ndarray) else "stays quiet")
    call = np.concatenate([room(1.5), me, room(4)])
    for label, sound, state, until, want in (("called while he talks, another app has the microphone", call, "reply", 99, False), ("called while he works, another app has the microphone", call, "agent", 99, False),
                                             ("clapped, another app has the microphone", np.concatenate([room(1), knock(), room(0.25), knock(), room(4)]), "", 99, False),
                                             ("called again when the microphone is free", np.concatenate([call, call]), "", len(call) / RATE, True)):
        end, kept = listen(sound, state=state, dictating=until)
        check(label, isinstance(kept, np.ndarray) == want, "listens" if isinstance(kept, np.ndarray) else "stays quiet")


def silences():
    for label, audio in (("silence", room(8)), ("a noisy room", room(8, 0.03)),
                         ("knocks and bangs", np.concatenate([np.concatenate([room(0.9), room(0.1, 0.3)]) for _ in range(8)]))):
        end, kept = listen(audio, follow=True)
        check(f"{label} while listening", isinstance(kept, str) and cfg["listen_seconds"] - 0.2 < end < cfg["listen_seconds"] + 0.5, f"stopped after {end:.1f}s")
    end, kept = listen(np.concatenate([room(3), say("open my downloads folder"), room(3)]), follow=True)
    check("an answer after three seconds", isinstance(kept, np.ndarray), "kept" if isinstance(kept, np.ndarray) else str(kept))
    knock = np.concatenate([rng.normal(0, 0.6, 130), np.zeros(1470)]).astype(np.float32)
    for label, audio, want in (("two claps", np.concatenate([room(1), knock, room(0.25), knock, room(1)]), True),
                               ("one clap", np.concatenate([room(1), knock, room(1.5)]), False),
                               ("typing", np.concatenate([np.concatenate([knock * 0.2, room(0.1)]) for _ in range(12)]), False),
                               ("talking", say("so then I told them we should go there tomorrow"), False)):
        b = buddy.Buddy.__new__(buddy.Buddy)
        b.claps = []
        got = any(b.clapped(audio[i:i + 800], i / RATE) for i in range(0, len(audio) - 800, 800))
        check(f"{label} {'wakes him' if want else 'does not wake him'}", got == want, "woke" if got else "ignored")


if __name__ == "__main__":
    part = sys.argv[1] if len(sys.argv) > 1 else ""
    for n, run in enumerate((sentences, silences, pace_of_speech, called_any_time), 1):
        if part in ("", str(n)):
            run()
    print("all passed" if not bad else f"{bad} failed", flush=True)
    os._exit(1 if bad else 0)
