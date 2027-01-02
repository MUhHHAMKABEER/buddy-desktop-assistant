"""What you spent: understood from how you say it, added up by day, week, month and kind. Only numbers and words in mine.json."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

KINDS = {
    "Food": r"food|lunch|dinner|breakfast|snacks?|chai|tea|coffee|burgers?|pizza|biryani|shawarma|samosas?|pakoras?|roti|naan|paratha|eating|restaurant|cafe|canteen|mess|juice|drinks?|water|cold drink|ice cream|chips|biscuits?|chocolates?|fruits?|milk|eggs?|chicken|meat|sweets?|mithai|karahi|meal|kfc|mcdonalds|foodpanda",
    "Transport": r"petrol|fuel|gas station|cng|diesel|bus|metro|taxi|cab|uber|careem|indrive|in ?drive|yango|bykea|rickshaw|rikshaw|fare|ride|travel|transport|train|parking|toll|bike|car|van|ticket",
    "Study": r"books?|notes|photocop(?:y|ies)|prints?|printing|printouts?|fees?|tuition|stationery|pens?|pencils?|registers?|notebooks?|course|exam|university|uni|college|assignment|project",
    "Phone and internet": r"balance|recharge|package|data|internet|wi ?fi|sim|easyload|load|mobile|phone|subscription|netflix|spotify|claude|chatgpt|hosting|domain",
    "Home and bills": r"rent|bills?|electricity|gas|groceries|grocery|laundry|hostel|soap|detergent|cleaning|furniture|maid|plumber",
    "Health": r"medicines?|doctor|pharmacy|hospital|clinic|dentist|tablets|gym|haircut|barber|shampoo|test",
    "Shopping": r"clothes|shirts?|shoes|jeans|trousers?|jacket|watch|perfume|gifts?|shopping|daraz|bag|headphones?|earphones?|charger|cable|mouse|keyboard",
    "Fun": r"movies?|cinema|games?|gaming|party|trip|picnic|cricket|snooker|outing",
    "Giving": r"sadqa|sadaqah|charity|zakat|donation|mosque|masjid"}
_SMALL = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_SMALL |= {w: 10 * n for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)} | {"a": 1}
_BIG = {"hundred": 100, "thousand": 1000, "hazar": 1000, "hazaar": 1000, "k": 1000, "lakh": 100000, "lac": 100000, "million": 1000000}
_CASH = r"(?:rupees?|rupay|rs|pkr|bucks|/-)"
_N = re.compile(rf"(?:\b{_CASH}\.? ?)?(?<![\w.])(\d[\d,]*(?:\.\d+)?)(?: ?(k|hundred|thousand|hazaa?r|lakh|lac)\b)?(?: ?{_CASH}(?!\w))?", re.I)
_SPENT = re.compile(r"\b(?:i(?:'ve| have)?(?: just| also)? (?:spent|spend|paid|used)|i(?:'ve| have)?(?: just| also)? bought|(?:spent|paid) |(?:add|note|log|put)(?: an?)? (?:expenses?|spending)|cost me|went on)\b", re.I)
_SHOW = re.compile(r"(?:(?:please|buddy|can you|could you) )*(?:(?:show|open|give)(?: me)? (?:my |the )?(?:spendings?|expenses?|money|budget|money card|expense tracker|spending tracker)(?: card)?|(?:my )?(?:spendings?|expenses?)|"
                   r"(?:how much|what)(?: money)? (?:did|have|has|had|do) i (?:spen[dt]|used?|paid|pay)(?: (?:money|in total|so far))*(?: on (?P<on>[\w ]+?))?|where did my money go|what did i spend(?: my)?(?: money)? on)"
                   r"(?: (?:so far|in total))*(?: (?P<when>today|yesterday|this week|this month|last week|last month|in total))?(?: so far)?")
_ADD = re.compile(r"(?:add|note|log)(?: an?| my| some)? (?:expenses?|spendings?|money)")
_DROP = re.compile(r"(?:remove|delete|undo|cancel|forget) (?:the |my )?(?:last |latest )?(?:expenses?|spending)")
_OFF = re.compile(r"(?:stop|don't|do not) (?:asking|ask)(?: me)? (?:about (?:my )?(?:money|spendings?|expenses?)|(?:how much|what) i (?:spent|spend).*)")
_ON = re.compile(r"(?:ask me (?:again )?(?:about (?:my )?(?:money|spendings?|expenses?)|(?:how much|what) i (?:spent|spend)).*)")
_LIMIT = re.compile(r"(?:(?:set )?my )?(?:(?:money|spending) )?(?:budget|limit)(?: is| to| of| at)* (?P<n>.+?) (?:a|per|every|each|for the|for a) (?P<per>week|month)|no (?:budget|spending limit)|(?:remove|forget) (?:my )?(?:budget|spending limit)")
NOTHING = re.compile(r"(?:(?:i|no|well|um|actually|today|buddy|so) )*(?:(?:spent|spend|didn't spend|did not spend|haven't spent|bought|didn't buy) )?(?:nothing|zero|anything|any money|no money|none|not a (?:single )?rupee|nope|no|a thing)(?: (?:today|at all|spent|really|much|else))*")


def digits(text: str) -> str:
    """"five hundred on food" becomes "500 on food"; "a burger" stays."""
    words, out, i = text.split(" "), [], 0
    while i < len(words):
        total = part = used = 0
        j = i
        while j < len(words):
            w = words[j].lower().strip(",.")
            if w in _SMALL and not (w == "a" and (j + 1 >= len(words) or words[j + 1].lower().strip(",.") not in _BIG)):
                part += _SMALL[w]
            elif w in _BIG and w != "k" and used:
                part = max(1, part) * _BIG[w]
                if _BIG[w] >= 1000:
                    total, part = total + part, 0
            elif not (w == "and" and used and words[j - 1].lower() in ("hundred", "thousand") and j + 1 < len(words) and words[j + 1].lower().strip(",.") in _SMALL
                      and not (j + 2 < len(words) and words[j + 2].lower().strip(",.") in _BIG)):
                break
            j += 1
            used += 1
        if used:
            tail = re.search(r"[,.]+$", words[j - 1])
            out.append(str(total + part) + (tail.group() if tail else ""))
            i = j
        else:
            out.append(words[i])
            i += 1
    return " ".join(out)


def kind(what: str) -> str:
    return next((k for k, p in KINDS.items() if re.search(rf"\b(?:{p})\b", what, re.I)), "Other")


def _what(words: str) -> str:
    words = re.sub(rf"\b(?:i|i've|have|spent|spend|paid|used|bought|just|also|then|today|yesterday|about|around|like|some|um|uh|maybe|almost|nearly|of|was|were|it|cost|costs|me|my|went|another|more|total|in|so|add|expense|note|log|rupees?|rs|pkr|and|plus|buddy|an?|the|worth)\b", " ", words, flags=re.I)
    words = re.sub(r"^(?:\s|[^\w])*(?:(?:on|for|to|at|from|with)\b\W*)*|(?:\W*\b(?:on|for|to|at|from|with))*\W*$", "", " ".join(re.sub(r"[^\w' -]", " ", words).split()), flags=re.I)
    return words.strip().lower()[:40]


def spent(text: str, answering: bool = False) -> list[dict] | None:
    """[{"amount", "what"}] in "I spent 500 on food and 200 on petrol". `answering`: he asked, so "500 food" is enough."""
    plain = digits(" ".join(text.replace("\u2019", "'").split()))
    if re.match(r"\W*(?:(?:please|can you|could you|buddy)\W+)*(?:message|text|tell|send|write|type|email|whatsapp|reply|remind|search|google)\b", plain, re.I):
        return None                                         # the words are for somebody else
    if not answering and not _SPENT.search(plain) or re.search(r"\b(?:how much|did i|minutes?|hours?|days?|percent|%)\b", plain, re.I):
        return None
    marks = list(_N.finditer(plain))
    marks = [m for m in marks if re.search(r"\d", m.group(1))]
    if not marks:
        return None
    size = lambda m: float(m.group(1).replace(",", "")) * _BIG.get((m.group(2) or "").lower(), 1)
    out, whole = [], {}
    for a, b in zip(marks, marks[1:]):                       # "3 thousand 500" is one amount
        if (a.group(2) or "").lower() in ("thousand", "hazar", "hazaar") and size(b) < 1000 and not plain[a.end():b.start()].strip():
            whole[b] = size(a)
    marks = [m for n, m in enumerate(marks) if n + 1 == len(marks) or marks[n + 1] not in whole]
    for n, m in enumerate(marks):
        amount = size(m) + whole.get(m, 0)
        end = marks[n + 1].start() if n + 1 < len(marks) else len(plain)
        after = plain[m.end():end]
        before = plain[marks[n - 1].end() if n else 0:m.start()]
        what = _what(after)
        if not what or re.match(r"\s*(?:,|and\b|\.|$)", after) and _what(before):       # "food 500, petrol 200"
            what = _what(before)
        if 0 < amount < 10_000_000:
            out.append({"amount": round(amount), "what": what or "something"})
    return out or None


def asked(t: str) -> dict | None:
    """A sentence about your spending that isn't a new expense."""
    if _DROP.fullmatch(t):
        return {"do": "drop"}
    if _OFF.fullmatch(t) or _ON.fullmatch(t):
        return {"do": "ask_on" if _ON.fullmatch(t) else "ask_off"}
    if _ADD.fullmatch(t):
        return {"do": "ask"}
    if m := _LIMIT.fullmatch(t):
        n = _N.search(digits(m["n"])) if m["n"] else None
        return {"do": "limit", "n": round(float(n.group(1).replace(",", "")) * _BIG.get((n.group(2) or "").lower(), 1)) if n else 0, "per": m["per"] or "month"} if n or not m["n"] else None
    if m := _SHOW.fullmatch(t):
        return {"do": "show", "when": m["when"], "on": m["on"]}
    return None


