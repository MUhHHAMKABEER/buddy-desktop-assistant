"""Turn a spoken phrase into a PC action.

parse() only decides what to do and returns an Action, so it can be tested
without touching the PC. run() carries the Action out.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import subprocess
import threading
import time
import urllib.parse
import webbrowser
from dataclasses import dataclass
from pathlib import Path

import files
import windows


@dataclass
class Action:
    kind: str          # url | app | shortcut | keys | type | lock | unknown
    target: str = ""
    say: str = ""      # short human description for the log


FILLER_START = re.compile(
    r"^(?:(?:hey|ok|okay|please|can you|could you|would you|i want to|i wanna|let's|lets)\s+)+"
)
FILLER_END = re.compile(r"\s+(?:please|for me|now)$")


def normalize(text: str) -> str:
    t = text.lower().strip()
    t = re.sub(r"[^\w\s.\-:/']", " ", t)   # drop punctuation, keep url-ish chars
    t = t.strip(" .")
    t = re.sub(r"\s+", " ", t)
    t = FILLER_START.sub("", t)
    t = FILLER_END.sub("", t)
    return t.strip()


def _start_menu_shortcuts() -> dict[str, Path]:
    roots = [
        Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
        Path(os.environ.get("PROGRAMDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
        Path.home() / "Desktop",
        Path.home() / "OneDrive/Desktop",
    ]
    found: dict[str, Path] = {}
    for root in roots:
        if not root.is_dir():
            continue
        # the desktop also holds whole projects with thousands of folders: only it and the folders on it are looked at
        for p in root.rglob("*.lnk") if "Start Menu" in str(root) else [*root.glob("*.lnk"), *root.glob("*/*.lnk")]:
            name = p.stem.lower()
            if "uninstall" in name or "readme" in name or "help" in name:
                continue
            found.setdefault(name, p)
    return found


_shortcut_cache: tuple[float, dict[str, Path]] | None = None


def find_shortcut(name: str) -> Path | None:
    """Fuzzy-match an installed app by its Start menu / desktop shortcut name."""
    global _shortcut_cache
    if _shortcut_cache is None or time.time() - _shortcut_cache[0] > 300:
        _shortcut_cache = (time.time(), _start_menu_shortcuts())
    shortcuts = _shortcut_cache[1]
    if name in shortcuts:
        return shortcuts[name]
    starts = [k for k in shortcuts if k.startswith(name + " ") or k.startswith(name)]
    if starts:
        return shortcuts[min(starts, key=len)]
    close = difflib.get_close_matches(name, list(shortcuts), n=1, cutoff=0.75)
    return shortcuts[close[0]] if close else None


def _search(engine: str, query: str) -> Action:
    q = urllib.parse.quote_plus(query)
    if engine == "youtube":
        return Action("url", f"https://www.youtube.com/results?search_query={q}", f"YouTube search: {query}")
    return Action("url", f"https://www.google.com/search?q={q}", f"Google search: {query}")


def user_folder(which: str) -> Path:
    """Real location of Desktop / Documents / Downloads (they may live inside OneDrive)."""
    import winreg
    value = {"desktop": "Desktop", "documents": "Personal", "pictures": "My Pictures", "music": "My Music", "videos": "My Video",
             "downloads": "{374DE290-123F-4565-9164-39C4925E467B}"}[which]
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                        r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
        return Path(os.path.expandvars(winreg.QueryValueEx(k, value)[0]))


_PLACE = r"(?:on|in|inside|at|to)\s+(?:the\s+|my\s+)?(desktop|documents|downloads)(?:\s+folder)?"


def new_folder(text: str) -> Action | None:
    """'create a new folder on the desktop named P-L-A-N' -> make Desktop\\PLAN (Desktop if no place is said)."""
    if not re.match(r"(?:(?:create|make|add|new)\b.{0,20}\bfolder\b|folder (?:named|called)\b)", normalize(text)):
        return None
    place = re.search(r"\b" + _PLACE + r"\b", text, re.I)
    where = place.group(1).lower() if place else "desktop"
    rest = re.sub(r"\b" + _PLACE + r"\b", " ", text, flags=re.I)
    m = re.search(r"\b(?:named|called|name it|with (?:the )?name(?: of)?)\s+(.+)$", rest, re.I) \
        or re.search(r"\bfolder\s+(.+)$", rest, re.I)
    name = m.group(1) if m else ""
    name = re.split(r"\s+and\s+(?:create|make)\b|\s+(?:please|for me)\b", name, flags=re.I)[0]
    name = re.sub(r'[\\/:*?"<>|,!]', " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .-")
    # spelled out letters ("p-l-a-n", "N U M L") become one word
    if re.fullmatch(r"(?:[A-Za-z0-9][-. ])+[A-Za-z0-9]", name):
        name = re.sub(r"[-. ]", "", name).upper()
    if not name:
        return Action("unknown", "folder", "Folder name missing")
    path = user_folder(where) / name[:80]
    state = "exists" if path.exists() else "new"
    return Action("folder", str(path), f"{state} folder|{path.name}|{where}")


def find_folder(name: str) -> Path | None:
    """A folder of yours by name, wherever it is."""
    import places
    return places.folder(name)


_apps: dict[str, str] = {}
_apps_ready = threading.Event()
APPS_FILE = Path(__file__).resolve().parent / "apps.json"


def remember_apps() -> None:
    """The list from last time, so apps open at once after a restart. load_apps() brings it up to date."""
    try:
        _apps.update(json.loads(APPS_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return
    if _apps:
        _apps_ready.set()


def load_apps() -> None:
    """Read the Start menu's app list. Slow (3 to 15 s), so Buddy does it in the background."""
    script = "[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-StartApps | ForEach-Object { $_.Name + [char]9 + $_.AppID }"
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=90, creationflags=subprocess.CREATE_NO_WINDOW).stdout
        found = {n.lower(): i for n, _, i in (line.partition("\t") for line in out.splitlines()) if i}
        if len(found) > len(_apps) / 2:          # Windows can give a half-empty list just after signing in
            _apps.clear()
        _apps.update(found)
        if found:
            APPS_FILE.write_text(json.dumps(_apps, ensure_ascii=False), encoding="utf-8")
    except (OSError, subprocess.TimeoutExpired):
        pass
    _apps_ready.set()


