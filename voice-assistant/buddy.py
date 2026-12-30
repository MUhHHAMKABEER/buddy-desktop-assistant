"""Buddy - a desktop robot buddy that sleeps in the bottom-right corner.

Say "Buddy" (or click him) and give a task: "open YouTube", "what time is it",
"search Google for cheap flights", "volume up", "lock my laptop"...
He wakes up, does it, and answers out loud. Every move has its own sound.

The push-to-talk keys from assistant.py still work too:
  hold Right Alt = dictation (types where your cursor is)
  hold Right Ctrl = command

Vosk listens for the name, faster-whisper understands the task and the Windows
voice speaks, all on this PC. General questions are sent as text to Groq (ai.py).
"""

from __future__ import annotations

import ctypes
import io
import json
import math
import os
import queue
import random
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import wave
import winsound
from collections import deque
from datetime import datetime
from pathlib import Path

import numpy as np
import sounddevice as sd

import agent
import ai
import brief
import proactive
import watch
import camera
import commands
import hearing
import power
import windows
import reminders
import screen
from assistant import TARGET_RATE, Assistant, log, single_instance, HALLUCINATIONS
from hands import Hands
from paster import paste_text

HERE = Path(__file__).resolve().parent
ART = HERE.parent / "robot-character"
SOUNDS = HERE / "sounds"
MEMORY = HERE / "memory.json"
VOSK_MODEL = HERE / "models" / "vosk-model-small-en-us-0.15"
KEY_HEX = "#ff00fe"  # window colour that Windows makes see-through (matches make_sprites.KEY)


# ------------------------------------------------------------------ sounds

def _synth(segments, rate=22050):
    """segments: list of (f_start, f_end, seconds, volume, kind) -> float array."""
    out = []
    for f0, f1, dur, vol, kind in segments:
        n = int(rate * dur)
        t = np.arange(n) / rate
        f = np.linspace(f0, f1, n)
        ph = 2 * np.pi * np.cumsum(f) / rate
        if kind == "sine":
            w = np.sin(ph)
        elif kind == "square":
            w = np.sign(np.sin(ph)) * 0.5
        elif kind == "servo":  # buzzy motor: square-ish tone + a little noise, wobbling
            w = 0.6 * np.sign(np.sin(ph)) * 0.4 + 0.25 * np.random.default_rng(1).uniform(-1, 1, n)
            w *= 0.7 + 0.3 * np.sin(2 * np.pi * 38 * t)
        elif kind == "silence":
            w = np.zeros(n)
        else:
            raise ValueError(kind)
        env = np.minimum(1, np.minimum(t / 0.006, (dur - t) / 0.03).clip(0))
        out.append(w * env * vol)
    return np.concatenate(out)


SOUND_DEFS = {
    "boot":   [(300, 600, .10, .35, "servo"), (660, 660, .07, .4, "sine"), (880, 880, .07, .4, "sine"),
               (1320, 1320, .12, .4, "sine")],
    "wake":   [(380, 1250, .16, .45, "sine"), (1500, 1500, .06, .35, "sine")],
    "sleep":  [(1000, 260, .38, .35, "sine"), (180, 120, .12, .25, "servo")],
    "listen": [(1050, 1050, .05, .35, "sine"), (0, 0, .03, 0, "silence"), (1400, 1400, .06, .35, "sine")],
    "think":  [(620, 760, .04, .25, "sine"), (0, 0, .03, 0, "silence"), (720, 900, .04, .25, "sine"),
               (0, 0, .03, 0, "silence"), (840, 1050, .05, .25, "sine")],
    "happy":  [(784, 784, .07, .38, "sine"), (988, 988, .07, .38, "sine"), (1319, 1319, .12, .38, "sine")],
    "sad":    [(520, 300, .3, .4, "square")],
    "hop":    [(260, 620, .09, .38, "sine"), (620, 300, .1, .3, "sine")],
    "blink":  [(2400, 2200, .018, .08, "sine")],
    "servo":  [(160, 240, .14, .28, "servo")],
    "drop":   [(140, 60, .09, .45, "sine")],
    "laugh":  [(880, 700, .07, .36, "sine"), (0, 0, .04, 0, "silence")] * 2 + [(980, 760, .07, .36, "sine"),
               (0, 0, .04, 0, "silence"), (820, 600, .12, .36, "sine")],
    "love":   [(660, 880, .14, .3, "sine"), (880, 1175, .14, .3, "sine"), (1175, 1320, .22, .3, "sine")],
    "surprised": [(420, 1600, .16, .4, "sine")],
    "shy":    [(900, 820, .1, .22, "sine"), (0, 0, .05, 0, "silence"), (980, 900, .14, .2, "sine")],
    "typed":  [(1200, 1200, .04, .3, "sine"), (1600, 1600, .05, .3, "sine")],
}


def build_sounds() -> None:
    SOUNDS.mkdir(exist_ok=True)
    for name, segs in SOUND_DEFS.items():
        path = SOUNDS / f"{name}.wav"
        data = (_synth(segs) * 32767).astype(np.int16)
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(data.tobytes())


class Sfx:
    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled
        build_sounds()

    def play(self, name: str) -> None:
        if self.enabled:
            winsound.PlaySound(str(SOUNDS / f"{name}.wav"),
                               winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)


# ------------------------------------------------------------------ voice (Windows SAPI)

TTS_SCRIPT = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
try { $s.SelectVoice($env:BUDDY_VOICE) } catch {}
$s.Rate = [int]$env:BUDDY_RATE
while ($true) {
  $l = [Console]::In.ReadLine()
  if ($l -eq $null) { break }
  $s.SetOutputToWaveFile($env:BUDDY_WAV)
  $s.Speak($l)
  $s.SetOutputToNull()
  [Console]::Out.WriteLine("done"); [Console]::Out.Flush()
}
"""


def robotize(a: np.ndarray, rate: int, pitch: float, robot: float) -> tuple[np.ndarray, int]:
    """Turn the Windows voice into a small robot: higher pitched, with a light metal-box ring."""
    n = int(len(a) / pitch)                       # fewer samples at the same rate = higher and quicker
    a = np.interp(np.arange(n) * pitch, np.arange(len(a)), a)
    a = np.concatenate([a, np.zeros(int(rate * 0.08))])
    d = int(rate * 0.0045)                        # very short echo: the sound of a hollow metal head
    box = a.copy()
    box[d:] += 0.7 * a[:-d]
    buzz = box * np.sin(2 * np.pi * 70 * np.arange(len(box)) / rate)
    out = (1 - robot) * box + robot * buzz * 1.4
    peak = float(np.abs(out).max()) or 1.0
    return (out * (0.85 / peak)).astype(np.float32), rate


class Voice:
    def __init__(self, cfg: dict, on_start, on_done) -> None:
        self.wav = SOUNDS / "speech.wav"
        self.pitch = float(cfg.get("voice_pitch", 1.35))
        self.robot = float(cfg.get("voice_robot", 0.3))
        env = dict(os.environ, BUDDY_VOICE=cfg.get("voice", "Microsoft David Desktop"),
                   BUDDY_RATE=str(int(cfg.get("voice_rate", -2))), BUDDY_WAV=str(self.wav))
        self.proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", TTS_SCRIPT],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
            encoding="utf-8", env=env, creationflags=subprocess.CREATE_NO_WINDOW)
        self.on_start, self.on_done = on_start, on_done
        self.cfg = cfg
        self.gen, self.queued = 0, deque()          # which sentences are still wanted
        self.speaking = False
        self.quiet_until = 0.0
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self) -> None:
        for line in self.proc.stdout:
            if line.strip() != "done":
                continue
            mine = self.queued.popleft() if self.queued else self.gen
            if mine != self.gen:                  # cut off before it was even played
                self.speaking = bool(self.queued)
                continue
            try:
                with wave.open(str(self.wav)) as w:
                    rate = w.getframerate()
                    a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32767
                out, rate = robotize(a, rate, self.pitch, self.robot)
                self.on_start()
                sd.play(out, rate)      # its own stream, so beeps don't cut the speech off
                sd.wait()
            except Exception as e:
                log(f"Voice failed: {type(e).__name__}: {e}")
            if mine != self.gen:
                log("Speech cut off")
                self.speaking = False
                continue
            log("Finished speaking")
            self.speaking = False
            self.quiet_until = time.time() + 0.6
            self.on_done()

    def stop(self) -> None:
        self.gen += 1
        self.quiet_until = 0.0
        sd.stop()

    def say(self, text: str, mood: str = "happy", private: bool = False) -> None:
        self.speaking = True
        threading.Thread(target=self._speak, args=(text, mood, self.gen, private), daemon=True).start()

    def _speak(self, text: str, mood: str, mine: int, private: bool = False) -> None:
        """The natural online voice if it is available, else Windows' voice."""
        data = None if private else ai.speak(text, mood, self.cfg)       # private words are spoken on this PC
        if mine != self.gen:                  # cut off while it was being made
            self.speaking = False
            return
        if data is None:
            self._say_local(text)
            return
        try:
            with wave.open(io.BytesIO(data)) as w:
                rate = w.getframerate()
                a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
            self.on_start()
            sd.play(a, rate)
            sd.wait()
        except Exception as e:
            log(f"Voice failed: {type(e).__name__}: {e}")
        self.speaking = False
        if mine != self.gen:
            log("Speech cut off")
            return
        log("Finished speaking")
        self.quiet_until = time.time() + 0.6
        self.on_done()

    def _say_local(self, text: str) -> None:
        self.queued.append(self.gen)
        try:
            self.proc.stdin.write(re.sub(r"\s+", " ", text) + "\n")
            self.proc.stdin.flush()
        except OSError:
            self.speaking = False
            self.on_done()

    def busy(self) -> bool:
        return self.speaking or time.time() < self.quiet_until

    def close(self) -> None:
        try:
            self.proc.kill()
        except OSError:
            pass


# ------------------------------------------------------------------ replies

JOKES = [
    "I tried to start a band with my printer, but it kept jamming.",
    "My favourite music? Heavy metal. Mostly because of my arms.",
    "I'd tell you a UDP joke, but you might not get it.",
    "Why did the robot go on holiday? It needed to recharge.",
    "I'm reading a book on anti-gravity. I can't put it down.",
]


