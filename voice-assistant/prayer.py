"""Prayer times, worked out on the laptop from the sun: no internet, no account.

Fajr and Isha at 18 degrees (University of Islamic Sciences, Karachi), Asr the Hanafi way, as most mosques in Pakistan do."""

from __future__ import annotations

import math
import re
from datetime import date, datetime, timedelta

NAMES = ("Fajr", "Dhuhr", "Asr", "Maghrib", "Isha")
EXTRA = {"Ishraq": "after sunrise", "Chasht": "before noon", "Awwabin": "after Maghrib"}      # the optional ones, and when they are prayed
CITIES = {"rawalpindi": (33.5984, 73.0441), "islamabad": (33.6844, 73.0479), "lahore": (31.5204, 74.3587), "karachi": (24.8607, 67.0011), "multan": (30.1575, 71.5249),
          "peshawar": (34.0151, 71.5249), "faisalabad": (31.4504, 73.1350), "quetta": (30.1798, 66.9750), "sialkot": (32.4945, 74.5229), "gujranwala": (32.1877, 74.1945),
          "hyderabad": (25.3960, 68.3578), "abbottabad": (34.1688, 73.2215), "murree": (33.9070, 73.3943), "mianwali": (32.5839, 71.5370), "sargodha": (32.0836, 72.6711),
          "bahawalpur": (29.3956, 71.6836), "mirpur": (33.1478, 73.7508), "muzaffarabad": (34.3700, 73.4711), "gilgit": (35.9208, 74.3144), "skardu": (35.2971, 75.6333),
          "sukkur": (27.7052, 68.8574), "jhelum": (32.9405, 73.7276), "gujrat": (32.5731, 74.0789), "sahiwal": (30.6682, 73.1114), "swat": (34.7717, 72.3602),
          "attock": (33.7667, 72.3667), "chakwal": (32.9328, 72.8630), "taxila": (33.7463, 72.8397), "wah": (33.7715, 72.7516), "mardan": (34.1986, 72.0404)}
SAME = {"rwp": "rawalpindi", "pindi": "rawalpindi", "isb": "islamabad", "raul pindi": "rawalpindi", "rawal pindi": "rawalpindi", "lhr": "lahore"}
_SPELT = {"Fajr": r"faj[ae]?r|fudge?r|sehri", "Dhuhr": r"(?:dh?|z)[uo]h[ua]?r|zuhar|johar|jum(?:m?[ua]h?|ma)|friday prayer", "Asr": r"as[ae]?r|asser", "Maghrib": r"magh?ri?b|magrib|maghreb|iftar(?:i)?", "Isha": r"(?:i|e)sh?a|ishaa?",
          "Ishraq": r"ish?ra[aq]?[qk]|ish rock", "Chasht": r"chaa?sh?t|(?:salat (?:al |ad |ud )?)?du[hz]a", "Awwabin": r"a[wv]{1,2}aa?b[ie]+n|a wabeen|ow+abeen"}
_ANY = "|".join(_SPELT.values())
_WORD = r"(?:prayers?|pray|namaa?z|salah|salat|a[dz]h?aa?n)"
_OFF = re.compile(rf"(?:(?:please|buddy) )*(?:stop|don't|do not|no more|turn off|switch off|disable)\b.*\b(?:{_WORD})\b.*")
_ON = re.compile(rf"(?:(?:please|buddy) )*(?:(?:remind|tell) me\b.*\b(?:{_WORD})\b.*|(?:turn on|switch on|start|enable)\b.*\b(?:{_WORD})\b.*)")
_ASK = re.compile(rf"(?:.*\b(?:when|what|which|show|next|time|times|timings?|left|until|how long|has|is it)\b.*)?\b(?:{_WORD}|{_ANY})\b(?: (?:times?|timings?|today|now|time table|timetable|tomorrow|prayer|namaa?z|a[dz]h?aa?n|in \w+|please))*")


def city(words: str) -> str | None:
    flat = " ".join(re.sub(r"[^a-z ]", " ", words.lower()).split())
    flat = SAME.get(flat, flat)
    return flat if flat in CITIES else None


def times(day: date, where: tuple[float, float], zone: float = 5.0) -> dict[str, datetime]:
    """The five prayers of a day."""
    return {k: v for k, v in _sun(day, where, zone).items() if k in NAMES}


def extra(day: date, where: tuple[float, float], zone: float = 5.0) -> dict[str, datetime]:
    """When the optional ones begin: Ishraq 20 minutes after sunrise (the sources say 15 to 20), Chasht when a quarter
    of the day has passed, until before noon, Awwabin after Maghrib, until Isha."""
    s = _sun(day, where, zone)
    quarter = s["Sunrise"] + (s["Maghrib"] - s["Sunrise"]) / 4
    return {"Ishraq": s["Sunrise"] + timedelta(minutes=20), "Chasht": quarter.replace(second=0, microsecond=0), "Awwabin": s["Maghrib"]}


def _sun(day: date, where: tuple[float, float], zone: float) -> dict[str, datetime]:
    lat, lon = math.radians(where[0]), where[1]
    jd0 = day.toordinal() + 1721424.5 - lon / 360

    def sun(hours: float) -> tuple[float, float]:
        d = jd0 + hours / 24 - 2451545.0
        g, q = math.radians(357.529 + 0.98560028 * d), 280.459 + 0.98564736 * d
        long = math.radians(q + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
        tilt = math.radians(23.439 - 0.00000036 * d)
        right = math.degrees(math.atan2(math.cos(tilt) * math.sin(long), math.cos(long))) / 15
        return math.asin(math.sin(tilt) * math.sin(long)), (q / 15 - right + 12) % 24 - 12

    def noon(h: float) -> float:
        return 12 - sun(h)[1]

    def at(angle: float, guess: float, side: int) -> float:          # when the sun stands `angle` under the horizon
        down = sun(guess)[0]
        x = (-math.sin(math.radians(angle)) - math.sin(lat) * math.sin(down)) / (math.cos(lat) * math.cos(down))
        return noon(guess) + side * math.degrees(math.acos(max(-1, min(1, x)))) / 15

    def shadow(guess: float) -> float:
        down = sun(guess)[0]
        return at(-math.degrees(math.atan(1 / (2 + math.tan(abs(lat - down))))), guess, 1)
    got = {"Fajr": at(18, 5, -1), "Sunrise": at(0.833, 7, -1), "Dhuhr": noon(12), "Asr": shadow(13), "Maghrib": at(0.833, 18, 1), "Isha": at(18, 18, 1)}
    start = datetime(day.year, day.month, day.day)
    return {k: start + timedelta(minutes=math.floor((h + zone - lon / 15) * 60 + 0.5)) for k, h in got.items()}


def called(name: str, at: datetime) -> str:
    return "Jummah" if name == "Dhuhr" and at.weekday() == 4 else name


def next_one(now: datetime, where: tuple[float, float]) -> tuple[str, datetime]:
    for n in (0, 1):
        for name, at in times(now.date() + timedelta(days=n), where).items():
            if at > now:
                return name, at
    raise ValueError("no prayer in two days")


def asked(t: str) -> tuple[str, str | None] | None:
    """("off" | "on" | "show", which prayer) for a sentence about prayer times."""
    if _OFF.fullmatch(t):
        return "off", None
    if _ON.fullmatch(t):
        return "on", None
    if not _ASK.fullmatch(t) or re.search(r"\b(?:search|google|youtube|play|open|video|write|message|send)\b", t):
        return None
    return "show", next((k for k, p in _SPELT.items() if re.search(rf"\b(?:{p})\b", t)), None)
