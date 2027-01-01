"""The sound library, loaded the first time it is used: it is slow to start, and the notch must not wait for it."""

from __future__ import annotations


class _Later:
    def __getattr__(self, name: str):
        import sounddevice
        return getattr(sounddevice, name)


sd = _Later()


class Bars:
    """How strong a voice is right now in four ranges of pitch, 0 to 1 each: the sound bars on the notch."""

    EDGES = (90, 300, 750, 1900, 5000)                       # hum and vowels on the left, s and t on the right

    def __init__(self) -> None:
        self.most = [0.0] * 4                                # the loudest each range has been lately

    def of(self, a, rate: int, quiet: float) -> tuple:
        import numpy as np
        if len(a) < 64 or float(np.sqrt(np.mean(a * a))) < quiet:
            return (0.0,) * 4
        power = np.abs(np.fft.rfft(a * np.hanning(len(a)))) ** 2
        pitch = np.fft.rfftfreq(len(a), 1 / rate)
        out = []
        for n, (low, high) in enumerate(zip(self.EDGES, self.EDGES[1:])):
            strong = float(np.sqrt(power[(pitch >= low) & (pitch < high)].sum())) / len(a)
            self.most[n] = max(self.most[n] * 0.985, strong, quiet * 0.2)
            out.append(round((strong / self.most[n]) ** 0.7, 2))
        return tuple(out)