FEELINGS = [                                  # what you said -> how he feels about it
    ("love", r"\b(?:i love you|love you|thank you|thanks|good job|well done|you(?:'re| are) (?:the best|great|amazing|awesome))\b"),
    ("shy", r"\byou(?:'re| are) (?:so )?(?:cute|sweet|adorable|handsome|pretty)\b"),
    ("sad", r"\b(?:you(?:'re| are) (?:so )?(?:stupid|useless|bad|dumb|slow|annoying)|i hate you|i(?:'m| am) (?:sad|tired|upset|stressed))\b"),
    ("laugh", r"\b(?:ha ha|haha|hehe|lol|joke|make me laugh|funny)\b"),
    ("surprised", r"\b(?:wow|oh my god|guess what|you won't believe|no way)\b"),
]


def feeling(said: str | None, reply: str, mood: str) -> str:
    for name, pattern in FEELINGS:
        if said and re.search(pattern, said.lower()):
            return name
    return "laugh" if re.search(r"\b(?:ha ha|haha|hehe)\b", reply.lower()) else mood


VERBS = (r"(?:open|launch|start|search|google|find|look up|play|watch|click|double click|type|write|change|set|turn|"
         r"keep|create|make|close|take|mute|unmute|switch|go to|show|lock|pause|scroll|select|press|send|read|check|"
         r"remind|new tab|volume)\b")


def split_steps(t: str, cfg: dict) -> tuple[str, str] | None:
    """('chrome', 'search for x') from "open chrome and search for x", only when the first part really is an app."""
    m = re.match(r"(?:open|launch|start|go to|switch to)(?: up)? (?:the |my )?(.+?)(?: app)?"
                 r"(?: (?:and then|and|then|also|after that))+ (.+)$", t)
    if not m or commands.parse(t, cfg).kind in ("url", "file", "folder", "keys"):   # one command already does it all
        return None
    app, rest = m.group(1), m.group(2)
    first = commands.parse(f"open {app}", cfg)
    if not (windows.find(app) or first.kind in ("app", "shortcut")):
        return None
    return app, rest


def battery_state() -> tuple[int, bool] | None:
    """(percent, plugged in), or None when Windows can't tell."""
    class SPS(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                    ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                    ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
    s = SPS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)) or s.BatteryLifePercent > 100:
        return None
    return s.BatteryLifePercent, s.ACLineStatus == 1


def battery_text() -> str:
    class SPS(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
                    ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
                    ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
    s = SPS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)) or s.BatteryLifePercent in (-1, 255):
        return "I can't read the battery right now."
    pct = s.BatteryLifePercent & 0xFF
    return f"Battery is at {pct} percent" + (", and charging." if s.ACLineStatus == 1 else ".")


KEY_REPLIES = {
    "volume_up": "Turning it up.", "volume_down": "Turning it down.", "mute": "Done.",
    "play_pause": "Okay.", "next": "Next track.", "previous": "Previous track.",
    "show_desktop": "Here's your desktop.", "screenshot": "Grab your screenshot.",
    "close_window": "Closing it.", "alt_tab": "Switching.", "new_tab": "New tab.",
}


def friendly(action: commands.Action, ok: bool) -> str:
    if action.kind == "folder" and ok:
        state, name, where = action.say.split("|")
        spot = "on your desktop" if where == "desktop" else f"in your {where}"
        if state.startswith("exists"):
            return f"You already have a folder called {name} {spot}."
        return f"Created the folder {name} {spot}."
    if action.kind == "file" and ok:
        return f"Opening {action.say[11:][:60]}."
    if action.kind == "unknown":
        if action.target == "file":
            return action.say
        if action.target == "folder":
            return "What should I call the folder? Say the name, or spell it."
        m = re.match(r"Couldn't find an app called '(.+)'", action.say)
        return f"Sorry, I couldn't find {m.group(1)}." if m else "Sorry, I can't do that yet."
    if not ok:
        return "Something went wrong, sorry."
    s = action.say
    if s.startswith("YouTube search: "):
        return f"Searching YouTube for {s[16:]}."
    if s.startswith("Google search: "):
        return f"Searching Google for {s[15:]}."
    if s.startswith("Open "):
        return f"Opening {s[5:]}."
    if action.kind == "keys":
        return KEY_REPLIES.get(action.target, "Done.")
    if action.kind == "lock":
        return "Locking your laptop. See you soon."
    if action.kind == "type":
        return "Typed it."
    return "Done."


# words the name-listener often hears instead of "buddy"; accepted only after "hey/hi/ok" or said on their own
SOUNDS_LIKE = r"(?:body|bodie|birdie|buddha|bunny|bobby)"


def wants_stop(text: str) -> bool:
    return bool(re.search(r"\bno\W+no\b|\bstop\W+stop\b|\bwait\W+wait\b|\bbuddy\W+(?:stop|wait)\b", text))


def heard_name(text: str, wake_words: list[str]) -> bool:
    words = text.split()
    if any(w in words for w in wake_words):
        return True
    return bool(re.search(r"\b(?:hey|hi|ok|okay)\s+" + SOUNDS_LIKE + r"\b", text)
                or re.fullmatch(SOUNDS_LIKE, text.strip()))


# ------------------------------------------------------------------ the buddy

