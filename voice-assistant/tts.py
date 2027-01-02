"""Buddy's voice, made on this PC. Nothing he says is sent anywhere.

  peter, anna  Pocket TTS, the most natural; he starts speaking while the rest is still being made
  alan         Piper, quick; also takes over if Pocket TTS can't run
  george       Kokoro, richer, but slower than he speaks on a laptop without a graphics card
  windows      the built-in Windows voice, used if the others can't load
  fasih        Piper, for Urdu and Roman Urdu; takes over by himself for a line in Urdu (urdu.py)
"""

from __future__ import annotations

import ctypes
import http.client
import os
import queue
import re
import socket
import subprocess
import threading
import time
import warnings
import wave
from pathlib import Path

import numpy as np

import urdu
from sound import Bars, sd

HERE = Path(__file__).resolve().parent
PIPER = HERE / "models" / "piper-alan" / "en_GB-alan-medium.onnx"
KOKORO = HERE / "models" / "kokoro"
POCKET = HERE / "models" / "pocket"
POCKET_VOICES = {"peter": ("peter_yearsley", 2.1), "anna": ("anna", 0.8)}       # file, loudness
WINDOWS = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SetOutputToWaveFile($env:BUDDY_WAV); $s.Speak([Console]::In.ReadToEnd()); $s.Dispose()
"""


def sentences(text: str) -> list[str]:
    """Pieces short enough to start speaking quickly."""
    out: list[str] = []
    for part in re.split(r"(?<=[.!?:;])\s+|\n+", text.strip()):
        while len(part) > 220:
            cut = part.rfind(" ", 0, 200)
            cut = cut if cut > 60 else 200
            out.append(part[:cut])
            part = part[cut:].strip()
        if re.search(r"\w", part):
            if out and len(out[-1]) < 12:
                out[-1] += " " + part
            else:
                out.append(part)
    return out


def polish(a: np.ndarray, rate: int, amount: float) -> np.ndarray:
    """A little room around the voice, like a speaker in the ceiling."""
    a = np.concatenate([a.astype(np.float32), np.zeros(int(rate * 0.12), np.float32)])
    wet = a.copy()
    for seconds, level in ((0.011, 0.5), (0.023, 0.35), (0.041, 0.2)):
        d = int(rate * seconds)
        wet[d:] += amount * level * a[:-d]
    return wet * (0.8 / max(float(np.abs(wet).max()), 1e-3))


def groups(text: str, most: int = 200) -> list[str]:
    """Sentences joined up to `most` letters, so the melody carries on from one to the next."""
    out: list[str] = []
    for s in sentences(text):
        if out and len(out[-1]) + len(s) < most:
            out[-1] += " " + s
        else:
            out.append(s)
    return out


def spoken(text: str) -> str:
    """Written forms that Pocket TTS reads badly, as words."""
    for short, word in (("TB", "terabyte"), ("GB", "gigabyte"), ("MB", "megabyte"), ("KB", "kilobyte")):
        text = re.sub(rf"(\d)\s?{short}\b", rf"\1 {word}s", text)
        text = re.sub(rf"(?<![\d.,])1 {word}s", f"1 {word}", text)
    text = re.sub(r"(\w)\.(pdf|docx?|xlsx?|pptx?|txt|py|js|html?|png|jpe?g|mp[34]|zip|csv|json|exe)\b", r"\1 dot \2", text, flags=re.I)
    text = re.sub(r"\b([A-Za-z]):\\", r"\1 drive, ", text)
    return re.sub(r"\s+", " ", re.sub(r"[_\\*#`]", " ", text)).strip()


def _full_speed(proc: subprocess.Popen) -> None:
    """Windows slows down programs without a window, and a busy laptop makes them wait; then his speech would stutter."""
    k, handle = ctypes.WinDLL("kernel32"), ctypes.c_void_p(int(proc._handle))
    state = (ctypes.c_uint32 * 3)(1, 1, 0)                         # power throttling: ours to decide, and off
    k.SetProcessInformation(handle, 4, ctypes.byref(state), ctypes.sizeof(state))
    k.SetPriorityClass(handle, 0x8000)                             # above normal


def _end_with_us(proc: subprocess.Popen):
    """Windows closes the program when Buddy ends, however he ends. Returns the handle that must stay open."""
    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", ctypes.c_uint32), ("c", ctypes.c_size_t),
                    ("d", ctypes.c_size_t), ("e", ctypes.c_uint32), ("f", ctypes.c_size_t), ("g", ctypes.c_uint32),
                    ("h", ctypes.c_uint32)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("m", ctypes.c_size_t * 4)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = ctypes.c_void_p
    job = ctypes.c_void_p(k.CreateJobObjectW(None, None))
    info = Extended()
    info.basic.LimitFlags = 0x2000                                 # end everything in it when the handle closes
    if not (k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
            and k.AssignProcessToJobObject(job, ctypes.c_void_p(int(proc._handle)))):
        raise ctypes.WinError(ctypes.get_last_error())
    return job


class Pocket:
    """Pocket TTS, running as a small program that only this PC can reach."""
    RATE = 24000

    def __init__(self, name: str) -> None:
        voice, self.gain = POCKET_VOICES[name]
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.proc = subprocess.Popen(
            [str(POCKET / "pocket-tts.exe"), "serve", "--host", "127.0.0.1", "--port", str(self.port), "--quantize",
             "--config", "config.yaml", "--default-voice", f"voices/{voice}.safetensors"],
            cwd=POCKET, env=dict(os.environ, HF_HUB_OFFLINE="1"), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            self.job = _end_with_us(self.proc)
            _full_speed(self.proc)
            end = time.time() + 30
            while True:
                try:
                    socket.create_connection(("127.0.0.1", self.port), timeout=1).close()
                    break
                except OSError:
                    if self.proc.poll() is not None or time.time() > end:
                        raise RuntimeError("Pocket TTS did not start") from None
                    time.sleep(0.1)
            if not sum(len(a) for a in self.stream("Ready.")):
                raise RuntimeError("Pocket TTS made no sound")
        except BaseException:
            self.close()
            raise

    def stream(self, text: str):
        """Pieces of sound as soon as they are made."""
        edge = "buddy-7f3a91c2"
        body = f'--{edge}\r\nContent-Disposition: form-data; name="text"\r\n\r\n{text}\r\n--{edge}--\r\n'.encode()
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            link.request("POST", "/tts", body, {"Content-Type": f"multipart/form-data; boundary={edge}"})
            r = link.getresponse()
            if r.status != 200:
                raise RuntimeError(f"Pocket TTS answered {r.status}")
            data, begun = b"", False
            while got := r.read1(65536):
                data += got
                if not begun:
                    at = data.find(b"data")
                    if at < 0 or len(data) < at + 8:
                        continue
                    data, begun = data[at + 8:], True
                whole = len(data) // 2 * 2
                if whole:
                    a = np.frombuffer(data[:whole], np.int16).astype(np.float32) / 32768
                    data = data[whole:]
                    yield np.clip(a * self.gain, -0.98, 0.98)
        finally:
            link.close()

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()


def louder(a: np.ndarray, by: float) -> np.ndarray:
    """Turned up, with the loudest moments rounded off instead of crackling."""
    if by <= 1:
        return a * by
    b, knee = np.abs(a * by), 0.6
    return (np.sign(a) * np.where(b < knee, b, knee + (0.98 - knee) * np.tanh((b - knee) / (0.98 - knee)))).astype(np.float32)


class Voice:
    def __init__(self, cfg: dict, on_start, on_done, log=print) -> None:
        self.cfg, self.on_start, self.on_done, self.log = cfg, on_start, on_done, log
        self.name = str(cfg.get("voice_name", "peter")).lower()
        self.speed = float(cfg.get("voice_speed", 1.0))
        self.engine, self.engine_name = None, None
        self.bars = (0.0,) * 4                                   # what he sounds like this moment, for the notch
        self.lock = threading.Lock()
        self.urdu = urdu.UrduVoice(log)
        self.gen, self.speaking, self.quiet_until, self.gaps, self.soft = 0, False, 0.0, 0, (-1, 0.0)
        threading.Thread(target=self._load, daemon=True).start()

    def _open(self, name: str):
        if name in POCKET_VOICES:
            return Pocket(name)
        if name == "george":
            from kokoro_onnx import Kokoro
            return Kokoro(str(KOKORO / "kokoro-v1.0.int8.onnx"), str(KOKORO / "voices-v1.0.bin"))
        if name == "alan":
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                try:
                    from piper_tts import PiperVoice, SynthesisConfig
                except ImportError:
                    from piper import PiperVoice, SynthesisConfig
            engine = PiperVoice.load(str(PIPER))
            self.style = SynthesisConfig(length_scale=1.0 / self.speed)
            list(engine.synthesize("Ready."))                      # the first sentence is always slow
            return engine
        return None

    def _load(self, name: str | None = None) -> bool:
        """The old voice stays until the new one is ready. True if the voice asked for is the one in use."""
        name = name or self.name
        with self.lock:
            if self.engine_name == name:
                return True
            for choice in dict.fromkeys((name, "alan", "windows")):
                try:
                    t, old = time.time(), self.engine
                    self.engine, self.engine_name = self._open(choice), choice
                    if isinstance(old, Pocket):
                        old.close()
                    self.log(f"Voice {choice} ready in {time.time() - t:.1f}s")
                    return choice == name
                except Exception as e:
                    self.log(f"Voice {choice} could not load: {type(e).__name__}: {e}")
        return False

    def use(self, name: str) -> bool:
        self.name = name
        return self._load()

    def pieces(self, text: str):
        """(sound, rate) in order, as early as possible. A line in Urdu or Roman Urdu is said by the Urdu voice."""
        lines: list[list] = []
        for line in text.split("\n"):
            mine = bool(urdu.kind(line)) and self.urdu.there
            if lines and lines[-1][0] == mine:
                lines[-1][1] += "\n" + line
            else:
                lines.append([mine, line])
        for mine, part in lines:
            if mine and self.urdu.load():
                rate = self._rate()
                yield from ((a, rate) for a in self.urdu.pieces(part, rate))
            elif re.search(r"\w", part):
                yield from self._english(part)

    def _rate(self) -> int:
        with self.lock:
            return Pocket.RATE if isinstance(self.engine, Pocket) or self.engine_name == "george" else 22050

    def _english(self, text: str):
        with self.lock:
            engine = self.engine
        if not isinstance(engine, Pocket):
            for part in sentences(text):
                a, rate = self._whole(part)
                yield polish(a, rate, float(self.cfg.get("voice_room", 0.25))), rate
            return
        for part in groups(text):
            begun = False
            try:
                for a in engine.stream(spoken(part)):
                    begun = True
                    yield a, Pocket.RATE
            except Exception as e:
                self.log(f"Voice failed: {type(e).__name__}: {e}")
                if begun:
                    continue
                with self.lock:
                    if self.engine is engine:                     # it stopped working, not just changed
                        self.engine_name = None
                self._load()                                      # start it again, or Alan takes over
                with self.lock:
                    engine = self.engine
                if isinstance(engine, Pocket):
                    yield from ((a, Pocket.RATE) for a in engine.stream(spoken(part)))
                else:
                    yield from self._english(text[text.find(part[:20]):])
                    return

    def make(self, text: str) -> tuple[np.ndarray, int]:
        """The whole sound at once."""
        found = list(self.pieces(text))
        return np.concatenate([a for a, _ in found]), found[0][1]

    def _whole(self, text: str) -> tuple[np.ndarray, int]:
        with self.lock:
            if self.engine_name == "george":
                a, rate = self.engine.create(text, voice="bm_george", speed=self.speed, lang="en-gb")
                return np.asarray(a, np.float32), rate
            if self.engine_name == "alan":
                parts = list(self.engine.synthesize(text, self.style))
                return np.concatenate([p.audio_float_array for p in parts]).astype(np.float32), parts[0].sample_rate
        wav = HERE / "sounds" / "speech.wav"
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", WINDOWS], input=text, text=True,
                       encoding="utf-8", env=dict(os.environ, BUDDY_WAV=str(wav)), timeout=60,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        with wave.open(str(wav)) as w:
            return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32767, w.getframerate()

    def say(self, text: str, mood: str = "happy", private: bool = False) -> None:
        self.speaking = True
        threading.Thread(target=self._speak, args=(text, self.gen), daemon=True).start()

    def _speak(self, text: str, mine: int) -> None:
        """The sound is made in one thread and played in another, so he starts at once and doesn't pause."""
        ready: queue.Queue = queue.Queue()

        def prepare() -> None:
            try:
                for piece in self.pieces(text):
                    if mine != self.gen and self.soft[0] != mine:      # (a little more is needed to fade out with)
                        break
                    ready.put(piece)
            except Exception as e:
                self.log(f"Voice failed: {type(e).__name__}: {e}")
            ready.put(None)

        threading.Thread(target=prepare, daemon=True).start()
        item, first, held, rate, begun = ready.get(), [], 0.0, 0, time.time()
        # a third of a second in hand, and more if the laptop is so busy that he would catch up with himself
        while item is not None and mine == self.gen:
            first.append(item[0])
            rate, held = item[1], held + len(item[0]) / item[1]
            pace = 0.9 * held / max(time.time() - begun, 0.01)
            if held > max(0.35, len(text) / 14 * (1 - pace)):
                break
            item = ready.get()
        if first and mine == self.gen:
            self.on_start()
            shape = Bars()
            try:
                with sd.OutputStream(samplerate=rate, channels=1, dtype="float32") as out:
                    volume, rest = float(self.cfg.get("voice_volume", 1.8)), None
                    a = louder(np.concatenate(first), volume)
                    while mine == self.gen:
                        for k in range(0, len(a), 1024):          # small steps, so he can be cut off at any moment
                            if mine != self.gen:
                                rest = a[k:]
                                break
                            self.bars = shape.of(a[k:k + 1024], rate, 0.01)
                            if out.write(a[k:k + 1024].reshape(-1, 1)):
                                self.gaps += 1
                        if rest is not None or item is None or (item := ready.get()) is None:
                            break
                        a = louder(item[0], volume)
                        rest = a if mine != self.gen else None
                    if rest is not None:
                        self._fade(out, rest, ready, rate, volume, mine)
            except Exception as e:
                self.log(f"Voice failed: {type(e).__name__}: {e}")
        self.bars = (0.0,) * 4
        if mine != self.gen:
            self.log("Speech cut off")
            return
        self.speaking = False
        self.log("Finished speaking")
        self.quiet_until = time.time() + 0.6
        self.on_done()

    def _fade(self, out, rest: np.ndarray, ready: queue.Queue, rate: int, volume: float, mine: int) -> None:
        """He goes on with his word while he gets quieter, as people do when someone else begins."""
        need, end = int(rate * self.soft[1]) if self.soft[0] == mine else 0, time.time() + 0.25
        parts, have = [rest], len(rest)
        while have < need and time.time() < end:               # his voice comes in small pieces: one is too short to fade in
            try:
                item = ready.get(timeout=0.05)
            except queue.Empty:
                continue
            if item is None:
                break
            parts.append(louder(item[0], volume))
            have += len(item[0])
        self.soft = (-1, 0.0) if self.soft[0] == mine else self.soft           # enough made
        rest = np.concatenate(parts)[:need]
        if not len(rest):
            out.abort()
            return
        t = np.linspace(0, 1, len(rest), dtype=np.float32)
        out.write((rest * (0.5 + 0.5 * np.cos(np.pi * t)) ** 1.4).astype(np.float32).reshape(-1, 1))

    def hush(self) -> None:
        """You start talking: he trails off quickly, but not suddenly."""
        self.stop(0.55)

    def stop(self, fade: float = 0.22) -> None:
        """"Stop", a click: almost at once, without a hard edge."""
        self.soft = self.gen, fade
        self.gen += 1
        self.speaking, self.quiet_until = False, 0.0

    def busy(self) -> bool:
        return self.speaking or time.time() < self.quiet_until

    def close(self) -> None:
        self.stop()
        if isinstance(self.engine, Pocket):
            self.engine.close()
