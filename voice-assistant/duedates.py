"""Deadlines and your timetable, in your own words: "my lab is due on Friday at 5", "I have a class on Monday at 9".

Only works out what was said (dates, names, what is worth reminding you of now). Saying it is in more.py. Nothing leaves the laptop."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
_DAY = "(?:" + "|".join(DAYS) + ")"
_MONTH = "(" + "|".join(f"{m[:3]}(?:{m[3:]})?" if m != "may" else "may" for m in MONTHS) + "|sept)"
_COUNT = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())} | {"a": 1, "an": 1, "couple of": 2, "a couple of": 2}
_ORDINAL = {w: n for n, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth "
                                       "eighteenth nineteenth twentieth".split(), 1)} | {"thirtieth": 30}
_TENTHS = {"twenty": 20, "thirty": 30}
_BEFORE = r"(?:\b(?:is |are )?(?:due |submitted |finished |ready )?(?:on|by|before|until|till|for|from|this|coming|every)\s+)*"


def plain(t: str) -> str:
    """Lower case, "twenty first" -> "21st", "5 p.m." -> "5 pm", "five" before pm or o'clock -> 5"""
    t = t.lower().replace("\u2019", "'")
    t = re.sub(r"\b([ap])\.?\s?m\b\.?", r"\1m", t)
    t = re.sub(r"(\d)[.](\d\d)\b", r"\1:\2", t)
    t = re.sub(r"\b(twenty|thirty)[\s-]?(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)\b", lambda m: f"{_TENTHS[m[1]] + _ORDINAL[m[2]]}th", t)
    t = re.sub(r"\b(" + "|".join(list(_ORDINAL)[3:]) + r")\b", lambda m: f"{_ORDINAL[m[1]]}th", t)
    t = re.sub(r"\b(" + "|".join(list(_COUNT)[1:13]) + r")(?= ?(?:am|pm|o'?clock|thirty|fifteen|days?|weeks?)\b)", lambda m: str(_COUNT[m[1]]), t)
    t = re.sub(r"\b(at|by|and) (" + "|".join(list(_COUNT)[1:13]) + r")\b(?! (?:one|ones)\b)", lambda m: f"{m[1]} {_COUNT[m[2]]}", t)
    t = re.sub(r"\b(\d{1,2}) thirty\b", r"\1:30", t)
    t = re.sub(r"\b(\d{1,2}) fifteen\b", r"\1:15", t)
    return re.sub(r"\s+", " ", re.sub(r"[^\w':/ -]", " ", t)).strip()


def _clock(t: str, late: bool) -> tuple[list[tuple[int, int]], str]:
    """Every time of day in it, and the rest. `late`: "at 8" is the evening (a deadline), not the morning (a class)."""
    found: list[tuple[int, int]] = []

    def take(m) -> str:
        if m["word"]:
            found.append((23, 59) if m["word"] == "midnight" else (12, 0))
            return " "
        hour, minute, half = int(m["h"]), int(m["m"] or 0), m["half"]
        if hour > 23 or minute > 59:
            return m[0]
        if half:
            hour = hour % 12 + (12 if half == "pm" else 0)
        elif 1 <= hour <= (7 if late else 6):
            hour += 12
        found.append((hour, minute))
        return " "
    rest = re.sub(r"(?:\b(?:at|by|before|from|and|around|till|until) )?\b(?:(?P<word>midnight|noon)|(?P<h>\d{1,2})(?::(?P<m>\d\d))? ?(?P<half>am|pm))\b", take, t)
    rest = re.sub(r"\b(?:at|and(?= \d{1,2}(?::\d\d)?(?: o'?clock)?(?: and|,|$))) (?P<h>\d{1,2})(?::(?P<m>\d\d))?(?: o'?clock)?\b(?! (?:days?|weeks?|minutes?|hours?|percent)\b)(?P<half>)(?P<word>)", take, rest)
    rest = re.sub(r"\b(?P<h>\d{1,2})(?::(?P<m>\d\d)| o'?clock)(?P<half>)(?P<word>)", take, rest)
    return sorted(found), re.sub(r"\s+", " ", rest).strip()


