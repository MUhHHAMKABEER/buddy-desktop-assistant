"""World clock: what time it is elsewhere, how far apart two places are, and "when it is 5 PM there, what is it here".

The zones and their summer times come from Windows itself (its ICU library, kept up to date by Windows). Nothing goes online."""

from __future__ import annotations

import ctypes
import difflib
import functools
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone

FIRST = ("karachi", "london", "new york", "dubai")        # until the user changes them
MOST = 6
# Large places whose zone has another name. Every zone's own city (Tokyo, Paris, Cairo ...) is known without being listed here.
CITIES = {z: names.split("|") for z, names in {
    "Asia/Karachi": "rawalpindi|islamabad|lahore|peshawar|multan|faisalabad|quetta|sialkot|gujranwala|murree", "Asia/Kolkata": "delhi|new delhi|mumbai|bombay|bangalore|chennai|hyderabad|calcutta|amritsar|srinagar",
    "Asia/Shanghai": "beijing|shenzhen|guangzhou|wuhan", "Asia/Riyadh": "jeddah|mecca|makkah|medina|madinah|dammam", "Asia/Dubai": "abu dhabi|sharjah|ajman", "Asia/Qatar": "doha",
    "Asia/Tokyo": "osaka|kyoto", "Asia/Ho_Chi_Minh": "ho chi minh city|hanoi|saigon", "Asia/Dhaka": "chittagong", "Asia/Jerusalem": "tel aviv", "Asia/Makassar": "bali|denpasar",
    "Europe/London": "manchester|birmingham|liverpool|leeds|edinburgh|glasgow|cardiff|bradford|oxford|cambridge", "Europe/Berlin": "munich|frankfurt|hamburg|cologne|stuttgart", "Europe/Paris": "lyon|marseille|nice",
    "Europe/Madrid": "barcelona|valencia|seville", "Europe/Rome": "milan|naples|venice|florence|turin", "Europe/Zurich": "geneva|bern|basel", "Europe/Istanbul": "ankara|izmir|antalya", "Europe/Amsterdam": "rotterdam|the hague",
    "Europe/Kyiv": "kiev", "Europe/Moscow": "saint petersburg|st petersburg",
    "America/New_York": "new york city|washington|washington dc|boston|miami|philadelphia|atlanta|orlando|new jersey|florida", "America/Chicago": "houston|dallas|austin|san antonio|texas|new orleans|minneapolis", "America/Denver": "salt lake city",
    "America/Los_Angeles": "san francisco|seattle|san diego|las vegas|silicon valley|california|portland|san jose", "America/Toronto": "ottawa|montreal|quebec city", "America/Vancouver": "victoria", "America/Edmonton": "calgary",
    "America/Sao_Paulo": "rio de janeiro|rio|brasilia", "America/Argentina/Buenos_Aires": "buenos aires", "Australia/Sydney": "canberra", "Africa/Johannesburg": "cape town|pretoria|durban", "Africa/Lagos": "abuja", "Africa/Casablanca": "rabat|marrakesh|marrakech",
}.items()}
# A country with one time: its name stands for its largest or main city. With several: the two at its ends.
LANDS = {"pakistan": "karachi", "india": "delhi", "bangladesh": "dhaka", "nepal": "kathmandu", "sri lanka": "colombo", "afghanistan": "kabul", "iran": "tehran", "iraq": "baghdad", "saudi arabia": "riyadh", "saudi": "riyadh",
         "uae": "dubai", "u a e": "dubai", "emirates": "dubai", "united arab emirates": "dubai", "qatar": "doha", "kuwait": "kuwait", "bahrain": "bahrain", "oman": "muscat", "turkey": "istanbul", "egypt": "cairo", "china": "beijing", "japan": "tokyo",
         "south korea": "seoul", "korea": "seoul", "malaysia": "kuala lumpur", "thailand": "bangkok", "vietnam": "hanoi", "philippines": "manila", "england": "london", "britain": "london", "uk": "london", "u k": "london", "united kingdom": "london",
         "great britain": "london", "scotland": "edinburgh", "wales": "cardiff", "ireland": "dublin", "france": "paris", "germany": "berlin", "italy": "rome", "spain": "madrid", "portugal": "lisbon", "netherlands": "amsterdam", "holland": "amsterdam",
         "belgium": "brussels", "switzerland": "zurich", "austria": "vienna", "poland": "warsaw", "sweden": "stockholm", "norway": "oslo", "denmark": "copenhagen", "finland": "helsinki", "greece": "athens", "ukraine": "kyiv", "romania": "bucharest",
         "hungary": "budapest", "czech republic": "prague", "south africa": "johannesburg", "nigeria": "lagos", "kenya": "nairobi", "morocco": "casablanca", "argentina": "buenos aires", "new zealand": "auckland",
         "america": ("new york", "los angeles"), "usa": ("new york", "los angeles"), "us": ("new york", "los angeles"), "u s": ("new york", "los angeles"), "u s a": ("new york", "los angeles"), "states": ("new york", "los angeles"),
         "united states": ("new york", "los angeles"), "united states of america": ("new york", "los angeles"), "canada": ("toronto", "vancouver"), "australia": ("sydney", "perth"), "russia": ("moscow", "vladivostok"), "brazil": ("sao paulo", "manaus"),
         "indonesia": ("jakarta", "bali"), "mexico": ("mexico city", "tijuana")}
