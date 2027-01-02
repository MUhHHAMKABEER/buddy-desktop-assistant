"""Push-to-talk voice assistant for Windows, CPU only.

  Hold the dictation key (default Right Alt), speak, release -> the words are typed
  where your cursor is.
  Hold the command key (default Right Ctrl), speak, release -> it runs a PC command
  ("open chrome", "search youtube for lofi", "volume up", ...).

Speech recognition runs on this PC (faster-whisper). Nothing is sent online.
"""

from __future__ import annotations

import ctypes
import json
import os
import queue
import sys
import threading
import time
import winsound
from datetime import datetime
from pathlib import Path

import numpy as np
from pynput import keyboard

import commands
from paster import paste_text
from sound import sd

HERE = Path(__file__).resolve().parent
LOG = HERE / "assistant.log"
TARGET_RATE = 16000

KEYS = {  # Windows virtual-key codes
    "right_alt": 0xA5, "right_ctrl": 0xA3, "right_shift": 0xA1,
    "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79, "scroll_lock": 0x91, "pause": 0x13,
}
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105
LLKHF_INJECTED = 0x10
# Keys that should never reach other apps on their own (Alt alone opens menus).
SUPPRESS = {0xA5}

DEBUG = os.environ.get("VA_DEBUG", "").strip() == "1"
ALLOW_INJECTED = os.environ.get("VA_ALLOW_INJECTED", "").strip() == "1"  # only for automated tests

HALLUCINATIONS = {"you", "thank you", "thank you.", "thanks for watching!", "thanks for watching.",
                  "bye.", "bye", ".", "uh", "um"}


def log(msg: str, private: str | None = None) -> None:
    """Print to the console. The log file never gets dictated text (`private`)."""
    stamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{stamp}] {msg}{(' ' + private) if private else ''}", flush=True)
    if Path(sys.argv[0]).name.startswith("test_") or os.environ.get("BUDDY_TEST"):      # tests stay out of his own log
        return
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
    except OSError:
        pass


def beep(kind: str, enabled: bool) -> None:
    if not enabled:
        return
    tones = {"start": [(880, 70)], "stop": [(620, 60)], "ok": [(990, 50), (1320, 60)],
             "error": [(330, 220)], "ready": [(660, 60), (880, 60), (1100, 80)]}[kind]
    threading.Thread(target=lambda: [winsound.Beep(f, d) for f, d in tones], daemon=True).start()


def single_instance() -> bool:
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\PushToTalkVoiceAssistant")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


class Recorder:
    def __init__(self) -> None:
        self.stream: sd.InputStream | None = None
        self.chunks: list[np.ndarray] = []
        self.rate = TARGET_RATE

    def start(self) -> None:
        self.chunks = []
        dev = sd.query_devices(kind="input")
        self.rate = int(dev["default_samplerate"])
        self.stream = sd.InputStream(samplerate=self.rate, channels=1, dtype="float32",
                                     callback=lambda data, *_: self.chunks.append(data[:, 0].copy()))
        self.stream.start()

    def stop(self) -> np.ndarray:
        if self.stream is not None:
            self.stream.stop()
            self.stream.close()
            self.stream = None
        if not self.chunks:
            return np.zeros(0, dtype=np.float32)
        audio = np.concatenate(self.chunks)
        if self.rate != TARGET_RATE:  # resample to the 16 kHz whisper expects
            n = int(len(audio) * TARGET_RATE / self.rate)
            audio = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(np.float32)
        return audio


class Models(dict):
    """Speech models that load in the background: asking for one waits until it is there."""

    def __init__(self, names) -> None:
        super().__init__()
        self.there = {name: threading.Event() for name in names}

    def __getitem__(self, name: str):
        self.there[name].wait()
        return super().__getitem__(name)                 # KeyError: it could not be loaded (see the log)


