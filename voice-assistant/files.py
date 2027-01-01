"""Find one of your files by the way you say it: "the holiday part 1 video in downloads".

Only documents, pictures, music and video are ever opened by voice, never programs or scripts.
"""

from __future__ import annotations

import difflib
import os
import re
from pathlib import Path

KINDS = {
    "video": {".mp4", ".mkv", ".mov", ".avi", ".webm", ".wmv", ".m4v"},
    "audio": {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac"},
    "picture": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic"},
    "document": {".pdf", ".docx", ".doc", ".pptx", ".ppt", ".xlsx", ".xls", ".txt", ".md", ".csv", ".pkt"},
}
KINDS["media"] = KINDS["video"] | KINDS["audio"]
SAFE = set().union(*KINDS.values())
WORDS = {"video": "video", "movie": "video", "clip": "video", "film": "video", "song": "audio", "audio": "audio",
         "recording": "audio", "photo": "picture", "picture": "picture", "image": "picture", "pic": "picture", "screenshot": "picture",
         "document": "document", "pdf": "document", "presentation": "document", "slides": "document",
         "file": None}
PLACE = re.compile(r"\b(?:from|in|inside|on|of|at)\s+(?:the\s+|my\s+)?(downloads?|documents?|desktop)(?:\s+folder)?\b")
NUMBERS = {w: str(n) for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve "
                                           "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
NEWEST = {"latest", "newest", "last", "recent"}
DROP = {"the", "a", "an", "my", "that", "this", "called", "named", "name", "folder", "downloaded", "download"}


def parse_request(t: str) -> tuple[list[str], str | None, str | None] | None:
    """(name words, kind, folder) when `t` asks for a file, else None. `t` is normalised text."""
    m = re.match(r"(?:open|play|watch|show me|show|start)\s+(.+)$", t)
    if not m or re.search(r"\bfile (?:explorer|manager)\b", t):
        return None
    rest = m.group(1)
    place = PLACE.search(rest)
    folder = None
    if place:
        folder = {"download": "downloads", "document": "documents"}.get(place.group(1), place.group(1))
        rest = rest[:place.start()] + " " + rest[place.end():]
    kind, words, said_type = None, [], False
    for word in re.findall(r"[a-z0-9']+", rest):
        if word in WORDS:
            kind, said_type = WORDS[word] or kind, True
        elif word not in DROP:
            words.append(NUMBERS.get(word, word))
    if not (said_type or folder or m.group(0).startswith("play ") and len(words) > 1) or not (words or said_type):
        return None                                  # "open my downloads folder" is about the folder itself
    if kind is None and re.match(r"(?:play|watch)\b", t):
        kind = "media"                               # you can't play a cover picture
    return words, kind, folder


def _squash(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _files(root: Path, depth: int = 2):
    try:
        entries = list(os.scandir(root))
    except OSError:
        return
    for e in entries:
        if e.name.startswith((".", "~")):
            continue
        if e.is_dir(follow_symlinks=False):
            if depth > 1 and e.name.lower() not in ("node_modules", "__pycache__", "venv", "site-packages", "appdata"):
                yield from _files(Path(e.path), depth - 1)
        elif os.path.splitext(e.name)[1].lower() in SAFE:
            yield e


def find(words: list[str], kind: str | None, roots: list[Path]) -> Path | None:
    """Near the top first; the whole of every folder only when it isn't there."""
    return _find(words, kind, roots, 2) or _find(words, kind, roots, 7)


def _find(words: list[str], kind: str | None, roots: list[Path], depth: int) -> Path | None:
    newest = bool(NEWEST & set(words))
    words = [w for w in words if w not in NEWEST]
    want, numbers = "".join(words), [w for w in words if w.isdigit()]
    if not want and not newest:
        return None
    best = []
    for root in roots:
        for e in _files(root, depth):
            stem, ext = os.path.splitext(e.name)
            if kind and ext.lower() not in KINDS[kind]:
                continue
            have = re.findall(r"[a-z0-9]+", stem.lower())
            if any(n not in have for n in numbers):              # "part 1" is never "part 2"
                continue
            if not want:
                score = 1.0
            else:
                hit = sum(1 for w in words if w in _squash(stem)) / len(words)
                close = difflib.SequenceMatcher(None, want, _squash(stem)).ratio()
                score = max(close, 1 if hit == 1 else 0.8 if hit >= 0.74 else 0)
            if score >= (0.78 if depth < 3 else 0.86):     # a clear match or none: never just something that looks a bit like it
                best.append((round(score, 2), e.stat().st_mtime, e.path))
    if not best:
        return None
    best.sort(key=lambda x: (x[1], x[0]) if newest else (x[0], x[1]), reverse=True)
    return Path(best[0][2])


# ------------------------------------------------------- "list all the folders on my desktop"
ROOTS = {"desktop": "desktop", "documents": "documents", "document": "documents", "downloads": "downloads", "download": "downloads",
         "pictures": "pictures", "photos": "pictures", "music": "music", "videos": "videos"}
GROUPS = {"folder": "folders", "directory": "folders", "directories": "folders", "file": "files", "document": "document",
          "pdf": ".pdf", "photo": "picture", "picture": "picture", "image": "picture", "screenshot": "picture", "video": "video",
          "movie": "video", "song": "audio", "recording": "audio", "shortcut": ".lnk", "icon": "all", "item": "all",
          "thing": "all", "stuff": "all", "everything": "all", "content": "all"}
_THING = r"(folders?|director(?:y|ies)|files?|documents?|pdfs?|photos?|pictures?|images?|screenshots?|videos?|movies?|songs?" \
         r"|recordings?|shortcuts?|icons?|items?|things?|stuff|everything|contents?)"
_ROOT = r"(desktop|documents?|downloads?|pictures|photos|music|videos)"
_NOT_LISTING = re.compile(
    r"^(?:type|write|say|search|google|note|add|put|remember|remind|play|research|translate)\b"
    r"|\b(?:create|delete|remove|erase|move|copy|rename|tidy|clean|organi[sz]e|sort|summari[sz]e|find|send|zip|upload|share|close)\b"
    r"|\b(?:make|new) (?:a |an |me a )?(?:new )?(?:folder|file)\b|\bhow (?:do|to|can|does)\b|\b(?:python|linux|code|explain|session|"
    r"do you see|youtube|google|whatsapp)\b")


def _heard_place(t: str) -> str:
    """'desktop' is often written down as something else."""
    t = re.sub(r"\b(?:desk ?tops?|dextop|desk ?stop|death ?top|test ?top|deck ?top|desktop's)\b", "desktop", t)
    return re.sub(r"\b(on|in|with|from|at) (my|the) (?:texture|desk|textile|laptop screen)\b", r"\1 \2 desktop", t)


def listing(text: str) -> tuple[str, str | None] | None:
    """(what to list, where) for "list all the folders on my desktop", however it is said; else None.

    what: folders, files, all, a kind of file, or an ending. where: a name in ROOTS, another folder's name, or None.
    """
    t = re.sub(r"\s+", " ", re.sub(r"[^\w\s']", " ", text.lower())).strip()
    t = _heard_place(t)
    if _NOT_LISTING.search(t):
        return None
    named = re.search(r"\b(?:in|inside|from|of|on|under)(?: my| the)? (?!all\b|my\b|the\b)([\w' -]{2,40}?) (?:folder|directory)\b", t)
    place = re.search(r"\b(?:in|on|inside|from|of|with|at|to|under)(?: my| the| this)? " + _ROOT + r"(?: folder)?\b", t)
    where = None
    if place:
        where = ROOTS[place.group(1)]
    elif named and not re.search(r"\b(?:which|what|folders?|files?|them|that|this|each|every)\b", named.group(1)):
        where = ROOTS.get(named.group(1), named.group(1))
    rest = t[:place.start()] + " " + t[place.end():] if place else t
    if not place and where:
        rest = t[:named.start()] + " " + t[named.end():]
    wants = re.search(r"(?<!my )(?<!the )(?<!to do )(?<!shopping )\blist\b(?! of my)|\b(?:make|give)(?: me)? a list\b|\bhow many\b|\bcount\b|\bshow\b|\bsee\b|"
                      r"\bview\b|\bdisplay\b|\bread out\b|\btell me\b|\bgive me\b|\bname\b|\bwhat(?:'s|s)?\b|\bwhich\b", rest)
    if not wants:
        return None
    thing = re.search(r"\b" + _THING + r"\b", rest)
    if thing:
        word = thing.group(1)
        what = GROUPS.get(word) or GROUPS.get(word.rstrip("s"), "all")
        one = word in ("folder", "directory", "file", "document", "pdf", "photo", "picture", "image", "screenshot", "video",
                       "movie", "song", "recording", "shortcut", "icon", "item", "thing")
        if one and not re.search(r"\blist\b|\ball\b|\bexists?\b|\bhow many\b", rest):
            return None                                       # "show me the report file on my desktop" is one file
        if re.search(r"\b(?:latest|newest|last|recent)\b", rest) or re.search(r"\b(?:called|named)\b", rest):
            return None
        if where:
            return what, where
        if what in ("folders", "files") and re.fullmatch(
                r"(?:(?:i (?:want|need|would like) to|i wanna|let me|can you|could you|please|just|open|and) )*(?:list|show|see|view|display|tell|give|name|what|which|how many|count)"
                r"(?: (?:me|all|of|out|my|the|are|list|a))* (?:folders?|files?|directories)(?: (?:do )?(?:i have|there are|are there|exist|i've got))?"
                r"(?: on (?:my|this) (?:laptop|computer|pc))?(?: please| now)?", t):
            return what, None
        return None
    if where and re.search(r"\bwhat(?:'s| is|s| all is| do i have| have i got| things are)\b|\blist\b", rest):
        return "all", where                                   # "what's on my desktop"
    bare = re.fullmatch(r"(?:please )?list (?:out )?(?:all )?(?:my |the )?" + _ROOT + r"(?: folder)?", t)
    return ("all", ROOTS[bare.group(1)]) if bare else None


def contents(folder: Path, what: str) -> tuple[list[Path], list[Path]]:
    """(folders, files) in `folder` that match, in the order Windows would show them. Hidden things are left out."""
    folders, found = [], []
    for e in os.scandir(folder):
        try:
            if e.stat(follow_symlinks=False).st_file_attributes & 0x6:          # hidden or system
                continue
            is_dir = e.is_dir()
        except OSError:
            continue
        if e.name.startswith("."):
            continue
        ext = os.path.splitext(e.name)[1].lower()
        if is_dir and what in ("folders", "all"):
            folders.append(Path(e.path))
        elif not is_dir and (what in ("files", "all") or ext == what or ext in KINDS.get(what, ())):
            found.append(Path(e.path))

    def order(p: Path):
        return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", p.name.lower())]
    return sorted(folders, key=order), sorted(found, key=order)
