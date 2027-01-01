"""Carries out the planner's steps. Nothing here deletes, overwrites or sends without your yes."""

from __future__ import annotations

import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

import commands
import files
import pages
import places
import power
import windows

SEARCH = {"google": "https://www.google.com/search?q={}", "youtube": "https://www.youtube.com/results?search_query={}",
          "wikipedia": "https://en.wikipedia.org/w/index.php?search={}", "amazon": "https://www.amazon.com/s?k={}",
          "github": "https://github.com/search?q={}", "maps": "https://www.google.com/maps/search/{}"}
PAGES = {"wifi": "network-wifi", "bluetooth": "bluetooth", "display": "display", "sound": "sound",
         "battery": "powersleep", "apps": "appsfeatures", "updates": "windowsupdate",
         "notifications": "notifications", "personalization": "personalization", "background": "personalization-background"}
KEYS = {"enter", "escape", "tab", "space", "f5", "alt+left", "alt+right", "page_up", "page_down", "home", "end"} | {f"ctrl+{k}" for k in "acvxsflntwz"}
# files Buddy may create: notes, documents and source code, never anything Windows would run on a double click
NEW_FILES = {".txt", ".md", ".py", ".html", ".css", ".json", ".csv", ".c", ".cpp", ".h", ".java", ".ts", ".tsx",
             ".sql", ".xml", ".yaml", ".yml", ".log", ".rtf"}
CHAT_APPS = re.compile(r"whatsapp|discord|slack|teams|telegram|messenger|claude|instagram|outlook|mail", re.I)


class Failed(Exception):
    """Carries the sentence to say when a step can't be done."""


def _safe_name(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|&^%]', " ", name)
    return re.sub(r"\s+", " ", name).strip(" .")[:80]


def _where(value) -> str:
    v = str(value or "desktop").lower().rstrip("s")
    return {"download": "downloads", "document": "documents"}.get(v, "desktop")


def first_video(query: str) -> str | None:
    """The first real YouTube result for `query`."""
    url = SEARCH["youtube"].format(urllib.parse.quote_plus(query))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            page = r.read(3_000_000).decode("utf-8", "replace")
    except OSError:
        return None
    m = re.search(r'"videoRenderer":\{"videoId":"([\w-]{11})"', page)
    return f"https://www.youtube.com/watch?v={m.group(1)}" if m else None


def open_target(target: str, cfg: dict) -> str:
    name = target.lower().strip()
    name = re.sub(r"^(?:the|my)\s+|\s+(?:app|application|website|folder)$", "", name)
    if re.search(r"\b(?:folder|directory)\b", target, re.I) or name in (*places.MAIN, *places.SAME):
        opened = places.show(name)
        if opened:
            return opened
        raise Failed(f"I can't find a folder called {name} on this laptop.")
    page = pages.asked(f"open {target}")
    if page:
        webbrowser.open(page[0])
        return page[1]
    if re.fullmatch(r"https://[\w-]+(?:\.[\w-]+)+(?:/[\w./?=&%#@+~-]*)?", target.strip()):
        webbrowser.open(target.strip())
        return f"Opened {target.strip().split('/')[2].removeprefix('www.')}."
    running = windows.find(name)
    if running and windows.focus(running):
        return f"{running['app']} is up."
    sites = cfg.get("sites", {})
    if name in sites:
        webbrowser.open(sites[name])
        return f"Opened {name}."
    action = commands.parse(f"open {name}", cfg)
    if action.kind != "unknown" and commands.run(action):
        end = time.time() + 8
        while time.time() < end and action.kind != "url" and not windows.find(name):
            time.sleep(0.3)
        win = windows.find(name)
        if win:
            windows.focus(win)
        return f"Opened {target}."
    if re.fullmatch(r"[\w-]+(?:\.[\w-]+)+(?:/\S*)?", name):
        webbrowser.open("https://" + name)
        return f"Opened {name}."
    opened = places.show(name)
    if opened:
        return opened
    raise Failed(f"I couldn't find {target} on this laptop.")


def create_folder(step: dict) -> tuple[str, Path | None]:
    name, where = _safe_name(str(step.get("name", ""))), _where(step.get("where"))
    if not name:
        raise Failed("What should I call the folder?")
    path = commands.user_folder(where) / name
    if path.exists():
        return f"You already have {name} on your {where}.", None
    path.mkdir()
    return f"Created the folder {name} in {where}.", path


