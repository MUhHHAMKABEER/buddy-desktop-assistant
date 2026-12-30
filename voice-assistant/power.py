"""How long the screen stays on: read and changed directly with Windows' own powercfg, no clicking needed."""

from __future__ import annotations

import os
import re
import subprocess

_UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
         "seventeen eighteen nineteen".split()
_NUMBERS = {w: n for n, w in enumerate(_UNITS)}
for _n, _tens in ((20, "twenty"), (30, "thirty"), (40, "forty"), (50, "fifty"), (60, "sixty")):
    _NUMBERS[_tens] = _n
    for _i, _u in enumerate(_UNITS[1:10], 1):
        _NUMBERS[f"{_tens} {_u}"] = _NUMBERS[f"{_tens}-{_u}"] = _n + _i

TOPIC = re.compile(r"\b(?:screens?|display|monitor)\b.*\b(?:time ?out|time|turns? off|turned (?:on|off)|stays? (?:on|awake)|"
                   r"remains?|on for|off after|sleeps?)\b|\b(?:keep|turn off|switch off)\b.*\b(?:screens?|display)\b|"
                   r"\bscreen ?time ?out\b")


def about_screen_timeout(t: str) -> bool:
    return bool(TOPIC.search(t)) and not re.search(r"\b(?:screenshot|next screen|other screen|what'?s on)\b", t)


def minutes_in(t: str) -> int | None:
    """Minutes named in the sentence; 0 means never; None means no time was said."""
    if re.search(r"\b(?:never|always on|all the time|forever)\b", t):
        return 0
    if re.search(r"\bhalf an hour\b", t):
        return 30
    words = sorted(_NUMBERS, key=len, reverse=True)
    m = re.search(r"\b(\d+|an?|" + "|".join(words) + r")\s*(minutes?|mins?|hours?)\b", t) \
        or re.search(r"\b(?:to|for|after)\s+(\d+|" + "|".join(words) + r")\b()", t)
    if not m:
        return None
    n = 1 if m.group(1) in ("a", "an") else int(m.group(1)) if m.group(1).isdigit() else _NUMBERS[m.group(1)]
    return n * 60 if m.group(2).startswith("hour") else n


def current() -> tuple[int, int] | None:
    """(minutes when plugged in, minutes on battery); 0 = never."""
    try:
        out = subprocess.run(["powercfg", "/query", "SCHEME_CURRENT", "SUB_VIDEO", "VIDEOIDLE"], capture_output=True,
                             text=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = re.findall(r":\s*0x([0-9a-fA-F]{8})\s*$", out, re.M)
    return (int(found[-2], 16) // 60, int(found[-1], 16) // 60) if len(found) >= 2 else None


def set_minutes(minutes: int, which: str) -> bool:
    """which: 'ac' (plugged in), 'dc' (battery) or 'both'."""
    ok = True
    for source in ("ac", "dc") if which == "both" else (which,):
        ok &= subprocess.run(["powercfg", "/change", f"monitor-timeout-{source}", str(minutes)], timeout=15,
                             creationflags=subprocess.CREATE_NO_WINDOW).returncode == 0
    return ok


def show_page() -> None:
    os.startfile("ms-settings:powersleep")


def words(minutes: int) -> str:
    return "never" if minutes == 0 else f"{minutes} minute{'s' if minutes != 1 else ''}"


def request(t: str, asked: bool = False) -> str:
    """Do what was asked about the screen timeout and return the sentence to say ('?' at the end = needs minutes)."""
    minutes = minutes_in(t)
    if minutes is None and asked:
        m = re.search(r"\b(\d+|" + "|".join(sorted(_NUMBERS, key=len, reverse=True)) + r")\b", t)
        minutes = None if not m else int(m.group(1)) if m.group(1).isdigit() else _NUMBERS[m.group(1)]
    if minutes is None:
        now = current()
        have = f" It's {words(now[0])} plugged in and {words(now[1])} on battery." if now else ""
        if re.match(r"(?:how long|what)\b", t):
            return "Here's your screen setting." + have
        show_page()
        return f"I've opened the setting.{have} How many minutes do you want?"
    which = "dc" if re.search(r"\bon battery\b", t) else "ac" if re.search(r"\b(?:plugged|charging)\b", t) else "both"
    if not set_minutes(minutes, which):
        return "Windows didn't let me change that."
    show_page()
    where = {"dc": " on battery", "ac": " when plugged in", "both": ""}[which]
    return f"Done. Your screen will now {'never turn off' if minutes == 0 else 'turn off after ' + words(minutes)}{where}."
