"""Watches your Claude Code sessions, so Buddy can say when one finishes or is waiting for you.

Reads the session files on this PC (~/.claude/projects) and changes nothing. When you ask what a session is doing, its
last request and last few steps go to Groq to be put into a sentence, with keys, passwords and addresses taken out.
"""

from __future__ import annotations

import difflib
import json
import re
import time
from pathlib import Path

ROOT = Path.home() / ".claude" / "projects"
QUESTIONS = {"AskUserQuestion", "ExitPlanMode"}


def state_of(path: Path) -> tuple[str, str, str]:
    """(title, 'done' | 'asking' | 'working', id of the message that decided it)."""
    with open(path, "rb") as f:
        f.seek(max(0, path.stat().st_size - 600_000))
        lines = f.read().decode("utf-8", "replace").splitlines()
    title, fallback, state, mark = "", "", None, ""
    for line in reversed(lines):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        title = title or d.get("customTitle") or ""
        fallback = fallback or d.get("aiTitle") or ""
        if state is None and d.get("type") in ("assistant", "user") and not d.get("isSidechain"):
            msg = d.get("message") or {}
            content = msg.get("content") if isinstance(msg.get("content"), list) else []
            asks = any(c.get("type") == "tool_use" and c.get("name") in QUESTIONS for c in content)
            if d["type"] == "assistant" and asks:
                state = "asking"
            elif d["type"] == "assistant" and msg.get("stop_reason") == "end_turn":
                state = "done"
            else:
                state = "working"
            mark = str(d.get("uuid", ""))
        if state and title:
            break
    return (title or fallback or "untitled")[:50], state or "working", mark


def recent(hours: float = 3) -> list[Path]:
    since = time.time() - hours * 3600
    found = []
    for p in ROOT.glob("*/*.jsonl"):
        try:
            if p.stat().st_mtime > since:
                found.append(p)
        except OSError:
            continue
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


class Sessions:
    def __init__(self) -> None:
        self.told: dict[Path, str] = {}
        self.seen: dict[Path, float] = {}
        for p in recent():                      # what was already finished at start-up is old news
            try:
                _, state, mark = state_of(p)
                self.seen[p] = p.stat().st_mtime
                if state != "working":
                    self.told[p] = mark
            except OSError:
                continue

    def news(self) -> list[tuple[str, str]]:
        """[(title, 'done' | 'asking')] for sessions that just stopped and have been quiet for a few seconds."""
        out = []
        for p in recent():
            try:
                changed = p.stat().st_mtime
                if self.seen.get(p) == changed or time.time() - changed < 6:
                    continue
                title, state, mark = state_of(p)
            except OSError:
                continue
            self.seen[p] = changed
            if state != "working" and self.told.get(p) != mark:
                self.told[p] = mark
                out.append((title, state))
        return out


_CLAUDE = r"(?:claude|cloud|claud|claw|clod|clawed|klaud)"          # speech recognition mixes these up
_STATE = (r"(?:happening|going on|doing|working|status|running|finished|finish|done|ready|complete|completed|up to|progress|busy|"
          r"waiting|stuck|active|updates?|need(?:s|ed)?|asking|left)")
_NOT = (r"\b(?:news|storage|drive|backup|hosting|weather|sky|google|icloud|aws|azure|computing|price|pricing|version|release|"
        r"youtube|search|watch|play)\b")


def asks_status(t: str) -> bool:
    """"what is happening in Claude right now", "are my sessions done", "is the opinion session finished"..."""
    if re.match(r"(?:open|start|create|go to|switch|tell|message|send|close|type|write|remind|add|when i|new)\b", t) and \
            not re.match(r"tell me\b", t) or re.search(_NOT, t):
        return False
    sessions = re.search(r"\bsessions?\b", t)
    if sessions and (re.search(rf"\b{_STATE}\b", t) or re.match(r"(?:show|list|tell me about|check|how|what|which|any)\b", t)):
        return True
    return bool(re.search(rf"\b{_CLAUDE}\b", t) and re.search(rf"\b{_STATE}\b", t)
                and re.search(r"^(?:what|whats|what's|how|is|are|has|have|any|check|show|tell me|did|which|give me|status)\b|\bstatus\b", t))