def create_file(step: dict) -> tuple[str, Path | None]:
    name, where = _safe_name(str(step.get("name", ""))), _where(step.get("where"))
    if not name:
        raise Failed("What should I call the file?")
    if not Path(name).suffix:
        name += ".txt"
    if Path(name).suffix.lower() not in NEW_FILES:
        raise Failed(f"I don't create {Path(name).suffix} files.")
    path = commands.user_folder(where) / name
    if path.exists():
        return f"{name} is already there, so I left it as it is.", None
    path.write_text(str(step.get("content") or ""), encoding="utf-8")
    return f"Created {name} on your {where}.", path


def vscode(step: dict) -> str:
    exe = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Microsoft VS Code/Code.exe"
    if not exe.exists():
        exe = Path(r"C:\Program Files\Microsoft VS Code\Code.exe")
    if not exe.exists():
        raise Failed("I couldn't find VS Code.")
    target, new = _safe_name(str(step.get("target") or "")), _safe_name(str(step.get("new_file") or ""))
    path = None
    if target:
        path = commands.find_folder(target)
        if not path:
            roots = [commands.user_folder(w) for w in ("desktop", "documents", "downloads")]
            path = files.find(target.lower().split(), None, roots)
        if not path:
            raise Failed(f"I couldn't find {target} to open in VS Code.")
    args = [str(exe)] + ([str(path)] if path else [])
    if new:
        if Path(new).suffix.lower() not in NEW_FILES:
            raise Failed(f"I don't create {Path(new).suffix or 'that kind of'} file.")
        file = (path if path and path.is_dir() else commands.user_folder("desktop")) / new
        if not file.exists():
            file.write_text("", encoding="utf-8")
        args.append(str(file))
    subprocess.Popen(args)
    end = time.time() + 10
    while time.time() < end and not windows.find("vs code"):
        time.sleep(0.3)
    win = windows.find("vs code")
    if win:
        windows.focus(win)
    return "Opened VS Code" + (f" with {new}" if new else f" with {path.name}" if path else "") + "."


def open_path(path: Path) -> str:
    """Documents, pictures, music and video open; anything else (it could be a program) is only shown in its folder."""
    if path.suffix.lower() in files.SAFE:
        os.startfile(path)
        return f"Opening {path.stem[:60]}."
    subprocess.Popen(["explorer", "/select,", str(path)])
    return f"Here is {path.name[:60]}, in its folder."


def open_file(step: dict) -> str:
    words = [files.NUMBERS.get(w, w) for w in re.findall(r"[a-z0-9']+", str(step.get("name") or "").lower())
             if w not in files.DROP and w not in files.WORDS]
    if step.get("newest"):
        words.append("latest")
    kind = step.get("kind") if step.get("kind") in files.KINDS else None
    place = str(step.get("folder") or "")
    home = places.folder(place) if place and place.lower() != "null" else None
    shot = re.search(r"screen ?shot", f"{step.get('name') or ''} {place}", re.I)
    if (step.get("newest") or not words and (shot or home)) and not [w for w in words if w not in ("latest", "screenshot", "screenshots", "screen", "shot")]:
        path = places.newest("screenshot" if shot else {"audio": "song", None: "file"}.get(kind, kind), None if shot or not home else place)
    else:
        path = files.find(words, kind, [home] if home else [commands.user_folder(f) for f in places.MAIN])
    if not path:
        named = str(step.get("name") or "")
        raise Failed(f"I couldn't find a {kind or 'file'}{' called ' + named if named else ''}.")
    return open_path(path)


def system(what: str) -> str:
    if what in ("minimize", "maximize"):
        import ctypes
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        ctypes.windll.user32.ShowWindow(ctypes.c_void_p(hwnd), 6 if what == "minimize" else 3)
        return "Done."
    if what == "lock":
        commands.run(commands.Action("lock", say=""))
        return "Locking."
    if what not in ("volume_up", "volume_down", "mute", "play_pause", "next", "previous", "screenshot",
                    "show_desktop", "close_window"):
        raise Failed("I can't do that one yet.")
    commands.run(commands.Action("keys", what, ""))
    return "Done."
