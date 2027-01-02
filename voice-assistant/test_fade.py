"""How he stops talking: he trails off. The loudspeaker is a list here, nothing is heard."""
import sys, threading, time, types
import numpy as np
import speaker, tts
ok = bad = 0
def check(what, got, want=True):
    global ok, bad
    if got == want: ok += 1
    else: bad += 1; print("FAIL ", what, "\n      got", got, "\n      want", want)
RATE = 24000
class Out:
    def __init__(s, **k): s.heard, s.aborted = [], False; outs.append(s)
    def __enter__(s): return s
    def __exit__(s, *a): pass
    def write(s, a):
        s.heard.append((voice.gen, a[:, 0].copy())); time.sleep(len(a) / RATE)
    def abort(s): s.aborted = True
    def start(s): pass
    def stop(s): pass
    def close(s): pass
outs = []; speaker.sd = types.SimpleNamespace(OutputStream=Out); tts.louder = lambda a, v: a
def talk(piece, slow, stop, after=0.6):
    """He talks in pieces this long (s), made this slowly, and is stopped. Returns what was heard after that, and whether it broke off."""
    global voice
    speaker.forget()
    voice = tts.Voice.__new__(tts.Voice)
    voice.cfg, voice.log, voice.on_start, voice.on_done, voice.bars = {}, lambda *_: None, lambda: None, lambda: done.append(1), (0,) * 4
    voice.gen, voice.speaking, voice.quiet_until, voice.gaps, voice.soft = 0, False, 0.0, 0, (-1, 0.0)
    made = []
    def pieces(text):
        for i in range(int(4 / piece)):
            time.sleep(piece * slow); made.append(1)
            yield np.sin(np.arange(int(RATE * piece)) * 0.06).astype(np.float32), RATE
    voice.pieces = pieces; done.clear(); voice.say("x" * 40); time.sleep(after); stop(voice); time.sleep(1.0); n = len(made); time.sleep(0.2)
    return np.concatenate([a for g, a in outs[-1].heard if g] or [np.zeros(0, np.float32)]), outs[-1].aborted, len(made) == n
done = []
for name, piece, slow in (("small pieces", 0.08, 0.3), ("long pieces", 1.5, 0.05), ("a busy laptop", 0.08, 0.9)):
    for how, stop, most, least in (("you start talking", lambda v: v.hush(), 0.62, 0.30), ("stop", lambda v: v.stop(), 0.30, 0.15)):
        a, aborted, quiet = talk(piece, slow, stop); long = len(a) / RATE
        check(f"{name}, {how}: trails off ({long:.2f} s)", least <= long <= most)
        loud = [float(np.abs(x).max()) for x in np.array_split(a, 8)] if len(a) > 80 else [1]
        check(f"{name}, {how}: quieter and quieter, to nothing", (loud == sorted(loud, reverse=True), loud[0] > 0.9, loud[-1] < 0.1, aborted), (True, True, True, False))
        check(f"{name}, {how}: nothing more is made, and he isn't 'finished'", (quiet, done, voice.busy()), (True, [], False))
print(f"{ok}/{ok + bad} passed"); sys.exit(bool(bad))
