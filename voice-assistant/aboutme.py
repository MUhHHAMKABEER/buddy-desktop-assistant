"""Who you are: answered at once, on the laptop. Kept in mine.json under "me"."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

_Q = r"(?:(?:hey|so|and|buddy|do you know|can you tell me|tell me|you know|do you remember) )*"
NAME = re.compile(_Q + r"(?:what(?:'s|s| is) my (?:full |real |own )?name|who am i|who i am|what(?:'s| is) the name of (?:me|your owner)|what my (?:full )?name is|my name|who (?:is|are) your (?:owner|boss|user)|who do you (?:work for|belong to))")
BORN = re.compile(_Q + r"(?:when(?:'s|s| is) my (?:birthday|birth ?date|date of birth)|when was i born|when my birthday is|my birthday|what(?:'s| is) my (?:birthday|birth ?date|date of birth)|how (?:long|many days) (?:until|till|to|is it until) my birthday)")
STUDY = re.compile(_Q + r"(?:(?:what|where) (?:do|am|did) i (?:study|studying|go to (?:university|uni|college))|what(?:'s| is) my (?:degree|university|uni|field|major)|which (?:university|uni|degree|college) (?:do|am) i .+|what i(?:'m| am)? study(?:ing)?|where i study)")
WORK = re.compile(_Q + r"(?:what (?:do i do|did i do|was i|is my (?:job|work|experience|background|profession))|what(?:'s| is) my (?:job|work|experience|background|profession)|what am i learning|(?:how long|how many years) (?:was i|did i|have i) .*(?:java|developer|work).*)")
EXAM = re.compile(_Q + r"(?:when (?:are|is|do|does) my (?:final |mid ?term |mids? ?)?exams?(?: (?:start|begin|end|finish|over|starting|ending))?|when do i have (?:my |an )?exams?|my exams?(?: dates?| schedule)?|how (?:long|many days) (?:until|till|to|are left (?:until|till|in|for|to)) my exams?(?: (?:end|start|finish|are over))?)")
CITY = re.compile(_Q + r"(?:where (?:do i live|am i(?: living| from)?)|which city (?:am i in|do i live in)|what(?:'s| is) my city)")
ALL = re.compile(r"(?:what do you (?:know|remember) about me|show (?:me )?what you know about me|tell me about (?:me|myself))")


def day(d: date) -> str:
    return f"{d.day} {d:%B}"


def exams(me: dict, today: date) -> tuple[date, date] | None:
    """The exam period, as long as it isn't over."""
    try:
        first, last = (date.fromisoformat(x) for x in me["exams"])
    except (KeyError, TypeError, ValueError):
        return None
    return (first, last) if today <= last else None


def birthday(me: dict, today: date) -> int | None:
    """Days until it."""
    try:
        month, d = map(int, me["birthday"].split("-"))
        at = date(today.year, month, d)
    except (KeyError, ValueError):
        return None
    return ((at if at >= today else date(today.year + 1, month, d)) - today).days


def exam_line(me: dict, today: date) -> str:
    got = exams(me, today)
    if not got:
        return ""
    first, last = got
    wait, left = (first - today).days, (last - today).days
    if wait > 14:
        return ""
    if wait > 0:
        return f"Your exams start {'tomorrow' if wait == 1 else f'in {wait} days, on {first:%A}'}."
    return "Your exams start today. Good luck." if wait == 0 else "Today is the last day of your exams." if left == 0 else f"{left} day{'s' if left != 1 else ''} of exams left."


def answer(t: str, me: dict, now: datetime) -> str | None:
    today = now.date()
    if NAME.fullmatch(t) and me.get("name"):
        return f"You're {me['name']}." if "who" in t else f"Your name is {me['name']}."
    if BORN.fullmatch(t) and me.get("birthday"):
        n = birthday(me, today)
        month, d = map(int, me["birthday"].split("-"))
        return f"Your birthday is {day(date(2000, month, d))}. " + ("That's today. Happy birthday!" if n == 0 else "That's tomorrow." if n == 1 else f"That's in {n} days.")
    if STUDY.fullmatch(t) and me.get("study"):
        return f"You're studying {me['study']} at {me['university']}."
    if WORK.fullmatch(t) and me.get("work"):
        return f"You {me['work']}, and now you're {me['now']}." if me.get("now") else f"You {me['work']}."
    if EXAM.fullmatch(t):
        got = exams(me, today)
        if not got:
            return "You have no exams coming up that I know of." if me.get("exams") else None
        return f"From {day(got[0])} to {day(got[1])}. " + (exam_line(me, today) or f"That's in {(got[0] - today).days} days.")
    if CITY.fullmatch(t) and me.get("city"):
        return f"You're in {me['city']}."
    return None


def lines(me: dict) -> list[str]:
    """For the card."""
    out = [f"You're {me['name']}"] if me.get("name") else []
    if me.get("study"):
        out.append(f"{me['study'][0].upper() + me['study'][1:]}, {me['university']}")
    if me.get("work"):
        out.append(f"You {me['work']}" + (f", now {me['now']}" if me.get("now") else ""))
    if me.get("birthday"):
        out.append(f"Birthday: {day(date(2000, *map(int, me['birthday'].split('-'))))}")
    if me.get("exams"):
        out.append("Exams: {} to {}".format(*(day(date.fromisoformat(x)) for x in me["exams"])))
    return out + ([f"City: {me['city']}"] if me.get("city") else [])


def for_ai(me: dict, question: str, today: date) -> str:
    """Sent along only when the question is about you. Never your full name or your birthday."""
    if not re.search(r"\b(?:i|my|me|i'm|myself)\b", question, re.I) or not re.search(r"\b(?:study|studying|degree|university|uni|exams?|learn|learning|job|work|career|cv|resume|experience|developer|project|advice|should i|plan|who am i|about me|skills?)\b", question, re.I):
        return ""
    out = [f"studies {me['study']} at {me['university']}"] if me.get("study") else []
    out += [me["work"].replace("were", "was", 1)] if me.get("work") else []
    out += [f"is {me['now']}"] if me.get("now") else []
    line = exam_line(me, today)
    return ("- the user " + ", ".join(out) + (f". {line}" if line else "")) if out else ""