def _doing(path: Path) -> str:
    """The last thing a session said or did, in a few words."""
    with open(path, "rb") as f:
        f.seek(max(0, path.stat().st_size - 400_000))
        lines = f.read().decode("utf-8", "replace").splitlines()
    for line in reversed(lines):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") != "assistant" or d.get("isSidechain"):
            continue
        content = (d.get("message") or {}).get("content")
        for c in reversed(content if isinstance(content, list) else []):
            inside = c.get("input") or {}
            if c.get("type") == "tool_use" and c.get("name") in QUESTIONS:
                asked = inside.get("questions") or [{}]
                return str(asked[0].get("question") or "Waiting for you to approve a plan")
            words = c.get("text") if c.get("type") == "text" else inside.get("description") if c.get("type") == "tool_use" else None
            if words and str(words).strip():
                return " ".join(re.sub(r"[*#`_]", "", str(words)).split())
    return ""


WORDS = {"asking": "is waiting for your answer", "working": "is working right now", "done": "is finished",
         "quiet": "has gone quiet without finishing"}


def details(path: Path) -> str:
    """What was asked of a session last, and what it said and did since: for a short spoken summary."""
    with open(path, "rb") as f:
        f.seek(max(0, path.stat().st_size - 3_000_000))
        lines = f.read().decode("utf-8", "replace").splitlines()
    asked, said, steps = [], [], []
    for line in reversed(lines):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("isSidechain"):
            continue
        msg, kind = d.get("message") or {}, d.get("type")
        content = msg.get("content")
        if kind == "last-prompt" and not asked:
            asked.append(str(d.get("lastPrompt") or ""))
        elif kind == "assistant" and isinstance(content, list):
            for c in reversed(content):
                if c.get("type") == "text" and len(said) < 2 and str(c.get("text")).strip():
                    said.append(str(c["text"]))
                elif c.get("type") == "tool_use" and len(steps) < 5 and (c.get("input") or {}).get("description"):
                    steps.append(str(c["input"]["description"]))
        if asked and len(said) == 2 and len(steps) == 5:
            break
    tidy = lambda x, n: " ".join(re.sub(r"[*#`_|]", "", x).split())[:n]
    return (f"the user last asked it: {tidy(asked[0], 400) if asked else '(unknown)'}\n"
            f"its latest messages: {' / '.join(tidy(x, 700) for x in reversed(said)) or '(none yet)'}\n"
            f"its latest steps: {'; '.join(tidy(x, 90) for x in reversed(steps)) or '(none)'}")


def status() -> list[dict]:
    """Every session used in the last 3 hours, the ones that need you first."""
    found = []
    for p in recent():
        try:
            title, state, _ = state_of(p)
            quiet = time.time() - p.stat().st_mtime
            if state == "working" and quiet > 900:
                state = "quiet"                             # no sign of life for 15 minutes: stopped, or a very long step
            found.append({"title": title, "state": state, "quiet": quiet, "doing": _doing(p), "path": p})
        except OSError:
            continue
    return sorted(found, key=lambda x: (["asking", "working", "quiet", "done"].index(x["state"]), x["quiet"]))


def ago(seconds: float) -> str:
    return "just now" if seconds < 60 else f"{round(seconds / 60)} min ago" if seconds < 5400 else f"{round(seconds / 3600)} hours ago"


_COMMON = {"laptop", "project", "claude", "session", "review", "video", "videos", "random", "working", "computer", "build",
           "create", "update", "check", "complete", "website", "windows", "buddy", "about", "story"}


