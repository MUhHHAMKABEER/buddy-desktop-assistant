"""WhatsApp, without reading anything out: every 30 minutes he says how many messages came in and from whom. Nothing new: silent.

Counted from the notifications Windows shows, on this laptop only. What a message says is thrown away at once: never spoken,
shown, logged, kept or sent anywhere. Nothing is marked as read.
"""

from __future__ import annotations

import base64
import json
import re
import subprocess
import threading
import time
from pathlib import Path

import urdu as urdu_words
from proactive import busy_screen, idle_seconds

HERE = Path(__file__).resolve().parent
EVERY = 30                                                  # minutes between two reports
_MSG = r"(?:(?:whats ?app|whatsapp's|chat|incoming|new|my|the) )*(?:messages?|msgs?|notifications?|whats ?app|chats?)"
_MY = r"(?:(?:all|my|the|any|every|these|me) )*"
_ASK = r"(?:(?:please|can you|could you|i want you to|you should|from now on|always|buddy|just|only) )*"
OFF = re.compile(rf"^{_ASK}(?:stop|don'?t|do not|never|no more|quit) (?:read(?:ing)?|speak(?:ing)?|say(?:ing)?|repeat(?:ing)?|describ(?:e|ing)|announc(?:e|ing)|count(?:ing)?|check(?:ing)?|report(?:ing)?|tell(?:ing)? me(?: about)?|notify(?:ing)?(?: me)?(?: (?:about|of))?) (?:out )?{_MY}{_MSG}\b"
                 rf"|^{_ASK}(?:turn|switch) off (?:the )?(?:reading (?:of )?)?{_MY}{_MSG}(?: (?:reading|announcements?|reports?|updates?|news))?$")
_TIME = r"(?:(?:every|each|once (?:an?|every|in an?)|per|after(?: every)?) )(?:(?P<n>\d+|ten|fifteen|twenty|thirty|forty five|sixty|ninety|two|three|half an|an|a|one) )?(?P<u>minutes?|mins?|hours?|half hour)"
HOW_OFTEN = re.compile(rf"^{_ASK}(?:tell|notify|update|inform|remind|check|count|report|give)\b.*\b(?:messages?|msgs?|notifications?|whats ?app)\b.*?\b{_TIME}(?: please| instead)?$"
                       rf"|^{_ASK}every (?P<n2>\d+|ten|fifteen|twenty|thirty|sixty|two|three)? ?(?P<u2>minutes?|hours?|half hour)[ ,]+(?:tell|check|update|notify|report)\b.*\b(?:messages?|notifications?|whats ?app)\b")
ON = re.compile(rf"^{_ASK}(?:start |keep )?(?:read(?:ing)?|speak(?:ing)?|say|announce|repeat) (?:out )?{_MY}{_MSG}(?: to me)? (?:out loud|aloud|out|again|when(?:ever)? .+|as they (?:come|arrive).*|from now on)$"
                rf"|^{_ASK}(?:tell|notify|alert|inform) me (?:when(?:ever)?|if|about|of) .*\b(?:get|gets|receive|comes?|arrives?|appears?|new|incoming|every)\b.*\b{_MSG}\b"
                rf"|^{_ASK}(?:tell|notify|alert|inform) me (?:when(?:ever)?|if) .*\b{_MSG} (?:comes?|arrives?|appears?|pops? up|is received)\b"
                rf"|^{_ASK}(?:tell|notify|update|inform) me about {_MY}{_MSG}(?: again)?$"
                rf"|^{_ASK}(?:start|turn on|switch on) (?:the )?(?:(?:reading|counting|reporting|telling me about) )?(?:of )?{_MY}{_MSG}(?: (?:reading|announcements?|reports?|updates?|news))?$")
NUMBERS = {"ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty five": 45, "sixty": 60, "ninety": 90, "one": 1, "two": 2, "three": 3, "an": 1, "a": 1, "half an": 0.5}


def name_of(chat: str) -> str:
    """A chat's name as a voice can say it."""
    text = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufe0f]", "", chat)
    text = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2190-\u21FF\u2B00-\u2BFF\u20E3]", " ", text)
    text = re.sub(r"\s*[(\[]\d+ (?:new )?(?:messages?|unread)[)\]]\s*$", "", text, flags=re.I)
    text = re.sub(r"^[~\s*_]+|[\s*_~]+$", "", re.sub(r"\s+", " ", text))
    if re.fullmatch(r"\+?[\d\s()-]{6,}", text):
        return "a number you haven't saved"
    if urdu_words.kind(text) == "script":
        return "a chat with an Urdu name"
    return text[:40].strip() if re.search(r"\w", text) else "a chat without a name"


def take(texts: list[str]) -> tuple[str, str] | None:
    """(who, message) from the lines of a notification."""
    lines = [t for t in texts if t and t.strip() and not re.fullmatch(r"(?:web\.)?whatsapp(?:\.com)?", t.strip(), re.I)]
    if len(lines) < 2:
        return None
    return lines[0].strip(), "\n".join(lines[1:]).strip()