ZONES = {"gmt": "Etc/GMT", "utc": "Etc/UTC", "greenwich": "Etc/GMT"}
SHOWN = {"sao paulo": "São Paulo", "washington dc": "Washington DC", "gmt": "GMT", "utc": "UTC", "rio de janeiro": "Rio de Janeiro", "the hague": "The Hague"}
HERE = {"here", "my time", "me", "us here", "our time", "my place", "home"}

# ---- what Windows knows
_int = ctypes.POINTER(ctypes.c_int)


@functools.lru_cache(1)
def _icu():
    i, p, d = ctypes.WinDLL("icu"), ctypes.c_void_p, ctypes.c_int
    for name, args, back in (("ucal_open", [ctypes.c_wchar_p, d, ctypes.c_char_p, d, _int], p), ("ucal_setMillis", [p, ctypes.c_double, _int], None), ("ucal_get", [p, d, _int], d),
                             ("ucal_close", [p], None), ("ucal_openTimeZones", [_int], p), ("uenum_unext", [p, _int, _int], ctypes.c_wchar_p), ("uenum_close", [p], None)):
        f = getattr(i, name)
        f.argtypes, f.restype = args, back
    return i


@functools.lru_cache(1)
def zones() -> frozenset:
    i, e, n, out = _icu(), ctypes.c_int(0), ctypes.c_int(), set()
    all_ = i.ucal_openTimeZones(e)
    while x := i.uenum_unext(all_, n, e):
        out.add(x)
    i.uenum_close(all_)
    return frozenset(out)


def offset(zone: str, at: float) -> timedelta:
    """How far this zone is ahead of UTC at that moment, summer time included."""
    i, e = _icu(), ctypes.c_int(0)
    cal = i.ucal_open(zone, -1, b"en", 0, e)
    if e.value > 0 or not cal:
        raise OSError(f"zone {zone}: {e.value}")
    try:
        i.ucal_setMillis(cal, at * 1000, e)
        return timedelta(milliseconds=i.ucal_get(cal, 15, e) + i.ucal_get(cal, 16, e))
    finally:
        i.ucal_close(cal)


# ---- places
def flat(words: str) -> str:
    plain = unicodedata.normalize("NFKD", words).encode("ascii", "ignore").decode().lower()
    return re.sub(r"^(?:the )?(?:city of )?", "", " ".join(re.sub(r"[^a-z ]", " ", plain).split())) if plain else ""


@functools.lru_cache(1)
def _places() -> dict:
    got = {}
    for z in zones():
        if z.split("/")[0] in ("Africa", "America", "Asia", "Atlantic", "Australia", "Europe", "Indian", "Pacific") and "/" in z:
            got[flat(z.split("/")[-1].replace("_", " "))] = z
    got.update({flat(n): z for z, names in CITIES.items() for n in names})
    got.update(ZONES)
    return got


