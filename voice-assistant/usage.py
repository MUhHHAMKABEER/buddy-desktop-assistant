"""How much of your Claude plan is left, asked from the official `claude` command (`claude -p "/usage"`, which costs nothing).

The command uses its own sign-in. Buddy never reads or handles that sign-in; if it has run out he says so.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

HOME = Path.home() / ".buddy"
SIGNED_IN = Path.home() / ".claude" / ".credentials.json"       # only its date is looked at: it changes when you sign in
LIMITS = ((r"current session", "5 hours"), (r"current week \(all models\)", "week"))


def program() -> str | None:
    found = shutil.which("claude")
    for p in ([Path(found).parent / "node_modules/@anthropic-ai/claude-code/bin/claude.exe"] if found else []) + \
            [Path.home() / ".local/bin/claude.exe"]:
        if p.exists():
            return str(p)
    return found


def read(text: str) -> list[dict]:
    """[{"name": "5 hours", "left": 60, "resets": "1pm"}] from what /usage prints."""
    out, flat = [], re.sub(r"[ \t]+", " ", text)
    for title, name in LIMITS:
        m = re.search(title + r"(?:(?!current (?:session|week)).){0,120}?(\d+(?:\.\d+)?) ?% used(?:\W{0,6}resets ([^\n(]+))?", flat, re.I | re.S)
        if m:
            out.append({"name": name, "left": max(0, min(100, 100 - round(float(m.group(1))))), "resets": (m.group(2) or "").strip()})
    return out


class Usage:
    EVERY = 300

    def __init__(self, log=print) -> None:
        self.log, self.limits, self.state, self.at = log, [], "asking", 0.0     # state: ok, asking, signin, missing, unknown
        self.now = threading.Event()

    def tightest(self) -> dict | None:
        return min(self.limits, key=lambda x: x["left"]) if self.limits else None

    def run(self) -> None:
        time.sleep(8)
        while True:
            before = self.state
            self.ask()
            if self.state != before:
                self.log(f"Claude usage: {self.state}")
            until, signed = time.time() + self.EVERY, self._signed()
            while time.time() < until and not self.now.wait(5):
                if self.state == "signin" and self._signed() != signed:
                    break
            self.now.clear()

    def _signed(self) -> float:
        try:
            return SIGNED_IN.stat().st_mtime
        except OSError:
            return 0.0

    def ask(self) -> None:
        exe = program()
        if not exe:
            self.limits, self.state = [], "missing"
            return
        HOME.mkdir(exist_ok=True)
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("CLAUDE", "ANTHROPIC"))}
        try:
            out = subprocess.run([exe, "-p", "/usage", "--output-format", "json", "--strict-mcp-config", "--no-session-persistence"],
                                 stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90,
                                 cwd=HOME, env=env, creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS).stdout
            said = str(json.loads(out[out.index("{"):]).get("result") or "")
        except (OSError, ValueError, subprocess.SubprocessError):
            said = ""
        limits = read(said)
        if limits:
            self.limits, self.state, self.at = limits, "ok", time.time()
        elif re.search(r"authenticat|log ?in|logged|signed? (?:in|out)|oauth|expired|total cost", said, re.I):
            self.limits, self.state = [], "signin"
        elif time.time() - self.at > 1800 and self.state != "signin":                       # one failed look is no reason to forget a fresh number
            self.limits, self.state = [], "unknown"

    def sign_in(self) -> None:
        """Opens the official sign-in in a window of its own. You sign in there yourself."""
        exe = program()
        if exe:
            subprocess.Popen([exe, "auth", "login"], creationflags=subprocess.CREATE_NEW_CONSOLE, cwd=Path.home())

    def spoken(self) -> str:
        if self.state == "signin":
            return "I can't see it yet, because the Claude command on this laptop is signed out. Click Sign in on the right side of the screen once."
        if self.state == "missing":
            return "The Claude command isn't installed on this laptop, so I can't see your usage."
        if not self.limits:
            return "I don't know it right now. Ask me again in a minute."
        say = {"5 hours": "of your five hour limit", "week": "of this week"}
        return "You have " + ", and ".join(f"{x['left']} percent {say[x['name']]} left" + (f", starting again {x['resets']}" if x["resets"] else "")
                                           for x in self.limits) + "."
