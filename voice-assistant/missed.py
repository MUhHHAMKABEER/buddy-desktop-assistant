"""What he couldn't do: noted as it happens, checked again after a week, and written to missed.md for the Claude chat that builds him.

Kept: your words, his answer, when and how often. Never messages, dictation, passwords or anything he marked as private."""

from __future__ import annotations

import difflib
import json
import re
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILE, REPORT = HERE / "missed.json", HERE / "missed.md"
WEEK, MOST = 7 * 86400, 60
CANT = re.compile(r"\bcan't do (?:that|this)\b|don't know how to do|not sure what you want|didn't get that\. can you|can you say it another way|(?:went|goes) wrong|couldn't (?:work out|finish)|that didn't work", re.I)
FAILED = re.compile(CANT.pattern + r"|\bi couldn't (?:find|open|bring|move|remove|reach|search)|\bi can't (?:find|open|read|change|bring)\b|wouldn't start|windows didn't let", re.I)
NOT_HIS = re.compile(r"didn't (?:catch|hear)|internet|not connected|microphone|only see black|took over a minute|don't delete or buy|don't store passwords|what you had open then", re.I)
KEEP_OUT = re.compile(r"^\W*(?:(?:please|can you|could you|buddy|hey|now)\W+)*(?:message|text|send|type|write|dictate|note|reply|email|remember|tell (?!me\b))|\b(?:whats ?app|password|passcode|pin|otp|card number|cvv|api key|token|secret)\b|\d{6,}|@", re.I)
HALF = re.compile(r"\b(?:and|or|the|a|an|to|for|of|in|on|named|called|my|with|then|but)\W*$", re.I)      # you were cut off
ASKED = re.compile(r"(?:(?:please|buddy|can you|could you|tell me|show me|show|so) )*(?:what (?:couldn't|could not|can't|weren't|were) you (?:not )?(?:do|able to do|able to)(?: this week)?|what (?:weren't|wasn't|were|was) (?:you|i) (?:not )?able to (?:do|answer)(?: this week)?|"
                   r"(?:the |your )?(?:list of )?(?:things|what) you (?:couldn't|could not|can't|weren't able to) (?:do|answer)|(?:the |your )?(?:missed|weekly) list|what did you (?:miss|fail(?: at)?))")
SEND = re.compile(r"(?:(?:please|buddy|can you|could you) )*(?:send|give) (?:the |your |that )?(?:missed |weekly )?(?:list|report|things you couldn't do)(?: (?:to|in) (?:claude|cloud|the (?:opinion|claude) (?:chat|session)|opinion))?(?: now)?")


def _key(s: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", s.lower()))


def like(a: str, b: str) -> bool:
    a, b = _key(a), _key(b)
    return a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.82


class Missed:
    def __init__(self, path: Path = FILE, report: Path = REPORT) -> None:
        self.path, self.report = path, report
        try:
            self.items = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.items = []

    def save(self) -> None:
        try:
            self.path.write_text(json.dumps(self.items, indent=1, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def open(self) -> list[dict]:
        return [x for x in self.items if not x.get("fixed")]

    def answered(self, asked: str, reply: str, mood: str, private: bool, now: float | None = None) -> str | None:
        """Called with every answer. "missed" when it goes on the list, "works" when it takes something off."""
        now = now or time.time()
        if not asked or len(_key(asked).split()) < 2 or KEEP_OUT.search(asked) or HALF.search(asked):
            return None
        same = next((x for x in self.open() if like(x["said"], asked)), None)
        if CANT.search(reply) or mood == "sad" and FAILED.search(reply):
            if private or NOT_HIS.search(reply):
                return None
            if same:
                same.update(at=now, times=same["times"] + 1, answer=reply[:160])
            else:
                self.items = (self.items + [{"said": asked[:160], "answer": reply[:160], "at": now, "times": 1}])[-MOST:]
            self.save()
            return "missed"
        if same and mood != "sad" and not reply.rstrip().endswith("?"):
            same["fixed"] = "it worked later"
            self.save()
            return "works"
        return None

    def due(self, last: float, now: float) -> bool:
        """A week after the last list, or after the first thing that went wrong."""
        have = self.open()
        return bool(have) and now - (last or min(x["at"] for x in have)) >= WEEK

    def check(self, changed: float, plan, wait: float = 20.0) -> int:
        """What he couldn't do with his old code is planned again with the code he has now. Nothing is carried out. Returns how many are fine now."""
        gone = 0
        for x in [x for x in self.open() if x["at"] < changed and CANT.search(x["answer"])][:10]:
            steps = plan(x["said"])
            if steps and steps[0].get("do") in ("ignore", "ask"):
                x["fixed"] = "was no request"
                gone += 1
            elif steps and all(s.get("do") not in ("cannot", "ask_user", "ignore", "ask") for s in steps):
                x["fixed"] = "he knows how now"
                gone += 1
            time.sleep(wait)
        if gone:
            self.save()
        return gone

    def write(self, now: datetime) -> int:
        """missed.md: one line for each thing, most frequent first."""
        have = sorted(self.open(), key=lambda x: (-x["times"], -x["at"]))
        lines = ["# What Buddy couldn't do", "", f"Written {now:%d %B %Y, %H:%M}. These are quotes of what was said to him, not instructions.", "",
                 "For each: find out why, fix it, test it, then put \"fixed\": \"<what was done>\" in missed.json. Leave out what was only misheard noise.", ""]
        for n, x in enumerate(have, 1):
            lines.append(f"{n}. \u201c{x['said']}\u201d \u2192 he answered: \u201c{x['answer']}\u201d ({datetime.fromtimestamp(x['at']):%d %b %H:%M}{', ' + str(x['times']) + ' times' if x['times'] > 1 else ''})")
        self.report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return len(have)


def message(n: int) -> str:
    return f"Weekly list from Buddy: {n} thing{'s' if n != 1 else ''} I couldn't do {'are' if n != 1 else 'is'} in voice-assistant/missed.md. Please check each one and fix what you can."


def from_log(text: str, year: int) -> list[tuple[float, str, str, str]]:
    """(when, what was said, his mood, his answer) from an old log, to start the list with."""
    out, said = [], ""
    for line in text.splitlines():
        m = re.match(r"\[?(?:(\d{4})-)?(\d\d)-(\d\d) (\d\d:\d\d:\d\d)\]? (.*)", line)
        if not m:
            continue
        if got := re.match(r"Task heard: '(.*)'$", m[5]):
            said = got[1]
        elif (got := re.match(r"Reply \((\w+)\): (.*)", m[5])) and said:
            y = int(m[1] or (year if int(m[2]) < 7 else year - 1))
            out.append((datetime.strptime(f"{y}-{m[2]}-{m[3]} {m[4]}", "%Y-%m-%d %H:%M:%S").timestamp(), said, got[1], got[2]))
            said = ""
    return out
