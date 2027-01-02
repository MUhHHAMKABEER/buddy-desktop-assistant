"""Wake-up alarms: what you ask for, when it rings next, and the sound."""

from __future__ import annotations

import math
import re
import wave
from array import array
from datetime import datetime, timedelta
from pathlib import Path

import duedates
import reminders

_SET = re.compile(r"\b(?:wake (?:me|up)|alarms?|get me up)\b")
_OFF = re.compile(r"\b(?:cancel|delete|remove|clear|turn off|switch off|stop|no|disable|don't)\b.*\b(?:alarms?|wake me)\b")
_TIME = re.compile(r"(?:\b(?:at|for|to|by) )?\b(\d{1,2})(?:[:. ]([0-5]\d))?\s*(a\.?\s?m|p\.?\s?m|o'?clock|in the morning|in the evening|in the afternoon|at night)?\b")
SNOOZE = re.compile(r".*\b(?:snooze|(?:five|5|ten|10|few|some|little) (?:more )?(?:minutes?|mins?|longer)|later|let me sleep|not now|more sleep)\b.*")


def asked(text: str, now: datetime) -> dict | None:
    t = duedates.plain(text)
    if not _SET.search(t) or re.search(r"\bremind me\b|\btimer\b", t):
        return None
    if _OFF.search(t):
        return {"do": "off"}
    if re.match(r"(?:(?:please|buddy|can you|could you) )*(?:when|what|show|open|is|are|do i|tell me)\b", t) and not re.search(r"\d|\bset (?:an|the|my)\b", t):
        return {"do": "show"}
    if reminders._SPAN.search(t):                            # "wake me in 20 minutes"
        got = reminders.parse(t, now) if re.search(r"\bwake me\b", t) else None
        return {"do": "set", "at": got[0].strftime("%H:%M"), "date": got[0].date().isoformat()} if got else None
    every = re.search(r"\b(?:every ?day|daily|each day|every morning|always)\b", t)
    week = re.search(r"\b(?:week ?days|working days)\b", t)
    day, rest = duedates.day_in(t, now.date())
    m = _TIME.search(re.sub(r"\b(?:every ?day|daily|week ?days)\b", " ", rest))
    if not m or int(m[1]) > 23:
        return {"do": "ask"} if re.search(r"\b(?:set|wake me|need|want|put)\b", t) else None
    half = (m[3] or "").replace(".", "").replace(" ", "")
    hour = int(m[1])
    if half in ("pm", "intheevening", "intheafternoon", "atnight"):
        hour = hour % 12 + 12
    elif half in ("am", "inthemorning"):
        hour %= 12
    at = f"{hour:02d}:{int(m[2] or 0):02d}"                  # "at 5" is the morning: it wakes you
    if every or week:
        return {"do": "set", "at": at, "days": list(range(7 if every else 5))}
    due = datetime.combine(day or now.date(), datetime.strptime(at, "%H:%M").time())
    return {"do": "set", "at": at, "date": (due if due > now else due + timedelta(days=1)).date().isoformat()}


def next_ring(alarms: list[dict], now: datetime) -> datetime | None:
    found = []
    for a in alarms:
        clock = datetime.strptime(a["at"], "%H:%M").time()
        days = [datetime.fromisoformat(a["date"]).date()] if a.get("date") else [now.date() + timedelta(days=n) for n in range(8) if (now.date() + timedelta(days=n)).weekday() in a["days"]]
        found += [x for d in days if (x := datetime.combine(d, clock)) > now]
    return min(found, default=None)


def rang(alarms: list[dict], since: datetime, now: datetime) -> datetime | None:
    """The latest alarm between two moments."""
    at = next_ring(alarms, since)
    last = None
    while at and at <= now:
        last, at = at, next_ring(alarms, at)
    return last


def spoken(a: dict, now: datetime) -> str:
    at = datetime.strptime(a["at"], "%H:%M")
    when = duedates.said_day(datetime.fromisoformat(a["date"]).date(), now.date()) if a.get("date") else "every day" if len(a["days"]) == 7 else "on weekdays" if a["days"] == [0, 1, 2, 3, 4] else "on " + duedates.said_days(a["days"])
    return f"{duedates.clock(at)} {when}"


def sound(path: Path) -> Path:
    """Three rising bells, two seconds, made once."""
    if path.exists():
        return path
    rate, n = 44100, int(44100 * 2.2)
    buf = [0.0] * n
    for start, pitch in ((0.0, 659.3), (0.28, 830.6), (0.56, 987.8), (1.1, 830.6), (1.38, 987.8)):
        for i in range(int(start * rate), n):
            s = (i - start * rate) / rate
            buf[i] += math.exp(-4 * s) * min(1, s * 300) * (math.sin(2 * math.pi * pitch * s) + 0.5 * math.sin(4 * math.pi * pitch * s) + 0.25 * math.sin(6 * math.pi * pitch * s))
    top = max(map(abs, buf))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(array("h", (int(30000 * x / top) for x in buf)).tobytes())
    return path