def _make(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def day_in(t: str, today: date) -> tuple[date | None, str]:
    """The day that is meant, and the sentence without it. `t` is plain()."""
    def cut(m) -> str:
        return re.sub(r"\s+", " ", t[:m.start()] + " " + t[m.end():]).strip()
    for pattern, days in ((r"the day after tomorrow|day after tomorrow", 2), (r"today|tonight", 0), (r"tomorrow(?: morning| night| evening| afternoon)?", 1)):
        if m := re.search(rf"{_BEFORE}\b(?:{pattern})\b", t):
            return today + timedelta(days=days), cut(m)
    if m := re.search(rf"\b(?:in|within|after) (?:the next )?(\d+|a couple of|a|an|one) (day|week|month)s?\b(?: time)?|\b(\d+) (day|week)s? from (?:now|today)\b", t):
        n, unit = m[1] or m[3], m[2] or m[4]
        return today + timedelta(days=(int(n) if n.isdigit() else _COUNT[n]) * {"day": 1, "week": 7, "month": 30}[unit]), cut(m)
    m = re.search(rf"{_BEFORE}(?:\b{_DAY} )?(?:the )?\b(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? {_MONTH}\b(?: (20\d\d))?", t)
    n = None if m else re.search(rf"{_BEFORE}(?:\b{_DAY} )?\b{_MONTH} (?:the )?(\d{{1,2}})(?:st|nd|rd|th)?\b(?!:)(?: (20\d\d))?", t)
    if m or n:
        x = m or n
        number, name = (x[1], x[2]) if m else (x[2], x[1])
        month = next(i for i, full in enumerate(MONTHS, 1) if full[:3] == name[:3])
        got = _make(int(x[3] or today.year), month, int(number))
        if got and got < today and not x[3]:
            got = _make(today.year + 1, month, int(number))
        return (got, cut(x)) if got else (None, t)
    if m := re.search(rf"{_BEFORE}(?:\b{_DAY} )?\b(?:the )?(\d{{1,2}})(?:st|nd|rd|th)\b(?: of (?:this|the|next) month)?", t):
        year, month = today.year, today.month
        for _ in range(12):
            got = _make(year, month, int(m[1]))
            if got and got >= today:
                return got, cut(m)
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        return None, t
    if m := re.search(r"(?:\b(?:at|by|on) )?\b(?:the )?end of (?:the |this )?(week|month)\b", t):
        if m[1] == "week":
            return today + timedelta(days=(4 - today.weekday()) % 7), cut(m)
        return (today.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1), cut(m)
    if m := re.search(rf"{_BEFORE}\b(next )?({_DAY})s?(?: (next) week| of next week)?\b", t):
        want = DAYS.index(m[2])
        if m[1] or "next week" in m[0]:                     # the one in next week, not the coming one
            return today + timedelta(days=7 - today.weekday() + want), cut(m)
        return today + timedelta(days=(want - today.weekday() - 1) % 7 + 1), cut(m)
    return None, t


def said_day(day: date, today: date) -> str:
    left = (day - today).days
    if left in (0, 1):
        return ("today", "tomorrow")[left]
    return f"on {day:%A}" if 1 < left < 7 else f"on {day:%A}, {day.day} {day:%B}"


def clock(t: datetime) -> str:
    return f"{t.hour % 12 or 12}{f':{t.minute:02d}' if t.minute else ''} {'PM' if t.hour >= 12 else 'AM'}"


# --------------------------------------------------------------- deadlines
WORK = r"(?:exam|quiz|test|mid ?term|finals?|viva|presentation|assignment|project|report|homework|essay|lab(?: report)?|paper|thesis|proposal)"
EVENT = re.compile(r"\b(?:exam|quiz|test|mid ?term|finals?|viva|presentation|interview|meeting)$")
OTHER = re.compile(r"^(?:(?:can|could|will) you )?(?:please )?(?:message|text|email|tell (?!me)|write|type|search|google|play|send|call|open|close|say|reply|translate|explain|summari[sz]e|create|make|note|read|find)\b")
_TRIGGER = re.compile(rf"\bdue\b(?! to\b)|\bdeadlines?\b|\b(?:submit|submission|submitted|hand(?:ed)? in|turn(?:ed)? in)\b|\b(?:i|we)(?:'ve| have| got|'ve got| have got) (?:(?:a|an|my|the|our|got) )*(?:[\w-]+ ){{0,4}}?{WORK}\b")
_ASKS = re.compile(r"\b(?:what(?:'s| is| are)?|which|when(?:'s| is| are)?|show|list|tell me|any|is there|do i have|how (?:many|long|much)|have i got)\b")
_LABEL = re.compile(r"\b(?:remind me (?:about|of|that|to)?|deadlines?|due|submission|submit(?:ted)?|hand(?:ed)? in|turn(?:ed)? in|(?:i|we)(?:'ve| have)(?: got)?|i need|i must|to be|needs?|must be|has|have|is|are|was|now|also|there's|there is|add|set|create|date|"
                    r"please|buddy|hey|okay|so|that|it|its|it's|for|of|on|by|in|at|and|to|the|a|an|my|our|me|got|only|before|until|till|but|finish|complete|new|from|then|every|this|week)\b")


def label(t: str) -> str:
    """What is left once the words around it are gone: "the lab nine report" -> "lab nine report"."""
    words = t.split()
    edge = lambda w: bool(_LABEL.fullmatch(w))
    t = re.sub(r"\b(?:remind me(?: about| of| that| to)?|(?:the |my |a )?deadlines?(?: (?:for|of|is))*|(?:i|we)(?:'ve| have)(?: got)?(?: to)?|i (?:need|must|should)(?: to)?|(?:has|have|needs?|must) (?:to )?be|(?:is|are|was)(?: now| also)? due|due date|"
               r"(?:is|are)(?: now)? to be|submission|submitted|submit|hand(?:ed)? in|turn(?:ed)? in|due)\b", " ", " ".join(words))
    words = t.split()
    while words and edge(words[0]):
        words.pop(0)
    while words and edge(words[-1]):
        words.pop()
    return " ".join(words)


def same(a: str, b: str) -> bool:
    """"lab nine" is the "lab 9 report"."""
    def words(s: str) -> set:
        s = re.sub(r"\b(" + "|".join(list(_COUNT)[1:13]) + r")\b", lambda m: str(_COUNT[m[1]]), s.lower())
        return {w.rstrip("s") or w for w in re.findall(r"\w+", s)} - {"the", "my", "a", "an", "of", "for", "deadline", "one", "due", "it"}
    x, y = words(a), words(b)
    return bool(x and y) and (x <= y or y <= x)


def deadline(text: str, now: datetime) -> dict | None:
    """{"do": "add", "what", "due", "timed"} | {"do": "ask", "what"} (no day said) | {"do": "list", "what", "day"} | None"""
    t = plain(text)
    if OTHER.match(t) or not _TRIGGER.search(t):
        return None
    if _ASKS.match(re.sub(r"^(?:(?:hey|buddy|okay|so|and|please|can you) )+", "", t)):
        if not re.search(r"\bdue\b|\bdeadlines?\b", t):
            return None
        day, rest = day_in(t, now.date())
        rest = re.sub(r"\b(?:what(?:'s)?|which|when(?:'s)?|show|list|tell|me|any|there|do|does|i|how|many|long|much|have|got|days?|time|left|all|next|coming|things?|upcoming|anything|something|week|work|of|up|left|until|remaining|still|ones?)\b", " ", label(rest))
        return {"do": "list", "what": label(rest), "day": day}
    if re.search(r"\b(?:did|didn't|have i|already|yesterday|last (?:week|month|night|" + _DAY + r"))\b", t):
        return None
    if t.startswith("remind me") and not re.search(r"\bdue\b|\bdeadline\b", t):
        return None                                         # an ordinary reminder, at the time you say
    day, rest = day_in(t, now.date())
    times, rest = _clock(rest, True)
    what = label(rest)
    if not day and times:                                   # "due at 5"
        day = now.date() if (now.hour, now.minute) < times[-1] else now.date() + timedelta(days=1)
    if not day:
        return {"do": "ask", "what": what} if what and re.search(r"\bdue\b|\bdeadline\b", t) and len(what.split()) < 7 else None
    due = datetime.combine(day, datetime.min.time()).replace(hour=times[-1][0], minute=times[-1][1]) if times else datetime.combine(day, datetime.min.time()).replace(hour=23, minute=59)
    return {"do": "add", "what": what or "something", "due": due, "timed": bool(times)}


def finished(text: str, have: list[dict]) -> dict | None:
    """The deadline you say is done or should go: "I submitted the lab", "remove the lab deadline"."""
    t = plain(text)
    m = re.fullmatch(r"(?:yes )?(?:i(?:'ve| have)?|we(?:'ve| have)?) (?:just |already |finally )?(?:finished|submitted|handed in|done|did|completed|turned in|gave|given|sent)(?: with)? (.+)", t) \
        or re.fullmatch(r"(.+?) (?:is|has been|was) (?:now |already )?(?:done|submitted|finished|complete|completed|over|cancelled|handed in)", t) \
        or re.fullmatch(r"(?:remove|delete|cancel|forget|clear|drop) (.+?)(?: deadline)?", t)
    if not m:
        return None
    if re.match(r"(?:remove|delete|cancel|forget|clear|drop)\b", t) and "deadline" not in t:       # "delete the lab folder" is about a folder
        return next((x for x in have if same(x["what"], m[1]) and same(m[1], x["what"]) and len(re.findall(r"\w+", re.sub(r"\b(?:the|my)\b", "", m[1]))) == len(x["what"].split())), None)
    return next((x for x in have if same(re.sub(r"\b(?:deadline|already|now|today|yesterday|just)\b", "", m[1]), x["what"])), None)


def left(due: datetime, now: datetime) -> str:
    """"in 3 days", "tomorrow at 5 PM", "in 2 hours" """
    gone, days = (due - now).total_seconds(), (due.date() - now.date()).days
    at = "" if (due.hour, due.minute) == (23, 59) else f" at {clock(due)}"
    if gone < 0:
        return "overdue"
    if days == 0:
        hours = round(gone / 3600)
        return f"today{at}" if not at or gone > 2.1 * 3600 else f"in {hours} hour{'s' if hours != 1 else ''}" if hours else f"in {max(1, round(gone / 60))} minutes"
    return f"tomorrow{at}" if days == 1 else f"in {days} days"


def stage(due: datetime, timed: bool, now: datetime) -> str | None:
    """Which reminder fits this moment."""
    days, gone = (due.date() - now.date()).days, (due - now).total_seconds()
    if gone <= 0:
        return None
    if timed and gone <= 2 * 3600:
        return "soon"
    if days == 0:
        return "today" if now.hour >= 7 else None
    if days == 1:
        return "evening" if now.hour >= 18 else None
    return "days" if days <= 3 and now.hour >= 9 else None


_ORDER = ["days", "evening", "today", "soon"]


def remind(have: list[dict], now: datetime) -> tuple[list[str], bool]:
    """(what to say now, whether anything changed). Each reminder comes once; a newer one replaces those you missed."""
    say, changed = [], False
    for x in list(have):
        due = datetime.fromisoformat(x["due"])
        if now - due > timedelta(days=1):
            have.remove(x)
            changed = True
            continue
        s = stage(due, x.get("timed", False), now)
        if not s or s in x["told"]:
            continue
        x["told"] = _ORDER[:_ORDER.index(s) + 1]
        changed = True
        when = left(due, now)
        name, is_ = "Your " + x["what"], "is" if EVENT.search(x["what"]) else "is due"
        say.append(f"{name} {is_} {when}, {said_day(due.date(), now.date())}." if s == "days" else
                   f"{name} {is_} {when}." + (" Is it ready?" if s == "evening" and is_ == "is due" else ""))
    return say, changed


def new(what: str, due: datetime, timed: bool, now: datetime) -> dict:
    s = stage(due, timed, now)                              # said while setting it: no need to hear it again a minute later
    return {"what": what, "due": due.isoformat(), "timed": timed, "told": _ORDER[:_ORDER.index(s) + 1] if s else []}


# --------------------------------------------------------------- timetable
_CLASS = r"(?:class(?:es)?|lectures?|uni|university|college|school|work|office|shift|gym|lab session|tutorial)"


def _weekdays(t: str) -> tuple[list[int], str]:
    found: set[int] = set()
    day = f"({_DAY})s?"

    def span(m) -> str:
        a, b = DAYS.index(m[1]), DAYS.index(m[2])
        found.update(range(a, b + 1) if a <= b else list(range(a, 7)) + list(range(b + 1)))
        return " "

    def one(m) -> str:
        found.add(DAYS.index(m[1]))
        return " "
    if re.search(r"\b(?:every ?day|daily|each day)\b", t):
        found.update(range(7))
    if re.search(r"\b(?:weekdays?|working days?)\b", t):
        found.update(range(5))
    t = re.sub(r"\b(?:on |every )?(?:every ?day|daily|each day|weekdays?|working days?)\b", " ", t)
    t = re.sub(rf"\b(?:from |on |every )?{day} (?:to|till|until|through) {day}\b", span, t)
    t = re.sub(rf"\b(?:on |every |and |each )*{day}\b", one, t)
    return sorted(found), re.sub(r"\s+", " ", t).strip()


def timetable(text: str, now: datetime) -> dict | None:
    """{"do": "add", "days" or "date", "at": ["09:00"], "what"} | {"do": "ask", ...} (no time said) | {"do": "remove", "days"} | {"do": "list", "day"} | None"""
    t = plain(text)
    if OTHER.match(t) or not re.search(rf"\b(?:{_CLASS}|timetable|time table)\b", t):
        return None
    school = re.search(r"\b(?:class(?:es)?|lectures?|timetable|time table)\b", t)
    if school and re.match(r"(?:what|which|when|show|list|do i have|have i got|is there|any|tell me|how many)\b", re.sub(r"^(?:(?:hey|buddy|okay|so|please|can you) )+", "", t)):
        day, _ = day_in(t, now.date())
        return {"do": "list", "day": day}
    days, rest = _weekdays(t)
    if school and re.search(r"\b(?:no|remove|delete|cancel|clear|forget|don't have|do not have)\b", t):
        day, _ = (None, "") if days else day_in(t, now.date())
        return {"do": "remove", "days": days, "date": day} if days or day or re.search(r"\b(?:all|timetable|time table)\b", t) else None
    if not re.search(rf"\b(?:i|we)(?:'ve| have| got| have got|'ve got)\b.*\b{_CLASS}\b|\bmy (?:[\w-]+ ){{0,3}}?{_CLASS}\b.*\b(?:is|are|starts?|begins?|on|at|from)\b|\badd\b.*\b{_CLASS}\b|^(?:{_CLASS}) (?:on|at|starts?|every)\b", t):
        return None
    once = None
    if not days or re.search(rf"\b(?:this|next) {_DAY}\b", t):
        once, rest = day_in(t, now.date())
        days = []
    if not days and not once:
        return None
    times, rest = _clock(rest, False)
    name = re.search(rf"(?:\b(?:a|an|my|the|have|got|add) )((?:(?!a\b|an\b|my\b|the\b|have\b|got\b|two\b|three\b|no\b|also\b)[\w-]+ ){{0,3}}?)({_CLASS})\b", rest)
    what = ((name[1] + name[2]) if name else "class").strip()
    what = re.sub(r"classes$", "class", re.sub(r"lectures$", "lecture", what))
    got = {"what": what, **({"days": days} if days else {"date": once.isoformat()})}
    return {"do": "add", "at": [f"{h:02d}:{m:02d}" for h, m in times], **got} if times else {"do": "ask", "at": [], **got} if school else None


def on(classes: list[dict], day: date) -> list[tuple[datetime, str]]:
    """What starts when on this day."""
    got = [(datetime.combine(day, datetime.strptime(x["at"], "%H:%M").time()), x["what"]) for x in classes if day.weekday() in x.get("days", ()) or x.get("date") == day.isoformat()]
    return sorted(got)


def said_days(days: list[int]) -> str:
    if len(days) == 7:
        return "every day"
    if len(days) > 2 and days == list(range(days[0], days[-1] + 1)):
        return f"{DAYS[days[0]].title()} to {DAYS[days[-1]].title()}"
    names = [DAYS[d].title() for d in days]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def article(what: str) -> str:
    return what if re.match(r"(?:work|uni|university|college|school|gym)$", what) else f"{'an' if what[0] in 'aeio' else 'a'} {what}"


def night(now: datetime, starts: list[tuple[datetime, str]], told: list[float]) -> str | None:
    """It is late and you are still here: what to say, or None. `told`: when he said so already (seconds since 1970)."""
    if not 0 <= now.hour < 5 or now.hour == 0 and now.minute < 30:
        return None
    tonight = [x for x in told if now.timestamp() - x < 8 * 3600]
    if len(tonight) >= 2 or tonight and now.timestamp() - tonight[-1] < 90 * 60:
        return None
    first = next(((at, what) for at, what in sorted(starts) if now < at and (at - now).total_seconds() < 11 * 3600), None)
    if first:
        hours = round((first[0] - now).total_seconds() / 3600)
        return f"It's {clock(now.replace(minute=0)) if now.minute < 10 else clock(now)}, and you have {article(first[1])} at {clock(first[0])}. That's {hours} hours from now. Get some sleep."
    return f"It's {clock(now.replace(minute=0)) if now.minute < 10 else clock(now)}. Time to get some sleep." if now.hour >= 2 else None