def span(when: str, today: date) -> tuple[date, date]:
    monday, first = today - timedelta(days=today.weekday()), today.replace(day=1)
    last = (first - timedelta(days=1))
    return {"today": (today, today), "yesterday": (today - timedelta(days=1),) * 2, "this week": (monday, today), "last week": (monday - timedelta(days=7), monday - timedelta(days=1)),
            "this month": (first, today), "last month": (last.replace(day=1), last)}.get(when, (date(2000, 1, 1), today))


def within(items: list[dict], first: date, last: date) -> list[dict]:
    return [x for x in items if first.isoformat() <= x["day"] <= last.isoformat()]


def total(items: list[dict]) -> int:
    return sum(x["amount"] for x in items)


def about(items: list[dict], words: str) -> list[dict]:
    """The expenses of a kind ("food") or with that word in them ("chai")."""
    words = words.lower().strip()
    k = next((k for k in KINDS if words in k.lower().split(" and ")), None)
    return [x for x in items if x["kind"] == k] if k else [x for x in items if re.search(rf"\b{re.escape(words)}", x["what"])]


def picture(items: list[dict], today: date, limit: dict | None = None) -> dict:
    """Everything the card shows."""
    of = lambda d: total(within(items, d, d))
    monday, first = span("this week", today)[0], today.replace(day=1)
    days = ((first.replace(day=28) + timedelta(days=4)).replace(day=1) - first).days
    week = [of(monday + timedelta(days=n)) for n in range(7)]
    month = [of(first + timedelta(days=n)) for n in range(days)]
    kinds: dict = {}
    for x in within(items, first, today):
        kinds[x["kind"]] = kinds.get(x["kind"], 0) + x["amount"]
    top = sorted(((k, v) for k, v in kinds.items() if v), key=lambda x: -x[1])
    if len(top) > 4:
        top = top[:3] + [("The rest", sum(v for _, v in top[3:]))]
    now = within(items, today, today)
    return {"today": of(today) if now else None, "things": [x for x in now if x["amount"]], "week": week, "month": month, "kinds": top, "any_week": bool(within(items, monday, today)), "any_month": bool(within(items, first, today)),
            "first": first, "noted_days": len({x["day"] for x in within(items, first, today)}), "limit": limit}


def rupees(n: int) -> str:
    return f"{n:,} rupees"


def spoken(new: list[dict]) -> str:
    parts = [f"{x['amount']:,} on {x['what']}" if x["what"] != "something" else f"{x['amount']:,}" for x in new]
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def over(items: list[dict], limit: dict | None, today: date, added: int) -> str:
    """Said once, when a new expense crosses 80 percent or all of your limit."""
    if not limit or not limit.get("n"):
        return ""
    now = total(within(items, *span("this " + limit["per"], today)))
    if now > limit["n"] >= now - added:
        return f" That's over your limit of {limit['n']:,} for this {limit['per']}."
    if now >= 0.8 * limit["n"] > now - added:
        return f" You have {limit['n'] - now:,} left this {limit['per']}."
    return ""