def _squash(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def named(t: str, sessions: list[dict]) -> list[dict]:
    """The one session you asked about by name, if you did: all of its name, or a part only it has ("cleanup")."""
    said = _squash(t)
    whole = [x for x in sessions if len(_squash(x["title"])) > 3 and _squash(x["title"]) in said]
    if whole:
        return whole
    spoken = t.lower().split()
    runs = {_squash("".join(spoken[i:i + n])) for i in range(len(spoken)) for n in (1, 2, 3)}
    found = []
    for x in sessions:
        words = x["title"].lower().split()
        parts = {_squash("".join(words[i:j])) for i in range(len(words)) for j in range(i + 1, len(words) + 1)}
        parts = {p for p in parts if len(p) > 5 and p not in _COMMON}
        if any(difflib.SequenceMatcher(None, p, r).ratio() > 0.87 for p in parts for r in runs if abs(len(p) - len(r)) < 3):
            found.append(x)
    return found if len({x["title"] for x in found}) == 1 else []


def titles(days: float = 7) -> list[str]:
    """Names of your recent sessions, newest first."""
    found = []
    for p in recent(days * 24)[:30]:
        try:
            found.append(state_of(p)[0])
        except OSError:
            continue
    return [x for x in dict.fromkeys(found) if x != "untitled"]


def closest(name: str, known: list[str], active=()) -> str | None:
    """The session you meant when its name was misheard ("opening" -> "opinion"). None when two could be meant, or none.
    One you are using now counts for a little more, a single word out of a long name for less."""
    want = _squash(re.sub(r"\b(?:the|my|claude|cloud|session|chat|one)\b", " ", name.lower()))
    if len(want) < 3:
        return None
    exact = [x for x in known if _squash(x) == want] or [x for x in known if want in _squash(x)]
    if len(exact) == 1 or exact and _squash(exact[0]) == want:
        return exact[0]
    soft = lambda s: re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouy]+", "a", s.replace("ph", "f").replace("c", "k").replace("q", "k").replace("z", "s")
                            .replace("sh", "s").replace("ng", "n").replace("g", "n").replace("tion", "n").replace("nion", "nn")))   # roughly how it sounds
    def like(x: str) -> float:
        score = lambda p: max(difflib.SequenceMatcher(None, want, p).ratio(), 0.95 * difflib.SequenceMatcher(None, soft(want), soft(p)).ratio())
        parts = [_squash(w) for w in x.split()] if " " in x.strip() else []
        return max([score(_squash(x))] + [0.85 * score(p) for p in parts if len(p) > 4 and p not in _COMMON]) + 0.06 * (x in active)
    ranked = sorted(((like(x), x) for x in known), reverse=True)
    if ranked and ranked[0][0] >= 0.7 and (len(ranked) == 1 or ranked[0][0] - ranked[1][0] >= 0.08):
        return ranked[0][1]
    return None


def asks_about(t: str, sessions: list[dict]) -> bool:
    """"what is the photo sorter working on": the name of a session is enough, without the words Claude or session."""
    if re.match(r"(?:open|start|create|go to|switch|message|send|close|type|write|remind|add|when i|new|search|find|play)\b", t) \
            or re.match(r"(?:tell|ask)\b(?! me\b)", t):
        return False
    for x in named(t, sessions):
        name = r"[\W_]*".join(map(re.escape, re.findall(r"[a-z0-9]+", x["title"].lower())))
        if " " in x["title"].strip() and re.search(rf"\b{_STATE}\b|\babout\b|\bhow(?:'s| is)\b", t):
            return True
        # one ordinary word ("opinion"): the question has to be about it, not merely contain it
        if re.search(rf"\b{name}\b(?: (?:session|chat|one|thing))?(?: (?:is|still|now|been|currently))* {_STATE}\b", t) \
                or re.search(rf"^(?:is|has|how(?:'s| is)) (?:the |my |your )?{name}\b(?: (?:session|chat|one))? ?(?:{_STATE}|going|getting|coming)\b", t):
            return True
    return False


def summary(t: str = "", sessions: list[dict] | None = None) -> str:
    sessions = status() if sessions is None else sessions
    if not sessions:
        return "No Claude sessions have been active in the last few hours."
    words, one = WORDS, named(t, sessions)
    if one:
        x = one[0]
        return f"{x['title']} {words[x['state']]}. Last activity {ago(x['quiet'])}."
    parts = []
    for state, single, many in (("asking", "is waiting for your answer", "are waiting for your answer"),
                                ("working", "is working right now", "are working right now"),
                                ("quiet", "has gone quiet without finishing", "have gone quiet without finishing"),
                                ("done", "is finished", "are finished")):
        names = list(dict.fromkeys(x["title"] for x in sessions if x["state"] == state))
        if names:
            shown = names[:4]
            listed = shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]
            extra = f", plus {len(names) - 4} more," if len(names) > 4 else ""
            parts.append(f"{listed}{extra} {single if len(names) == 1 else many}.")
    if not any(x["state"] == "working" for x in sessions):
        parts.insert(0, "No session is working right now.")
    return " ".join(parts)
