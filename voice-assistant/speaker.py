"""The loudspeaker, opened once and kept.

Windows' sound engine on this laptop never gives back what it takes when a sound begins: about 9 handles for each one (measured on
2 January 2027; it held 53,000 after three days, from all programs together). A line that is stopped and started again costs nothing, so the lines
stay here and are used again. Two sounds at once get a line each.
"""

from __future__ import annotations

import ctypes
import threading
import time
import wave
from contextlib import contextmanager

import numpy as np
import sounddevice as sd

_free: list[tuple] = []                                        # (rate, which speakers, line) that nobody uses right now
_lock, _used = threading.Lock(), 0                             # _used: lines that are sounding right now
_now = 0                                                       # the newest short sound


def _speakers() -> tuple:
    """Which ones Windows prefers now: earbuds may have come or gone."""
    try:
        w, one, flags = ctypes.windll.winmm, ctypes.c_uint(0), ctypes.c_uint(0)
        w.waveOutMessage(ctypes.c_void_p(-1), 0x2015, ctypes.byref(one), ctypes.byref(flags))
        return w.waveOutGetNumDevs(), one.value
    except OSError:
        return ()


def _close(lines: list) -> None:
    for line in lines:
        try:
            line.close()
        except Exception:
            pass


@contextmanager
def line(rate: int):
    """A started line for sounds of this rate. At the end it plays out what it has and waits for the next one."""
    where = _speakers()
    global _used
    with _lock:
        _used += 1
        old = [x for x in _free if x[1] != where]
        out = next((x[2] for x in _free if x[0] == rate and x[1] == where), None)
        _free[:] = [x for x in _free if x[1] == where and x[2] is not out]
    keep = False
    try:
        _close([x[2] for x in old])
        try:
            if out is None:
                raise LookupError
            out.start()
        except Exception:                                      # none yet, or it died: a new one
            _close([out] if out else [])
            out = sd.OutputStream(samplerate=rate, channels=1, dtype="float32")
            out.start()
        yield out
        out.stop()
        keep = True
    finally:
        with _lock:
            if keep := keep and len(_free) < 4:
                _free.append((rate, where, out))
        if not keep and out is not None:
            _close([out])
        with _lock:
            _used -= 1


def forget(wait: float = 1.5) -> bool:
    """Before the sound library is started anew, which would break them: closes all lines. False when something is still sounding."""
    end = time.time() + wait
    while True:
        with _lock:
            if not _used:
                old, _free[:] = [x[2] for x in _free], []
                break
        if time.time() > end:
            return False
        time.sleep(0.05)
    _close(old)
    return True


def play(path: str, log=print) -> None:
    """A short sound, in the background. A newer one takes its place."""
    global _now
    with _lock:
        _now += 1
        mine = _now

    def work() -> None:
        try:
            with wave.open(path, "rb") as w:
                rate, a = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, w.getnchannels())[:, :1]
            a = a.astype(np.float32) / 32768
            with line(rate) as out:
                for i in range(0, len(a), 1024):
                    if mine != _now:
                        break
                    out.write(a[i:i + 1024])
        except Exception as e:
            log(f"Sound: {type(e).__name__}: {e}")
    threading.Thread(target=work, daemon=True).start()