def _and(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def sentence(counts: dict[str, int]) -> str:
    """"You got 5 WhatsApp messages: 3 from Ali, 1 from Sara and 1 from Uni Group." Never a word of what they say."""
    total = sum(counts.values())
    most = sorted(counts.items(), key=lambda x: -x[1])
    if len(most) == 1:
        return f"You got {total} WhatsApp message{'s' if total != 1 else ''} from {most[0][0]}."
    shown = most if len(most) <= 4 else most[:3]
    parts = [f"{n} from {who}" for who, n in shown]
    if len(most) > len(shown):
        parts.append(f"{total - sum(n for _, n in shown)} from {len(most) - len(shown)} other chats")
    return f"You got {total} WhatsApp messages: {_and(parts)}."


def spoken(minutes: int) -> str:
    return "hour" if minutes == 60 else f"{minutes // 60} hours" if minutes % 60 == 0 else f"{minutes} minutes"


class Messages:
    def __init__(self, buddy, cfg: dict, locked, log) -> None:
        self.b, self.cfg, self.locked, self.log = buddy, cfg, locked, log
        self.counts: dict[str, int] = {}                        # chat -> how many since the last report
        self.lock = threading.Lock()
        self.told = time.time()                                 # the last report, or when he started

    def start(self) -> None:
        if self.cfg.get("count_messages", True):
            threading.Thread(target=self.listen, daemon=True).start()
            threading.Thread(target=self.deliver, daemon=True).start()

    def on(self) -> bool:
        return bool(self.b.mem.get("count_messages", True))

    def every(self) -> int:
        return int(self.b.mem.get("message_minutes") or self.cfg.get("message_minutes", EVERY))

    def listen(self) -> None:
        from tts import _end_with_us
        tries = 0
        while tries < 5:
            begun = time.time()
            try:
                p = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "notify.ps1"),
                                      "-Apps", str(self.cfg.get("count_messages_from", "whatsapp"))],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
                self.job = _end_with_us(p)
                for line in p.stdout:
                    line = line.decode("ascii", "replace").strip()
                    if line.startswith("READY"):
                        self.log(f"Message counting: {line[6:]}")
                        if "Allowed" not in line:               # switched off in Windows' privacy settings
                            p.kill()
                            return
                        continue
                    self.arrived(json.loads(base64.b64decode(line))["texts"])
            except (OSError, ValueError, KeyError) as e:
                self.log(f"Message counting stopped: {type(e).__name__}")
            tries = 1 if time.time() - begun > 600 else tries + 1
            time.sleep(5 * tries)
        self.log("Message counting gave up")

    def arrived(self, texts) -> None:
        got = take(texts if isinstance(texts, list) else [texts])
        if not got or not self.on() or re.search(r"(?:^|\s)reacted\b.{0,12}\bto\b", got[1], re.I):      # a thumbs-up is not a message
            return
        who = name_of(got[0])
        with self.lock:
            self.counts[who] = self.counts.get(who, 0) + 1

    def deliver(self) -> None:
        while True:
            time.sleep(2)
            try:
                self.step(time.time())
            except Exception as e:
                self.log(f"Messages could not be counted out: {type(e).__name__}")

    def step(self, now: float) -> None:
        b = self.b
        if now < self.told:                                     # Windows set its clock back
            self.told = now
        if now - self.told < self.every() * 60:
            return
        if not self.counts:                                     # nothing came in: not a word, and the next half hour begins
            self.told = now
            return
        if not self.on() or b.hushed or b.mem.get("quiet"):     # you asked for silence: WhatsApp still has them
            self.counts, self.told = {}, now
            return
        if b.state not in ("idle", "sleep") or b.cap is not None or b.voice.busy() or b.focus and b.focus["kind"] == "focus":
            return
        quiet_for = min(idle_seconds(), now - (b.talked or (0,))[0])                # mouse, keyboard, or talking to him
        if self.locked() or quiet_for > 600:                    # nobody there: he waits until you are back
            return
        with self.lock:
            counts, self.counts, self.told = self.counts, {}, now
        text = sentence(counts)
        b.announce(text, "surprised", private=True, silent=busy_screen())
        b.last_said = (text, True)                              # "repeat that"


def asked(t: str) -> bool | int | None:
    """"Stop telling me about my messages" -> False, "tell me about my messages" -> True, "... every hour" -> 60, anything else -> None."""
    if OFF.search(t):
        return False
    often = HOW_OFTEN.search(t)
    if often:
        n, unit = often["n"] or often["n2"], often["u"] or often["u2"]
        n = 1.0 if n is None else float(NUMBERS.get(n) or n)
        minutes = 30 if unit.startswith("half") else n * (60 if unit.startswith("hour") else 1)
        return max(5, min(720, int(minutes)))
    return True if ON.search(t) else None
