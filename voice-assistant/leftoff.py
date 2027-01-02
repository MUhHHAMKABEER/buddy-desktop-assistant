"""What you had open, so "continue where I left off" can bring it back: programs, folders, documents and browser tabs.

Every two minutes the names are written to leftoff.json on this laptop (names only, private windows never). The address of a tab is looked up
in the browser's own history at the moment you ask for it, and not stored."""

from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import sqlite3
import tempfile
import time
from ctypes import wintypes
from datetime import date, datetime, timedelta
from pathlib import Path

import tabs

FILE = Path(__file__).with_name("leftoff.json")
EVERY = 120
GAP = 20 * 60                                               # away for longer: a new sitting
LAST = 10 * 60                                              # open within the last minutes of a sitting: that is where you left off
SITTINGS = 20
MOST_TABS = 12
DOCS = {"winword": "Word", "excel": "Excel", "powerpnt": "PowerPoint", "notepad": "Notepad", "acrobat": "Acrobat", "acrord32": "Acrobat", "wordpad": "WordPad", "mspaint": "Paint", "vlc": "VLC media player"}
SKIP = {"applicationframehost", "systemsettings", "taskmgr", "lockapp", "credentialuibroker", "consent", "snippingtool", "screenclippinghost", "explorer"}
HISTORY = [("LOCALAPPDATA", r"Google\Chrome\User Data"), ("LOCALAPPDATA", r"Microsoft\Edge\User Data"), ("LOCALAPPDATA", r"BraveSoftware\Brave-Browser\User Data")]


def program(hwnd: int) -> str:
    """Where the program of this window is installed."""
    pid, size, buf = wintypes.DWORD(), wintypes.DWORD(520), ctypes.create_unicode_buffer(520)
    ctypes.windll.user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = wintypes.HANDLE
    h = k.OpenProcess(0x1000, False, pid.value)
    if not h:
        return ""
    ok = k.QueryFullProcessImageNameW(wintypes.HANDLE(h), 0, buf, ctypes.byref(size))
    k.CloseHandle(wintypes.HANDLE(h))
    return buf.value if ok else ""


def items(wins: list[dict], open_tabs: list[dict], where=program) -> dict[str, dict]:
    """{key: what it is}, from the windows and tabs that are open now."""
    out: dict[str, dict] = {}
    for w in wins:
        exe, title = w["exe"], w["title"].strip()
        if exe in tabs.BROWSERS or tabs.aware.PRIVATE.search(title):
            continue
        if exe == "explorer":
            name = re.sub(r"(?: and \d+ more tabs?)?(?: [-\u2013] File Explorer)?$", "", title).strip()
            if name and name not in ("File Explorer", "Home", "This PC", "Recycle Bin"):
                out[f"folder:{name.lower()}"] = {"kind": "folder", "name": name}
            continue
        if exe in SKIP:
            continue
        if exe in ("code", "cursor"):                       # "file.py - folder - Visual Studio Code"
            parts = re.split(r" [-\u2013\u2014] ", title.lstrip("\u25cf ").strip())
            name = re.sub(r" (?:\[[^]]*\]|\([^)]*\))$", "", parts[-2]).strip() if len(parts) > 1 else ""
            if name and name != "Welcome":
                out[f"project:{name.lower()}"] = {"kind": "project", "name": name, "app": w["app"], "exe": where(w["hwnd"])}
                continue
        if exe in DOCS:
            name = re.sub(r"^[*\u25cf] ?", "", re.split(r" [-\u2013\u2014] (?=(?:Word|Excel|PowerPoint|Notepad|Adobe|Acrobat|WordPad|Paint|VLC|Saved|Compatibility|Read-Only|Protected|AutoRecovered|Last saved)\b)", title)[0]).strip()
            if name and name not in ("Untitled", DOCS[exe]) and not re.fullmatch(r"(?:Document|Book|Presentation)\d+", name):
                out[f"file:{name.lower()}"] = {"kind": "file", "name": name, "app": w["app"]}
                continue
        out.setdefault(f"app:{exe}", {"kind": "app", "name": w["app"], "exe": where(w["hwnd"])})
    for x in open_tabs:
        if x["name"] and not tabs.BLANK.match(x["name"]):
            out[f"tab:{x['name'].lower()}"] = {"kind": "tab", "name": x["name"], "app": x.get("app", "")}
    return out


