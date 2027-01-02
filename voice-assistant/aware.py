"""Knows what is going on on this laptop: the open windows, the one in front and since when, and your Claude sessions.

Looked at every five seconds and once more the moment you ask. Kept in memory only, never written down. What you have
open (names, no pictures) goes to Groq together with your request, so he can tell what you mean; private windows never do.
"""

from __future__ import annotations

import re
import threading
import time
from collections import deque

import watch
import windows

PRIVATE = re.compile(r"incognito|inprivate|private brows|passwords?\b|bitwarden|1password|keepass|lastpass|authenticator|"
                     r"\bbank(?:ing)?\b|wallet|\.env\b|credential|secret", re.I)
SECRET = re.compile(r"(?:gsk|sk|pk|ghp|gho|xox[abp]|AIza|eyJ)[-_A-Za-z0-9]{8,}|\b[A-Za-z0-9_-]{32,}\b|[\w.+-]+@[\w-]+\.[\w.]+|"
                    r"(?i:(?:password|passcode|token|api[ _-]?key|secret|otp|pin)\s*(?:is|:|=)\s*\S+)")

_NOW = (r"(?:right now|now|here|currently|at the moment|these days|today|around here|"
        r"(?:on|in|with|at) (?:my |the |this )?(?:laptop|computer|pc|machine|desktop|screens?|system)|"
        r"(?:in|on|with) (?:each|every|all|any)?(?: ?(?:one )?of)?(?: ?(?:my|the|these|them|those))*(?: ?(?:current|open|opened|active|available))*(?: ?(?:windows?|apps?|tabs?|programs?|them|one))?)")
_LEAD = r"(?:(?:so|hey|hi|and|now|okay|ok|please|just|can you|could you|tell me|see|check|look and tell me|do you know|i want to know)[ ,]+)*"
EVERYTHING = re.compile(
    rf"{_LEAD}(?:what(?:'s|s| is| are| all is)? (?:all )?(?:going on|happening|up)|what(?:'s|s| is) (?:my |the |this )?(?:laptop|computer|pc) (?:doing|up to)|"
    rf"what (?:am i|i am|i'm|was i) (?:doing|working on|up to))(?: {_NOW})*", re.I)
EACH = re.compile(r"(?=.*\b(?:each|every|all|my|current|open|available|these)\b.*\bwindows\b(?! (?:10|11|update|settings|version)))"
                  r"(?=.*\b(?:happening|going on|doing|tell me|describe|check|look|see|explain|summari[sz]e|what)\b)"
                  r"(?!.*\b(?:close|minimi[sz]e|maximi[sz]e|hide|arrange|move|open the|how do)\b)", re.I)


def clean(text: str) -> str:
    """Without anything that looks like a key, a password or an address."""
    return SECRET.sub("(hidden)", text)


def asks_everything(t: str) -> bool:
    """"what's going on", "what is happening in each of my windows", "what am I doing" - but not "...in the world"."""
    t = t.strip(" .?!,")
    return bool(EVERYTHING.fullmatch(t) or EACH.match(t))


class Aware:
    EVERY = 5.0

    def __init__(self, log=print, laptop=lambda: "", known=lambda title: "") -> None:
        self.log, self.lock = log, threading.Lock()
        self.laptop = laptop                              # one line about the laptop itself: internet, battery, sound
        self.known = known                                # what the thing in a window's title is: "your own code"
        self.windows: list[dict] = []
        self.sessions: list[dict] = []
        self.trail: deque = deque(maxlen=40)          # (app, title, from, until): what was in front
        self.names: list[str] = []                    # every session of the last week, for names that were misheard
        self.looked = self.read = self.named = 0.0

    def run(self) -> None:
        failed = False
        while True:
            try:
                self.refresh()
                failed = False
            except Exception as e:                       # one bad look must not end it
                if not failed:
                    self.log(f"Could not look around: {type(e).__name__}: {e}")
                failed = True
            time.sleep(self.EVERY)

    def refresh(self, now: bool = False) -> None:
        with self.lock:
            t = time.time()
            self.windows = [w for w in windows.open_windows() if not PRIVATE.search(w["title"])]
            front = next((w for w in self.windows if w["active"]), None)
            if front:
                same = self.trail and self.trail[-1][:2] == (front["app"], front["title"]) and t - self.trail[-1][3] < 60
                since = self.trail.pop()[2] if same else t
                self.trail.append((front["app"], front["title"], since, t))
            if now or t - self.read > 10:
                self.read, self.sessions = t, watch.status()
            self.looked = t
        if t - self.named > 300:
            self.named, self.names = t, watch.titles()

    def named_title(self, w: dict) -> str:
        what = self.known(w["title"])
        return clean(w["title"])[:90] + (f" ({clean(what)})" if what else "")

    def facts(self, trail: bool = False, laptop: bool = False) -> str:
        """What is going on, in plain lines for the AI."""
        lines = [f"- {self.laptop()}"] if laptop else []
        for w in self.windows[:12]:
            how = "in front" if w["active"] else "minimised" if windows.user32.IsIconic(w["hwnd"]) else "behind"
            lines.append(f"- window, {how}: {w['app']}: {self.named_title(w)}")
        for s in self.sessions[:8]:
            lines.append(f"- Claude session \"{s['title']}\": {watch.WORDS[s['state']]}, last activity {watch.ago(s['quiet'])}")
        if trail and self.trail:
            lines += [f"- {time.strftime('%H:%M', time.localtime(a))} to {time.strftime('%H:%M', time.localtime(b))} in front: "
                      f"{app}: {clean(title)[:70]}" for app, title, a, b in list(self.trail)[-8:]]
        return "\n".join(lines) or "- nothing is open"
