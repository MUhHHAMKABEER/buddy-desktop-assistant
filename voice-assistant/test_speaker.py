"""The loudspeaker is opened once and used again. A stand-in for the sound library: nothing is heard."""
import os, sys, tempfile, threading, time, types, wave
import numpy as np
import speaker as s
ok = bad = 0
def check(what, got, want=True):
    global ok, bad
    if got == want: ok += 1
    else: bad += 1; print("FAIL ", what, "\n      got", got, "\n      want", want)
made, where = [], [(1, 0)]
class Out:
    def __init__(o, samplerate, **k): o.rate, o.on, o.shut, o.got, o.dead = samplerate, False, False, 0, False; made.append(o)
    def start(o):
        if o.dead or o.shut: raise RuntimeError("gone")
        o.on = True
    def stop(o): o.on = False
    def close(o): o.shut = True
    def write(o, a): o.got += len(a); time.sleep(len(a) / o.rate / 20)
s.sd = types.SimpleNamespace(OutputStream=Out); s._speakers = lambda: where[0]
def say(rate=24000):
    with s.line(rate) as o: o.write(np.zeros((100, 1))); return o
a = say(); check("the same line again and again", (all(say() is a for _ in range(50)), len(made), a.on, a.shut), (True, 1, False, False))
b = say(22050); check("another rate: a line of its own, both stay", (b is not a, say() is a, say(22050) is b, len(made)), (True, True, True, 2))
with s.line(24000) as one, s.line(24000) as two: check("two at once", one is not two)
check("... and both are kept", (len(made), len(s._free)), (3, 3)); where[0] = (2, 1); c = say(); check("earbuds came: a new line, the old ones closed", (c in made[:3], [x.shut for x in made[:3]]), (False, [True] * 3))
c.dead = True; d = say(); check("the line died: another one, the sound is still heard", (d is not c, d.got, c.shut), (True, 100, True))
try:
    with s.line(24000) as o: raise ValueError
except ValueError: pass
check("something broke in the middle: that line is not used again", (o.shut, s._used, say() is not o), (True, 0, True))
def fails(**k): raise RuntimeError("no loudspeaker")
s.forget(); s.sd.OutputStream = fails
try: say(); got = "no error"
except RuntimeError: got = "error"
check("no loudspeaker: the error arrives, nothing stays counted", (got, s._used), ("error", 0)); s.sd.OutputStream = Out
e = say(); check("forget: closed", (s.forget(), e.shut, s._free), (True, True, []))
with s.line(24000): check("... not while something sounds", s.forget(0.1), False)
n = len(made); logs = []; ts = [threading.Thread(target=lambda: [say() for _ in range(30)]) for _ in range(6)]; [t.start() for t in ts]; [t.join() for t in ts]; check("six at the same time, 30 times each: a handful of lines", (s._used, len(s._free) <= 4, len(made) - n < 60), (0, True, True))
def wav(name, seconds):                                       # the real ones are only made when he starts
    path = os.path.join(box.name, name)
    with wave.open(path, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050); w.writeframes(bytes(2 * int(22050 * seconds)))
    return path
box = tempfile.TemporaryDirectory(); short, long = wav("short.wav", 0.4), wav("long.wav", 4)
s.forget(); n = len(made); s.play(short, logs.append); time.sleep(0.4); check("a short sound", (len(made) - n, made[-1].got > 1000, logs, len(s._free)), (1, True, [], 1)); s.play(long, logs.append); time.sleep(0.05); s.play(short, logs.append); time.sleep(0.6); check("a newer one takes its place", s._used, 0); s.play(os.path.join(box.name, "none.wav"), logs.append); time.sleep(0.1); check("a sound that isn't there: a line in the log, no crash", len(logs), 1)
print(f"{ok}/{ok + bad} passed"); sys.exit(bool(bad))
