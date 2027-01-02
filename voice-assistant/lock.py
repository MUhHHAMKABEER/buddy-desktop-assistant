"""Locking the laptop: "lock my screen", "lock it", "lock it in five minutes", "don't lock it"."""

from __future__ import annotations

import re
import threading

import reminders

_Q = r"(?:please |hey |okay |so |now |can you |could you |will you |would you |i want you to |go ahead and |just )*"
_WHAT = r"(?:(?:the|my|this) )?(?:computer|pc|laptop|screen|system|windows|device|machine|desktop|display|everything|it|this|up|screens)"
NOW = re.compile(_Q + rf"(?:lock(?: {_WHAT})?(?: up| down)?|screen lock|lock screen|(?:turn|put) on the lock screen|(?:log|look|block|locks|locked) my (?:screen|laptop|computer))(?: for me| now| right| right away| immediately| please| buddy| quickly)*")
LATER = re.compile(_Q + rf"lock(?: {_WHAT})?(?: up)? (?:in|after) (?P<when>.+?)(?: please)?")
NOT = re.compile(_Q + rf"(?:(?:do not|don't|dont|never mind|stop|cancel)(?: the)? lock(?:ing)?(?: {_WHAT})?|(?:do not|don't|dont) lock)(?: now| please| yet)*")


def parse(t: str) -> tuple | None:
    """("now", 0), ("in", seconds) or ("not", 0). "How do I lock my screen" and "lock the door" are neither."""
    if NOT.fullmatch(t):
        return "not", 0
    if NOW.fullmatch(t):
        return "now", 0
    if (m := LATER.fullmatch(t)) and (d := re.fullmatch(r"(\d+|[a-z]+(?: five)?) ?(seconds?|minutes?|mins?|hours?)", m["when"])):
        n = float(d[1]) if d[1].isdigit() else reminders.WORDS.get(d[1])
        if n:
            return "in", n * {"s": 1, "m": 60, "h": 3600}[d[2][0]]
    return None


class Lock:
    """Part of Buddy (see extras.py)."""
    lock_timer: threading.Timer | None = None

    def lock_request(self, t: str) -> bool:
        """Only what has to wait, or not to happen; "now" goes the ordinary way (commands.py)."""
        got = None if getattr(self, "pending", None) else parse(t)
        if not got or got[0] == "now":
            return False
        waiting, self.lock_timer = self.lock_timer, None
        if waiting:
            waiting.cancel()
        if got[0] == "not":
            self.reply("Okay, I won't lock it.", follow_up=True)
            return True
        import commands
        self.lock_timer = threading.Timer(got[1], lambda: commands.run(commands.Action("lock", say="")))
        self.lock_timer.daemon = True
        self.lock_timer.start()
        self.reply(f"I'll lock it in {reminders.spoken(got[1])}.", follow_up=True)
        return True