def store_app(name: str) -> str | None:
    """Start-menu id of an installed app with exactly this name (finds Store apps that have no shortcut)."""
    if not _apps_ready.is_set():
        threading.Thread(target=load_apps, daemon=True).start()
        _apps_ready.wait(60)
    return _apps.get(name)


def open_file(t: str) -> Action | None:
    """A video, photo or document of yours, asked for by name."""
    asked = files.parse_request(t)
    if not asked:
        return None
    words, kind, folder = asked
    roots = [user_folder(w) for w in ([folder] if folder else ["downloads", "documents", "desktop", "pictures", "videos", "music"])]
    path = files.find(words, kind, roots)
    if path:
        return Action("file", str(path), f"Open file: {path.stem}")
    if kind is None and folder is None:
        return None                          # "play ..." with no such file: leave it to the other commands
    named = " ".join(words)
    what = {"audio": "song", None: "file"}.get(kind, kind)
    return Action("unknown", "file", f"I couldn't find a {what}{' called ' + named if named else ''}"
                                     f"{' in ' + folder if folder else ''}.")


def parse(text: str, cfg: dict) -> Action:
    t = normalize(text)
    apps: dict = cfg.get("apps", {})
    sites: dict = cfg.get("sites", {})

    if not t:
        return Action("unknown", say="(heard nothing)")

    t = re.sub(r"^(open (?:up )?(?:my |the )?(?:downloads|documents|desktop)) folder$", r"\1", t)
    # "open chrome and search for ..." is one request: the search opens the browser anyway
    spoken = t
    t = re.sub(r"^open (?:up )?(?:the )?(?:google )?(?:chrome|edge|browser)(?: browser)?(?: and)? "
               r"(?=(?:search|google|look up|find|play|watch|youtube)\b)", "", t)
    t = re.sub(r"^(?:open|go to) youtube(?: and)? (?:search(?: for)?|find|play|watch|look up) ", "search youtube for ", t)
    m = re.match(r"^(?:search|google|look up|find|play|watch)(?: me)?(?: for)? (.*\byoutube\b.*\bvideos?\b.*|.*\bvideos?\b.*\bon youtube)$", t)
    if m:
        query = re.sub(r"\b(?:on youtube|youtube|videos?|the|a|an)\b", " ", m.group(1))
        return _search("youtube", " ".join(query.split()) or "videos")

    if t != spoken and re.match(r"(?:search|google|look up|find)\b.*\bvideos?$", t):     # "... and search for a video"
        query = re.sub(r"^(?:search|google|look up|find)(?: for)?\b|\b(?:videos?|the|a|an)\b", " ", t)
        return _search("youtube", " ".join(query.split()) or "videos")

    folder = new_folder(text.strip())
    if folder:
        return folder

    # --- YouTube ---
    m = re.match(r"^(?:play|watch)\s+(.+?)\s+on\s+youtube$", t)
    if m:
        return _search("youtube", m.group(1))
    m = re.match(r"^(?:search\s+)?(?:on\s+)?youtube\s+(?:for\s+)?(.+)$", t) or \
        re.match(r"^search\s+(?:for\s+)?(.+?)\s+on\s+youtube$", t)
    if m:
        return _search("youtube", m.group(1))

    # --- Google ---
    m = re.match(r"^(?:search|google|look up|find)\s+(?:on\s+google\s+)?(?:for\s+)?(.+?)(?:\s+on\s+google)?$", t)
    if m and m.group(1) not in ("google",):
        return _search("google", m.group(1))

    # --- volume / media ---  (never for a sentence about a folder or file, and never for "don't ...")
    if re.search(r"\b(?:folders?|files?|directory)\b|^(?:don't|dont|do not|never)\b", t) and not re.match(r"(?:open|launch|start|run|go to|show|play|watch|type|write)\b", t):
        return Action("unknown", t, f"Didn't understand: '{t}'")
    if re.search(r"\b(?:volume up|louder|increase (?:the )?volume|turn (?:it|the volume) up)\b", t):
        return Action("keys", "volume_up", "Volume up")
    if re.search(r"\b(?:volume down|quieter|decrease (?:the )?volume|lower (?:the )?volume|turn (?:it|the volume) down)\b", t):
        return Action("keys", "volume_down", "Volume down")
    if re.search(r"\b(?:mute|unmute)\b", t):
        return Action("keys", "mute", "Mute / unmute")
    if re.fullmatch(r"(?:pause|play|resume|pause music|play music|pause the video|play the video)", t):
        return Action("keys", "play_pause", "Play / pause")
    wanted = open_file(t)
    if wanted:
        return wanted
    if re.fullmatch(r"(?:next|next song|next track|skip|skip song)", t):
        return Action("keys", "next", "Next track")
    if re.fullmatch(r"(?:previous|previous song|previous track|go back a song)", t):
        return Action("keys", "previous", "Previous track")

    # --- window / screen ---
    if re.search(r"\b(?:show (?:the )?desktop|minimi[sz]e (?:everything|all))\b", t):
        return Action("keys", "show_desktop", "Show desktop")
    if re.fullmatch(r"(?:(?:now|then|and|just|quickly) )*(?:(?:take|grab|capture|make|get|do|snap|press)(?: me)?(?: (?:a|an|another|one|the|new|more))* )?(?:screen ?shots?|snips?|snipping|screen ?grab|screen capture)"
                    r"(?: (?:of|from) (?:this|it|that|my screen|the screen|this (?:screen|page|window)|the (?:page|window)))?(?: (?:now|please|again))*|(?:capture|snip|screenshot) (?:this|it|that|my screen|the screen)", t):
        return Action("keys", "screenshot", "Screenshot (snipping)")
    if re.search(r"\block (?:the |my )?(?:computer|pc|laptop|screen)\b", t) or t == "lock":
        return Action("lock", say="Lock the PC")
    if re.fullmatch(r"(?:close (?:this|the|this window|the window|window|it)|close)", t):
        return Action("keys", "close_window", "Close the active window")
    if re.fullmatch(r"(?:switch (?:window|windows|app)|alt tab)", t):
        return Action("keys", "alt_tab", "Switch window")
    m = re.fullmatch(r"(?:(?:open|create|make|add|start|get)(?: me)?(?: up)? )?(?:a |the |another |one more )?new tab"
                     r"(?: (?:on|in) (?:the |my )?(?:google )?(?:chrome|edge|browser))?(?: (?:and|then)(?: (.+))?)?", t)
    if m:
        then = re.match(r"(?:search(?: for)?|google|look up|find) (.+)", m.group(1) or "")
        if then:
            return _search("google", then.group(1))          # a search opens in its own new tab
        return Action("keys", "new_tab", "New tab")

    # --- type something ---
    m = re.match(r"^(?:type|write)\s+(.+)$", text.strip(), flags=re.I)
    if m:
        return Action("type", m.group(1).strip(), f"Type: {m.group(1).strip()}")

    # --- open / launch ---
    m = re.match(r"^(?:open|launch|start|run|go to|show me|show)\s+(?:the\s+|my\s+)?(.+?)(?:\s+app)?$", t)
    if m:
        name = m.group(1).strip()
        name = re.sub(r"\s+(?:website|site|web)$", "", name)
        if name == "claude" and not re.search(r"\b(?:website|site|web)\b", t):
            app_id = store_app(name)
            if app_id:
                return Action("app", f"explorer shell:AppsFolder\\{app_id}", "Open Claude")
        if name in sites:
            return Action("url", sites[name], f"Open {name}")
        if name in apps:
            return Action("app", apps[name], f"Open {name}")
        # spoken web address: "github dot com", "example.com"
        spoken = re.sub(r"\s+dot\s+", ".", name).replace(" ", "")
        if re.fullmatch(r"[a-z0-9\-]+(\.[a-z0-9\-]+)+(/\S*)?", spoken):
            return Action("url", "https://" + spoken, f"Open {spoken}")
        wanted = re.sub(r"\s+(?:folder|directory)$|^(?:folder|directory)\s+", "", name)
        if wanted != name:                      # "open my PLAN folder"
            folder = find_folder(wanted)
            if folder:
                return Action("shortcut", str(folder), f"Open {folder.name} folder")
            return Action("unknown", name, f"Couldn't find an app called '{name}'")
        lnk = find_shortcut(name)
        if lnk:
            return Action("shortcut", str(lnk), f"Open {lnk.stem}")
        close = difflib.get_close_matches(name, list(sites) + list(apps), n=1, cutoff=0.8)
        if close:
            c = close[0]
            return Action("url", sites[c], f"Open {c}") if c in sites else Action("app", apps[c], f"Open {c}")
        folder = find_folder(name)
        if folder:
            return Action("shortcut", str(folder), f"Open {folder.name} folder")
        return Action("unknown", name, f"Couldn't find an app called '{name}'")

    return Action("unknown", t, f"Didn't understand: '{t}'")