class LeftOff:
    def __init__(self, path: Path = FILE) -> None:
        self.path = path
        try:
            self.sittings: list[dict] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.sittings = []

    def note(self, now_open: dict[str, dict], now: float, fresh: bool = False) -> None:
        """`fresh`: the laptop was just started, so this is a new sitting however short the break was."""
        if not now_open:
            return
        s = self.sittings[-1] if self.sittings else None
        if not s or fresh or now - s["end"] > GAP:
            s = {"start": now, "end": now, "items": {}}
            self.sittings = (self.sittings + [s])[-SITTINGS:]
        s["end"] = now
        for k, x in now_open.items():
            s["items"][k] = {**x, "seen": now}
        if len(s["items"]) > 80:
            s["items"] = dict(sorted(s["items"].items(), key=lambda kv: -kv[1]["seen"])[:80])
        new = self.path.with_suffix(".new")
        new.write_text(json.dumps(self.sittings, ensure_ascii=False), encoding="utf-8")
        new.replace(self.path)

    def find(self, now_open: dict[str, dict], day: date | None = None, words: str = "", boot: float = 0.0) -> tuple[list[dict], float] | None:
        """(what was open then and isn't now, when that was). `day`: of that day; `words`: only what has these in its name."""
        night = lambda at: datetime.fromtimestamp(at - 5 * 3600).date()        # until five in the morning it is still the evening before
        last = self.sittings[-1] if self.sittings else None
        here = last is not None and last["end"] >= boot and time.time() - last["end"] < GAP          # the last one is the one you are in
        past = [s for s in self.sittings if night(s["start"]) <= day <= night(s["end"])] if day else self.sittings[:-1] if here else self.sittings
        want = [w.rstrip("s") for w in re.findall(r"\w+", words.lower())]
        for s in reversed(past):
            got = [(k, x) for k, x in s["items"].items() if words or x["seen"] >= s["end"] - LAST]
            if want:
                got = [(k, x) for k, x in got if all(w in (x["name"] + " " + x.get("app", "")).lower() for w in want)]
            if got:
                return [x for k, x in got if k not in now_open], s["end"]
        return None


# ---------------------------------------------------------- what you say
_ALL = re.compile(r"(?:(?:can|could) (?:you|we) )?(?:please )?(?:(?:let's |let us )?(?:continue|resume|carry on|start|pick up|go back(?: to)?|take me back(?: to)?|bring me back(?: to)?|open|reopen|restore|bring back|show me)(?: again)?(?: everything| all)?(?: from| to)? )?(?:where|what) (?:i|we)(?: had|'d)? ?"
                  r"(?:left(?: it)?(?: off| of)?|stopped|was|were|had open|was working on|was doing)(?: (?:last time|yesterday|last night|before|from|the last time))*")
_BACK = re.compile(r"(?:(?:can|could) you )?(?:please )?(?:re-?open|restore|bring back|continue|resume|open)(?: (?:with|up))? (?P<what>.+?)(?: (?:that |which )?(?:i|we) (?:had|was|were|did|worked on|used)(?: (?:open|working on|using|doing))?)?(?: (?:from|of|on|since))? (?P<when>last time|last night|yesterday|yesterday (?:evening|night)|before (?:the |i )?(?:restart(?:ed)?|shut ?down|closed|turned (?:it )?off)|last session)")
_JUNK = re.compile(r"\b(?:my|the|all|everything|every|work|stuff|things?|windows?|apps?|tabs?|pages?|files?|documents?|programs?|sessions?|session|a|that|were|was|open|old|of|again)\b")


