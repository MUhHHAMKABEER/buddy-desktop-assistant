"""Watches your Claude Code sessions, so Buddy can say when one finishes or is waiting for you.

Reads the session files on this PC (~/.claude/projects). Only the title and the state are used; nothing is sent
anywhere and nothing is changed.
"""

from __future__ import annotations

import json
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


def summary() -> str:
    groups: dict[str, list[str]] = {"asking": [], "done": [], "working": []}
    for p in recent()[:6]:
        try:
            title, state, _ = state_of(p)
        except OSError:
            continue
        if state == "working" and time.time() - p.stat().st_mtime > 600:
            continue                            # stopped long ago without finishing
        groups[state].append(title)
    parts = []
    if groups["asking"]:
        parts.append("Waiting for your answer: " + ", ".join(groups["asking"]) + ".")
    if groups["working"]:
        parts.append("Still working: " + ", ".join(groups["working"]) + ".")
    if groups["done"]:
        parts.append("Finished: " + ", ".join(groups["done"][:3]) + ".")
    return " ".join(parts) or "No Claude sessions have been active in the last few hours."