# ---------------------------------------------------------------- executing

def run(action: Action) -> bool:
    from pynput.keyboard import Controller, Key

    kb = Controller()

    def combo(*keys):
        for k in keys:
            kb.press(k)
        for k in reversed(keys):
            kb.release(k)

    k = action.kind
    if k == "url":
        import tabs
        tabs.open_url(action.target)
    elif k == "app":
        # "start" resolves App Paths (chrome, code, msedge) and URI schemes (ms-settings:)
        parts = action.target.split(" ", 1)
        args = ["cmd", "/c", "start", "", parts[0]] + ([parts[1]] if len(parts) > 1 else [])
        subprocess.Popen(args, creationflags=subprocess.CREATE_NO_WINDOW)
    elif k == "file":
        os.startfile(action.target)          # files.py only ever returns media and documents
    elif k == "shortcut":
        os.startfile(action.target)
    elif k == "folder":
        Path(action.target).mkdir(exist_ok=True)     # never touches a folder that is already there
    elif k == "lock":
        subprocess.Popen(["rundll32.exe", "user32.dll,LockWorkStation"])
    elif k == "keys":
        t = action.target
        if t == "volume_up":
            for _ in range(5):
                combo(Key.media_volume_up)
        elif t == "volume_down":
            for _ in range(5):
                combo(Key.media_volume_down)
        elif t == "mute":
            combo(Key.media_volume_mute)
        elif t == "play_pause":
            combo(Key.media_play_pause)
        elif t == "next":
            combo(Key.media_next)
        elif t == "previous":
            combo(Key.media_previous)
        elif t == "show_desktop":
            combo(Key.cmd, "d")
        elif t == "screenshot":
            combo(Key.cmd, Key.shift, "s")
        elif t == "close_window":
            combo(Key.alt, Key.f4)
        elif t == "alt_tab":
            combo(Key.alt, Key.tab)
        elif t == "new_tab":
            browser = windows.find("chrome") or windows.find("edge")
            if not browser:
                webbrowser.open("about:blank")
            elif windows.focus(browser):
                combo(Key.ctrl, "t")
            else:
                return False
        else:
            return False
    elif k == "type":
        from paster import paste_text
        paste_text(action.target)
    else:
        return False
    return True