def place(words: str, near_too: bool = True) -> list[str]:
    """The city somebody means, two for a country with several times, none if he doesn't know it. `near_too`: also a name that was heard not quite right."""
    w = flat(words)
    if w not in _places():
        w = re.sub(r"^(?:in|at) |(?: (?:right|now|currently|time|today|city|please))+$", "", w)
    if w in LANDS or w in _places():
        got = LANDS.get(w, w)
        return [got] if isinstance(got, str) else list(got)
    near = difflib.get_close_matches(w, [*_places(), *LANDS], 1, 0.82) if near_too and len(w) > 4 else []
    return place(near[0]) if near else []


def zone(city: str) -> str:
    return _places()[city]


def name(city: str) -> str:
    return SHOWN.get(city) or " ".join(w if w in ("de", "of", "es") else w.capitalize() for w in city.split())


def there(city: str, at: float) -> datetime:
    """The clock on the wall there."""
    return (datetime.fromtimestamp(at, timezone.utc) + offset(zone(city), at)).replace(tzinfo=None)


def moment(city: str | None, wall: datetime) -> float:
    """When it is that time there (None: here)."""
    if city is None:
        return wall.timestamp()
    asif = wall.replace(tzinfo=timezone.utc).timestamp()
    at = asif - offset(zone(city), asif).total_seconds()
    return asif - offset(zone(city), at).total_seconds()


def ahead(city: str, at: float, of: str | None = None) -> timedelta:
    """How far that place is ahead of here, or of another place."""
    base = offset(zone(of), at) if of else datetime.fromtimestamp(at).astimezone().utcoffset()
    return offset(zone(city), at) - base


# ---- words
def clock(t: datetime) -> str:
    return f"{t:%I:%M %p}".lstrip("0")


def span(d: timedelta, short: bool = False) -> str:
    h, m = divmod(round(abs(d).total_seconds() / 60), 60)
    if short:
        return " ".join(x for x in (f"{h} h" * bool(h), f"{m} min" * bool(m)) if x)
    return " and ".join(x for x in (f"{h} hour{'s' * (h != 1)}" * bool(h), f"{m} minutes" * bool(m)) if x)


def compared(d: timedelta, short: bool = False, who: str = "") -> str:
    if not d:
        return "same time as here" if short else "the same time as here" if not who else f"the same time as {who}"
    return f"{span(d, short)} {'ahead' if d > timedelta(0) else 'behind'}" + ("" if short else f" of {who or 'you'}" if d > timedelta(0) else f" {who or 'you'}")


def day(t: datetime, here: datetime) -> str:
    return {0: "today", 1: "tomorrow", -1: "yesterday"}.get((t.date() - here.date()).days, f"{t:%A}")


_Q = r"(?:(?:what(?:'s| is)?|tell me|do you know|show(?: me)?|and|so) )*"
_TIME = r"(?:the )?(?:current |local |exact )?time(?: (?:is it|it is|now))*(?: (?:right now|now|currently))?"
_IF = r"(?:when|if|once) (?:it(?:'s| is| was) |it will be )?"
_CLOCK = r"(?P<h>\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|noon|midnight)(?:[:. ]?(?P<m>[0-5]\d|thirty|fifteen|forty five))?(?: ?(?P<ap>a\.? ?m\.?|p\.? ?m\.?|o'?clock|in the (?:morning|afternoon|evening)|at night))?"
_P = r"[^\W\d_][^\d]*?"
_LIST = r"(?:(?:my|the|your) )?(?:world )?clocks?(?: (?:list|tab|card))?"
ASK = re.compile(rf"{_Q}{_TIME} (?:in|at|over in) (?P<p>{_P})|{_Q}(?:the )?(?P<q>{_P}) time(?: (?:right now|now))?|(?:is it (?:late|early|morning|night|day|evening|daytime|night ?time)(?: already)? in) (?P<r>{_P})")
APART = re.compile(rf"{_Q}(?:the )?time (?:difference|gap)(?: is there)? (?:between |with |to |from |of |in )(?P<a>{_P})(?: (?:and|to|with) (?P<b>{_P}))?|how (?:many hours|far|much) (?:ahead|behind)(?: of (?:me|us|here))? (?:is|are) (?P<c>{_P})|how (?:many hours|far|much) (?:is|are) (?P<e>{_P}) (?:ahead|behind)(?: (?:of|from))?(?: (?P<d>{_P}))?|how many hours (?:away|apart) (?:is|are) (?P<f>{_P})")
WHEN = (re.compile(rf"{_Q}{_TIME} (?:(?:in|at) )?(?P<to>{_P}) {_IF}{_CLOCK}(?: time)?(?: (?:in )?(?P<from>{_P}))?"),
        re.compile(rf"{_IF}{_CLOCK}(?: time)?(?: (?:in )?(?P<from>{_P}))? {_Q}{_TIME}(?: (?:in )?(?P<to>{_P}))?"),
        re.compile(rf"(?:what(?:'s| is) |convert |when is )?{_CLOCK} (?:in |at )?(?P<from>{_P})(?: time)?(?: (?:to|in|into|for) (?P<to>{_P}))?"))