class Buddy(Assistant):
    """Assistant + wake word + robot window + talking."""

    def __init__(self, cfg: dict) -> None:  # noqa: D401 - models load later, in boot()
        self.cfg = cfg
        self.state = "boot"
        self.ui_q: queue.Queue = queue.Queue()
        self.follow_up = False
        self.sfx = Sfx(bool(cfg.get("sounds", True)))
        self.voice = Voice(cfg, lambda: self.ui.set(talking=True), self._speech_done)
        self.wake_words = [w.lower() for w in cfg.get("wake_words", ["buddy"])]
        self.gate = float(cfg.get("mic_gate", 0.006))
        self.gate_max = float(cfg.get("mic_gate_max", 0.015))
        self.follow_seconds = float(cfg.get("follow_up_seconds", 7))
        self.following = False
        self.said = None
        self.awaiting_folder = None
        self.turn, self.local = 0, threading.local()
        self.saying, self.say_timer = "", None
        self.awaiting_screen = 0.0
        self.pending, self.undos, self.confidence = None, [], 0.0
        self.agent = None
        try:                                     # what was said last, kept across restarts
            self.mem = json.loads(MEMORY.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.mem = {}
        apps = ", ".join(dict.fromkeys(list(cfg.get("sites", {})) + list(cfg.get("apps", {}))))
        self.prompt = (f"Voice commands for Buddy: open, search, Chrome, YouTube, MrBeast, video, downloads folder, camera, what am I holding, Claude app, Claude session, cloud storage, set a timer, remind me, create a folder named, play, volume, screenshot, battery, time, "
                       f"{apps}.")
        self.cap: list[np.ndarray] | None = None   # audio captured after waking
        self.cap_t0 = 0.0
        self.cap_speech = False
        self.cap_last_loud = 0.0
        self.mic_q: queue.Queue = queue.Queue()
        self.ui = BuddyWindow(self, cfg)

    # ----------------------------------------------------------- start-up
    def boot(self) -> None:
        try:
            self.ui.set(mood="think", bubble="Starting up...")
            Assistant.__init__(self, dict(self.cfg, beeps=False))
            from vosk import KaldiRecognizer, Model, SetLogLevel
            SetLogLevel(-1)
            self.vosk = Model(str(VOSK_MODEL))
            self.rec = KaldiRecognizer(self.vosk, TARGET_RATE)
            # a second listener for while he is busy (full vocabulary: a tiny word list hears "no no" everywhere)
            self.stopper = KaldiRecognizer(self.vosk, TARGET_RATE)
            threading.Thread(target=self.worker, daemon=True).start()
            from pynput import keyboard
            self.listener = keyboard.Listener(win32_event_filter=self.win32_filter)
            self.listener.start()
            self.start_mic()
            threading.Thread(target=self.wake_loop, daemon=True).start()
            threading.Thread(target=self.timer_loop, daemon=True).start()
            log("Buddy ready. Say 'Buddy', click him, or hold Right Alt / Right Ctrl.")
            self.sfx.play("boot")
            self.reply("Hi! Say Buddy when you need me.", mood="wave", then_sleep=True)
        except Exception as e:
            log(f"Start-up failed: {type(e).__name__}: {e}")
            self.ui.set(mood="sad", bubble=f"Start-up failed: {e}")

    # ----------------------------------------------------------- microphone
    def start_mic(self) -> None:
        test = os.environ.get("BUDDY_TEST_WAV")
        if test:  # automated test: play a 16 kHz wav file in instead of the microphone
            def feed():
                time.sleep(float(os.environ.get("BUDDY_TEST_DELAY", "9")))
                with wave.open(test) as w:
                    data = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32767
                data = np.concatenate([data, np.zeros(TARGET_RATE * 12, np.float32)])
                for i in range(0, len(data), 800):
                    self.mic_q.put(data[i:i + 800])
                    time.sleep(0.05)
            threading.Thread(target=feed, daemon=True).start()
            return
        dev = sd.query_devices(kind="input")
        rate = int(dev["default_samplerate"])
        block = int(rate * 0.05)

        def cb(data, *_):
            a = data[:, 0]
            if rate != TARGET_RATE:
                n = int(len(a) * TARGET_RATE / rate)
                a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a)
            self.mic_q.put(a.astype(np.float32))

        self.mic = sd.InputStream(samplerate=rate, channels=1, dtype="float32", blocksize=block, callback=cb)
        self.mic.start()

    def wake_loop(self) -> None:
        """Listen for the name. Vosk is only fed while there is sound, so silence costs ~nothing."""
        preroll: deque = deque(maxlen=16)   # 0.8 s of the most recent audio
        gate_open_until = 0.0
        blocks_since_partial = 0
        utt: list = []                      # the whole current utterance (so "Buddy, open X" keeps the X)
        levels: deque = deque(maxlen=200)   # last 10 s of loudness, to learn the room's noise level
        gate = self.gate
        stat_t, stat_n, stat_open = time.time(), 0, 0
        while True:
            a = self.mic_q.get()
            now = time.time()
            rms = float(np.sqrt(np.mean(a * a))) if len(a) else 0.0
            levels.append(rms)
            if len(levels) == levels.maxlen and stat_n % 20 == 0:   # adapt once a second
                gate = min(self.gate_max, max(self.gate, float(np.percentile(levels, 40)) * 2.5))
            loud = rms > gate
            stat_n += 1
            if now - stat_t > 300:
                log(f"Name listener busy {100 * stat_open / max(1, stat_n):.0f}% of the last 5 min "
                    f"(threshold {gate:.4f})")
                stat_t, stat_n, stat_open = now, 0, 0

            if self.cap is not None:          # capturing a task after waking
                self.capture_block(a, now, loud)
                preroll.append(a)
                continue
            preroll.append(a)
            if self.state in ("reply", "agent", "think"):        # busy: listen only for "no no no" / "stop stop"
                self.listen_for_stop(a)
                continue
            if self.state not in ("sleep", "idle") or self.voice.busy():
                continue
            if loud:
                if now > gate_open_until:     # gate opening: give vosk the lead-in too
                    self.rec.Reset()
                    utt = list(preroll)[:-1]
                    for b in utt:
                        self.rec.AcceptWaveform((b * 32767).astype(np.int16).tobytes())
                gate_open_until = now + 1.2
            if now > gate_open_until:
                continue
            stat_open += 1
            utt.append(a)
            del utt[:-160]                    # keep at most 8 s
            if self.rec.AcceptWaveform((a * 32767).astype(np.int16).tobytes()):
                text = json.loads(self.rec.Result()).get("text", "")
            else:
                blocks_since_partial += 1
                if blocks_since_partial < 4:
                    continue
                blocks_since_partial = 0
                text = json.loads(self.rec.PartialResult()).get("partial", "")
            if heard_name(text, self.wake_words):
                self.rec.Reset()
                log("Wake word heard")
                self.start_capture(utt)
                utt = []

    def listen_for_stop(self, a: np.ndarray) -> None:
        if self.stopper.AcceptWaveform((a * 32767).astype(np.int16).tobytes()):
            text = json.loads(self.stopper.Result()).get("text", "")
        else:
            text = json.loads(self.stopper.PartialResult()).get("partial", "")
        if wants_stop(text) and not wants_stop(self.saying):     # not his own voice saying it
            self.stopper.Reset()
            self.interrupt()

    def interrupt(self) -> None:
        """Drop what he is doing and take the next instruction."""
        log("Interrupted by you")
        self.turn += 1                    # anything still being worked out is thrown away
        if self.say_timer:
            self.say_timer.cancel()
        self.voice.stop()
        self.stop_task()
        self.follow_up = self.sleep_after = False
        self.saying = ""
        self.ui.set(talking=False, pointer=None)
        self.start_capture()
        self.ui.set(bubble="Okay, stopping. I'm listening.")

    def start_capture(self, lead_in: list | None = None, follow: bool = False) -> None:
        self.following = follow                  # listening for the next question, no name needed
        self.cap = list(lead_in or [])
        self.cap_by_name = bool(lead_in)
        self.cap_t0 = time.time()
        self.cap_speech = False
        self.cap_last_loud = self.cap_t0
        self.cap_peak = 0.0
        self.state = "listen"
        if follow:
            self.sfx.play("listen")
            last = self.mem.get("heard")
            self.ui.set(mood="listen", bubble=f'You: "{last}"\n\nI\'m listening...' if last else "I'm listening...")
        else:
            self.sfx.play("wake")
            self.ui.set(mood="listen", bubble="Yes?", effect="hop")

    def capture_block(self, a: np.ndarray, now: float, loud: bool) -> None:
        self.cap.append(a)
        after_chirp = now - self.cap_t0 > 0.35   # ignore our own wake sound
        rms = float(np.sqrt(np.mean(a * a))) if len(a) else 0.0
        if after_chirp:
            self.cap_peak = max(self.cap_peak, rms)
        if loud and after_chirp and rms > 0.25 * self.cap_peak:   # background noise after you stop doesn't count
            self.cap_speech = True
            self.cap_last_loud = now
        if self.cap_speech and now - self.cap_last_loud > float(self.cfg.get("end_silence", 0.8)) or now - self.cap_t0 > 10:
            audio, self.cap = np.concatenate(self.cap), None
            self.state = "think"
            self.jobs.put(("task", None, audio))
        elif not self.cap_speech and self.cap_by_name and now - self.cap_t0 > 2.0:
            # nothing more after the name: the task may already be in the same breath ("Buddy, open X")
            audio, self.cap = np.concatenate(self.cap), None
            self.state = "think"
            self.jobs.put(("task", None, audio))
        elif not self.cap_speech and now - self.cap_t0 > (self.follow_seconds if self.following else 6):
            self.cap = None
            log("Nothing said after waking")
            self.rest()

    # ----------------------------------------------------------- work (worker thread)
    def worker(self) -> None:
        while True:
            kind, vk, payload = self.jobs.get()
            self.local.turn = self.turn
            try:
                if kind == "start":                      # push-to-talk key down
                    self.state = "hotkey"
                    self.following = False
                    self.recorder.start()
                    self.sfx.play("listen")
                    dict_mode = vk == self.dictation_vk
                    self.ui.set(mood="listen", bubble="Dictating..." if dict_mode else "Listening...")
                    log("Listening..." + (" (dictation)" if dict_mode else " (command)"))
                elif kind == "stop":                     # push-to-talk key up
                    audio = self.recorder.stop()
                    if not payload:
                        log("Ignored (key tap too short, or used as a shortcut)")
                        self.rest()
                        continue
                    self.think()
                    if vk == self.dictation_vk:
                        self.dictate(audio)
                    else:
                        self.task(self.transcribe(audio, "command"))
                elif kind == "task":                     # spoken after the wake word
                    self.think()
                    started = time.time()
                    text = self.transcribe(payload, "command")
                    log(f"Listened {len(payload) / 16000:.1f}s, understood in {time.time() - started:.1f}s")
                    self.task(text)
            except Exception as e:
                log(f"Error: {type(e).__name__}: {e}")
                self.reply("Oops, something broke.", mood="sad", then_sleep=True)

    def think(self) -> None:
        self.state = "think"
        self.sfx.play("think")
        self.ui.set(mood="think", bubble="...")

    def dictate(self, audio: np.ndarray) -> None:
        t = time.time()
        text = self.transcribe(audio, "dictation")
        if not text:
            log("Heard nothing (dictation)")
            self.reply("I didn't hear anything.", mood="sad", then_sleep=True, speak=False)
            return
        paste_text(text + (" " if self.cfg.get("add_space_after_dictation", True) else ""))
        n = len(text.split())
        log(f"Dictated {n} words ({len(audio) / TARGET_RATE:.1f}s audio, {time.time() - t:.1f}s):", private=text)
        self.sfx.play("typed")
        self.reply(f"Typed {n} word{'s' if n != 1 else ''}.", mood="happy", then_sleep=True, speak=False)

    # ----------------------------------------------------------- timers and reminders
    def reminder_request(self, t: str) -> bool:
        pending = self.mem.get("timers", [])
        now = datetime.now()
        if re.search(r"\b(?:cancel|stop|delete|clear|remove)\b.*\b(?:timer|reminder|alarm)s?\b", t):
            self.remember(timers=[])
            self.reply("Cancelled your timers and reminders." if pending else "You have no timers running.",
                       follow_up=True)
            return True
        if re.search(r"\bhow (?:much time|long)\b.*\b(?:left|timer|reminder)\b|\bmy (?:reminders|timers)\b", t):
            if not pending:
                self.reply("You have no timers running.", follow_up=True)
            else:
                left = [f"{x['label'] or 'a timer'} in {reminders.spoken(x['due'] - time.time())}" for x in pending[:3]]
                self.reply("You have " + ", and ".join(left) + ".", follow_up=True)
            return True
        if not reminders.is_request(t):
            return False
        before = list(pending)

        def cancel() -> str:
            self.remember(timers=before)
            return "Cancelled that reminder."
        got = reminders.parse(t, now)
        if not got:
            self.reply("When? Say: remind me in ten minutes to drink water.", follow_up=True)
            return True
        due, label = got
        self.undos.append(cancel)
        self.remember(timers=sorted(pending + [{"due": due.timestamp(), "label": label}], key=lambda x: x["due"]))
        wait = due.timestamp() - time.time()
        when = f"in {reminders.spoken(wait)}" if wait < 3 * 3600 else f"at {due.strftime('%I:%M %p').lstrip('0')}"
        self.reply(f"Okay, I'll remind you {when}" + (f": {label}." if label else "."), follow_up=True)
        return True

    def timer_loop(self) -> None:
        while True:
            time.sleep(1)
            pending = self.mem.get("timers", [])
            if pending and pending[0]["due"] <= time.time() and self.state in ("idle", "sleep") and self.cap is None:
                first = pending[0]
                self.remember(timers=pending[1:])
                for _ in range(3):
                    self.sfx.play("wake")
                    time.sleep(0.45)
                self.reply(f"Reminder: {first['label']}." if first["label"] else "Time's up!", then_sleep=True)

    # ----------------------------------------------------------- using the cursor
    def start_task(self, task: str) -> None:
        self.make_agent()
        self.state = "agent"                        # not listening for his name while he works
        self.said = None
        self.sfx.play("think")
        self.ui.set(mood="think", bubble=f'Task: "{task}" (Esc to stop)')

        turn = self.turn

        def work() -> None:
            self.local.turn = turn
            end = self.agent.run(task)
            self.reply(end, mood="happy", then_sleep=True)

        threading.Thread(target=work, daemon=True).start()

    def make_agent(self) -> None:
        if self.agent is None:
            self.agent = agent.Agent(self.cfg, Hands(), lambda at: self.ui.set(pointer=at), self.open_thing,
                                     lambda words: self.ui.set(bubble=f"{words}... (Esc to stop)"), log)

    def prepare(self) -> None:
        """Do the slow lookups once, in the background, so the first request is fast."""
        watcher = proactive.Watcher(self, self.cfg, battery_state)
        threading.Timer(15.0, lambda: threading.Thread(target=watcher.run, daemon=True).start()).start()
        commands.load_apps()
        if self.cfg.get("cursor_control", True):
            self.make_agent()
            self.agent.warm()
        log("Ready for fast actions")

    def open_session(self, t: str, app: str) -> None:
        self.make_agent()
        name = agent.session_name(t)
        if not name:
            win = windows.find(app)
            if win:
                windows.focus(win)
            self.reply(f"{app} is up. Which session?" if win else f"Which session, and is {app} open?", follow_up=True)
            return
        self.state = "agent"
        self.said = None
        self.ui.set(mood="think", bubble=f"Finding {name}... (Esc to stop)")

        turn = self.turn

        def work() -> None:
            self.local.turn = turn
            started = time.time()
            end = self.agent.open_session(app, name)
            log(f"Session shortcut took {time.time() - started:.1f}s: {'done' if end else 'not sure, asking the AI'}")
            if turn != self.turn:
                return
            if end is None:
                self.start_task(f"{t}. {app} is already in front; click the right item in its sidebar.")
            else:
                self.reply(end, mood="happy", then_sleep=True)

        threading.Thread(target=work, daemon=True).start()

    def transcribe(self, audio: np.ndarray, mode: str = "dictation") -> str:
        """Commands can use Groq's Whisper (faster and more accurate) if `cloud_speech` is on."""
        if mode == "command" and self.cfg.get("cloud_speech", False) and len(audio) > 4000 and np.abs(audio).max() > 0.003:
            heard = ai.hear(audio, self.prompt, self.cfg)
            if heard is not None:
                text, self.confidence = heard
                return "" if text.lower() in HALLUCINATIONS else text
        return super().transcribe(audio, mode)

    def do_steps(self, app: str, rest: str, whole: str) -> None:
        """Bring up the app named first, then carry out what was said after it."""
        running = windows.find(app)
        if not (running and windows.focus(running)):
            if not self.open_thing(app):
                self.reply(f"Sorry, I couldn't open {app}.", mood="sad", follow_up=True)
                return
            end = time.time() + 10
            while time.time() < end and not windows.find(app):
                time.sleep(0.3)
            running = windows.find(app)
            if running:
                windows.focus(running)
        time.sleep(0.8)                              # let it be ready for typing or clicking
        log(f"Step 1 done ({app}); next: '{rest}'")
        if re.match(VERBS, rest):
            self.task(rest)
        elif commands.parse(f"open {rest}", self.cfg).kind in ("app", "shortcut", "url"):
            self.task(f"open {rest}")
        else:
            self.start_task(whole)                   # anything else: work it out with the cursor

    def tell_session(self, name: str, message: str) -> None:
        self.make_agent()
        self.state = "agent"
        self.said = None
        self.ui.set(mood="think", bubble=f"Writing to {name}... (Esc to stop)")
        turn = self.turn

        def send() -> None:
            sent = self.agent.send_to_session(name)
            self.reply("Sent." if sent else "That session isn't in front any more, so I didn't send it.",
                       mood="happy" if sent else "sad")

        def work() -> None:
            self.local.turn = turn
            problem = self.agent.write_to_session(name, message)
            if turn != self.turn:
                return
            if problem:
                self.reply(problem, mood="sad", follow_up=True)
            else:
                self.ask_first(f"I typed it into {name}: {message}. Shall I send it?", send)

        threading.Thread(target=work, daemon=True).start()

    def open_thing(self, name: str) -> bool:
        action = commands.parse(f"open {name}", self.cfg)
        return action.kind != "unknown" and commands.run(action)

    def stop_task(self) -> None:
        if self.agent is not None and self.agent.running:
            self.agent.stop.set()
            log("Cursor task stopped by you")

    def _filter(self, msg, data):
        if data.vkCode == 0x1B and not data.flags & 0x10:       # your own Esc, not one he pressed
            self.stop_task()
        return super()._filter(msg, data)

    def move_screen(self, words: str) -> None:
        screens = screen.monitors()
        if len(screens) < 2:
            self.reply("I can only find one screen right now.", follow_up=True)
            return
        x, y = self.ui.center()
        here = screen.index_at(screens, x, y) or 0
        there = screen.pick(screens, here, words)
        if there == here:
            self.reply("I'm already on that screen.", follow_up=True)
            return
        self.ui.set(goto=screens[there]["work"])
        self.sfx.play("servo")
        self.reply("Coming over.", follow_up=True)

    def ignore(self) -> None:
        """Not meant for him: do nothing, but show what was heard."""
        said, self.said = self.said, None
        log(f"Ignored: '{said}'")
        self.rest()
        if said:
            self.state = "idle"
            self.ui.set(bubble=f'Heard: "{said}" (ignored)')
            threading.Timer(3.0, lambda: self.ui.set(bubble=None) if self.state == "idle" else None).start()

    def remember(self, **kw) -> None:
        self.mem.update(kw)
        try:
            MEMORY.write_text(json.dumps(self.mem, indent=2), encoding="utf-8")
        except OSError as e:
            log(f"Could not save memory: {e}")

    def task(self, heard: str) -> None:
        text = re.sub(r"^\W*(?:(?:hey|hi|ok|okay)\W+)?(?:" + "|".join(map(re.escape, self.wake_words)) + r"|buddie|buddy|bud|" + SOUNDS_LIKE + r")\b\W*",
                      "", heard.strip(), flags=re.I)
        text = re.sub(r"^(?:(?:no|stop|wait)\b\W*){2,}", "", text, flags=re.I)      # "no no no, open Chrome"
        # "get a drop of Buddy, repeat that": what matters comes after the name
        text = re.split(r"\bbuddy\b\W+(?=\w+\W+\w+)", text, flags=re.I)[-1]
        # misheard words: repaired from the meaning of the sentence, unless it is already a clear command
        text = hearing.fix(text, self.cfg)
        clear = commands.parse(text, self.cfg)
        quick = re.match(r"(?:open|switch to|go to)\b", commands.normalize(text)) is not None and (
            windows.find(re.sub(r"^(?:open|switch to|go to)\b", "", commands.normalize(text))) is not None
            or re.search(r"\b(?:session|chat|conversation)\b", text, re.I) is not None)
        clear = quick or clear.kind in ("keys", "lock", "type")  # nothing to repair, or text you want typed as is
        fixed = text if clear else hearing.fix(text, self.cfg, whole=True)
        if fixed != text:
            log(f"Understood as: '{fixed}'")
        heard_words, text = hearing.fix(heard.strip(), self.cfg), fixed
        t = commands.normalize(text)
        self.said = (fixed if fixed != heard_words and fixed.lower() not in heard_words.lower() else heard_words) or None
        log(f"Task heard: '{heard}'")
        asked, self.awaiting_folder = self.awaiting_folder, None
        if t and asked and time.time() - asked[0] < 40:
            if re.fullmatch(r"(?:no|nothing|cancel|never ?mind|stop|forget it)", t):
                self.reply("Okay, no folder.", follow_up=True)
                return
            name = re.sub(r"^\W*(?:(?:create|make)(?: a)?(?: new)? )?(?:(?:the )?folder )?(?:(?:named|called|name it|"
                          r"call it|it'?s name is|the name is|it'?s)\b)?\W*", "", text.strip(), flags=re.I)
            text = f"create a folder named {name} in {asked[1]}"
            t = commands.normalize(text)
        if not t:
            self.said = None
            if self.following:                   # just noise after an answer: stay quiet
                self.rest()
            elif heard:  # only the name: ask what they want and keep listening
                self.reply("Yes? What can I do?", mood="listen", follow_up=True)
            else:
                self.reply("Sorry, I didn't catch that.", mood="sad", follow_up=True)
            return

        # ---- answering "shall I?"
        pending, self.pending = self.pending, None
        if pending and time.time() - pending[1] < 25:
            if re.match(r"(?:yes|yeah|yep|yup|sure|do it|go ahead|okay|ok|correct|right|confirm)\b", t):
                pending[0]()
                return
            if re.match(r"(?:no|nope|don'?t|cancel|leave it|never ?mind|wrong|stop)\b", t):
                self.reply("Okay, I'll leave it.", follow_up=True)
                return
        if self.following and re.fullmatch(r"(?:no|nope|no thanks|no thank you|nothing|nothing else|that's all|thats all|"
                                           r"that's it|stop|okay|ok|thanks|thank you)", t):
            self.reply("Okay.", mood="happy")
            return

        if re.fullmatch(r"(?:undo|undo (?:that|it|the last (?:one|thing|action))|take (?:that|it) back|put it back)", t):
            self.undo()
            return
        if re.search(r"\b(?:morning briefing|brief me|my briefing|daily briefing|what'?s my day|how does my day look)\b", t) \
                or re.fullmatch(r"good morning(?: buddy)?", t):
            self.ui.set(bubble="Getting your briefing...")
            self.remember(briefed=datetime.now().strftime("%Y-%m-%d"))
            self.reply(brief.compose(battery_state(), self.mem.get("timers", [])), private=True)
            return
        if re.search(r"\bclaude\b.*\b(?:sessions?|status|done|finished|waiting|working)\b|\b(?:sessions?)\b.*\b(?:done|finished|waiting|status)\b", t) \
                and not re.match(r"(?:open|start|create|go to|switch)\b", t):
            self.reply(watch.summary(), follow_up=True)
            return
        if re.fullmatch(r"(?:be quiet|quiet mode|don'?t disturb(?: me)?|do not disturb(?: me)?|stop talking on your own)", t):
            self.remember(quiet=True)
            self.reply("Okay, I won't speak up until you say I can talk.", follow_up=False, then_sleep=True)
            return
        if re.fullmatch(r"(?:you can (?:talk|speak)(?: again| now)?|quiet mode off|speak up again)", t):
            self.remember(quiet=False)
            self.reply("Good to be back.", follow_up=True)
            return

        # ---- "tell the opinion session to ...": typed into that Claude session, sent only after you say yes
        m = re.match(r"(?:(?:can|could) you )?(?:please )?(?:tell|message|ask) (?:the |my )?(?:claude )?(.+?) (?:session|chat)\b"
                     r"[\s,]*(?:(?:to|that|and say)\b)?\s*(.+)$", text.strip(), flags=re.I)
        if m and self.cfg.get("cursor_control", True):
            self.tell_session(m.group(1).strip(), m.group(2).strip())
            return

        # ---- "open Chrome and ...": first the app, then the rest as its own request
        dangling = r"(?:[\s,.]+(?:and then|and|then|also))+[\s,.]*$"         # "open Chrome, and..." cut short
        t, text = re.sub(dangling, "", t), re.sub(dangling, "", text, flags=re.I)
        steps = split_steps(t, self.cfg)
        if steps:
            self.do_steps(*steps, whole=text)
            return

        # ---- things that need the last message
        if re.search(r"\bdid you (?:create|make)\b.*\bfolder\b|\byou remember\b.*\bfolder\b", t):
            made = self.mem.get("folder")
            self.reply(f"The last folder I made is {Path(made).name}." if made else "I haven't made a folder yet.",
                       follow_up=True)
            return
        if re.search(r"\brepeat (?:your |the )?(?:last )?(?:message|answer|reply)\b", t):
            self.reply(self.mem.get("reply") or "I haven't said anything yet.", follow_up=True)
            return
        if re.search(r"\bwhat did i (?:just )?(?:say|ask|tell)\b|\bmy last (?:message|question|command)\b", t):
            last = self.mem.get("heard")
            self.reply(f"You said: {last}" if last else "You haven't asked me anything yet.", follow_up=True)
            return
        if re.search(r"\bwhat did you (?:just )?(?:say|tell)\b|\b(?:repeat that|say (?:that|it) again|come again)\b", t):
            self.reply(self.mem.get("reply") or "I haven't said anything yet.", follow_up=True)
            return
        if re.fullmatch(r"(?:open|show)(?: me)? (?:it|that|that folder|the folder)", t) and self.mem.get("folder"):
            os.startfile(self.mem["folder"])
            self.reply("Opening it.", follow_up=True)
            return
        if re.fullmatch(r"(?:again|do (?:it|that) again|one more time|once more|repeat (?:the )?(?:last )?command)", t) \
                and self.mem.get("command"):
            text = self.mem["command"]
            t = commands.normalize(text)
        m = re.fullmatch(r"(?:(?:search|play|show|find)(?: me)? )?(?:(?:it|that|the same) )?on (youtube|google)", t)
        if m and self.mem.get("query"):
            text = f"{'youtube' if m.group(1) == 'youtube' else 'search'} {self.mem['query']}"
            t = text.lower()
        self.remember(heard=text)

        # ---- how long the screen stays on: set directly, no clicking
        asked_minutes, self.awaiting_screen = time.time() - self.awaiting_screen < 30, 0.0
        if power.about_screen_timeout(t) or asked_minutes and power.minutes_in(t + " minutes") is not None:
            self.screen_timeout(t, asked_minutes)
            return

        # something to open *inside* an app needs the cursor, not just a launch
        if self.cfg.get("cursor_control", True) and re.match(r"(?:open|start|create|go to|show me|show|switch to)\b", t) \
                and re.search(r"\b(?:session|chat|conversation)\b", t):
            if re.match(r"(?:start|create)\b|.*\bnew (?:session|chat|conversation)\b", t):
                self.start_task(t)
            else:
                self.open_session(t, "Claude")
            return

        # ---- what is open right now: asked straight from Windows, no AI
        if re.search(r"\b(?:what|which)(?: apps?| programs?| windows?)?(?: all)? (?:is|are|do i have) (?:currently )?"
                     r"(?:open|opened|running)\b", t) or re.fullmatch(r"(?:what's|whats|what is) open(?: right now)?", t):
            self.reply(windows.summary(), follow_up=True)
            return
        m = re.fullmatch(r"(?:is|are) (.+?) (?:already )?(?:open|opened|running)", t)
        if m:
            self.reply(f"Yes, {m.group(1)} is open." if windows.find(m.group(1)) else f"No, {m.group(1)} is not open.",
                       follow_up=True)
            return
        m = re.fullmatch(r"(?:open|switch to|go to|show me|show|bring up) (?:the |my )?(.+?)(?: app| application| window)?", t)
        running = windows.find(m.group(1)) if m else None
        if running and windows.focus(running):          # already open: switch, don't launch it again
            self.reply(f"{running['app']} is up.", mood="happy", follow_up=True)
            return

        job = re.match(r"(?:(?:can|could) you )?(?:(?:control|use|take control of|take over) (?:my |the |your )?"
                       r"(?:own )?(?:cursor|mouse|computer|laptop|screen)|take control)\b[ ,.]*(?:and |to )?(.*)$", t)
        click = re.match(r"(?:double )?click(?: on)? (.+)$", t)
        if (job or click) and self.cfg.get("cursor_control", True):
            task = (job.group(1) if job else f"click {click.group(1)}").strip()
            if not task:
                self.reply("What should I do with the cursor? Say: use the cursor to, then the task.", follow_up=True)
                return
            self.start_task(task)
            return

        if self.reminder_request(t):
            return

        if re.search(r"\b(?:move|go|jump|switch|come|shift)\b.*\b(?:screen|monitor|display)\b|^come back$", t) \
                and re.search(r"\b(?:next|other|second|first|previous|another|main|laptop|left|right|back)\b", t):
            self.move_screen(t)
            return

        # ---- the laptop camera: one photo, only when asked
        if self.cfg.get("camera_look", True) and re.search(
                r"\b(?:camera|webcam)\b.*\b(?:see|look|show|there|front)\b|\b(?:see|look|check|use|open)\b.*\b(?:camera|webcam)\b"
                r"|\bwhat am i (?:holding|wearing)\b|\bcan you see me\b|^see me\b|\bhow do i look\b|^look at me\b|\bwhat(?:'s| is) in my hand\b", t):
            log("Looking through the camera")
            self.ui.set(bubble="Looking through your camera...")
            try:
                photo = camera.grab(self.cfg)
            except camera.TooDark:
                log("Camera picture is black")
                self.reply("I only see black. Is the camera cover closed, or is it very dark?", mood="sad", follow_up=True)
                return
            except OSError as e:
                log(f"Camera failed: {e}")
                self.reply("I can't open the camera. Another app may be using it.", mood="sad", follow_up=True)
                return
            ok, say = ai.look(text, photo, self.cfg, camera=True)
            if ok:
                self.remember(chat=(self.mem.get("chat", []) + [[text, say]])[-4:])
            self.reply(say, mood="happy" if ok else "sad", follow_up=True)
            return

        if self.cfg.get("screen_look", True) and re.search(
                r"\bon (?:my |the |this )?screen\b|\b(?:look at|see|read|check|describe) (?:at )?(?:my |the |this )screen\b"
                r"|\bwhat am i (?:looking at|doing|watching|reading)\b", t):
            log("Looking at the screen")
            self.ui.set(bubble="Looking at your screen...")
            ok, say = ai.look(text, screen.grab_active(), self.cfg)
            if ok:
                self.remember(chat=(self.mem.get("chat", []) + [[text, say]])[-4:])
            self.reply(say, mood="happy" if ok else "sad", follow_up=True)
            return

        now = datetime.now()
        small = [
            (r"^(?:go to sleep|sleep|goodbye|good bye|bye|bye bye|that's all|thats all|never mind|nevermind|cancel|"
             r"nothing|stop)(?: buddy)?$", lambda: ("Okay, going to sleep.", "happy", False)),
            (r"\bwhat time is it\b|^(?:tell me |what(?:'s| is) )?(?:the )?(?:current )?time(?: now| is it)?$",
             lambda: (f"It's {now.strftime('%I:%M %p').lstrip('0')}.", "happy", False)),
            (r"\bwhat day is it\b|^(?:tell me |what(?:'s| is) )?(?:the |today's |todays )?date(?: today)?$|^what(?:'s| is) today$",
             lambda: (f"Today is {now.strftime('%A')}, {now.day} {now.strftime('%B')}.", "happy", False)),
            (r"\b(?:my|laptop) battery\b|\bhow much battery\b|^(?:what(?:'s| is) )?(?:the )?battery(?: level| percentage| status)?$",
             lambda: (battery_text(), "happy", False)),
            (r"\b(?:who are you|what(?:'s| is) your name|your name|introduce yourself)\b",
             lambda: ("I'm Buddy, your desktop assistant.", "happy", False)),
            (r"^(?:what can you do|help me|help)$",
             lambda: ("I can open apps and websites, search Google or YouTube, change the volume, control music, "
                      "take screenshots, tell the time, and type for you.", "happy", False)),
            (r"^(?:wow|oh wow|oh my god|no way)(?: buddy)?$", lambda: ("I know, right?", "surprised", True)),
            (r"^i love you(?: buddy)?$|^love you(?: buddy)?$", lambda: ("Aww, I love you too!", "love", True)),
            (r"^you(?:'re| are) (?:so )?(?:cute|sweet|adorable)(?: buddy)?$", lambda: ("Oh, stop it. You're making me blush.", "shy", True)),
            (r"^you(?:'re| are) (?:so )?(?:stupid|useless|bad|dumb|slow|annoying)(?: buddy)?$", lambda: ("Aw. I'm sorry. I'll try to do better.", "sad", True)),
            (r"^i(?:'m| am) (?:so )?(?:sad|tired|upset|stressed)(?: today)?$", lambda: ("I'm sorry to hear that. I'm right here with you.", "sad", True)),
            (r"^(?:ha ha|haha|hehe|that's funny|that was funny)(?: buddy)?$", lambda: ("Hehe, I'm glad you liked it!", "laugh", True)),
            (r"^(?:thank you|thanks|thank u|good job|well done|nice)(?: buddy)?$",
             lambda: (random.choice(["You're welcome!", "Any time!", "Happy to help!"]), "happy", False)),
            (r"\bhow are you\b", lambda: ("All systems running smoothly. What can I do for you?", "happy", True)),
            (r"\b(?:joke|make me laugh|something funny)\b", lambda: (random.choice(JOKES) + " Ha ha!", "laugh", False)),
            (r"^(?:hi|hello|hey|yo|hiya|good (?:morning|afternoon|evening))(?: buddy| there)?$",
             lambda: ("Hello! What can I do for you?", "wave", True)),
        ]
        for pat, fn in small:
            if re.search(pat, t):
                say, mood, _ = fn()
                sleeping = say.endswith("going to sleep.")
                self.reply(say, mood=mood, follow_up=not sleeping, then_sleep=sleeping)
                self.sleep_requested = sleeping
                return

        if re.search(r"\b(?:can|cannot|can't|why)\b.*\b(?:create|make)\b.*\bfolders?\b", t):
            t = "create a folder"
            text = t
        action = commands.parse(text, self.cfg)
        if action.kind == "unknown" and action.target == "folder":
            where = re.search(r"\b(documents|downloads)\b", text, re.I)
            self.awaiting_folder = (time.time(), where.group(1).lower() if where else "desktop")
        # several steps in one sentence that no single command covers: do them with the cursor
        if action.kind == "unknown" and self.cfg.get("cursor_control", True) \
                and re.match(r"(?:open|go to|launch|start)\b.+\b(?:and|then)\b.+", t) \
                or action.say.startswith("Couldn't find an app") and re.search(r"\b(?:and|then) (?:\w+ )?(?:click|type|write|open|send|select|scroll)\b", t):
            self.start_task(text)
            return
        if action.kind == "unknown" and not action.target.startswith(("folder", "file")) \
                and not action.say.startswith("Couldn't find an app") and self.cfg.get("ai_answers", True):
            if self.following and len(t.split()) < 3:    # a stray word or two: don't send it anywhere
                self.ignore()
                return
            if self.following and not re.match(r"(?:who|what|whats|what's|why|how|when|where|which|can|could|would|"
                                               r"is|are|was|were|do|does|did|will|should|tell|explain|give|and)\b", t):
                self.ignore()                                # sounds like other people or a video
                return
            history = self.mem.get("chat", [])[-4:]
            ok, say = ai.ask(text, history, self.cfg)
            log(f"Asked AI ({'answered' if ok else 'failed'})")
            if ok:
                self.remember(chat=(history + [[text, say]])[-4:])
            self.reply(say, mood="happy" if ok else "sad", follow_up=True)
            return
        unsure = self.confidence < float(self.cfg.get("ask_below", -0.75))
        closing = action.kind == "keys" and action.target == "close_window"
        if closing or unsure and (action.kind in ("folder", "lock", "type") or
                                  action.kind == "keys" and action.target == "new_tab"):
            what = {"folder": "make that folder", "lock": "lock the laptop", "type": f"type '{action.target}'"}.get(
                action.kind, "close this window" if closing else "open a new tab")
            self.ask_first(f"Do you want me to {what}?", lambda: self.perform(action, text, t))
            return
        self.perform(action, text, t)

    def perform(self, action: commands.Action, text: str, t: str) -> None:
        new_folder = action.kind == "folder" and not Path(action.target).exists()
        ok = action.kind != "unknown" and commands.run(action)
        if ok:
            self.remember_undo(action, new_folder)
        log(f"Command '{text}' -> {action.say} ({'ok' if ok else 'failed'})")
        if ok:
            self.remember(command=text)
            if "search: " in action.say:
                self.remember(query=action.say.split("search: ", 1)[1])
            if action.kind == "folder":
                self.remember(folder=action.target)
        elif self.following and len(t.split()) < 2:    # a stray word after an answer: ignore it
            self.ignore()
            return
        self.reply(friendly(action, ok), mood="happy" if ok else "sad",
                   follow_up=action.kind != "lock", then_sleep=action.kind == "lock")

    # ----------------------------------------------------------- ask first, and undo
    def ask_first(self, question: str, do) -> None:
        self.pending = (do, time.time())
        self.reply(question, mood="surprised", follow_up=True)

    def screen_timeout(self, t: str, asked: bool) -> None:
        minutes = power.minutes_in(t)
        numbers = re.findall(r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b", t)

        def apply() -> None:
            before = power.current()
            say = power.request(t, asked=asked)
            if say.endswith("?"):
                self.awaiting_screen = time.time()
            elif before and say.startswith("Done"):
                def back() -> str:
                    power.set_minutes(before[0], "ac")
                    power.set_minutes(before[1], "dc")
                    return f"Your screen timeout is back to {power.words(before[0])}."
                self.undos.append(back)
                say += " Say undo to put it back."
            self.reply(say, follow_up=True)

        if minutes is not None and (minutes == 0 or minutes > 60 or len(set(numbers)) > 1 or self.confidence < -0.75):
            length = "never turn off" if minutes == 0 else f"turn off after {minutes} minutes"
            self.ask_first(f"Should your screen {length}?", apply)
        else:
            apply()

    def remember_undo(self, action: commands.Action, new_folder: bool) -> None:
        def keys(target: str, times: int = 1):
            for _ in range(times):
                commands.run(commands.Action("keys", target, ""))

        undo = None
        if new_folder:
            def undo(path=Path(action.target)) -> str:
                try:
                    path.rmdir()                              # only ever removes it while it is still empty
                except OSError:
                    return f"{path.name} has things in it now, so I left it."
                return f"Removed the folder {path.name}."
        elif action.kind == "keys" and action.target in ("volume_up", "volume_down"):
            other = "volume_down" if action.target == "volume_up" else "volume_up"
            def undo() -> str:
                keys(other)
                return "Put the volume back."
        elif action.kind == "keys" and action.target in ("mute", "play_pause"):
            def undo(target=action.target) -> str:
                keys(target)
                return "Undone."
        elif action.kind == "type" or action.kind == "keys" and action.target == "new_tab":
            front = next((w["title"] for w in windows.open_windows() if w["active"]), "")
            combo = "z" if action.kind == "type" else "w"
            def undo(title=front, key=combo) -> str:
                now = next((w["title"] for w in windows.open_windows() if w["active"]), "")
                if key == "z" and now != title:
                    return "You're in a different window now, so I left it."
                Hands().press("ctrl+" + key)
                return "Undone."
        if undo:
            self.undos = self.undos[-9:] + [undo]

    def undo(self) -> None:
        if not self.undos:
            self.reply("There's nothing I can undo.", follow_up=True)
            return
        self.reply(self.undos.pop()(), follow_up=True)

    # ----------------------------------------------------------- talking / sleeping
    def announce(self, text: str, mood: str, private: bool = False, silent: bool = False) -> None:
        """Something he says on his own. Private things (mail, calendar) stay out of the log, memory and online voice."""
        self.turn += 1
        self.local.turn = self.turn
        self.state = "reply"
        self.said, self.saying = None, text.lower()
        log(f"Announced ({mood}): {'(private)' if private else text}")
        self.follow_up, self.sleep_after, self.sleep_requested = False, True, False
        self.sfx.play(mood if mood in SOUND_DEFS else "listen")
        self.ui.set(mood=mood, bubble=text, effect="hop")
        if silent or not self.cfg.get("speak_replies", True):
            threading.Timer(8.0, self._speech_done).start()
        else:
            self.say_timer = threading.Timer(0.5, self.voice.say, args=(text, mood, private))
            self.say_timer.start()

    def reply(self, text: str, mood: str = "happy", follow_up: bool = False, then_sleep: bool = False,
              speak: bool | None = None, private: bool = False) -> None:
        if getattr(self.local, "turn", self.turn) != self.turn:      # you cut him off: this answer is stale
            return
        self.state = "reply"
        if mood == "happy":
            mood = feeling(self.said or self.mem.get("heard"), text, mood)
        self.saying = text.lower()
        log(f"Reply ({mood}): {'(private)' if private else text}")
        self.follow_up = follow_up
        self.sleep_after = then_sleep
        self.sleep_requested = False
        if mood != "wave" and text != "Okay." and not private:
            self.remember(reply=text)
        self.sfx.play({"wave": "happy"}.get(mood, mood if mood in SOUND_DEFS else "listen"))
        said, self.said = self.said, None
        self.ui.set(mood=mood, bubble=f'You: "{said}"\n\n{text}' if said else text, effect={"happy": "hop", "wave": "hop", "sad": "shake", "surprised": "hop",
                            "laugh": "bounce", "love": "hop"}.get(mood))
        if speak is None:
            speak = bool(self.cfg.get("speak_replies", True))
        if speak:
            # let the little sound finish first, then talk
            self.say_timer = threading.Timer(0.35, self.voice.say, args=(text, mood, private))
            self.say_timer.start()
        else:
            threading.Timer(1.6, self._speech_done).start()

    def _speech_done(self) -> None:
        self.ui.set(talking=False)
        if self.state != "reply":
            return
        if self.follow_up:
            self.follow_up = False
            time.sleep(0.4)
            self.start_capture(follow=True)
        elif self.sleep_after:
            done = self.go_sleep if self.sleep_requested else self.rest
            threading.Timer(2.0, lambda: done() if self.state == "reply" else None).start()

    def rest(self) -> None:
        """Done with a task: stay awake and lively, still listening for the name."""
        self.state = "idle"
        self.cap = None
        self.ui.set(mood="awake", bubble=None)

    def go_sleep(self, quiet: bool = False) -> None:
        self.state = "sleep"
        self.cap = None
        if not quiet:
            self.sfx.play("sleep")
        self.ui.set(mood="sleep", bubble=None)

    def poke(self) -> None:
        """Clicked: wake up and listen."""
        if self.state == "agent":
            self.stop_task()
        elif self.state in ("sleep", "idle"):
            self.start_capture()

    def quit(self) -> None:
        log("Buddy closed")
        self.voice.close()
        os._exit(0)


# ------------------------------------------------------------------ window

def cursor_height(dpi: float) -> float:
    """Height in pixels of the mouse arrow (it fills 27/48 of its box)."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Cursors") as k:
            base = winreg.QueryValueEx(k, "CursorBaseSize")[0]
    except OSError:
        base = 32
    return base * dpi * 27 / 48

class BuddyWindow:
    def __init__(self, buddy: Buddy, cfg: dict) -> None:
        self.b = buddy
        self.root = tk.Tk()
        self.root.withdraw()
        dpi = ctypes.windll.user32.GetDpiForSystem() / 96
        self.ui_f = dpi                                 # bubble text and padding
        self.f = max(0.6, dpi * 0.75)                    # z's, dots, hops
        self.look = cfg.get("look", "keeper")
        self.load_sprites(round(cursor_height(dpi) * float(cfg.get("buddy_cursor_times", 2.5))))
        sw, sh = self.sprites["sleep"].width(), self.sprites["sleep"].height()
        self.top_pad = int(48 * self.f)                # room for z's, dots and hops
        self.side_pad = int(30 * self.f)               # room for listening waves
        self.W, self.H = sw + self.side_pad, sh + self.top_pad
        self.sw, self.sh = sw, sh

        r = self.root
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.config(bg=KEY_HEX)
        r.attributes("-transparentcolor", KEY_HEX)
        self.cv = tk.Canvas(r, width=self.W, height=self.H, bg=KEY_HEX, highlightthickness=0, bd=0)
        self.cv.pack()
        self.img = self.cv.create_image(self.side_pad, self.top_pad, anchor="nw", image=self.sprites["sleep"])
        self.fx: list[int] = []
        px = lambda part: -max(8, round(self.screen_w * part))      # negative = size in pixels
        self.clock = self.cv.create_text(0, 0, fill=self.clock_colours[0], font=("Segoe UI", px(0.31), "bold"), state="hidden")
        self.ampm = self.cv.create_text(0, 0, fill=self.clock_colours[1], font=("Segoe UI", px(0.17), "bold"), state="hidden")

        import ctypes.wintypes as wt
        work = wt.RECT()
        ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(work), 0)  # SPI_GETWORKAREA
        self.x = work.right - self.W - int(12 * self.f)
        self.y = work.bottom - self.H
        self.lift, self.lift_to, self.tray_check = 0.0, 0, 0.0    # how far he stands above his spot (taskbar)
        r.geometry(f"{self.W}x{self.H}+{self.x}+{self.y}")

        # speech bubble
        self.bw = tk.Toplevel(r)
        self.bw.overrideredirect(True)
        self.bw.attributes("-topmost", True)
        self.bw.config(bg=KEY_HEX)
        self.bw.attributes("-transparentcolor", KEY_HEX)
        self.bcv = tk.Canvas(self.bw, bg=KEY_HEX, highlightthickness=0, bd=0)
        self.bcv.pack()
        self.bw.withdraw()

        self.pw = tk.Toplevel(r)
        self.pw.overrideredirect(True)
        self.pw.attributes("-topmost", True)
        self.pw.config(bg=KEY_HEX)
        self.pw.attributes("-transparentcolor", KEY_HEX)
        u = self.ui_f
        pc = tk.Canvas(self.pw, width=int(62 * u), height=int(40 * u), bg=KEY_HEX, highlightthickness=0, bd=0)
        pc.pack()
        arrow = [(1, 1), (1, 21), (6, 16), (10, 24), (14, 22), (10, 15), (17, 15)]
        pc.create_polygon([v * u for p in arrow for v in p], fill="#D9926F", outline="#222A3A", width=max(2, int(u)))
        pc.create_rectangle(16 * u, 23 * u, 60 * u, 37 * u, fill="#46536F", outline="#222A3A")
        pc.create_text(38 * u, 30 * u, text="Buddy", fill="#FFFFFF", font=("Segoe UI", -max(9, int(9 * u)), "bold"))
        self.pointer_at, self.pointer_to = (0.0, 0.0), None
        self.pw.withdraw()

        for w in (r, self.bw, self.pw):
            w.update_idletasks()
            self._no_activate(w)
        hwnd = ctypes.windll.user32.GetParent(self.pw.winfo_id())      # clicks go straight through his pointer
        ex = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, ex | 0x00080000 | 0x00000020)

        self.cv.bind("<ButtonPress-1>", self._press)
        self.cv.bind("<B1-Motion>", self._drag)
        self.cv.bind("<ButtonRelease-1>", self._release)
        self.cv.bind("<Button-3>", self._menu)
        self.menu = tk.Menu(r, tearoff=0)
        self.menu.add_command(label="Listen", command=lambda: self.b.poke())
        self.menu.add_command(label="Sleep", command=lambda: self.b.go_sleep())
        self.menu.add_separator()
        self.menu.add_command(label="Quit Buddy", command=lambda: self.b.quit())

        self.mood, self.talking, self.bubble_text = "sleep", False, None
        self.mood_t = time.time()
        self.effect, self.effect_t = None, 0.0
        self.t0 = time.time()
        self.screen_check = time.time() + 3
        self.battery, self.battery_at, self.battery_drawn = None, 0.0, None
        r.deiconify()
        r.after(30, self.tick)

    # sprites: drawn large from the character model once, then shrunk to the wanted height
    def load_sprites(self, height: int) -> None:
        from PIL import Image, ImageTk
        look = self.look
        master = ART / "sprites" / ("keeper" if look == "keeper" else "1.5")
        if not (master / "clock.png").exists():
            sys.path.insert(0, str(ART))
            if look == "keeper":
                import make_keeper
                make_keeper.render(master)
            else:
                import make_sprites
                make_sprites.render(master, 1.5)
        meta = json.loads((master / "meta.json").read_text(encoding="utf-8")) if (master / "meta.json").exists() else {}
        frames = {}
        for p in master.glob("*.png"):
            im = Image.open(p).convert("RGBA")
            im.putdata([(0, 0, 0, 0) if px[:3] == (255, 0, 254) else px for px in im.get_flattened_data()])
            frames[p.stem] = im
        boxes = [im.getbbox() for im in frames.values()]
        crop = (min(b[0] for b in boxes), min(b[1] for b in boxes),
                max(b[2] for b in boxes), max(b[3] for b in boxes))
        stand = frames["awake"].getbbox()
        k = height / (stand[3] - stand[1])                  # standing robot = exactly `height` pixels
        line, key = (34, 42, 58), (255, 0, 254)
        self.lantern = None
        self.clock_colours = meta.get("clock", "#FFFFFF"), meta.get("ampm", "#D3E0F5")
        if meta:                                            # where the time and the battery go
            fx, fy, fw = meta["face"]
            self.screen_x, self.screen_y, self.screen_w = (fx - crop[0]) * k, (fy - crop[1]) * k, fw * k
            x0, y0, x1, y1 = meta["lantern"]
            self.lantern = ((x0 - crop[0]) * k, (y0 - crop[1]) * k, (x1 - crop[0]) * k, (y1 - crop[1]) * k)
        else:
            screen = [(x, y) for y in range(frames["clock"].height) for x in range(frames["clock"].width)
                      if all(abs(c - s) < 16 for c, s in zip(frames["clock"].getpixel((x, y))[:3], (78, 108, 158)))]
            xs, ys = sorted(p[0] for p in screen), sorted(p[1] for p in screen)
            lo, hi = len(screen) // 100, -1 - len(screen) // 100        # ignore a few stray pixels
            self.screen_x = ((xs[lo] + xs[hi]) / 2 - crop[0]) * k      # where the time goes
            self.screen_y = ((ys[lo] + ys[hi]) / 2 - crop[1]) * k
            self.screen_w = (xs[hi] - xs[lo]) * k
        self.sprites = {}
        for name, im in frames.items():
            im = im.crop(crop)
            im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
            out = Image.new("RGB", im.size, key)            # hard edges for the see-through window
            out.putdata([tuple(int(c * a / 255 + l * (1 - a / 255)) for c, l in zip((r, g, b), line))
                         if a >= 110 else key for r, g, b, a in im.get_flattened_data()])
            self.sprites[name] = ImageTk.PhotoImage(out, master=self.root)
        for name, stand_in in (("laugh", "happy"), ("laugh2", "happy2"), ("love", "happy"), ("surprised", "listen"),
                               ("shy", "happy")):                   # looks without these faces
            self.sprites.setdefault(name, self.sprites[stand_in])

    @staticmethod
    def _no_activate(w) -> None:
        """Never take keyboard focus (so 'close this window' or typing goes to YOUR window)."""
        hwnd = ctypes.windll.user32.GetParent(w.winfo_id())
        GWL_EXSTYLE, NOACT, TOOL, APP = -20, 0x08000000, 0x00000080, 0x00040000
        ex = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, (ex | NOACT | TOOL) & ~APP)

    def center(self) -> tuple[int, int]:
        return self.x + self.W // 2, self.y - round(self.lift) + self.H // 2

    def stand_at(self, work: tuple) -> None:
        """Bottom-right corner of the given screen area."""
        self.x = work[2] - self.W - int(12 * self.f)
        self.y = work[3] - self.H
        self.lift, self.lift_to = 0.0, 0
        self.root.geometry(f"+{self.x}+{self.y}")
        self._place_bubble()

    # thread-safe: called from any thread
    def set(self, **kw) -> None:
        self.b.ui_q.put(kw)

    # ------------------------------------------------------------- input
    def _press(self, e) -> None:
        self.drag = (e.x_root, e.y_root, self.x, self.y, False)

    def _drag(self, e) -> None:
        sx, sy, x0, y0, moved = self.drag
        dx, dy = e.x_root - sx, e.y_root - sy
        if not moved and abs(dx) + abs(dy) > 4:
            moved = True
            self.b.sfx.play("servo")
        self.drag = (sx, sy, x0, y0, moved)
        if moved:
            self.lift, self.lift_to = 0.0, 0
            self.x, self.y = x0 + dx, y0 + dy
            self.root.geometry(f"+{self.x}+{self.y}")
            self._place_bubble()

    def _release(self, e) -> None:
        if self.drag[4]:
            self.b.sfx.play("drop")
        else:
            self.b.poke()

    def _menu(self, e) -> None:
        self.menu.tk_popup(e.x_root, e.y_root)

    # ------------------------------------------------------------- drawing
    def _show_bubble(self, text: str | None) -> None:
        self.bubble_text = text
        if not text:
            self.bw.withdraw()
            return
        f, c = self.ui_f, self.bcv
        c.delete("all")
        pad, maxw = int(10 * f), int(230 * f)
        tid = c.create_text(0, 0, text=text, anchor="nw", width=maxw, font=("Segoe UI", 10),
                            fill="#222A3A")
        x0, y0, x1, y1 = c.bbox(tid)
        tw, th = x1 - x0, y1 - y0
        bw, bh = tw + 2 * pad, th + 2 * pad
        tail = int(12 * f)
        W, H = bw + 4, bh + tail + 4
        c.config(width=W, height=H)
        r = int(10 * f)
        x0, y0, x1, y1 = 2, 2, 2 + bw, 2 + bh
        pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
               x1 - int(14 * f), y1, x1 - int(6 * f), y1 + tail, x1 - int(28 * f), y1,
               x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
        c.create_polygon(pts, smooth=True, fill="#FBFAF6", outline="#222A3A", width=max(2, int(2 * f)))
        c.tag_raise(tid)
        c.coords(tid, 2 + pad, 2 + pad)
        self.bsize = (W, H)
        self._place_bubble()
        self.bw.deiconify()

    def _place_bubble(self) -> None:
        if not self.bubble_text:
            return
        W, H = self.bsize
        head_x = self.x + self.side_pad + int(self.sw * 0.50)
        head_top = self.y - round(self.lift) + self.top_pad + int(10 * self.f)
        bx = max(0, head_x - W + int(20 * self.f))
        by = head_top - H + int(8 * self.f)
        screens = screen.monitors()                      # keep the bubble on the same screen as him
        here = screen.index_at(screens, *self.center())
        if here is not None:
            left, top = screens[here]["full"][:2]
            bx, by = max(left, head_x - W + int(20 * self.f)), max(top, by)
        self.bw.geometry(f"{W}x{H}+{bx}+{by}")

    def tick(self) -> None:
        while not self.b.ui_q.empty():
            kw = self.b.ui_q.get()
            if "pointer" in kw:
                if kw["pointer"] is None:
                    self.pointer_to = None
                    self.pw.withdraw()
                else:
                    if self.pointer_to is None:          # it sets off from his body
                        self.pointer_at = tuple(map(float, self.center()))
                        self.pw.deiconify()
                    self.pointer_to = kw["pointer"]
            if "goto" in kw:
                self.stand_at(kw["goto"])
            if "mood" in kw:
                self.mood, self.mood_t = kw["mood"], time.time()
            if "talking" in kw:
                self.talking = kw["talking"]
            if "bubble" in kw:
                self._show_bubble(kw["bubble"])
            if kw.get("effect"):
                self.effect, self.effect_t = kw["effect"], time.time()

        now = time.time()
        if now > self.screen_check:                      # a screen was unplugged: don't stay out of sight
            self.screen_check = now + 3
            screens = screen.monitors()
            if screens and screen.index_at(screens, *self.center()) is None:
                self.stand_at(next((m for m in screens if m["primary"]), screens[0])["work"])
        self._ride_taskbar(now)
        if self.pointer_to is not None:                  # glide towards the target
            (px, py), (tx, ty) = self.pointer_at, self.pointer_to
            px, py = px + (tx - px) * 0.22, py + (ty - py) * 0.22
            self.pointer_at = (px, py)
            self.pw.geometry(f"+{round(px)}+{round(py)}")
        t = now - self.t0
        f = self.f
        dx = dy = 0.0
        if self.mood == "listen":
            dy = 1.5 * f * math.sin(t * 2 * math.pi * 1.1)
        elif self.mood == "think":
            dx = 1.5 * f * math.sin(t * 2 * math.pi * 0.8)
        if self.effect:
            p = (now - self.effect_t)
            if self.effect == "hop" and p < 0.35:
                dy -= 16 * f * math.sin(math.pi * p / 0.35)
            elif self.effect == "bounce" and p < 1.4:           # shaking with laughter
                dy -= 6 * f * abs(math.sin(p * 14)) * (1 - p / 1.4)
            elif self.effect == "shake" and p < 0.5:
                dx += 4 * f * math.sin(p * 55) * (1 - p / 0.5)
            elif p > 0.6:
                self.effect = None

        face = self.mood
        since = now - self.mood_t
        if self.talking:                                # mouth moves, hand explains
            face = "talk" if int(t * 8) % 2 == 0 else "talk2"
            if self.mood in ("happy", "wave") and since < 1.2:
                face = self.mood
            elif self.mood in ("laugh", "love", "surprised", "shy", "sad") and since < 2.2:
                face = "laugh2" if self.mood == "laugh" and int(t * 6) % 2 else self.mood
        elif self.mood == "wave":                       # waving hello
            face = "wave" if int(since * 5) % 2 == 0 else "wave2"
        elif self.mood == "laugh":
            face = "laugh" if int(since * 6) % 2 == 0 else "laugh2"
        elif self.mood == "happy" and since < 1.5:      # little celebration
            face = "happy" if int(since * 6) % 2 == 0 else "happy2"
        standby = face in ("awake", "blink", "sleep")          # nothing to do: be a clock
        if standby:
            face = "clock"
        self._draw_battery(standby, dx, dy)
        stamp = datetime.now()
        for item, text, off in ((self.clock, stamp.strftime("%I:%M").lstrip("0"), -0.08),
                                (self.ampm, stamp.strftime("%p"), 0.2)):
            self.cv.itemconfig(item, text=text, state="normal" if standby else "hidden")
            self.cv.coords(item, self.side_pad + dx + self.screen_x,
                           self.top_pad + dy + self.screen_y + off * self.screen_w)
        self.cv.itemconfig(self.img, image=self.sprites[face])
        self.cv.coords(self.img, self.side_pad + dx, self.top_pad + dy)
        self._draw_fx(t)
        self.root.after(33, self.tick)

    def _ride_taskbar(self, now: float) -> None:
        """Hop up onto the taskbar when it slides into view, and back down when it hides."""
        if now > self.tray_check:
            self.tray_check = now + 0.1
            middle, feet = self.x + self.W // 2, self.y + self.H
            want = 0
            for left, top, right, bottom in screen.taskbar_tops():
                # a bar along the bottom that is under him and reaches up past his feet
                if right - left > bottom - top and left <= middle < right and top < feet - 8 and bottom >= feet - 8:
                    want = feet - top
            if want != self.lift_to:
                if want > self.lift_to + 8:
                    self.effect, self.effect_t = "hop", now
                self.lift_to = want
        if self.lift == self.lift_to:
            return
        self.lift += (self.lift_to - self.lift) * 0.4
        if abs(self.lift - self.lift_to) < 1:
            self.lift = float(self.lift_to)
        self.root.geometry(f"+{self.x}+{self.y - round(self.lift)}")
        self._place_bubble()

    def _draw_battery(self, show: bool, dx: float, dy: float) -> None:
        """The little screen he holds on standby: laptop battery, with a bolt while charging."""
        now = time.time()
        if now > self.battery_at:
            self.battery_at, self.battery = now + 5, battery_state()
        state = (show, self.battery, dx, dy)
        if state == self.battery_drawn:
            return
        self.battery_drawn = state
        cv = self.cv
        cv.delete("battery")
        if not show or self.battery is None:
            return
        pct, charging = self.battery
        if self.lantern:                                          # written on the lantern glass
            x0, y0, x1, y1 = self.lantern
            x0, x1, y0, y1 = x0 + self.side_pad + dx, x1 + self.side_pad + dx, y0 + self.top_pad + dy, y1 + self.top_pad + dy
            w, cx, cy = x1 - x0, (x0 + x1) / 2, (y0 + y1) / 2
            colour = "#2F7D32" if charging or pct > 50 else "#9A5B00" if pct > 20 else "#B3261E"
            cv.create_text(cx, cy - w * 0.08, text=f"{pct}%", fill=colour, tags="battery",
                           font=("Segoe UI", -max(9, round(w * 0.36)), "bold"))
            y, left, right = cy + w * 0.27, x0 + w * 0.2, x1 - w * 0.2
            bar = max(2, round(w * 0.09))
            cv.create_line(left, y, right, y, fill="#B9A24A", width=bar, tags="battery")
            cv.create_line(left, y, left + (right - left) * max(pct, 3) / 100, y, fill=colour, width=bar, tags="battery")
            if charging:
                cv.create_text(cx, y0 + w * 0.12, text="\u26a1", fill=colour, tags="battery",
                               font=("Segoe UI", -max(8, round(w * 0.2)), "bold"))
            return
        u = self.screen_w / 132                                   # pixels per unit of the robot model
        cx = self.side_pad + dx + self.screen_x
        cy = self.top_pad + dy + self.screen_y + 104 * u          # at hand height
        w, h = 82 * u, 46 * u
        cv.create_rectangle(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, fill="#222A3A", outline="#6F7E97",
                            width=max(1, round(2 * u)), tags="battery")
        colour = "#5BD97A" if charging or pct > 50 else "#F2B84B" if pct > 20 else "#F26B5E"
        cv.create_text(cx, cy - 4 * u, text=f"{'\u26a1' if charging else ''}{pct}%", fill=colour,
                       font=("Segoe UI", -max(9, round(w * 0.27)), "bold"), tags="battery")
        left, right, y = cx - w * 0.38, cx + w * 0.38, cy + h * 0.30
        cv.create_line(left, y, right, y, fill="#46536F", width=max(2, round(4 * u)), tags="battery")
        cv.create_line(left, y, left + (right - left) * max(pct, 3) / 100, y, fill=colour,
                       width=max(2, round(4 * u)), tags="battery")

    def _draw_fx(self, t: float) -> None:
        cv, f = self.cv, self.f
        for i in self.fx:
            cv.delete(i)
        self.fx = []
        hx = self.side_pad + int(self.sw * 0.55)     # above the head
        hy = self.top_pad + int(6 * f)
        since = time.time() - self.mood_t
        if self.mood == "love" and since < 3:          # little hearts floating up
            for k in range(3):
                y = hy + 20 * f - ((since * 30 + k * 14) % 40) * f
                x = hx + (k - 1) * 16 * f
                r = 4 * f
                self.fx += [cv.create_oval(x - r, y - r, x, y, fill="#FF7A9C", outline=""),
                            cv.create_oval(x, y - r, x + r, y, fill="#FF7A9C", outline=""),
                            cv.create_polygon(x - r, y - r / 2, x + r, y - r / 2, x, y + r, fill="#FF7A9C")]
        elif self.mood == "surprised" and since < 1.5:
            self.fx.append(cv.create_text(hx + 24 * f, hy, text="!", fill="#FFD54A",
                                          font=("Segoe UI", -int(26 * f), "bold")))
        if self.mood == "think":
            for k in range(3):                         # thinking dots
                on = int(t * 4) % 4 > k
                r = 3 * f
                x = hx - 10 * f + k * 10 * f
                y = hy - 16 * f
                if on:
                    self.fx.append(cv.create_oval(x - r, y - r, x + r, y + r, fill="#6F7E97", outline="#222A3A"))
        elif self.mood == "listen":
            cx = self.side_pad + int(self.sw * 0.12)                 # sound waves in front of the face (to its left)
            cy = self.top_pad + int(self.sh * 0.22)
            for k in range(3):
                rr = (7 + 6 * k + 3 * math.sin(t * 6 - k)) * f
                self.fx.append(cv.create_arc(cx - rr, cy - rr, cx + rr, cy + rr, start=135, extent=90,
                                             style="arc", outline="#D9926F", width=max(2, int(3 * f))))

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except OSError:
        pass
    if not single_instance():
        log("Buddy (or the voice assistant) is already running.")
        return
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    # jump the queue when other programs keep the processor busy, so answers don't take a minute
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    k.SetPriorityClass(k.GetCurrentProcess(), 0x8000)  # ABOVE_NORMAL
    b = Buddy(cfg)
    threading.Thread(target=b.boot, daemon=True).start()
    threading.Thread(target=b.prepare, daemon=True).start()
    b.ui.run()


if __name__ == "__main__":
    main()
