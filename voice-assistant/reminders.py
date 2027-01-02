"""Understand "set a timer for 5 minutes" / "remind me at 5 pm to call Ali"."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
         "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty five": 45, "fifty": 50}
UNITS = {"s": 1, "m": 60, "h": 3600}
_NUM = r"\d+(?:\.\d+)?|half an?|" + "|".join(sorted(WORDS, key=len, reverse=True))
_SPAN = re.compile(rf"\b({_NUM})[\s-]*(seconds?|secs?|minutes?|mins?|hours?|hrs?)\b( and a half)?")
_AT = re.compile(r"\bat (\d{1,2})(?:[:.](\d{2}))?\s*(a\.?m|p\.?m|o'?clock)?(?!\w)")


def is_request(t: str) -> bool:
    return bool(re.search(r"\bremind me\b|\b(?:set|start|put)\b.*\b(?:timer|alarm|reminder)\b|^timer\b", t))


def parse(t: str, now: datetime) -> tuple[datetime, str] | None:
    """(when, what to remind about); None if no time was said. `t` is lower-case text."""
    seconds, spans = 0.0, []
    for m in _SPAN.finditer(t):
        n = m.group(1)
        value = 0.5 if n.startswith("half") else WORDS.get(n) or float(n)
        unit = UNITS[m.group(2)[0]]
        seconds += (value + (0.5 if m.group(3) else 0)) * unit
        spans.append(m.group(0))
    due = now + timedelta(seconds=seconds) if seconds else None
    if due is None:
        m = _AT.search(t)
        if m:
            hour, minute, half = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").replace(".", "")
            if hour > 23 or minute > 59:
                return None
            if half in ("am", "pm"):
                hour = hour % 12 + (12 if half == "pm" else 0)
            due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            step = 12 if half not in ("am", "pm") and hour <= 12 else 24    # "at 5": the next 5 o'clock
            while due <= now:
                due += timedelta(hours=step)
            spans.append(m.group(0))
    if due is None:
        return None
    label = t
    for s in spans:
        label = label.replace(s, " ")
    label = re.sub(r"\b(?:remind me|(?:set|start|put)(?: me)?(?: a| an)?|timer|alarm|reminder|tomorrow)\b", " ", label)
    label = " ".join(label.split())
    label = re.sub(r"^(?:(?:for|in|after|to|that|about|of|and)\b\s*)+|(?:\s*\b(?:for|in|after|to|and|from now))+$", "", label)
    return due, label.strip()


def on_day(t: str, now: datetime) -> tuple[datetime, str] | None:
    """"remind me on Friday at 5 to call Ali", "remind me tomorrow to ..." (then at 9). None when no day was said."""
    import duedates
    whole = duedates.plain(t)
    if not whole.startswith("remind me") or _SPAN.search(whole):
        return None
    day, rest = duedates.day_in(whole, now.date())
    if not day:
        return None
    times, rest = duedates._clock(rest, True)
    hour, minute = times[0] if times else (9, 0)
    due = datetime.combine(day, datetime.min.time()).replace(hour=hour, minute=minute)
    if due <= now:
        return None
    label = re.sub(r"^remind me\b\s*(?:(?:to|that|about|of|and|for)\b\s*)*|(?:\s*\b(?:to|and|for|at|on))+$", "", rest)
    return due, label.strip()


def spoken(seconds: float) -> str:
    seconds = max(1, round(seconds))
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    parts = [f"{n} {w}{'s' if n != 1 else ''}" for n, w in ((h, "hour"), (m, "minute"), (s, "second")) if n]
    return " and ".join(parts[:2])