SHOW = re.compile(rf"(?:(?:show|open|see)(?: me)? )?(?:(?:my|the|your) )?(?:world ?clocks?|clocks|world times?)(?: (?:tab|card))?")
ADD = re.compile(rf"(?:add|put|show|include|pin) (?P<p>{_P}) (?:to|on|in|into) {_LIST}|(?:add|put) (?:a |the )?clock (?:for|of) (?P<q>{_P})")
OFF = re.compile(rf"(?:remove|delete|take|drop|hide) (?P<p>{_P})(?: off| out)? (?:from|of|off) {_LIST}|(?:remove|delete|drop|hide) (?:the )?(?:clock (?:for|of) )?(?P<q>{_P})(?:'s|s)? clock")
_N = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}


def hour(m: re.Match, now: datetime, loose: bool) -> datetime | None:
    """Today at the time that was said. `loose`: "when it's 5 in London" counts without AM or PM; he says which one he took."""
    h, mins, ap = m["h"], m["m"], re.sub(r"[. ]", "", m["ap"] or "")
    if h in ("noon", "midnight"):
        return now.replace(hour=12 * (h == "noon"), minute=0, second=0, microsecond=0)
    n, k = _N.get(h) if h in _N else int(h), {"thirty": 30, "fifteen": 15, "forty five": 45}.get(mins) or int(mins or 0)
    sure = ap in ("am", "pm", "inthemorning", "intheafternoon", "intheevening", "atnight") or n > 12 or n == 0
    if n > 23 or not (sure or mins or ap or loose):              # "5 london" is no time
        return None
    if not sure and n < 8:                                       # a bare 5 is the afternoon, a bare 9 the morning
        n += 12
    if n <= 12 and ap in ("pm", "intheafternoon", "intheevening", "atnight"):
        n = n % 12 + (0 if ap == "atnight" and n == 12 else 12)
    elif n == 12 and ap in ("am", "inthemorning"):
        n = 0
    return now.replace(hour=n, minute=k, second=0, microsecond=0)


