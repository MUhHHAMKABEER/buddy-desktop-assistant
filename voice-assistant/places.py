"""Your folders and newest files, by the way you say them: "the screenshot folder", "my latest screenshot", "the last thing I downloaded".

All worked out on this laptop. Nothing is sent anywhere, and nothing is ever moved or changed.
"""

from __future__ import annotations

import difflib
import os
import re
import threading
import time
from pathlib import Path

import commands
import files

SKIP = {"node_modules", "appdata", "__pycache__", "venv", "site-packages", "dist", "build", "$recycle.bin"}
MAIN = ("desktop", "documents", "downloads", "pictures", "videos", "music")
SHELL = {"recyclebin": ("shell:RecycleBinFolder", "the recycle bin"), "trash": ("shell:RecycleBinFolder", "the recycle bin"),
         "bin": ("shell:RecycleBinFolder", "the recycle bin"), "thispc": ("shell:MyComputerFolder", "This PC"),
         "mycomputer": ("shell:MyComputerFolder", "This PC"), "mypc": ("shell:MyComputerFolder", "This PC"),
         "fileexplorer": ("shell:MyComputerFolder", "File Explorer")}
SAME = {"document": "documents", "download": "downloads", "picture": "pictures", "photo": "pictures", "photos": "pictures", "image": "pictures",
        "images": "pictures", "video": "videos", "movies": "videos", "songs": "music", "home": "desktop"}
_lock = threading.Lock()
_known: tuple[float, list[Path]] = (0.0, [])


