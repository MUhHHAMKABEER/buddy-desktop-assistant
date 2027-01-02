"""What is playing, the volume, the brightness and the sound output, asked from Windows through system.ps1.

Lyrics come from lrclib.net: only the song name and singer are sent, and only while lyrics are switched on.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Desk:
    def __init__(self, on_change, log=print) -> None:
        self.on_change, self.log = on_change, log
        self.state: dict = {}
        self.read_at = 0.0
        self.moved = (0.0, 0.0, 0.0)                            # jumped: until when to trust that, when, to which second
        self.proc, self.lock = None, threading.Lock()
        self.lyrics_on, self.lyrics, self.lyrics_for = False, [], None

    def ask(self, line: str = "") -> dict:
        with self.lock:
            if self.proc is None or self.proc.poll() is not None:
                self.proc = subprocess.Popen(
                    ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                     str(HERE / "system.ps1")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW)
            watchdog = threading.Timer(15, self.proc.kill)
            watchdog.start()
            try:
                self.proc.stdin.write(line + "\n")
                self.proc.stdin.flush()
                self.state = json.loads(self.proc.stdout.readline())
                self.read_at = time.time()
                until, since, to = self.moved
                if self.read_at < until:                        # the player tells its new place a moment later
                    at = to + (self.read_at - since if self.state.get("playing") else 0)
                    if abs(float(self.state.get("position") or 0) - at) > 3:
                        self.state["position"] = at
            except (OSError, ValueError):
                self.state = {}
            finally:
                watchdog.cancel()
            return self.state

    def run(self) -> None:
        before: dict = {}
        while True:
            now = self.ask()
            if before and now:
                if now.get("output") != before.get("output") and now.get("output"):
                    self.on_change(now["output"], None)
                elif (now.get("volume"), now.get("muted")) != (before.get("volume"), before.get("muted")):
                    self.on_change("Muted" if now.get("muted") else "Volume", now.get("volume"))
                elif now.get("brightness") != before.get("brightness") and before.get("brightness") is not None:
                    self.on_change("Brightness", now.get("brightness"))
            before = now or before
            if self.lyrics_on:
                self._load_lyrics()
            time.sleep(0.6 if now else 5)

    def position(self) -> float:
        """The second it is at now."""
        s = self.state
        return float(s.get("position") or 0) + (time.time() - self.read_at if s.get("playing") else 0)

    def seek(self, to: float) -> bool:
        """Jumps to that second. False when the player doesn't allow it or nothing plays."""
        length = float(self.state.get("length") or 0)
        if not self.state.get("title") or not self.state.get("canseek") or length < 5:
            return False
        to = max(0.0, min(length - 1, to))
        self.moved = time.time() + 2.5, time.time(), to
        self.ask(f"seek {round(to)}")
        return True

    def pause(self) -> None:
        """Pauses what the browser plays right now."""
        self.ask("pause")

    def mic_taken(self) -> bool:
        """Another app (dictation, a call) is using the microphone right now."""
        return any(pid != os.getpid() for pid in self.state.get("mic") or [])

    def song(self) -> tuple[str, str, bool] | None:
        s = self.state
        plain = lambda t: unicodedata.normalize("NFKC", t or "")       # titles in fancy letters, as ordinary ones
        return (plain(s["title"]), plain(s.get("artist")), bool(s.get("playing"))) if s.get("title") else None

    def playing(self) -> list[str]:
        """The names of everything that plays right now, the main one first."""
        song, rest = self.song(), self.state.get("playingall") or []
        rest = [rest] if isinstance(rest, str) else rest
        return list(dict.fromkeys(([song[0]] if song and song[2] else []) + [unicodedata.normalize("NFKC", t) for t in rest if t]))

    def _load_lyrics(self) -> None:
        song = self.song()
        if not song or self.lyrics_for == song[:2]:
            return
        self.lyrics_for, self.lyrics = song[:2], []
        title = re.sub(r"\s*[\(\[][^)\]]*(?:official|video|audio|lyrics?|remaster|hd|4k)[^)\]]*[\)\]]", "", song[0], flags=re.I)
        artist = re.sub(r"\s*-\s*Topic$|VEVO$", "", song[1])
        if " - " in title:
            artist, title = title.split(" - ", 1)
        url = "https://lrclib.net/api/search?" + urllib.parse.urlencode({"track_name": title, "artist_name": artist})
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "desktop-assistant"}),
                                        timeout=12) as r:
                found = json.load(r)
        except (OSError, ValueError):
            return
        length = float(self.state.get("length") or 0)
        found = [f for f in found if f.get("syncedLyrics")]
        found.sort(key=lambda f: abs(float(f.get("duration") or 0) - length))
        if found:
            self.lyrics = parse_lyrics(found[0]["syncedLyrics"])

    def lyric(self) -> str | None:
        s = self.state
        if not self.lyrics_on or not s.get("playing") or not self.lyrics or self.lyrics_for != (self.song() or ())[:2]:
            return None
        at = float(s.get("position") or 0) + (time.time() - self.read_at) + 0.15
        line = ""
        for t, words in self.lyrics:
            if t > at:
                break
            line = words
        return line or None


def parse_lyrics(text: str) -> list[tuple[float, str]]:
    found = []
    for line in text.splitlines():
        m = re.match(r"((?:\[\d+:\d+(?:\.\d+)?\])+)\s*(.*)", line)
        for minute, second in re.findall(r"\[(\d+):(\d+(?:\.\d+)?)\]", m.group(1)) if m else []:
            found.append((int(minute) * 60 + float(second), m.group(2).strip()))
    return sorted(found)
