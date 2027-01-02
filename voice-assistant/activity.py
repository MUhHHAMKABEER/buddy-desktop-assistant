"""How much the laptop was in use, from Windows' own record (powercfg /batteryreport), and its battery over the day.
Sleep, heart rate and stress need something that measures them: HEALTH is where a watch will fill them in later."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import time
from datetime import datetime, timedelta

SLOTS = 48                                                  # half hours in a day
DAYS = 7
HEALTH = ("sleep", "heart", "stress")                       # {"heart": {"value": "61", "note": "resting", "line": [...]}}: nothing measures these yet


def read() -> str:
    """Windows' record of the last week. Takes a second or so; the file is removed at once."""
    handle, path = tempfile.mkstemp(suffix=".xml")
    os.close(handle)
    try:
        subprocess.run(["powercfg", "/batteryreport", "/xml", "/duration", str(DAYS), "/output", path], capture_output=True, timeout=30,
                       creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL)
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return ""
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def entries(xml: str) -> list[tuple[datetime, str, int | None]]:
    """(from when, what the laptop was doing, battery in percent)"""
    out = []
    for m in re.finditer(r"<UsageEntry([^>]*)>", xml.split("<RecentUsage>", 1)[-1].split("</RecentUsage>", 1)[0]):
        a = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
        try:
            full = int(a.get("FullChargeCapacity") or 0)
            pct = min(100, round(100 * int(a["ChargeCapacity"]) / full)) if full else None
            out.append((datetime.fromisoformat(a["LocalTimestamp"]), a["EntryType"], pct))
        except (KeyError, ValueError):
            continue
    return sorted(out, key=lambda x: x[0])


def spans(got: list, now: datetime) -> list[tuple[datetime, datetime]]:
    """When the laptop was awake. The last entry only says when the report was made."""
    out = []
    for (start, kind, _), after in zip(got, [x[0] for x in got[1:]] + [now]):
        if kind in ("Active", "ReportGenerated") and after > start:
            if kind == "ReportGenerated" and after - start > timedelta(minutes=30):
                continue
            if out and start - out[-1][1] < timedelta(seconds=5):
                out[-1] = (out[-1][0], after)
            else:
                out.append((start, after))
    return out


def minutes(awake: list, a: datetime, b: datetime) -> float:
    return sum(max(0.0, (min(y, b) - max(x, a)).total_seconds()) for x, y in awake) / 60


def summary(xml: str, now: datetime) -> dict:
    """{"minutes", "slots": share of each half hour, "note", "battery": percent at each half hour or None}"""
    got = entries(xml)
    awake, day = spans(got, now), now.replace(hour=0, minute=0, second=0, microsecond=0)
    half = timedelta(minutes=30)
    today = minutes(awake, day, now)
    before = []
    for n in range(1, DAYS):                                # the same hours on earlier days that are in the record
        start = day - timedelta(days=n)
        if got and got[0][0] <= start:
            before.append(minutes(awake, start, now - timedelta(days=n)))
    usual = sum(before) / len(before) if before else None
    note = "so far today" if usual is None or abs(today - usual) < max(10, usual * 0.1) else "above average" if today > usual else "below average"
    battery, at, last = [], 0, None
    for i in range(SLOTS):
        end = day + half * (i + 1)
        while at < len(got) and got[at][0] < end:
            last = got[at][2] if got[at][2] is not None else last
            at += 1
        battery.append(last if day + half * i <= now else None)
    stretches: list[tuple[datetime, datetime]] = []          # a break of less than a quarter of an hour doesn't count
    for a, b in awake:
        a = max(a, day)
        if b <= a:
            continue
        if stretches and a - stretches[-1][1] < timedelta(minutes=15):
            stretches[-1] = (stretches[-1][0], b)
        else:
            stretches.append((a, b))
    return {"now": now, "stretches": stretches, "minutes": round(today), "slots": [min(1.0, minutes(awake, day + half * i, day + half * (i + 1)) / 30) for i in range(SLOTS)],
            "note": note, "battery": battery, "usual": usual, "days": len(before), "known": bool(got)}


def clock(m: int) -> str:
    """Minutes as the number on the tile."""
    return str(m) if m < 60 else f"{m // 60}:{m % 60:02d}"


def length(m: float) -> str:
    h, m = divmod(round(m), 60)
    return " and ".join(x for x in (f"{h} hour{'s' if h != 1 else ''}" if h else "", f"{m} minute{'s' if m != 1 else ''}" if m or not h else "") if x)


def at(t: datetime) -> str:
    """A time as said aloud, to the nearest five minutes."""
    t = (t + timedelta(minutes=2, seconds=30)).replace(second=0, microsecond=0)
    t -= timedelta(minutes=t.minute % 5)
    if t.minute == 0 and t.hour in (0, 12):
        return "midnight" if t.hour == 0 else "noon"
    return t.strftime("%I:%M %p" if t.minute else "%I %p").lstrip("0")


def say(s: dict, battery: tuple | None = None) -> str:
    """What the card shows, told in a few sentences. `battery`: (percent, charging)"""
    told = []
    if not s["known"]:
        told.append("I can't read the laptop's record right now.")
    else:
        told.append(f"Your laptop was on for {length(s['minutes'])} today.")
        if s["stretches"]:
            a, b = max(s["stretches"], key=lambda x: x[1] - x[0])
            if s["now"] - b < timedelta(minutes=5):
                told.append(f"It has been on since {at(a)}" + (", your longest stretch." if len(s["stretches"]) > 1 else "."))
            else:
                told.append(f"The longest stretch was from {at(a)} to {at(b)}" + (f", and it's been on again since {at(s['stretches'][-1][0])}." if s["now"] - s["stretches"][-1][1] < timedelta(minutes=5) else "."))
        if s["usual"] is not None:
            more = 5 * round((s["minutes"] - s["usual"]) / 5)
            told.append("That's about the same as usual by this time." if s["note"] == "so far today" or not more else
                        f"That's about {length(abs(more))} {'more' if more > 0 else 'less'} than usual by this time.")
    if battery:
        told.append(f"Energy, the battery, is at {battery[0]} percent" + (" and charging." if battery[1] else "."))
    return " ".join(told + ["Sleep, heart rate and stress are coming soon."])


class Activity:
    """The last summary, read again when it is older than five minutes."""

    def __init__(self) -> None:
        self.at, self.got = 0.0, None

    def now(self) -> dict:
        if self.got is None or time.time() - self.at > 300:
            self.got, self.at = summary(read(), datetime.now()), time.time()
        return self.got
