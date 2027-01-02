"""Show him once: you do a job while he watches, and next time you only say its name.

Kept is WHAT you used (the name of a button, in which program), never where on the screen, so it still works when a window has moved.
He watches only between "watch me" and "done" (a red dot with the number of steps). What you type goes into jobs.json on this laptop
and nowhere else; never a password: before the first letter counts, Windows is asked whether the box is a password box, and when
that can't be known, nothing is kept. On the way back he never presses on a guess: what he can't find, and everything that sends,
deletes or pays, he points at and leaves to you, then he goes on.
"""

from __future__ import annotations

import base64
import ctypes
import difflib
import json
import os
import queue
import re
import threading
import time
import webbrowser
from ctypes import wintypes as wt
from datetime import datetime
from pathlib import Path

import agent
import windows

HERE = Path(__file__).resolve().parent
JOBS = HERE / "jobs.json"                                     # yours: never in the public copy
MOST, PATIENCE, YOURS = 80, 10.0, 90.0                        # steps / seconds until something has to be there / for what you do yourself
SHELL = {"searchhost", "startmenuexperiencehost", "shellexperiencehost", "textinputhost", "lockapp"}
BARS = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "TopLevelWindowForOverflowXamlIsland", "XamlExplorerHostIslandWindow", "TaskListThumbnailWnd", "MultitaskingViewFrame"}
DESK = {"Progman", "WorkerW"}
BROWSERS = {"chrome", "msedge", "firefox", "brave", "opera"}
SECRET = re.compile(r"[?&#][^=]*(?:token|key|auth|sess|sid|code|pass|secret|sig)[^=]*=", re.I)
DATES = ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%y", "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%B %Y", "%B")
user32 = ctypes.WinDLL("user32")
user32.WindowFromPoint.argtypes, user32.WindowFromPoint.restype = [wt.POINT], wt.HWND
user32.GetAncestor.argtypes, user32.GetAncestor.restype = [wt.HWND, wt.UINT], wt.HWND
user32.GetForegroundWindow.restype = wt.HWND
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]


# ------------------------------------------------------------------ what you say
_NAME = r"(?:\s*[:,]?\s*(?P<a>.+?))?"
TEACH = re.compile(r"(?:(?:can|could) you |i want you to |please )?(?:watch (?:me|how i)(?: (?:do|doing|make|making))?(?: (?:it|this))?"
                   r"|(?:let me|i(?:'ll| will| want to| wanna)|can i) (?:show|teach) you (?:how (?:to|i) (?:do )?|once\b|(?:a|this|my) (?:new )?(?:job|task)\b)"
                   r"|(?:learn|record|remember) (?:(?:a|this|my) (?:new )?(?:job|task)|what i(?:'m| am)? do(?:ing)?)(?: (?:called|named))?)" + _NAME + r"(?: please| now)?", re.I)
DONE = re.compile(r"(?:(?:ok|okay|buddy|yes|and|so|now|alright) )*(?:(?:i(?:'m| am) |we(?:'re| are) |all )?(?:done|finished|ready)|that(?:'s| is| was) (?:it|all|the (?:job|whole thing))|finish(?: it)?|save it|(?:you )?(?:can )?stop (?:watching|recording|looking|learning|it|now)|(?:you can )?stop|the end)(?: now| buddy| thanks| thank you)?", re.I)
NEVER_MIND = re.compile(r"(?:no )?(?:cancel(?: (?:it|that|this))?|forget (?:it|that|this)|never ?mind|throw it away|don't save (?:it|this))", re.I)
LIST = re.compile(r"(?:(?:what|which) jobs (?:do you know|can you do|have you learn(?:ed|t)|did i (?:teach|show) you)|(?:what|which) tasks (?:did i (?:teach|show) you|have you learn(?:ed|t))"
                  r"|what (?:did|have) i (?:teach|taught|show|shown|showed) you|(?:show|list|open)(?: me)?(?: all)?(?: of)? (?:my|your|the)(?: saved| learned)? jobs|my jobs)", re.I)
