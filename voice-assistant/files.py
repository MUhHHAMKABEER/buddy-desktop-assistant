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
         "recording": "audio", "photo": "picture", "picture": "picture", "image": "picture", "pic": "picture",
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
            if depth > 1:
                yield from _files(Path(e.path), depth - 1)
        elif os.path.splitext(e.name)[1].lower() in SAFE:
            yield e


def find(words: list[str], kind: str | None, roots: list[Path]) -> Path | None:
    newest = bool(NEWEST & set(words))
    words = [w for w in words if w not in NEWEST]
    want, numbers = "".join(words), [w for w in words if w.isdigit()]
    if not want and not newest:
        return None
    best = []
    for root in roots:
        for e in _files(root):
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
                score = max(close, hit if hit == 1 else hit * 0.8)
            if score >= 0.6:
                best.append((round(score, 2), e.stat().st_mtime, e.path))
    if not best:
        return None
    best.sort(key=lambda x: (x[1], x[0]) if newest else (x[0], x[1]), reverse=True)
    return Path(best[0][2])
