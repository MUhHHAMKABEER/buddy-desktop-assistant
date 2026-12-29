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
import commands
import reminders
import screen
from assistant import TARGET_RATE, Assistant, log, single_instance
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
        self.speaking = False
        self.quiet_until = 0.0
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self) -> None:
        for line in self.proc.stdout:
            if line.strip() != "done":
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
            log("Finished speaking")
            self.speaking = False
            self.quiet_until = time.time() + 0.6
            self.on_done()

    def say(self, text: str) -> None:
        self.speaking = True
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
    if action.kind == "unknown":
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
        self.agent = None
        try:                                     # what was said last, kept across restarts
            self.mem = json.loads(MEMORY.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.mem = {}
        apps = ", ".join(dict.fromkeys(list(cfg.get("sites", {})) + list(cfg.get("apps", {}))))
        self.prompt = (f"Voice commands for Buddy: open, search, set a timer, remind me, create a folder named, play, volume, screenshot, battery, time, "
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

    def start_capture(self, lead_in: list | None = None, follow: bool = False) -> None:
        self.following = follow                  # listening for the next question, no name needed
        self.cap = list(lead_in or [])
        self.cap_by_name = bool(lead_in)
        self.cap_t0 = time.time()
        self.cap_speech = False
        self.cap_last_loud = self.cap_t0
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
        if loud and after_chirp:
            self.cap_speech = True
            self.cap_last_loud = now
        if self.cap_speech and now - self.cap_last_loud > 1.2 or now - self.cap_t0 > 10:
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
                    self.task(self.transcribe(payload, "command"))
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
        got = reminders.parse(t, now)
        if not got:
            self.reply("When? Say: remind me in ten minutes to drink water.", follow_up=True)
            return True
        due, label = got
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
        if self.agent is None:
            self.agent = agent.Agent(self.cfg, Hands(), lambda at: self.ui.set(pointer=at), self.open_thing,
                                     lambda words: self.ui.set(bubble=f"{words}... (Esc to stop)"), log)
        self.state = "agent"                        # not listening for his name while he works
        self.said = None
        self.sfx.play("think")
        self.ui.set(mood="think", bubble=f'Task: "{task}" (Esc to stop)')

        def work() -> None:
            end = self.agent.run(task)
            self.reply(end, mood="happy", then_sleep=True)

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
        # "get a drop of Buddy, repeat that": what matters comes after the name
        text = re.split(r"\bbuddy\b\W+(?=\w+\W+\w+)", text, flags=re.I)[-1]
        t = commands.normalize(text)
        self.said = heard.strip() or None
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

        if self.following and re.fullmatch(r"(?:no|nope|no thanks|no thank you|nothing|nothing else|that's all|thats all|"
                                           r"that's it|stop|okay|ok|thanks|thank you)", t):
            self.reply("Okay.", mood="happy")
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
            (r"^(?:thank you|thanks|thank u|good job|well done|nice)(?: buddy)?$",
             lambda: (random.choice(["You're welcome!", "Any time!", "Happy to help!"]), "happy", False)),
            (r"\bhow are you\b", lambda: ("All systems running smoothly. What can I do for you?", "happy", True)),
            (r"\b(?:joke|make me laugh|something funny)\b", lambda: (random.choice(JOKES), "happy", False)),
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
        if action.kind == "unknown" and not action.target.startswith("folder") \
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
        ok = action.kind != "unknown" and commands.run(action)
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

    # ----------------------------------------------------------- talking / sleeping
    def reply(self, text: str, mood: str = "happy", follow_up: bool = False, then_sleep: bool = False,
              speak: bool | None = None) -> None:
        self.state = "reply"
        log(f"Reply ({mood}): {text}")
        self.follow_up = follow_up
        self.sleep_after = then_sleep
        self.sleep_requested = False
        if mood != "wave" and text != "Okay.":
            self.remember(reply=text)
        self.sfx.play({"happy": "happy", "wave": "happy", "sad": "sad"}.get(mood, "listen"))
        said, self.said = self.said, None
        self.ui.set(mood=mood, bubble=f'You: "{said}"\n\n{text}' if said else text, effect={"happy": "hop", "wave": "hop", "sad": "shake"}.get(mood))
        if speak is None:
            speak = bool(self.cfg.get("speak_replies", True))
        if speak:
            # let the little sound finish first, then talk
            threading.Timer(0.35, self.voice.say, args=(text,)).start()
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
        self.clock = self.cv.create_text(0, 0, fill="#FFFFFF", font=("Segoe UI", px(0.31), "bold"), state="hidden")
        self.ampm = self.cv.create_text(0, 0, fill="#D3E0F5", font=("Segoe UI", px(0.17), "bold"), state="hidden")

        import ctypes.wintypes as wt
        work = wt.RECT()
        ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(work), 0)  # SPI_GETWORKAREA
        self.x = work.right - self.W - int(12 * self.f)
        self.y = work.bottom - self.H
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
        r.deiconify()
        r.after(30, self.tick)

    # sprites: drawn large from the character model once, then shrunk to the wanted height
    def load_sprites(self, height: int) -> None:
        from PIL import Image, ImageTk
        master = ART / "sprites" / "1.5"
        if not (master / "clock.png").exists():
            sys.path.insert(0, str(ART))
            import make_sprites
            make_sprites.render(master, 1.5)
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

    @staticmethod
    def _no_activate(w) -> None:
        """Never take keyboard focus (so 'close this window' or typing goes to YOUR window)."""
        hwnd = ctypes.windll.user32.GetParent(w.winfo_id())
        GWL_EXSTYLE, NOACT, TOOL, APP = -20, 0x08000000, 0x00000080, 0x00040000
        ex = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, (ex | NOACT | TOOL) & ~APP)

    def center(self) -> tuple[int, int]:
        return self.x + self.W // 2, self.y + self.H // 2

    def stand_at(self, work: tuple) -> None:
        """Bottom-right corner of the given screen area."""
        self.x = work[2] - self.W - int(12 * self.f)
        self.y = work[3] - self.H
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
        head_top = self.y + self.top_pad + int(10 * self.f)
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
        elif self.mood == "wave":                       # waving hello
            face = "wave" if int(since * 5) % 2 == 0 else "wave2"
        elif self.mood == "happy" and since < 1.5:      # little celebration
            face = "happy" if int(since * 6) % 2 == 0 else "happy2"
        standby = face in ("awake", "blink", "sleep")          # nothing to do: be a clock
        if standby:
            face = "clock"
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

    def _draw_fx(self, t: float) -> None:
        cv, f = self.cv, self.f
        for i in self.fx:
            cv.delete(i)
        self.fx = []
        hx = self.side_pad + int(self.sw * 0.55)     # above the head
        hy = self.top_pad + int(6 * f)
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
    b.ui.run()


if __name__ == "__main__":
    main()
