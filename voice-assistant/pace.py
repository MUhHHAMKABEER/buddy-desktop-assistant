"""When have you finished speaking? Some people rush, some think between words, and the same person does both.

The wait after your last word follows how you speak right now: longer when you are slow or pause between words, longer when
the sentence can't be over yet ("open the...", "set a timer"), short when it is plainly complete.
"""

from __future__ import annotations

import re

import commands

LAG = 0.35                  # the word recogniser shows a word about this long after it was said
LONGEST = 2.8

# nobody ends a request with these, so a pause after them is only a pause
_LAST = (r"the|a|an|to|and|or|but|of|for|from|with|my|your|his|her|their|our|that|which|because|if|when|then|also|into|called|named|saying|about|is|are|was|he|she|they|we|i|"
         r"uh|um|like|so|what|what's|whats|who|who's|how|why|where|where's|can|could|please|in|on|at|as|than|between|by|under|"
         r"open|close|play|search|find|show|create|make|write|type|add|move|bring|put|set|turn|switch|tell|send|ask|message|call|remind|check|start|go|take|give|read|change|look|"
         r"me|it's|there's|these|those|this is|i want|i need|you to|first|second|next|new|another|every|some|aur|ke|ka|ki|ko|mein|se|pe|par|mera|meri")
UNFINISHED = re.compile(rf"(?:^|\s)(?:{_LAST})$")
WHOLE = re.compile(r"^(?:(?:hey|ok|okay|please|buddy|now|just)\s+)*(?:go|look|check|read|start|call|play|turn it (?:on|off)|(?:go|play|do|show me|read|check|open|close|move|start|send|tell me) (?:it|this|that|next|again|back)|"
                   r"play next|what's next|who's this|what is this|what's this|come here|go on|next|move on|switch it on|what|why|how)$")
NEEDS_MORE = re.compile(r"(?:^|\s)(?:(?:set|start|put)(?: a| the| an| my)? (?:timer?|alarm|reminder)|remind me(?: to)?|(?:send|write)(?: a| an)?(?: whatsapp)? (?:message|email)|create(?: a| the)?(?: new)? (?:folder|file)|"
                        r"search (?:for|on|google|youtube)|add (?:it )?to|(?:timer|minutes?|hours?) (?:for|and)|(?:for|in|after|to) (?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty|fifty|sixty|ninety))$")


class Pace:
    """Follows one request while it is being said."""

    def __init__(self, base: float = 0.8) -> None:
        self.base, self.words = base, ""
        self.first = self.last = 0.0
        self.gap = 0.0                                          # the longest pause between two words so far

    def heard(self, words: str, now: float) -> None:
        """All the words so far, each time they change."""
        if words == self.words:
            return
        if self.words and len(words.split()) > len(self.words.split()):
            self.gap = max(self.gap, now - self.last - LAG)
        if not self.words:
            self.first = now
        self.words, self.last = words, now

    def slow(self) -> bool:
        return self.patience() > self.base + 0.3

    def patience(self) -> float:
        """Seconds of silence after which the request is over."""
        t = re.sub(r"\s+", " ", self.words.strip().lower())
        count = len(t.split())
        if not count:
            return self.base
        wait = self.base
        if count >= 3:
            rate = (count - 1) / max(0.3, self.last - self.first)      # words a second
            wait = max(wait, 1.8 if rate < 1.3 else 1.4 if rate < 1.9 else 1.1 if rate < 2.4 else self.base)
        if self.gap > 0.4:
            wait = max(wait, self.gap * 1.35 + 0.35)
        if WHOLE.match(t):
            return min(LONGEST, max(wait, self.base))
        if NEEDS_MORE.search(t):
            return max(2.0, min(LONGEST, wait + 0.4))
        if UNFINISHED.search(t):
            return max(2.4, min(LONGEST, wait + 0.6))
        if count <= 2 and commands.parse(t, {}).kind == "unknown" and not re.fullmatch(r"(?:yes|yeah|yep|no|nope|okay|ok|sure|stop|cancel|thanks|thank you|bye|never mind|come back|go ahead|do it)(?: \w+)?", t):
            wait = max(wait, 1.3)                                       # a word or two that mean nothing yet
        return min(LONGEST, wait)