STEPS = re.compile(r"(?:show(?: me)?|what are|tell me|read(?: me)?) the steps (?:of|for|in)(?: the| my)?(?: job)? (?P<a>.+)", re.I)
FORGET = re.compile(r"(?:forget|delete|remove) (?:(?:the |my )?job (?:called |named )?(?P<a>.+)|(?:the |my )?(?P<b>.+) job|how to (?P<c>.+))", re.I)
RUN = re.compile(r"(?:(?:please|can you|could you|now|go ahead and|i want you to) )*(?:do|run|start|repeat|play|perform|make|launch)(?: (?:the|my|that))?(?: (?:job|task))?(?: (?:called|named))? (?P<a>.+?)(?: (?:job|task))?(?: (?:again|now|for me|please))*", re.I)


def clean(name: str | None) -> str:
    """'Call it the monthly report.' -> 'monthly report'"""
    name = re.sub(r"[.!?,;:\"]+", " ", name or "").strip()
    name = re.sub(r"^(?:(?:okay|ok|um|uh|please|you can|just|let's) )*(?:(?:call|name|save) (?:it|this|that|the job)(?: as)?|(?:the|its|it's) name (?:is|should be)|it(?:'s| is)(?: called)?|that(?:'s| is))\s+", "", name, flags=re.I)
    name = re.sub(r"^(?:do|doing|make|making|the|my|a|an)\s+(?=\S)", "", re.sub(r"^(?:do|doing|make|making)\s+(?=\S)", "", name, flags=re.I), flags=re.I)
    return " ".join(name.split())[:60]


def match(name: str | None, jobs: dict) -> str | None:
    """The saved job this is the name of."""
    want = agent._squash(clean(name))
    if len(want) < 2:
        return None
    best = max(jobs, key=lambda j: difflib.SequenceMatcher(None, want, agent._squash(j)).ratio(), default=None)
    return best if best and difflib.SequenceMatcher(None, want, agent._squash(best)).ratio() >= 0.84 else None


def dated(text: str, day: datetime) -> str:
    """Today's date in what you typed becomes 'the day it is done'."""
    for form in DATES:
        today = day.strftime(form)
        at = re.search(rf"(?<!\w){re.escape(today)}(?!\w)", text)
        if at and "{date:" not in text:
            return text[:at.start()] + "{date:" + form + "}" + text[at.end():]
    return text


def filled(text: str, day: datetime) -> str:
    return re.sub(r"\{date:([^}]+)\}", lambda m: day.strftime(m.group(1)), text)


def told(step: dict) -> str:
    """One step in words, for the card."""
    what = step["do"]
    if what == "click":
        verb = {"double": "Double-click", "right": "Right-click"}.get(step.get("button"), "Click")
        return f"{verb} {step['name'][:50] or 'the ' + {'Edit': 'box', 'Document': 'page'}.get(step['type'], step['type'].lower())}"
    if what == "type":
        words = re.sub(r"\{date:[^}]+\}", "today's date", step["text"]).replace("\n", " ")
        return f"Type \u201c{words[:40]}{'\u2026' if len(words) > 40 else ''}\u201d"
    if what == "key":
        return f"Press {step['key'].replace('+', ' + ').title()}"
    if what == "open":
        return f"Open {step['name']}"
    return {"password": "You type your password", "drag": "You drag something", "unseen": "You click something I can't name", "terminal": "You type in the terminal"}.get(step["why"], "You do this one")


def lines(steps: list) -> list[str]:
    """All steps, with the program in front when it changes."""
    out, before = [], None
    for n, s in enumerate(steps, 1):
        here = s.get("app")
        out.append(f"{n}. {here + ': ' if here and here != before else ''}{told(s)}")
        before = here or before
    return out