def squash(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def roots() -> list[Path]:
    out = []
    for m in MAIN:
        try:
            p = commands.user_folder(m)
            if p.exists():
                out.append(p)
        except OSError:
            continue
    return out


def folders(fresh: float = 60) -> list[Path]:
    """Every folder of yours, nearest to the top first. Half a second the first time, then remembered for a minute."""
    global _known
    with _lock:
        if time.time() - _known[0] < fresh and _known[1]:
            return _known[1]
        seen, out = set(), []
        level = [(p, 0) for p in [*roots(), Path.home()]]
        while level:
            below = []
            for p, deep in level:
                if str(p).lower() in seen:
                    continue
                seen.add(str(p).lower())
                out.append(p)
                if deep >= 5:
                    continue
                try:
                    for e in os.scandir(p):
                        if e.name.startswith((".", "$")) or e.name.lower() in SKIP or not e.is_dir(follow_symlinks=False) \
                                or e.stat(follow_symlinks=False).st_file_attributes & 0x2:
                            continue
                        below.append((Path(e.path), deep + 1))
                except OSError:
                    continue
            level = below
        _known = (time.time(), out)
        return out


def _said(name: str) -> str:
    """'the screen shot folder on my pc' -> 'screenshot'"""
    t = re.sub(r"\b(?:folders?|director(?:y|ies)|the|my|a|an|please|named|called)\b", " ", name.lower())
    t = re.sub(r"\b(?:on|in|from|of) (?:this |my )?(?:pc|laptop|computer|file explorer|explorer|files)\b", " ", t)
    return squash(t)


def folder(name: str) -> Path | None:
    """Your folder called `name`: exactly, then singular/plural, then a small slip of the speech recognition."""
    want = _said(name)
    want = squash(SAME.get(want, want))
    if len(want) < 2:
        return None
    if want in MAIN:
        return commands.user_folder(want)
    if m := re.fullmatch(r"(?:drive([a-z])|([a-z])drive)", want):
        drive = Path(f"{(m.group(1) or m.group(2)).upper()}:\\")
        return drive if drive.exists() else None
    mains, best = {str(r).lower() for r in roots()}, []
    for n, p in enumerate(folders()):
        have = squash(p.name)
        if not have:
            continue
        score = 1.0 if have == want else 0.97 if have.rstrip("s") == want.rstrip("s") else 0.0
        if not score:
            close = difflib.SequenceMatcher(None, want, have).ratio()
            score = close if close >= (0.8 if len(want) > 5 else 0.86) else 0.85 if len(want) >= 5 and have.startswith(want) else 0.0
        if score:
            inside = any(str(a).lower() in mains for a in p.parents)
            best.append((score, inside, -len(p.parts), -n, p))
    return max(best)[-1] if best else None


# ------------------------------------------------------- "my latest screenshot"
NEW = r"(?:latest|newest|last|most recent|recent|new)"
THING = {"screenshot": "picture", "screen shot": "picture", "snip": "picture", "screen recording": "video", "recording": "video", "screen record": "video",
         "download": None, "downloaded file": None, "picture": "picture", "photo": "picture", "image": "picture", "pic": "picture", "video": "video", "movie": "video",
         "song": "audio", "pdf": ".pdf", "document": "document", "word file": ".docx", "word document": ".docx", "powerpoint": ".pptx",
         "presentation": ".pptx", "slides": ".pptx", "excel file": ".xlsx", "spreadsheet": ".xlsx", "file": None}
_THINGS = "|".join(sorted((re.escape(k) for k in THING), key=len, reverse=True))
NEWEST = re.compile(rf"\b{NEW}\s+(?:\w+\s+)??({_THINGS})s?\b|\b({_THINGS})s?\s+(?:that )?(?:i|you) (?:just |last |recently )?(?:took|made|downloaded|saved|recorded)\b"
                    r"|\b(?:last|latest|newest) (?:thing|file) (?:that )?i (downloaded)\b|\bwhat did i (?:just |last )(?:download)()\b")
LOOK = re.compile(r"\b(?:check|read|describe|explain|summari[sz]e|look (?:at|into)|tell me (?:about|what)|what(?:'s|s| is| does| did)|understand)\b")
OTHER = re.compile(r"\b(?:delete|remove|send|share|upload|move|copy|rename|edit|email|attach|print|post|whatsapp|youtube|google|online|session|put|paste|convert|"
                   r"how (?:do|to|can)|news|channel|song (?:by|from)|on chrome|remind|take (?:a|another))\b")


def newest_asked(t: str) -> tuple[str, str | None, bool] | None:
    """(what, folder name or None, look inside it?) for "check my latest screenshot", "open the last pdf in downloads"."""
    t = re.sub(r"\bscreen shots?\b", "screenshot", t.lower())
    m = NEWEST.search(t)
    if not m or OTHER.search(t) or not re.search(r"\b(?:open|show|see|find|get|check|view|bring|pull|display|give|play|watch|where|want|can you|what did i)\b", t) and not LOOK.search(t):
        return None
    what = m.group(1) or m.group(2) or "download"
    if what in ("video", "movie", "song") and not re.search(r"\b(?:my|i|in|from|on my)\b", t):
        return None                                            # "play the latest video" is YouTube's business
    rest = t[m.end():]
    where = re.search(r"\b(?:in|from|inside|of|on)\s+(?:the |my )?([\w' -]{2,40}?)(?: folder)?(?: please)?$", rest)
    place = where.group(1) if where and not re.search(r"\b(?:pc|laptop|computer|explorer|screen|it|there)\b", where.group(1)) else None
    return what, place, bool(LOOK.search(t))


def newest(what: str, place: str | None = None) -> Path | None:
    """The newest file of that kind. Names are looked at, never the contents."""
    kind = THING.get(what)
    if place:
        home = folder(place)
        if not home:
            return None
        look_in = [(home, 3)]
    elif what in ("screenshot", "screen shot", "snip"):
        look_in = [(p, 1) for p in folders() if squash(p.name) in ("screenshots", "screenshot") and p.parent in (commands.user_folder("pictures"), Path.home())]
    elif "record" in what:
        look_in = [(p, 1) for p in folders() if re.search(r"screenrec|recordings?$|^captures$", squash(p.name)) and commands.user_folder("videos") in p.parents]
    elif what.startswith("download"):
        look_in = [(commands.user_folder("downloads"), 1)]
    else:
        look_in = [(p, 3) for p in roots()]
    best = (0.0, None)

    def go(p: Path, deep: int) -> None:
        nonlocal best
        try:
            entries = list(os.scandir(p))
        except OSError:
            return
        for e in entries:
            try:
                if e.name.startswith((".", "~")) or e.stat(follow_symlinks=False).st_file_attributes & 0x6:
                    continue
                if e.is_dir(follow_symlinks=False):
                    if deep > 1 and e.name.lower() not in SKIP:
                        go(Path(e.path), deep - 1)
                    continue
                ext = os.path.splitext(e.name)[1].lower()
                if ext in (".ini", ".tmp", ".part", ".crdownload", ".lnk") or kind and ext not in files.KINDS.get(kind, {kind}):
                    continue
                s = e.stat()
                when = max(s.st_mtime, s.st_ctime) if what.startswith("download") else s.st_mtime       # a download can keep an old date
                if when > best[0]:
                    best = (when, Path(e.path))
            except OSError:
                continue
    for p, deep in look_in:
        go(p, deep)
    return best[1]


# ------------------------------------------------------- "open the screenshot folder"
_LEAD = (r"(?:(?:please|now|okay|ok|so|and|then|just|no|buddy|hey|hey buddy|i said|i meant|i mean|can you|could you|will you|i want you to|i want to|i need to|"
         r"try to|go and|you have to|you need to)\s+)*")
_DO = r"(?:open(?: up)?|show(?: me)?|go (?:to|in|into|inside)|take me to|bring up|pull up|find(?: me)?|check|look (?:in|into|inside|at|for)|see|get(?: me)?(?: to)?|locate|search for)"
ASKS = [re.compile(p) for p in (
    rf"^{_LEAD}{_DO} (?:the |my |a |that )?(?:folder|directory) (?:named|called|of|for|with the name) (?P<n>.+?)$",
    rf"^{_LEAD}{_DO} (?:the |my |a |that )?(?P<n>[\w' .&-]+?) (?:folders?|directory)(?: for me| please| now| again)*$",
    rf"^{_LEAD}(?:in|inside|into|to|the|my)(?: (?:the|my))? (?P<n>[\w' .&-]+?) (?:folder|directory)$",
    rf"^{_LEAD}{_DO} (?:the |my )?(?P<n>(?:recycle bin|trash|this pc|my computer|my pc|file explorer|[a-z] drive|drive [a-z]|screenshots))$",
    r"\bthere(?:'s| is) a folder (?:in|on|inside) (?:my |the )?[\w ]+? (?:named|called) (?P<n>[\w' -]+?)$",
)]
_TAIL = re.compile(r"(?:,| )+(?:on|in|from|inside|using|with) (?:the |my |this )?(?:file explorer|files? manager|explorer|pc|laptop|computer|windows)$|"
                   r"(?:,| )+(?:not|don'?t (?:open|do|use)(?: it)?) (?:on|in|inside|with)? ?(?:the |my )?(?:claude|cloud|claud|chrome|browser|google)$")


def folder_asked(t: str) -> str | None:
    """The folder name in "open the screenshot folder", else None. `t` is normalised text."""
    t = re.sub(r"\s+", " ", t.lower()).strip(" .,!?")
    while (short := _TAIL.sub("", t)) != t:
        t = short.strip(" .,")
    if (m := ASKS[-1].search(t)) and not re.search(r"\b(?:create|make|delete|remove|rename|move|copy)\b", t):
        return m.group("n").strip()
    if re.search(r"\b(?:create|make|new|delete|remove|rename|move|copy|list|how many|which|what|vs ?code|visual studio|session|and|then)\b(?! open)", re.sub(rf"^{_LEAD}", "", t)):
        return None
    for p in ASKS:
        if m := p.search(t):
            name = m.group("n").strip()
            return None if re.fullmatch(r"(?:it|that|this|them|a|the|my|same|other|last|new|any|all|every)", name) else name
    return None


def show(name: str) -> str | None:
    """Opens that folder in File Explorer and says so; None when you have no such folder."""
    if special := SHELL.get(_said(name)):
        os.startfile(special[0])
        return f"Opened {special[1]}."
    p = folder(name)
    if not p:
        return None
    os.startfile(p)
    return f"Opened your {p.name or str(p)} folder."