class Clocks:
    """Part of Buddy (see extras.py)."""

    def clock_cities(self) -> list[str]:
        got = self.mem.get("clocks")
        return [c for c in (FIRST if got is None else got) if c in _places()]

    def clock_rows(self, at: float | None = None) -> list[dict]:
        """What the card shows; worked out anew every minute."""
        at, rows = at or time.time(), []
        here = datetime.fromtimestamp(at)
        try:
            for c in self.clock_cities():
                t, d = there(c, at), ahead(c, at)
                rows.append({"city": c, "name": name(c), "time": t, "note": f"{day(t, here)}, {compared(d, True)}" if d else "same time as here"})
        except OSError as e:                                     # no ICU: an old Windows
            self._clock_log(e)
        return rows

    @staticmethod
    def _clock_log(e) -> None:
        from assistant import log
        log(f"World clock: {type(e).__name__}: {e}")

    def clock_data(self) -> dict:
        import cards
        start = lambda m: lambda: (self.timer_start(m * 60, others=self._others(), card=False), self.ui.set(sheet=self.clock_data()))
        return {"title": "Clock", "rows": [], "buttons": [], "stay": 60,
                "clocks": {"off": {c: (lambda c=c: self.clock_off(c)) for c in self.clock_cities()}, "timer": {**{m: start(m) for m in cards.PRESETS}, "stop": self.timer_stop, "pause": self.timer_switch}}}

    def clock_off(self, city: str) -> None:
        self.remember(clocks=[c for c in self.clock_cities() if c != city])
        self.ui.set(sheet=self.clock_data())

    def clock_request(self, t: str) -> bool:
        if getattr(self, "pending", None) or getattr(self, "expect", None):
            return False
        try:
            say = self._clock_answer(re.sub(r"^(?:(?:hey|please|can you|could you|buddy) )+|(?: (?:please|buddy))+$", "", t))
        except OSError as e:
            self._clock_log(e)
            return False
        if say is None:
            return False
        self.reply(say, follow_up=True)
        return True

    def _clock_answer(self, t: str, at: float | None = None) -> str | None:
        at = at or time.time()
        here, get = datetime.fromtimestamp(at), lambda m, *keys: next((m[k] for k in keys if m.groupdict().get(k)), None)
        if SHOW.fullmatch(t):
            self.ui.set(sheet=self.clock_data())
            return "Here are your clocks." if self.clock_cities() else "There is no city yet. Say: add Tokyo to my clocks."
        if m := ADD.fullmatch(t):
            have, got = self.clock_cities(), place(get(m, "p", "q"))
            if not got:
                return f"I don't know where {get(m, 'p', 'q')} is. Tell me a large city near it."
            if got[0] in have:
                say = f"{name(got[0])} is already there."
            elif len(have) >= MOST:
                say = f"There is room for {MOST}. Tell me which one to remove first."
            else:
                self.remember(clocks=[*have, got[0]])
                say = f"Added. It's {clock(there(got[0], at))} in {name(got[0])}."
            self.ui.set(sheet=self.clock_data())
            return say
        if m := OFF.fullmatch(t):
            got = [c for c in place(get(m, "p", "q")) if c in self.clock_cities()]
            if not got:
                return "That city isn't on your clocks." if "clock" in t and place(get(m, "p", "q")) else None
            self.clock_off(got[0])
            return f"Okay, {name(got[0])} is gone."
        for i, pattern in enumerate(WHEN):
            if (m := pattern.fullmatch(t)) and (wall := hour(m, here, i < 2)):
                ends = []
                for k in ("from", "to"):
                    w = m[k]
                    ends.append([None] if not w or flat(w) in HERE else place(w))
                if not all(ends) or ends[0][0] == ends[1][0]:
                    continue
                a, b = ends[0][0], ends[1][0]
                base = there(a, at) if a else here                # today there, not here
                begin = moment(a, base.replace(hour=wall.hour, minute=wall.minute, second=0, microsecond=0))
                start, end = there(a, begin) if a else datetime.fromtimestamp(begin), there(b, begin) if b else datetime.fromtimestamp(begin)
                shift = {0: "", 1: " the next day", -1: " the day before"}.get((end.date() - start.date()).days, "")
                return f"{clock(start)} {'in ' + name(a) if a else 'here'} is {clock(end)}{shift} {'in ' + name(b) if b else 'here'}."
        if m := APART.fullmatch(t):
            a, b = get(m, "a", "c", "e", "f"), get(m, "b", "d")
            b = None if not b or flat(b) in HERE else b
            if flat(a) in HERE:
                a, b = b, None
            if not a or not (x := place(a)) or b and not place(b):
                return None
            y = place(b)[0] if b else None
            return " ".join(f"{name(c)} is {compared(ahead(c, at, y), who=name(y) if y else '')}." for c in x)
        if m := ASK.fullmatch(t):
            words = get(m, "p", "q", "r")
            if not (got := place(words, not m["q"])):
                strict = m["p"] and not re.search(r"\b(?:minutes?|hours?|days?|weeks?|months?|total|my|the|this|that|video|song|game|meeting)\b", words) and len(words.split()) < 4
                return f"I don't know where {words} is. Tell me a large city near it." if strict else None
            out = []
            for c in got:
                there_, d = there(c, at), ahead(c, at)
                when = {"today": "", "tomorrow": " tomorrow", "yesterday": " yesterday"}[day(there_, here)]
                out.append(f"{clock(there_)}{when} in {name(c)}" + (f", {compared(d)}" if len(got) == 1 else ""))
            return f"It's {' and '.join(out)}."
        return None