class Assistant:
    def __init__(self, cfg: dict, load: bool = True) -> None:
        self.cfg = cfg
        self.dictation_vk = KEYS[cfg.get("dictation_key", "right_alt")]
        self.command_vk = KEYS[cfg.get("command_key", "right_ctrl")]
        self.min_hold = float(cfg.get("min_hold_seconds", 0.3))
        self.beeps = bool(cfg.get("beeps", True))
        self.recorder = Recorder()
        self.jobs: queue.Queue = queue.Queue()
        self.held: int | None = None      # which hotkey is down
        self.held_since = 0.0
        self.cancelled = False
        self.lock = threading.Lock()
        self.listener: keyboard.Listener | None = None

        self.model_for = {"dictation": cfg.get("dictation_model", "base.en"),
                          "command": cfg.get("command_model", "tiny.en")}
        self.models = Models(self.model_for.values())
        if load:
            self.load_models()

    def load_models(self) -> None:
        from faster_whisper import WhisperModel
        for name in dict.fromkeys(self.model_for.values()):
            t = time.time()
            how = {"device": "cpu", "compute_type": "int8", "cpu_threads": int(self.cfg.get("cpu_threads", os.cpu_count() or 4))}
            try:
                try:                                     # already on this PC: don't ask the internet first
                    model = WhisperModel(name, local_files_only=True, **how)
                except Exception:
                    log(f"Downloading speech model '{name}'...")
                    model = WhisperModel(name, **how)
                # one throw-away run so the first real request isn't slow
                list(model.transcribe(np.zeros(TARGET_RATE, dtype=np.float32), language="en",
                                      beam_size=1, without_timestamps=True, max_new_tokens=5)[0])
                self.models[name] = model
                log(f"Speech model '{name}' ready in {time.time() - t:.1f}s")
            except Exception as e:
                log(f"Speech model '{name}' could not load: {type(e).__name__}: {e}")
            finally:
                self.models.there[name].set()

    # ------------------------------------------------------------- keyboard hook
    # This runs inside Windows' low-level keyboard hook, so it must return fast:
    # heavy work goes to the worker thread.
    def win32_filter(self, msg, data):
        try:
            return self._filter(msg, data)
        except Exception as e:
            if type(e).__name__ == "SuppressException":  # pynput's way of swallowing the key
                raise
            log(f"Key hook error: {type(e).__name__}: {e}")
            return True

    def _filter(self, msg, data):
        vk, injected = data.vkCode, bool(data.flags & LLKHF_INJECTED)
        if DEBUG and (vk in (self.dictation_vk, self.command_vk) or 0xA0 <= vk <= 0xA5 or vk in (0x10, 0x11, 0x12)):
            log(f"[debug] key vk=0x{vk:02X} msg=0x{msg:03X} injected={injected}")
        if injected and not ALLOW_INJECTED:
            return True
        down = msg in (WM_KEYDOWN, WM_SYSKEYDOWN)
        up = msg in (WM_KEYUP, WM_SYSKEYUP)
        hot = vk in (self.dictation_vk, self.command_vk)

        with self.lock:
            if hot and down:
                if self.held is None:
                    self.held, self.held_since, self.cancelled = vk, time.time(), False
                    self.jobs.put(("start", vk, None))
            elif hot and up and self.held == vk:
                self.held = None
                long_enough = time.time() - self.held_since >= self.min_hold
                self.jobs.put(("stop", vk, (not self.cancelled) and long_enough))
            elif down and self.held is not None and not hot:
                # Another key pressed while holding (e.g. Right Ctrl+C): it's a shortcut, not speech.
                self.cancelled = True

        if vk in SUPPRESS and vk in (self.dictation_vk, self.command_vk):
            self.listener.suppress_event()
        return True

    # ------------------------------------------------------------------ worker
    def worker(self) -> None:
        while True:
            kind, vk, keep = self.jobs.get()
            try:
                if kind == "start":
                    self.recorder.start()
                    beep("start", self.beeps)
                    log("Listening..." + (" (dictation)" if vk == self.dictation_vk else " (command)"))
                elif kind == "stop":
                    audio = self.recorder.stop()
                    if not keep:
                        log("Ignored (key tap too short, or used as a shortcut)")
                        continue
                    beep("stop", self.beeps)
                    self.handle(vk, audio)
            except Exception as e:  # keep running whatever happens
                log(f"Error: {type(e).__name__}: {e}")
                beep("error", self.beeps)

    def transcribe(self, audio: np.ndarray, mode: str = "dictation") -> str:
        if len(audio) < TARGET_RATE * 0.25:
            return ""
        peak = float(np.abs(audio).max())
        if peak < 0.003:  # effectively silence (this laptop's mic outputs zeros when quiet)
            return ""
        audio = audio * min(0.9 / peak, 30.0)  # boost quiet recordings (mic level is low)
        segments, _ = self.models[self.model_for[mode]].transcribe(
            audio, language="en", beam_size=int(self.cfg.get("beam_size", 1)), vad_filter=True,
            condition_on_previous_text=False, without_timestamps=True,
            initial_prompt=getattr(self, "net_hint", "") + getattr(self, "prompt", "") if mode == "command" else None)
        segments = list(segments)
        self.confidence = min((s.avg_logprob for s in segments), default=0.0)
        text = " ".join(s.text.strip() for s in segments).strip()
        return "" if text.lower() in HALLUCINATIONS else text

    def handle(self, vk: int, audio: np.ndarray) -> None:
        t = time.time()
        text = self.transcribe(audio, "dictation" if vk == self.dictation_vk else "command")
        took = time.time() - t
        secs = len(audio) / TARGET_RATE
        if not text:
            log(f"Heard nothing ({secs:.1f}s audio)")
            beep("error", self.beeps)
            return

        if vk == self.dictation_vk:
            out = text + (" " if self.cfg.get("add_space_after_dictation", True) else "")
            paste_text(out)
            log(f"Dictated {len(text.split())} words ({secs:.1f}s audio, {took:.1f}s to recognise):", private=text)
        else:
            action = commands.parse(text, self.cfg)
            log(f"Command heard: '{text}' -> {action.say}")
            if action.kind == "unknown" or not commands.run(action):
                beep("error", self.beeps)
            else:
                beep("ok", self.beeps)

    # -------------------------------------------------------------------- main
    def run(self) -> None:
        threading.Thread(target=self.worker, daemon=True).start()
        self.listener = keyboard.Listener(win32_event_filter=self.win32_filter)
        self.listener.start()
        d = self.cfg.get("dictation_key", "right_alt").replace("_", " ").title()
        c = self.cfg.get("command_key", "right_ctrl").replace("_", " ").title()
        log(f"Ready. Hold {d} to dictate, hold {c} for a command. Close this window to quit.")
        beep("ready", self.beeps)
        self.listener.join()


def main() -> None:
    if not single_instance():
        print("Voice assistant is already running.")
        time.sleep(2)
        return
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    try:
        Assistant(cfg).run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