# ------------------------------------------------------------------ Windows
def _about(hwnd) -> dict:
    cls, title = ctypes.create_unicode_buffer(128), ctypes.create_unicode_buffer(300)
    user32.GetClassNameW(hwnd, cls, 128)
    windows.user32.GetWindowTextW(hwnd, title, 300)
    pid, exe = wt.DWORD(), windows._exe(hwnd)
    windows.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return {"hwnd": hwnd, "class": cls.value, "title": title.value, "exe": exe, "mine": pid.value == os.getpid(),
            "app": windows.FRIENDLY.get(exe) or (title.value if exe == "applicationframehost" else exe.title())}


def window_at(x: int, y: int) -> dict:
    return _about(user32.GetAncestor(user32.WindowFromPoint(wt.POINT(x, y)), 2))


def window_front() -> dict:
    return _about(user32.GetForegroundWindow())


def mouse_at() -> tuple[int, int]:
    p = wt.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def _inside(hwnd, x: int, y: int) -> list[float]:
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return [round((x - r.left) / max(1, r.right - r.left), 3), round((y - r.top) / max(1, r.bottom - r.top), 3)]


class Eye(agent.Screen):
    """Asks Windows what is at a place, which box has the keyboard, and where something is now. A process of its own, only while needed."""

    def at(self, x: int, y: int) -> dict:
        return self.ask(f"at {x} {y}").get("item") or {}

    def focused(self) -> dict:
        return self.ask("focus").get("item") or {}

    def address(self, hwnd) -> str:
        return self.ask(f"page {int(hwnd)}").get("page") or ""

    def seek(self, hwnd, step: dict) -> list[dict]:
        what = base64.b64encode(json.dumps({"hwnd": int(hwnd), "type": step["type"], "name": step["name"], "id": step.get("id", "")}).encode()).decode()
        return self.ask(f"seek {what}").get("found") or []

    def close(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
        self.proc = None


# ------------------------------------------------------------------ watching
class Watcher:
    """Turns what you do into steps. Events come from the mouse and the keyboard, `note` works them off one by one."""

    def __init__(self, eye, log=print) -> None:
        self.eye, self.log = eye, log
        self.steps: list[dict] = []
        self.events: queue.Queue = queue.Queue()
        self.on = False
        self.seen, self.seen_at, self.seen_when = {}, (-99, -99), 0.0       # what was under the mouse before you pressed
        self.text, self.secret, self.text_win = "", None, None
        self.mods: set[str] = set()
        self.last = (None, 0.0, (0, 0))

    # ---- the three that look
    def start(self) -> None:
        from pynput import keyboard, mouse
        self.on, self.down = True, {}
        self.clicks = mouse.Listener(win32_event_filter=self._mouse)     # a tap on the touchpad is over in a few milliseconds: only a hook sees them all
        self.clicks.start()
        self.keys = keyboard.Listener(on_press=lambda k: self._key(k, True), on_release=lambda k: self._key(k, False))
        self.keys.start()
        for part in (self._hover, self._work):
            threading.Thread(target=part, daemon=True).start()

    def stop(self) -> list[dict]:
        self.on = False
        self.keys.stop()
        self.clicks.stop()
        self.events.put(None)
        self.worker_done.wait(6)
        return self.steps

    def _hover(self) -> None:
        before = None
        while self.on:
            at = mouse_at()
            if at == before and (math_far(at, self.seen_at, 3) or time.time() - self.seen_when > 0.6):
                try:
                    item = self.eye.at(*at)
                    if mouse_at() == at:
                        self.seen, self.seen_at, self.seen_when = item, at, time.time()
                except Exception as e:
                    self.log(f"Watching: {type(e).__name__}")
                    time.sleep(0.5)
            before = at
            time.sleep(0.03)

    def _mouse(self, msg, data) -> bool:
        """Inside Windows' mouse hook: quick, and never in the way."""
        if msg not in (0x201, 0x202, 0x204, 0x205):
            return False                                        # moving: nothing to do
        try:
            name, at, now = "left" if msg < 0x204 else "right", mouse_at(), time.time()
            if msg in (0x201, 0x204):
                self.down[name] = at
                item = self.seen if not math_far(at, self.seen_at, 4) and now - self.seen_when < 30 else None
                self.seen_when = min(self.seen_when, now - 0.35)                  # look again soon: a menu may open here
                self.events.put(("press", name, at, item, window_at(*at), now))
            elif name in self.down and math_far(self.down.pop(name), at, 14):
                self.events.put(("drag",))
        except Exception as e:
            self.log(f"Watching: {type(e).__name__}")
        return False

    def _key(self, key, pressed: bool) -> None:
        name = getattr(key, "name", None)
        for mod in ("ctrl", "shift", "alt", "cmd"):
            if name and name.split("_")[0] == mod:
                (self.mods.add if pressed else self.mods.discard)(mod)
                return
        if pressed:
            self.events.put(("key", name, getattr(key, "char", None), getattr(key, "vk", None), frozenset(self.mods), window_front()))

    worker_done = None

    def _work(self) -> None:
        self.worker_done = threading.Event()
        while (event := self.events.get()) is not None:
            try:
                self.note(event)
            except Exception as e:
                self.log(f"Watching: {type(e).__name__}")
        self.flush()
        self.worker_done.set()

    # ---- one thing after the other
    def add(self, step: dict, win: dict) -> None:
        if len(self.steps) < MOST:
            self.steps.append({**step, "exe": win["exe"], "app": win["app"], "title": win["title"][:120]})
            if win["exe"] in BROWSERS and not any(s["exe"] == win["exe"] and "page" in s for s in self.steps):      # where it starts
                page = self.eye.address(win["hwnd"])
                self.steps[-1]["page"] = page.split("?")[0] if SECRET.search(page) or len(page) > 300 else page

    @staticmethod
    def skip(win: dict) -> bool:
        return win["mine"] or win["exe"] in SHELL or win["class"] in BARS

    def flush(self) -> None:
        text, secret, win = self.text, self.secret, self.text_win
        self.text, self.secret, self.text_win = "", None, None
        if win is None or self.skip(win):
            return
        if secret:
            if not (self.steps and self.steps[-1].get("why") == secret):
                self.add({"do": "you", "why": secret}, win)
        elif text:
            self.add({"do": "type", "text": dated(text, datetime.now())}, win)

    def note(self, event: tuple) -> None:
        if event[0] == "press":
            _, button, at, item, win, when = event
            self.flush()
            step, then, where = self.last
            again = button == "left" and step is not None and when - then < 0.5 and not math_far(at, where, 6)
            self.last = (None, 0.0, (0, 0))
            if win["mine"] or self.skip(win):
                return
            if win["class"] in DESK:                            # an icon on the desktop: what it opens, not where it lies
                if again and step.get("name"):
                    self.steps.append({"do": "open", "name": step["name"], "exe": "", "app": "", "title": ""})
                else:
                    item = item or self.eye.at(*at)
                    self.last = ({"name": item.get("name", "")}, when, at)
                return
            if again and self.steps and self.steps[-1] is step:
                step["button"] = "double"
                return
            item = item or self.eye.at(*at)
            if not item or not item.get("name") and item.get("type") not in ("Edit", "Document", "ComboBox"):
                self.add({"do": "you", "why": "unseen"}, win)
            else:
                self.add({"do": "click", "type": item["type"], "name": item.get("name", ""), "id": item.get("id", ""), "button": button, "at": _inside(win["hwnd"], *at)}, win)
            self.last = (self.steps[-1] if self.steps else None, when, at)
        elif event[0] == "drag":
            step = self.last[0]
            if step is not None and self.steps and self.steps[-1] is step:
                if step.get("type") in ("Edit", "Document") or step["do"] == "you":
                    return                                      # only marking words, or named already
                step.clear()
                step.update({"do": "you", "why": "drag", "exe": "", "app": "", "title": ""})
        elif event[0] == "key":
            _, name, char, vk, mods, win = event
            if self.skip(win) or "alt" in mods and "ctrl" not in mods or "cmd" in mods:
                return                                          # the Start menu and switching windows: the next step says which program
            if "ctrl" in mods and "alt" not in mods:
                letter = chr(vk).lower() if vk and (0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A) else name
                if letter:
                    self.flush()
                    self.add({"do": "key", "key": "ctrl+" + ("shift+" if "shift" in mods else "") + letter}, win)
                return
            if name == "space":
                char = " "
            if char and char.isprintable():
                if self.text_win is None:
                    self.text_win = win
                    self.secret = "terminal" if agent.TERMINAL.search(win["title"]) or win["exe"] == "windowsterminal" or win["class"] == "ConsoleWindowClass" else self._hidden()
                if not self.secret:
                    self.text += char
                return
            if name == "backspace" and (self.text or self.secret):
                self.text = self.text[:-1]
                return
            if name and name not in ("caps_lock", "num_lock", "media_volume_up", "media_volume_down", "media_volume_mute", "print_screen"):
                self.flush()
                self.add({"do": "key", "key": ("shift+" if "shift" in mods else "") + {"esc": "escape", "page_up": "pageup", "page_down": "pagedown"}.get(name, name)}, win)

    def _hidden(self) -> str | None:
        """'password' also when Windows can't say which box it is."""
        try:
            box = self.eye.focused()
        except Exception:
            box = {}
        return None if box and box.get("password") is False else "password"


def math_far(a: tuple, b: tuple, much: float) -> bool:
    return abs(a[0] - b[0]) > much or abs(a[1] - b[1]) > much


# ------------------------------------------------------------------ doing it again
class Player:
    """Does the steps with Buddy's own hands. `yours(words, kinds)` waits for you to do one and says what you did ('click', 'key') or None."""

    def __init__(self, eye, hands, show, say, stopped, open_thing, yours, log=print, find=windows.open_windows, focus=windows.focus, front=window_front, page=webbrowser.open, nap=time.sleep) -> None:
        self.eye, self.hands, self.show, self.say, self.stopped, self.open_thing, self.yours = eye, hands, show, say, stopped, open_thing, yours
        self.log, self.find, self.focus, self.front, self.page, self.nap = log, find, focus, front, page, nap

    def run(self, name: str, steps: list[dict]) -> tuple[bool, str]:
        """(all done, the sentence at the end)"""
        skip, began = None, set()
        for n, step in enumerate(steps, 1):
            if self.stopped():
                return False, f"Okay, I stopped at step {n}."
            if skip and step["do"] == skip:                     # you did that one too ("type your password" and Enter)
                skip = None
                continue
            skip = None
            self.say(f"Step {n} of {len(steps)}: {told(step)}")
            if step["do"] == "open":
                if not self._open(step["name"]):
                    return False, f"I couldn't open {step['name']}. That was step {n}."
                continue
            win = self._window(step, began)
            if win is None:
                return False, "Okay, I stopped." if self.stopped() else f"I couldn't open {step['app'] or 'the program'}. That was step {n}."
            mine = self._do(step, win)
            if self.stopped():
                return False, f"Okay, I stopped at step {n}."
            if mine is not None:                                # yours: a reason in words
                did = self.yours(mine)
                if did is None:
                    return False, f"Okay, I stopped at step {n}." if self.stopped() else f"I waited for you at step {n}, so I stopped there."
                skip = did if step["do"] == "you" and step["why"] == "password" else None
                self.hands.remember_position()
            self.nap(0.35)
        return True, f"Done: {name}."

    def _open(self, name: str) -> bool:
        for folder in {Path.home() / "Desktop", Path(os.environ.get("OneDrive", str(Path.home()))) / "Desktop", Path(os.environ.get("PUBLIC", "C:/Users/Public")) / "Desktop"}:
            for p in folder.glob("*") if folder.is_dir() else ():
                if name.lower() in (p.name.lower(), p.stem.lower()):
                    os.startfile(p)
                    self.nap(1.5)
                    return True
        ok = self.open_thing(name)
        self.nap(1.5)
        return bool(ok)

    def _window(self, step: dict, began: set) -> dict | None:
        """The program this step belongs to, in front."""
        exe, first = step["exe"], step["exe"] not in began
        began.add(exe)
        here = self.front()
        if here["exe"] != exe or exe == "applicationframehost" and here["title"] != step["title"]:
            same = [w for w in self.find() if w["exe"] == exe and (exe != "applicationframehost" or w["title"] == step["title"])]
            same.sort(key=lambda w: w["title"] != step["title"])
            if same:
                self.focus(same[0])
            else:
                self.open_thing(step["app"])
            end = time.time() + 20
            while not self.stopped() and time.time() < end:
                here = self.front()
                if here["exe"] == exe:
                    break
                again = next((w for w in self.find() if w["exe"] == exe), None)
                if again:
                    self.focus(again)
                self.nap(0.4)
            if here["exe"] != exe:
                return None
            self.nap(0.4)
        if first and step.get("page") and "." in step["page"]:
            now, want = (re.sub(r"^\w+://|/$", "", x) for x in (self.eye.address(here["hwnd"]), step["page"]))
            if now != want:
                self.page(step["page"] if "://" in step["page"] else "https://" + step["page"])
                self.nap(2.0)
                here = self.front()
        return here

    def _find(self, win: dict, step: dict) -> dict | None:
        end = time.time() + PATIENCE
        while not self.stopped():
            best = pick(self.eye.seek(win["hwnd"], step), step)
            if best:
                return best
            if time.time() > end:
                return None
            self.nap(0.4)
            win = {**win, **{k: v for k, v in self.front().items() if k == "hwnd"}}          # a dialog that has opened
        return None

    def _do(self, step: dict, win: dict) -> str | None:
        """Does it, or returns what you are asked to do."""
        what = step["do"]
        if what == "you":
            return {"password": "Type your password, then press Enter", "terminal": "Type this one yourself, then press Enter", "drag": "Drag it yourself"}.get(step["why"], "Click the next thing yourself")
        if what == "click":
            item = self._find(win, step)
            if item is None:
                return None if self.stopped() else f"I can't find {step['name'] or 'that box'}. Click it yourself"
            self.show((item["x"], item["y"]))
            self.nap(0.3)
            if agent.RISKY.search(step["name"]):
                return f"This is {step['name'][:40]}. Press it yourself"
            if self.stopped():
                return None
            self.hands.click(item["x"], item["y"], step.get("button", "left"))
            return None
        if agent.TERMINAL.search(win["title"]):
            return "I don't type into terminals. Do this one yourself, then press Enter"
        if what == "type":
            box = self.eye.focused()
            if box.get("password") is not False or self.hands.focus_is_password():
                return "That is a password box. Type it yourself, then press Enter"
            self.hands.type(filled(step["text"], datetime.now()))
        else:
            if step["key"] == "enter" and agent.CHAT.search(win["title"]) or step["key"] in ("delete", "shift+delete"):
                return f"Press {step['key'].title()} yourself, if it is right"
            self.hands.press(step["key"])
        return None


def pick(found: list[dict], step: dict) -> dict | None:
    """The one you used. Same name first; a name whose numbers changed ('Inbox 12') next; several: the nearest to where it was."""
    if not found:
        return None
    bare = lambda s: re.sub(r"[\d\W_]+", "", s.lower())
    same = [f for f in found if f["name"] == step["name"]] or [f for f in found if step["name"] and bare(f["name"]) == bare(step["name"]) != ""]
    if not same and step.get("id"):
        same = [f for f in found if f.get("id") == step["id"]]
    if not same:
        return None
    ax, ay = step.get("at", (0.5, 0.5))
    away = lambda f: abs(f.get("rx", 0.5) - ax) + abs(f.get("ry", 0.5) - ay)
    best = min(same, key=away)
    return None if not step["name"] and not step.get("id") and away(best) > 0.3 else best      # a box without any name: only about where it was


# ------------------------------------------------------------------ Buddy's part
class Show:
    """Part of Buddy (see extras.py)."""
    teaching: Watcher | None = None
    teach_name, taught = "", None                               # the name you gave at the start / steps that wait for a name
    eye: Eye | None = None

    def _jobs(self) -> dict:
        try:
            return json.loads(JOBS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _keep_jobs(self, jobs: dict) -> None:
        part = JOBS.with_suffix(".tmp")
        part.write_text(json.dumps(jobs, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(part, JOBS)

    def show_request(self, text: str, t: str) -> bool:
        """Everything about jobs. First of all requests: while he watches, "done" means the job."""
        if self.teaching:
            if NEVER_MIND.fullmatch(t):
                self.teaching, watcher = None, self.teaching
                watcher.stop()
                self.eye.close()
                self._log_job("thrown away")
                self.reply("Okay, I've forgotten it.", follow_up=True)
            elif DONE.fullmatch(t):
                self.teach_done()
            else:
                return False
            return True
        if getattr(self, "expect", None) or getattr(self, "pending", None):
            return False
        if (m := TEACH.fullmatch(t)) and not self.on_phone():
            self.teach(clean(m["a"]))
            return True
        jobs = self._jobs()
        if LIST.fullmatch(t):
            self.job_list(jobs)
        elif not jobs:
            return False
        elif (m := STEPS.fullmatch(t)) and (name := match(m["a"], jobs)):
            self._job_card(name, jobs[name]["steps"], f"{name}: {len(jobs[name]['steps'])} steps.")
        elif (m := FORGET.fullmatch(t)) and (name := match(m["a"] or m["b"] or m["c"], jobs)):
            self.ask_first(f"Forget the job {name} for good?", lambda: self.job_forget(name))
        elif name := match(m["a"], jobs) if (m := RUN.fullmatch(t)) else None:
            self.job_run(name)
        elif len(t.split()) > 1 and agent._squash(t) in {agent._squash(j) for j in jobs}:
            self.job_run(match(t, jobs))
        else:
            return False
        return True

    def _log_job(self, what: str) -> None:
        from assistant import log
        log(f"Job: {what}")                                     # never what you typed

    def teach(self, name: str) -> None:
        self.teach_name = name
        self.eye = Eye()
        self.teaching = Watcher(self.eye, self._log_job)
        self.teaching.start()
        self._log_job("watching")
        self.reply("I'm watching. Do it once, slowly. When you're finished, click me, or say: Buddy, done.", then_sleep=True)

    def teach_done(self) -> None:
        watcher, self.teaching = self.teaching, None
        if not watcher:
            return
        steps = watcher.stop()
        self.eye.close()
        self._log_job(f"{len(steps)} steps seen")
        if not steps:
            self.reply("I didn't see you do anything, so I saved nothing.", mood="sad", follow_up=True)
            return
        if self.teach_name:
            self.job_save(self.teach_name, steps)
            return
        self.taught = steps
        self.expect_next(self._job_named, 60)
        self.reply(f"Got it, {len(steps)} steps. What should I call it?", follow_up=True)

    def _job_named(self, said: str) -> None:
        import commands
        steps, name = self.taught, clean(said)
        if NEVER_MIND.fullmatch(commands.normalize(said)):
            self.taught = None
            self.reply("Okay, I've forgotten it.", follow_up=True)
        elif len(agent._squash(name)) < 3:
            self.expect_next(self._job_named, 60)
            self.reply("Give it a name of a word or two.", follow_up=True)
        else:
            self.job_save(name, steps)

    def job_save(self, name: str, steps: list) -> None:
        jobs = self._jobs()
        old = match(name, jobs)
        if old and agent._squash(old) == agent._squash(name):
            self.taught = steps
            self.ask_first(f"I already know {old}. Replace it?", lambda: self._job_put(name, steps, old))
            return
        self._job_put(name, steps)

    def _job_put(self, name: str, steps: list, old: str | None = None) -> None:
        jobs = self._jobs()
        jobs.pop(old, None)
        jobs[name] = {"steps": steps, "made": datetime.now().isoformat(timespec="minutes"), "done": 0}
        self._keep_jobs(jobs)
        self.taught = None
        self._log_job(f"saved, {len(steps)} steps")
        yours = sum(s["do"] == "you" or s["do"] == "click" and bool(agent.RISKY.search(s["name"])) for s in steps)
        more = f" {'One step is' if yours == 1 else f'{yours} steps are'} yours: I wait for you there." if yours else ""
        self._job_card(name, steps, f"Learned. Next time, say: do {name}.{more}")

    def _job_card(self, name: str, steps: list, say: str) -> None:
        self.sheet(name, [(x, None, None) for x in lines(steps)], say, [("Forget it", lambda: self.ask_first(f"Forget the job {name} for good?", lambda: self.job_forget(name))), ("Do it now", lambda: self.job_run(name))], private=True)

    def job_list(self, jobs: dict) -> None:
        if not jobs:
            self.reply("None yet. Say: watch me, do a job once, and I can repeat it.", follow_up=True)
            return
        self.sheet("Jobs I know", [(f"{name}  \u00b7  {len(j['steps'])} steps", lambda name=name: self.job_run(name), None) for name, j in jobs.items()],
                   f"I know {len(jobs)} job{'s' * (len(jobs) != 1)}. Say a name, or click one.")

    def job_forget(self, name: str) -> None:
        jobs = self._jobs()
        jobs.pop(name, None)
        self._keep_jobs(jobs)
        self.reply(f"I've forgotten {name}.", follow_up=True)

    def job_run(self, name: str) -> None:
        job = self._jobs().get(name)
        if not job or self.teaching:
            return
        self.make_agent()
        a, turn = self.agent, self.turn
        self.ui.set(sheet=None)
        self.state, self.said = "agent", None                   # Esc, the mouse or a click on him stops it
        self.sfx.play("think")
        self.ui.set(mood="think", bubble=f"{name}... (Esc to stop)")
        a.stop.clear()
        a.running = True
        a.hands.remember_position()
        waiting = [False]

        def work() -> None:
            self.local.turn = turn
            eye = Eye()
            player = Player(eye, a.hands, a.show, lambda w: self.ui.set(bubble=f"{w} (Esc to stop)"),
                            lambda: a.stop.is_set() or not waiting[0] and a.hands.user_moved(), self.open_thing, lambda w: self._your_turn(w, a, waiting), self._log_job)
            try:
                ok, end = player.run(name, job["steps"])
            except Exception as e:
                ok, end = False, "Something went wrong, so I stopped."
                self._log_job(f"failed: {type(e).__name__}: {e}")
            finally:
                a.running = False
                a.show(None)
                eye.close()
            self._log_job("done" if ok else "not finished")
            if ok:
                jobs = self._jobs()
                if name in jobs:
                    jobs[name]["done"] = jobs[name].get("done", 0) + 1
                    self._keep_jobs(jobs)
            self.reply(end, mood="happy" if ok else "sad")

        threading.Thread(target=work, daemon=True).start()

    def _your_turn(self, words: str, a, waiting: list) -> str | None:
        """Waits until you have clicked, or pressed Enter or Tab."""
        waiting[0] = True
        self.ui.set(bubble=f"{words}. I'll go on after that. (Esc to stop)")
        self.sfx.play("wake")
        keys = {1: "click", 0x0D: "key", 0x09: "key", 0x2E: "key"}
        typing = "then press Enter" in words
        try:
            for k in keys:
                user32.GetAsyncKeyState(k)
            end = time.time() + YOURS
            while time.time() < end and not a.stop.is_set():
                time.sleep(0.02)
                for k, did in keys.items():
                    if user32.GetAsyncKeyState(k) & 0x8000 and not (k == 1 and window_at(*mouse_at())["mine"]):
                        if k == 1 and typing and self._in_a_box():
                            continue                            # into the box you are going to type in
                        while user32.GetAsyncKeyState(k) & 0x8000:
                            time.sleep(0.02)
                        time.sleep(0.5)
                        return did
            return None
        finally:
            a.hands.remember_position()
            waiting[0] = False
            a.show(None)

    def _in_a_box(self) -> bool:
        time.sleep(0.15)
        return self.agent.hands.focus_is_password() or (self.agent.screen.ask("focus").get("item") or {}).get("type") in ("Edit", "Document")