def asked(t: str) -> dict | None:
    """{"words": only these, "day": days ago or None}"""
    t = t.strip()
    ago = 1 if re.search(r"\b(?:yesterday|last night)\b", t) else None
    if _ALL.fullmatch(t) and re.search(r"\b(?:left|stopped)\b|^(?:can |could |please |let|continue|resume|carry|go back|take|bring|re-?open|restore|open)", t):
        return {"words": "", "day": ago}
    if re.fullmatch(r"(?:restore|bring back|reopen|open) (?:my |the )?(?:last|previous|old) (?:session|work|windows|apps|tabs)", t):
        return {"words": "", "day": None}
    m = _BACK.fullmatch(t)
    if not m or re.search(r"\b(?:download(?:ed)?|screenshots?|recordings?|photos?|pictures?|claude|whatsapp|chats?|messages?|news|emails?|mail|conversations?|results?|match)\b", m["what"]):
        return None
    return {"words": " ".join(_JUNK.sub(" ", m["what"]).split()), "day": ago}


# ------------------------------------------------------- bringing it back
def addresses(names: list[str], places: list[Path] | None = None, days: int = 30) -> dict[str, str]:
    """{title of a page: its address}, from the browsers' history on this laptop. Read from a copy that is removed at once."""
    plain = lambda s: re.sub(r"[\W_]+", "", re.sub(r"\(\d+\+?\)", "", s.lower()))   # "(3) Inbox" is "Inbox (1)"
    want, found = {plain(n) for n in names} - {""}, {}
    if places is None:
        roots = [Path(os.environ.get(a, "")) / b for a, b in HISTORY]
        places = sorted((p for r in roots if r.is_dir() for p in r.glob("*/History")), key=lambda p: -p.stat().st_mtime)
    since = (time.time() - days * 86400 + 11644473600) * 1e6    # Chrome counts microseconds from 1601
    for p in places:
        if len(found) == len(want):
            break
        handle, copy = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        try:
            shutil.copyfile(p, copy)
            db = sqlite3.connect(copy)
            try:
                for url, title in db.execute("SELECT url, title FROM urls WHERE last_visit_time > ? ORDER BY last_visit_time DESC LIMIT 20000", (since,)):
                    name = plain(tabs.clean(title or ""))
                    if name in want and name not in found and re.match(r"https?://", url):
                        found[name] = url
            finally:
                db.close()
        except (OSError, sqlite3.Error):
            continue
        finally:
            try:
                os.unlink(copy)
            except OSError:
                pass
    site = lambda n: f"https://{n}" if re.fullmatch(r"(?:[\w-]+\.)+[a-z]{2,}(?:/\S*)?", n, re.I) else None      # a page without a title shows its address
    return {n: url for n in names if (url := found.get(plain(n)) or site(n))}


def recent(name: str, folder: Path | None = None) -> Path | None:
    """Windows' own shortcut to a document you opened lately."""
    folder = folder or Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Recent"
    try:
        links = {p.stem.lower(): p for p in folder.glob("*.lnk")}
    except OSError:
        return None
    want = name.lower()
    return links.get(want) or next((p for stem, p in links.items() if stem.rsplit(".", 1)[0] == want), None)


def when(at: float, now: datetime) -> str:
    """"yesterday evening", "Friday afternoon" """
    d = datetime.fromtimestamp(at)
    part = "night" if d.hour >= 21 or d.hour < 5 else "morning" if d.hour < 12 else "afternoon" if d.hour < 17 else "evening"
    day = d.date() - timedelta(days=1) if d.hour < 5 else d.date()
    ago = (now.date() - day).days
    return ("last night" if ago <= 1 and part == "night" else f"this {part}" if ago == 0 else f"yesterday {part}" if ago == 1 else f"{day:%A} {part}" if ago < 7 else f"{day.day} {day:%B}")


def spoken(got: list[dict]) -> str:
    """"VS Code with buddy, Word with Lab 9, 3 tabs" """
    parts = [f"{x['app']} with {x['name']}" if x["kind"] in ("project", "file") and x.get("app") else f"the folder {x['name']}" if x["kind"] == "folder" else x["name"] for x in got if x["kind"] != "tab"]
    n = sum(x["kind"] == "tab" for x in got)
    parts = parts[:4] + ([f"{len(parts) - 4} more"] if len(parts) > 4 else []) + ([f"{n} tab{'s' if n != 1 else ''}"] if n else [])
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1] if parts else ""
