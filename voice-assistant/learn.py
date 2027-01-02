"""He misheard you and you put it right: "no, I meant show my activity". From then on he takes the wrong words for the right ones.

Learned at once when the two sound alike and the first made no sense as a command; otherwise after you have said it twice, so one change
of mind ("open Spotify... no, I meant Discord") teaches him nothing. Numbers and opposites are never learned."""

from __future__ import annotations

import difflib
import re

from wifi import _digits, _sound

CORRECT = re.compile(r"^\W*(?:(?P<no>(?:no+|nope|wrong|that'?s (?:wrong|not it|not right)|not that(?: one)?|that'?s not what i (?:said|meant|asked(?: for)?|wanted))[\s,.!]+(?:(?:buddy|bro)[\s,.!]+)?)+)?"
                     r"(?:i (?:just |only |actually |really )?(?P<how>meant|mean|said|was saying|am saying|asked(?: you)?(?: to| for)?|told you(?: to)?|wanted(?: you)?(?: to)?)|i'?m (?:saying|asking(?: you)? (?:to|for)))(?: to say| to| that)?[\s,:]+(?P<rest>\S.*)$", re.I)
PRIVATE = re.compile(r"^\W*(?:(?:please|can you|could you)\s+)*(?:message|send|text|type|write|dictate|note|take a note|tell|reply|whatsapp|email|remember|add|search|google)\b", re.I)
POINTS = re.compile(r"\b(?:it|that|this|these|those|them|one|ones|other|another|same)\b", re.I)
PAIRS = [{"on", "off"}, {"up", "down"}, {"open", "close"}, {"next", "previous", "last"}, {"left", "right"}, {"start", "stop"}, {"more", "less"}, {"mute", "unmute"}, {"louder", "quieter"},
         {"first", "second", "third", "last"}, {"today", "tomorrow", "yesterday"}, {"in", "out"}, {"yes", "no"}, {"male", "female"}, {"light", "dark"}, {"bigger", "smaller"}, {"show", "hide"},
         {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}, {"pause", "play", "resume"}, {"faster", "slower"}, {"lock", "unlock"}]
ALIKE = 0.6


def key(t: str) -> str:
    t = re.sub(r"[^\w' ]", " ", t.lower().replace("\u2019", "'"))
    t = re.sub(r"^\s*(?:(?:hey|okay|ok|please|buddy|can you|could you)\s+)+|\s+(?:please|buddy)\s*$", "", t)
    return re.sub(r"\s+", " ", t).strip()


def correction(text: str) -> tuple[str, bool] | None:
    """(what you really said, whether you first said "no"). None: no correction."""
    m = CORRECT.match(text.strip())
    if not m:
        return None
    if not m["no"] and (m["how"] or "said").lower() not in ("meant", "mean", "said"):      # "I asked you to ..." alone is only asking again
        return None
    return m["rest"].strip(" .,!?"), bool(m["no"])


def _numbers(t: str) -> list[str]:
    return re.findall(r"\d+", _digits(t))


def other_wish(a: str, b: str) -> bool:
    """Not misheard but different: "tab 2" and "tab 3", "volume up" and "volume down"."""
    x, y = set(a.split()), set(b.split())
    return _numbers(a) != _numbers(b) or any((x & p) != (y & p) and x & p and y & p for p in PAIRS)


def alike(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _sound(a), _sound(b), autojunk=False).ratio()


def worth(heard: str, meant: str) -> bool:
    """Could this be something to learn at all?"""
    a, b = key(heard), key(meant)
    return 2 <= len(a.split()) <= 9 and 2 <= len(b.split()) <= 9 and a != b and not PRIVATE.match(heard) and not PRIVATE.match(meant) and not POINTS.search(b) and not other_wish(a, b)


class Learned:
    """`store`: {"known": {wrong words: right words}, "once": {wrong words: right words}}, kept in mine.json."""

    def __init__(self, store: dict) -> None:
        self.s = store
        store.setdefault("known", {})
        store.setdefault("once", {})

    def corrected(self, heard: str, meant: str, clear: bool) -> bool:
        """True when he knows it from now on. `clear`: the first words were a command that made sense."""
        if not worth(heard, meant):
            return False
        a = key(heard)
        if not clear and alike(a, key(meant)) >= ALIKE or key(self.s["once"].get(a, "")) == key(meant):
            self.s["once"].pop(a, None)
            self.s["known"].pop(a, None)
            self.s["known"][a] = meant
            while len(self.s["known"]) > 200:
                self.s["known"].pop(next(iter(self.s["known"])))
            return True
        self.s["once"][a] = meant
        while len(self.s["once"]) > 40:
            self.s["once"].pop(next(iter(self.s["once"])))
        return False

    def meant(self, text: str) -> str | None:
        """What these words stand for, if you put them right before."""
        a = key(text)
        if a in self.s["known"]:
            return self.s["known"][a]
        if len(a.split()) < 3:
            return None
        near = [(difflib.SequenceMatcher(None, a, k, autojunk=False).ratio(), k) for k in self.s["known"] if abs(len(k) - len(a)) < 4]
        best = max(near, default=(0, ""))
        return self.s["known"][best[1]] if best[0] >= 0.92 and not other_wish(a, best[1]) else None
