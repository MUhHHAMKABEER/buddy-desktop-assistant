"""Packing for a trip, and the weather of a place. The weather comes from open-meteo.com: only the city's position is sent."""

from __future__ import annotations

import json
import re
import urllib.request
from datetime import date, datetime

import duedates
import prayer

ALWAYS = ["Wallet and ID card", "Phone and its charger", "Laptop and its charger", "Clothes", "Toothbrush and toothpaste", "Medicine you take", "House keys"]
OUT = ["Wallet", "Phone", "Keys", "ID card"]
_LEAD = r"(?:(?:hey|so|ok|okay|buddy|please|and) )*"
_GO = re.compile(_LEAD + r"(?:i(?:'m| am| will be|'ll be)?(?: gonna| going to)? (?:going|go|travell?ing|travel|leaving|leave|flying|fly|driving|heading|moving) (?:to |for )(?P<a>[a-z ]+?)|(?:i have|there's) a (?:trip|flight|bus|train) to (?P<b>[a-z ]+?)|"
                 r"(?:pack|packing list|help me pack|make (?:me )?a packing list|what should i (?:pack|take))(?: (?:for|to)(?: (?:my|a|the))?(?: trip)?(?: to)?)? (?P<c>[a-z ]+?))")
_SHOW = re.compile(_LEAD + r"(?:(?:show|open)(?: me)? )?(?:my |the )?(?:packing(?: list)?|trip)|" + _LEAD + r"(?:what(?:'s| is| do i have) (?:left )?to pack|what (?:should|do) i (?:pack|need to pack)|help me pack|(?:make (?:me )?)?a packing list)")
_ADD = re.compile(_LEAD + r"(?:add|put) (?P<a>.+?) (?:to|on|in) (?:my |the )?(?:packing(?: list)?|bag|suitcase)")
_DONE = re.compile(_LEAD + r"(?:i(?:'ve| have)? )?(?:packed|i've packed) (?:my |the )?(?P<a>.+)")
_OFF = re.compile(_LEAD + r"(?:cancel|delete|remove|forget) (?:my |the )?(?:trip|packing(?: list)?)(?: to [a-z ]+)?|" + _LEAD + r"i(?:'m| am) (?:not going|back)(?: to [a-z ]+| home)?(?: any ?more)?")
_LEAVE = re.compile(_LEAD + r"(?:i(?:'m| am) (?:leaving|going out|heading out|about to leave|off)(?: now| the house| home)?|what should i take(?: with me)?(?: when i leave)?)")


def asked(text: str, t: str, today: date) -> dict | None:
    if _SHOW.fullmatch(t):
        return {"do": "show"}
    if _OFF.fullmatch(t):
        return {"do": "off"}
    if _LEAVE.fullmatch(t):
        return {"do": "leave"}
    if m := _ADD.fullmatch(t):
        return {"do": "add", "what": m["a"]}
    if m := _DONE.fullmatch(t):
        return {"do": "done", "what": m["a"]}
    day, rest = duedates.day_in(duedates.plain(text), today)
    m = _GO.fullmatch(" ".join(re.sub(r"[^a-z' ]", " ", rest).split()))
    where = m and next(x for x in (m["a"], m["b"], m["c"]) if x)
    where = where and re.sub(r"(?: (?:on|for|at|by|with|this|next|in)(?: .*)?)+$", "", where)
    place = prayer.city(where) if where else None
    if not m or not place and not re.search(r"\b(?:trip|flight|pack|packing|travell?ing|flying)\b", rest):
        return None                                         # "I'm going to sleep"
    return {"do": "new", "to": (place or where).title(), "date": day}


def pack(weather: dict | None) -> list[str]:
    out = list(ALWAYS)
    if weather:
        if weather["low"] <= 12:
            out.insert(4, "Jacket or sweater")
        if weather["rain"] >= 40:
            out.insert(4, "Umbrella")
        if weather["high"] >= 33:
            out.insert(4, "Water bottle and a cap")
    return out


def _get(url: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "desktop-assistant"}), timeout=8) as r:
        return json.load(r)


def weather(where: tuple[float, float], day: date) -> dict | None:
    """{"high", "low", "rain" percent} for a day in the next two weeks; None when it can't be known."""
    if not 0 <= (day - date.today()).days <= 14:
        return None
    try:
        got = _get(f"https://api.open-meteo.com/v1/forecast?latitude={where[0]}&longitude={where[1]}&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max"
                   f"&timezone=auto&start_date={day}&end_date={day}")["daily"]
        return {"high": round(got["temperature_2m_max"][0]), "low": round(got["temperature_2m_min"][0]), "rain": round(got["precipitation_probability_max"][0] or 0)}
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None


def said(w: dict | None) -> str:
    return "" if not w else f"{w['low']} to {w['high']} degrees" + (f", {w['rain']} percent chance of rain" if w["rain"] >= 30 else ", no rain expected")


def when(iso: str | None) -> date | None:
    return datetime.fromisoformat(iso).date() if iso else None
