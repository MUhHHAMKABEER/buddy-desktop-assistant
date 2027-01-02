"""Time, date and battery: read from the laptop itself, at once, never asked online."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

_ASK = (r"^(?:(?:hey|so|and|okay|ok|now) )*(?:(?:can|could|will) you )?(?:please )?(?:(?:just )?(?:tell|show|give) me |do you (?:know|have) |check |say |(?:i )?(?:want|need) to know )?"
        r"(?:(?:what|which)(?:'s|s| is| are)? |how(?:'s| is)? )?")
_END = r"(?: (?:is it|it is|now|right now|right|buddy|currently|at the moment|today|is today|today is|please|here|exactly|again|on (?:my|the|this) laptop|of (?:my|the|this) laptop|do we have|have we got|are we(?: in| on)?|left))*$"
TIME = re.compile(_ASK + r"(?:the |my )?(?:current |exact |local )?time" + _END)
DATE = re.compile(_ASK + r"(?:the |today'?s |my )?(?:current |exact )?(?:date|day(?: and date)?|date and (?:time|day)|time and date|day of the week)(?: of today)?" + _END + r"|^(?:what(?:'s|s| is) )?today(?:'s date)?$")
MONTH = re.compile(_ASK + r"(?:the )?(?:current |this )?(month|year)" + _END)
OTHER = re.compile(_ASK + r"(?:the )?(?:date|day)(?: (?:is it|is|was it|was|will it be|will be))? (tomorrow|yesterday)$|^what(?:'s|s| is) (tomorrow|yesterday)$")
IS_IT = re.compile(r"^(?:is (?:it|today)|today is) (monday|tuesday|wednesday|thursday|friday|saturday|sunday)(?: today)?$")
BATTERY = re.compile(_ASK + r"(?:much |many )?(?:the |my |your |is the |is my )?(?:laptop(?:'s)? |current )?(?:percent(?:age)? (?:is |of )?)?(?:the |my )?(?:laptop(?:'s)? )?(?:battery|charge)(?: (?:level|percent(?:age)?|status|life))?"
                     r"(?: (?:do i have|have i got|is there|remaining|is left|does (?:my|the|this) laptop have|(?:is|does) it(?: have)?|doing))*" + _END
                     + r"|^(?:is )?(?:(?:my|the|this) )?(?:laptop|battery|it) (?:plugged in|charging)$|^am i (?:plugged in|charging)$")


def clock(now: datetime) -> str:
    return now.strftime("%I:%M %p").lstrip("0")


def day(at: datetime) -> str:
    return f"{at:%A}, {at.day} {at:%B}"


def answer(t: str, now: datetime, battery) -> str | None:
    """`t` as commands.normalize leaves it; `battery` is called only when it is asked about."""
    if TIME.search(t):
        return f"It's {clock(now)}."
    if MONTH.search(t):
        return f"It's {now:%B}." if MONTH.search(t).group(1) == "month" else f"It's {now.year}."
    if DATE.search(t):
        return f"It's {clock(now)}, {day(now)}." if re.search(r"\btime\b", t) else f"Today is {day(now)}."
    if m := OTHER.search(t):
        which = m.group(1) or m.group(2)
        at = now + timedelta(days=1 if which == "tomorrow" else -1)
        return f"{which.title()} {'is' if which == 'tomorrow' else 'was'} {day(at)}."
    if m := IS_IT.search(t):
        return f"{'Yes, it is' if m.group(1) == f'{now:%A}'.lower() else 'No, today is'} {now:%A}."
    if BATTERY.search(t):
        return battery()
    return None
