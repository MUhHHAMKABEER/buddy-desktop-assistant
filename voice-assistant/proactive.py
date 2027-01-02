"""Buddy speaking up on his own: battery, breaks, meetings, Claude sessions and the morning briefing."""

from __future__ import annotations

import ctypes
import re
import threading
import time
from collections import deque
from datetime import datetime

import brief
import watch


def idle_seconds() -> float:
    """How long since you last touched the mouse or keyboard."""
    class Last(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    info = Last(ctypes.sizeof(Last))
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
    return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000


def busy_screen() -> bool:
    """A full-screen app, game or presentation is up: show the message but stay quiet."""
    state = ctypes.c_int(0)
    ok = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0
    return ok and state.value in (2, 3, 4)


class Watcher:
    """Decides what is worth saying. `say(text, mood, private)` is called only when Buddy is free."""

    def __init__(self, buddy, cfg: dict, battery) -> None:
        self.b, self.cfg, self.battery = buddy, cfg, battery
        self.queue: deque = deque(maxlen=6)
        self.low_told = self.full_told = False
        self.working_since = time.time()
        self.meetings_told: set = set()

    def run(self) -> None:
        sessions = watch.Sessions() if self.cfg.get("watch_claude", True) else None
        meeting_check = 0.0
        while True:
            time.sleep(5)
            try:
                if not self.cfg.get("speak_up", True):
                    continue
                self._battery()
                self._breaks()
                if sessions:
                    for title, state in sessions.news():
                        self.queue.append((f"Your Claude session {title} " +
                                           ("has a question for you." if state == "asking" else "is finished."),
                                           "surprised" if state == "asking" else "happy", False))
                if time.time() > meeting_check:
                    meeting_check = time.time() + 60
                    self._meetings()
                    self._morning()
                    if idle_seconds() < 600:
                        self.queue.extend(self.b.speak_up(datetime.now()))
                self._deliver()
            except Exception as e:                          # one bad check must not stop the others
                from assistant import log
                log(f"Speaking-up check failed: {type(e).__name__}: {e}")

    def _deliver(self) -> None:
        b = self.b
        if not self.queue or b.mem.get("quiet") or b.state not in ("idle", "sleep") or b.cap is not None \
                or b.voice.busy() or idle_seconds() > 600 \
                or (b.focus and b.focus["kind"] == "focus"):  # nobody there: keep it for later
            return
        text, mood, private = self.queue.popleft()
        b.announce(text, mood, private, silent=busy_screen())

    def _battery(self) -> None:
        state = self.battery()
        if not state:
            return
        pct, plugged = state
        if pct <= int(self.cfg.get("low_battery", 20)) and not plugged and not self.low_told:
            self.low_told = True
            self.queue.append((f"Your battery is at {pct} percent. Please plug in the charger.", "sad", False))
        elif plugged or pct > 30:
            self.low_told = False
        if pct >= 100 and plugged and not self.full_told:
            self.full_told = True
            self.queue.append(("Battery is full. You can unplug the charger.", "happy", False))
        elif pct < 95:
            self.full_told = False

    def _breaks(self) -> None:
        if not self.b.mem.get("care", True):
            return
        if idle_seconds() > 300:                            # you stepped away: that was a break
            self.working_since = time.time()
        elif time.time() - self.working_since > 60 * int(self.cfg.get("break_after_minutes", 120)):
            self.working_since = time.time()
            self.queue.append(("You've been at the screen for a long while. Stretch and rest your eyes for a minute.",
                               "love", False))

    def _meetings(self) -> None:
        for start, title, all_day in brief.calendar_today() or []:
            left = (start - datetime.now()).total_seconds() / 60
            if not all_day and 0 < left <= 10 and (start, title) not in self.meetings_told:
                self.meetings_told.add((start, title))
                self.queue.append((f"{title} starts in {max(1, round(left))} minutes.", "surprised", True))

    def _morning(self) -> None:
        now, today = datetime.now(), datetime.now().strftime("%Y-%m-%d")
        if self.cfg.get("morning_briefing", True) and 5 <= now.hour < 12 and self.b.mem.get("briefed") != today \
                and idle_seconds() < 60:
            self.b.remember(briefed=today)
            text = brief.compose(self.battery(), self.b.mem.get("timers", []), more=self.b.day_ahead(now))
            self.queue.appendleft((text, "happy", True))
