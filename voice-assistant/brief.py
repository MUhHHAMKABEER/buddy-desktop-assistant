"""The morning briefing: date, battery, reminders, today's calendar and unread important mail.

Calendar and mail only work once you put these in voice-assistant/.env (never shared, never committed):
  CALENDAR_ICS_URL=      Google Calendar > your calendar's settings > "Secret address in iCal format"
  GMAIL_ADDRESS=
  GMAIL_APP_PASSWORD=    an app password from your Google account (not your normal password)
Mail is opened read-only, and only the sender and subject are read.
"""

from __future__ import annotations

import email
import imaplib
import re
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from email.header import decode_header, make_header
from pathlib import Path

HERE = Path(__file__).resolve().parent
DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


def secret(name: str) -> str:
    path = HERE / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip().strip('"')
    return ""


def _when(value: str) -> datetime | None:
    """iCal time -> local time. All-day entries give midnight. Other time zones are taken as this PC's."""
    m = re.fullmatch(r"(\d{8})(?:T(\d{6})(Z)?)?", value)
    if not m:
        return None
    t = datetime.strptime(m.group(1) + (m.group(2) or "000000"), "%Y%m%d%H%M%S")
    return t.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None) if m.group(3) else t


def events_on(ics: str, day: date) -> list[tuple[datetime, str, bool]]:
    """[(start, title, all_day)] for one day, including simple daily and weekly repeats."""
    return [(e["at"], e["what"], e["all_day"]) for e in planned(ics, day)]


def planned(ics: str, day: date) -> list[dict]:
    """The same with its end and everything a link to a call can be in: {"at", "end", "what", "all_day", "more"}"""
    found = []
    ics = re.sub(r"\r?\n[ \t]", "", ics)                       # long lines are folded
    for block in ics.split("BEGIN:VEVENT")[1:]:
        fields: dict[str, list[str]] = {}
        for line in block.split("END:VEVENT")[0].splitlines():
            key, _, value = line.partition(":")
            fields.setdefault(key.split(";")[0], []).append(value)
        start = _when(fields.get("DTSTART", [""])[0])
        if not start or fields.get("STATUS", [""])[0] == "CANCELLED":
            continue
        title = fields.get("SUMMARY", ["something"])[0].replace("\\,", ",").replace("\\;", ";")[:80]
        all_day = "T" not in fields["DTSTART"][0]
        hit = start.date() == day
        rule = dict(p.split("=", 1) for p in fields.get("RRULE", [""])[0].split(";") if "=" in p)
        if not hit and rule and start.date() < day:
            every, gap = int(rule.get("INTERVAL", 1)), (day - start.date()).days
            until = _when(rule.get("UNTIL", ""))
            if until and until.date() < day:
                continue
            if rule.get("FREQ") == "DAILY":
                hit = gap % every == 0 and ("COUNT" not in rule or gap // every < int(rule["COUNT"]))
            elif rule.get("FREQ") == "WEEKLY":
                days = rule.get("BYDAY", DAYS[start.weekday()]).split(",")
                weeks = (gap + start.weekday()) // 7
                hit = DAYS[day.weekday()] in days and weeks % every == 0 and \
                    ("COUNT" not in rule or weeks // every * len(days) < int(rule["COUNT"]))
        if hit and not any(_when(x) and _when(x).date() == day for v in fields.get("EXDATE", []) for x in v.split(",")):
            end, at = _when(fields.get("DTEND", [""])[0]), datetime.combine(day, start.time())
            more = " ".join(v for k in ("X-GOOGLE-CONFERENCE", "LOCATION", "URL", "DESCRIPTION") for v in fields.get(k, []))
            found.append({"at": at, "end": at + (end - start) if end and end > start else None, "what": title, "all_day": all_day,
                          "more": more.replace("\\n", " ").replace("\\,", ",").replace("\\;", ";")})
    return sorted(found, key=lambda e: (e["at"], e["what"]))


_cache: tuple[float, str] = (0.0, "")


def calendar_today() -> list[tuple[datetime, str, bool]] | None:
    """None when no calendar is set up or it can't be reached."""
    found = agenda(date.today())
    return None if found is None else [(e["at"], e["what"], e["all_day"]) for e in found]


def agenda(day: date) -> list[dict] | None:
    """Your calendar on that day, as planned() gives it."""
    global _cache
    url = secret("CALENDAR_ICS_URL")
    if not url.startswith("https://"):
        return None
    if time.time() - _cache[0] > 600:
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                _cache = (time.time(), r.read(5_000_000).decode("utf-8", "replace"))
        except OSError:
            return None
    return planned(_cache[1], day)


def unread_mail() -> tuple[int, list[str]] | None:
    """(how many unread important mails from the last 2 days, a few 'sender: subject'), or None if not set up."""
    user, password = secret("GMAIL_ADDRESS"), secret("GMAIL_APP_PASSWORD")
    if not user or not password:
        return None
    try:
        box = imaplib.IMAP4_SSL("imap.gmail.com", timeout=25)
        try:
            box.login(user, password.replace(" ", ""))
            box.select("INBOX", readonly=True)
            _, data = box.search(None, "X-GM-RAW", '"is:unread is:important newer_than:2d"')
            ids = data[0].split()
            lines = []
            for i in reversed(ids[-3:]):
                _, part = box.fetch(i, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])")
                head = email.message_from_bytes(part[0][1])
                who = str(make_header(decode_header(head.get("From", "someone")))).split("<")[0].strip(' "')
                what = str(make_header(decode_header(head.get("Subject", "no subject"))))
                lines.append(f"{who[:30]}: {what[:60]}")
            return len(ids), lines
        finally:
            box.logout()
    except (imaplib.IMAP4.error, OSError):
        return None


def clock(t: datetime) -> str:
    return t.strftime("%I:%M %p").lstrip("0")


def compose(battery: tuple[int, bool] | None, timers: list, now: datetime | None = None, more: str = "") -> str:
    now = now or datetime.now()
    hello = "Good morning" if now.hour < 12 else "Good afternoon" if now.hour < 17 else "Good evening"
    parts = [f"{hello}. It's {now:%A}, {now.day} {now:%B}."]
    if battery:
        parts.append(f"Battery is at {battery[0]} percent{', charging' if battery[1] else ''}.")
    if timers:
        parts.append(f"You have {len(timers)} reminder{'s' if len(timers) != 1 else ''} set.")
    if more:
        parts.append(more)
    events = calendar_today()
    if events is not None:
        coming = [e for e in events if e[2] or e[0] >= now]
        parts.append("Nothing else on your calendar today." if not coming else "Today: " + ", ".join(
            title if all_day else f"{title} at {clock(start)}" for start, title, all_day in coming[:4]) + ".")
    mail = unread_mail()
    if mail is not None:
        count, lines = mail
        parts.append("No unread important mail." if not count else
                     f"{count} unread important mail{'s' if count != 1 else ''}. " + ". ".join(lines) + ".")
    if events is None and mail is None:
        parts.append("Calendar and mail aren't connected yet.")
    return " ".join(parts)
