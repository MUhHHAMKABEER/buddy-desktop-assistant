"""What you copied, the last 30 things: text, links, pictures, files. "Show my clipboard", "paste the second one", "find the link I copied from Chrome".

It lives in this program's memory only: never written to a file, never logged, never sent anywhere, and gone when Buddy or the laptop restarts.
Left out: what an app marks as not to be kept (password managers do), what looks like a password, a key or a card number, and what Buddy
himself puts there for a moment to type for you.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import io
import os
import re
import threading
import time
from contextlib import contextmanager
from datetime import datetime

import picked

MOST, PICTURES, LONG, PAGE = 30, 8, 200_000, 7                # things kept; pictures among them; letters of one text; rows on a card
u, k32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
u.GetClipboardData.restype = k32.GlobalLock.restype = k32.GlobalAlloc.restype = u.SetClipboardData.restype = ctypes.c_void_p
k32.GlobalLock.argtypes = k32.GlobalUnlock.argtypes = k32.GlobalFree.argtypes = k32.GlobalSize.argtypes = [ctypes.c_void_p]
k32.GlobalSize.restype, k32.GlobalAlloc.argtypes = ctypes.c_size_t, [wt.UINT, ctypes.c_size_t]
u.SetClipboardData.argtypes, u.OpenClipboard.argtypes = [wt.UINT, ctypes.c_void_p], [ctypes.c_void_p]
u.CreateWindowExW.restype = ctypes.c_void_p
u.DestroyWindow.argtypes = [ctypes.c_void_p]
TEXT, DIB, FILES = 13, 8, 15
_KEEP_OUT = ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore")          # its being there is enough
_MAY = "CanIncludeInClipboardHistory"                          # a number: 0 is no
_own, _until = 0, 0.0


@contextmanager
def own():
    """Around what Buddy puts on the clipboard only for a moment: that is nothing you copied."""
    global _own, _until
    _own += 1
    try:
        yield
    finally:
        _own, _until = _own - 1, time.time() + 0.6


def _format(name: str) -> int:
    return u.RegisterClipboardFormatW(name)


@contextmanager
def _open(owner=None):
    for _ in range(12):                                        # another program may have it open
        if u.OpenClipboard(owner):
            break
        time.sleep(0.03)
    else:
        raise OSError("the clipboard is in use")
    try:
        yield
    finally:
        u.CloseClipboard()


def _bytes(kind: int) -> bytes | None:
    handle = u.GetClipboardData(kind)
    at = handle and k32.GlobalLock(handle)
    if not at:
        return None
    try:
        return ctypes.string_at(at, k32.GlobalSize(handle))
    finally:
        k32.GlobalUnlock(handle)


def read() -> dict | None:
    """What is on the clipboard now: {"kind": "text" "link" "picture" "files", ...}, None for nothing or what must not be kept."""
    if any(u.IsClipboardFormatAvailable(_format(x)) for x in _KEEP_OUT):
        return None
    with _open():
        if u.IsClipboardFormatAvailable(_format(_MAY)) and not any((_bytes(_format(_MAY)) or b"\1")[:4]):
            return None
        raw = _bytes(TEXT) if u.IsClipboardFormatAvailable(TEXT) else None
    if raw:
        text = raw.decode("utf-16-le", "replace").split("\0")[0]
        if not text.strip() or len(text) > LONG or picked.secret(text):
            return None
        return {"kind": "link" if re.fullmatch(r"(?:https?://|www\.)\S+", text.strip()) else "text", "text": text}
    if u.IsClipboardFormatAvailable(FILES) or u.IsClipboardFormatAvailable(DIB):
        from PIL import Image, ImageGrab
        got = ImageGrab.grabclipboard()
        if isinstance(got, list):
            return {"kind": "files", "paths": [str(x) for x in got]} if got else None
        if isinstance(got, Image.Image) and got.width * got.height <= 40_000_000:
            out, small = io.BytesIO(), got.convert("RGB")
            small.save(out, "PNG", compress_level=1)
            size = small.size
            small.thumbnail((240, 160))
            return {"kind": "picture", "png": out.getvalue(), "size": size, "small": small}
    return None


def write(one: dict) -> None:
    """Puts it back on the clipboard."""
    if "text" in one:
        import pyperclip
        pyperclip.copy(one["text"])
        return
    if one["kind"] == "files":
        kind, data = FILES, (20).to_bytes(4, "little") + bytes(12) + (1).to_bytes(4, "little") + ("\0".join(one["paths"]) + "\0\0").encode("utf-16-le")
    else:
        from PIL import Image
        out = io.BytesIO()
        Image.open(io.BytesIO(one["png"])).save(out, "BMP")
        kind, data = DIB, out.getvalue()[14:]
    owner = u.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, None, None, None, None)
    try:
        with _open(owner):
            u.EmptyClipboard()
            handle = k32.GlobalAlloc(2, len(data))
            ctypes.memmove(k32.GlobalLock(handle), data, len(data))
            k32.GlobalUnlock(handle)
            if not u.SetClipboardData(kind, handle):
                k32.GlobalFree(handle)
                raise OSError("Windows did not take it")
    finally:
        u.DestroyWindow(owner)


def same(a: dict, b: dict) -> bool:
    return a["kind"] == b["kind"] and all(a.get(x) == b.get(x) for x in ("text", "png", "paths"))


def title(one: dict) -> str:
    """One line of it."""
    if "text" in one:
        return " ".join(one["text"][:400].split())
    if one["kind"] == "files":
        return os.path.basename(one["paths"][0].rstrip("\\/")) + (f" and {len(one['paths']) - 1} more" if len(one["paths"]) > 1 else "")
    return "Picture, {} x {}".format(*one["size"])


def ago(seconds: float) -> str:
    return "just now" if seconds < 60 else f"{int(seconds // 60)} min ago" if seconds < 3600 else f"{int(seconds // 3600)} h ago"


class Clips:
    """The list, newest first. `run` looks twice a second whether something new was copied; that is one cheap question to Windows."""

    def __init__(self, log=print, front=lambda: "") -> None:
        self.list, self.log, self.front, self.n, self.on, self.lock = [], log, front, 0, True, threading.Lock()
        self.seen = u.GetClipboardSequenceNumber()

    def run(self) -> None:
        while True:
            time.sleep(0.5)
            try:
                self.look()
            except Exception as e:                             # never the words of the error: they could hold what was copied
                self.log(f"Clipboard: {type(e).__name__}")

    def look(self) -> None:
        now = u.GetClipboardSequenceNumber()
        if now == self.seen:
            return
        if _own or time.time() < _until:                       # Buddy is typing for you
            self.seen = now
            return
        app = self.front()
        time.sleep(0.15)                                       # programs put several forms of it there, one after the other
        if _own:
            return
        self.seen = u.GetClipboardSequenceNumber()
        one = read() if self.on else None
        if one and not _own:
            self.add({**one, "app": app})

    def add(self, one: dict) -> None:
        with self.lock:
            old = next((x for x in self.list if same(x, one)), None)      # copied again: up it goes, no second entry
            if old:
                self.list.remove(old)
                one["app"] = old["app"]
            self.list.insert(0, {**one, "at": time.time()})
            pictures = [x for x in self.list if x["kind"] == "picture"]
            for x in pictures[PICTURES:]:
                self.list.remove(x)
            del self.list[MOST:]
            self.n += 1

    def drop(self, one: dict) -> None:
        with self.lock:
            self.list = [x for x in self.list if x is not one]
            self.n += 1

    def clear(self) -> list:
        with self.lock:
            old, self.list = self.list, []
            self.n += 1
        return old

    def back(self, old: list) -> None:
        with self.lock:
            self.list = (self.list + old)[:MOST]
            self.n += 1


_LEAD = r"(?:(?:please|can you|could you|buddy|now|and|then|okay) )*"
_I = r"(?: (?:that |which )?i(?:'ve| have)?(?: just)? copied)"
_WHEN = r"(?: (?:today|earlier|before|so far|recently|this morning|until now))"
_WHAT = {"link": "link", "url": "link", "address": "link", "picture": "picture", "photo": "picture", "image": "picture", "screenshot": "picture", "file": "files", "folder": "files", "text": "text", "sentence": "text", "paragraph": "text"}
_KIND = "|".join(_WHAT)
_COUNT = {w: i + 1 for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth".split())} | {w: i + 1 for i, w in enumerate("one two three four five six seven eight nine ten".split())} \
    | {"1st": 1, "2nd": 2, "3rd": 3, **{f"{i}th": i for i in range(4, 31)}, **{str(i): i for i in range(1, 31)}}
_N = "|".join(sorted(_COUNT, key=len, reverse=True))
_ONE = rf"(?:(?:the )?(?P<last>last|latest|newest|previous)(?: (?P<k1>{_KIND}|one|thing))?{_I}?|(?:the )?(?P<nth>{_N})(?: (?P<k2>{_KIND}|one|thing))?{_I}?|(?:the )?(?:number|entry) (?P<n>{_N})|(?:the )?(?P<k3>{_KIND}){_I}" \
       rf"|(?:what|the thing|the one){_I}(?P<before> (?:before(?: (?:that|this))?|earlier|previously))|(?:the )?one before(?: (?:that|this))?(?P<b2>))"
SHOW = re.compile(rf"{_LEAD}(?:(?:show|open|see|list|give|display)(?: me)?(?: (?:my|the|all))* (?:clipboard(?: history)?|copied (?:things|texts?|stuff|items|links)|(?:everything|things|all|what|stuff){_I}){_WHEN}?|(?:my )?(?:clipboard history|copy history|clipboard)"
                  rf"|what (?:did i copy|have i copied){_WHEN}|what (?:else )?(?:did i copy|have i copied) (?:else|before that))")
PASTE = re.compile(rf"{_LEAD}(?:paste|insert) {_ONE}(?: (?:here|again|for me))*")
NOW = re.compile(rf"{_LEAD}paste(?: (?:it|that|this|what{_I}|my clipboard|the clipboard))?(?: (?:here|again|for me))*")
AGAIN = re.compile(rf"{_LEAD}(?:copy|get|give)(?: me)?(?: back)? {_ONE}(?: (?:again|back|for me))*")
FIND = re.compile(rf"{_LEAD}(?:(?:find|search|look for|show|get)(?: me)?(?: for)? (?:the )?(?:(?P<k>{_KIND})s?|what|things?|everything|one){_I}|what (?:did i copy|have i copied)|(?:search|look through) my clipboard) (?P<how>about|with|from|in|for|on) (?P<q>.+)")
CLEAR = re.compile(rf"{_LEAD}(?:clear|empty|delete|forget|wipe|erase)(?: (?:my|the|all|all of))* (?:clipboard(?: history)?|copied (?:things|texts?|stuff|items)|(?:everything|things){_I})")
LESS = re.compile(rf"{_LEAD}(?:forget|delete|remove) (?:the (?:last|newest) (?:one|thing){_I}?|what i just copied|the thing i just copied)")
OFF = re.compile(rf"{_LEAD}(?:stop|don't|do not|never) (?:keep(?:ing)?|remember(?:ing)?|sav(?:e|ing)|collect(?:ing)?|watch(?:ing)?) (?:what i copy|my clipboard|the things i copy|things i copy)(?: anymore)?")
ON = re.compile(rf"{_LEAD}(?:start|you can|you may)?(?: ?(?:keep(?:ing)?|remember(?:ing)?|sav(?:e|ing)|collect(?:ing)?)) (?:what i copy|my clipboard|the things i copy|things i copy)(?: again)?")


class Copied:
    """Part of Buddy (see extras.py)."""
    clips: Clips | None = None

    def start_clips(self) -> None:
        import windows
        from assistant import log

        def front() -> str:
            w = next((w for w in windows.open_windows() if w["active"]), None)
            return NAMES.get(w["exe"].lower(), w["exe"].capitalize()) if w else ""
        self.clips = Clips(log, front)
        self.clips.on = not self.mem.get("clips_off")
        if not os.environ.get("BUDDY_TEST"):
            threading.Thread(target=self.clips.run, daemon=True).start()

    def clip_data(self, found: list | None = None, words: str = "") -> dict:
        """`found`: only these, for "find what I copied about ..."."""
        return {"title": "Copied", "rows": [], "buttons": [], "stay": 60, "clips": {"found": found, "words": words, "clear": self._clear_clips}}

    def clip_rows(self, got: dict) -> list[dict]:
        """As they are right now: a row for each, with what a click and the cross do."""
        have, now = list(self.clips.list) if self.clips else [], time.time()
        rows = []
        for i, x in enumerate(have):
            if got["found"] is None or any(x is y for y in got["found"]):
                x.setdefault("do", lambda x=x: self._copy_again(x))
                x.setdefault("off", lambda x=x: self.clips.drop(x))
                rows.append({"n": i + 1, "kind": x["kind"], "title": title(x), "note": ", ".join(filter(None, (x["app"] and f"from {x['app']}", ago(now - x["at"])))), "small": x.get("small"), "do": x["do"], "off": x["off"]})
        return rows

    def clip_key(self) -> tuple:
        return (self.clips.n if self.clips else 0), int(time.time() // 60)

    def _copy_again(self, x: dict) -> None:
        write(x)
        self.ui.set(level=("Copied. Paste it anywhere", None))

    def _clear_clips(self) -> None:
        old = self.clips.clear()
        self.undos.append(lambda: (self.clips.back(old), "What you copied is back.")[1])
        self.ui.set(sheet=None, level=("Cleared", None))

    def _paste(self, x: dict | None) -> None:
        """Into the window you are in. The notch never takes the focus, so that is still yours."""
        from hands import Hands
        if x and "text" in x:
            from paster import paste_text
            paste_text(x["text"])                              # the clipboard is as before afterwards
            return
        if x:
            write(x)
            time.sleep(0.1)
        Hands().press("ctrl+v")

    def _the_one(self, m: re.Match) -> dict | str:
        """The thing that is meant, or what to say when there is none."""
        g, have = m.groupdict(), list(self.clips.list)
        kind = _WHAT.get(g.get("k1") or g.get("k2") or g.get("k3") or "")
        if kind:
            have = [x for x in have if x["kind"] == kind or kind == "text" and x["kind"] == "link"]
        n = _COUNT[g["nth"] or g["n"]] if g.get("nth") or g.get("n") else 2 if g.get("before") or g.get("b2") is not None or g.get("last") == "previous" else 1
        if n <= len(have):
            return have[n - 1]
        return f"I only have {len(have)} of those." if have else "I don't have one. I only keep what you copy while I'm running."

    def clip_request(self, text: str, t: str) -> bool:
        if not self.clips or getattr(self, "pending", None) or getattr(self, "expect", None):
            return False
        say = self._clip_answer(t)
        if say is None:
            return False
        if say:
            self.reply(say, private=True, follow_up=True)
        return True

    def _clip_answer(self, t: str) -> str | None:
        c = self.clips
        if SHOW.fullmatch(t):
            if not c.on:
                return "I don't keep what you copy right now. Say: remember what I copy."
            if not c.list:
                return "Nothing yet. I keep what you copy from now on, until I'm restarted."
            self.ui.set(sheet=self.clip_data())
            return "Here's what you copied. Click one to copy it again."
        if m := PASTE.fullmatch(t):
            one = self._the_one(m)
            if isinstance(one, str):
                return one
            self._paste(one)
            self.ui.set(level=("Pasted", None))
            return ""
        if NOW.fullmatch(t):
            self._paste(None)
            self.ui.set(level=("Pasted", None))
            return ""
        if m := FIND.fullmatch(t):
            kind, q = _WHAT.get(m["k"] or ""), re.sub(r"^(?:the|my|a) ", "", m["q"])
            in_app = m["how"] in ("from", "in", "on")
            found = [x for x in c.list if (not kind or x["kind"] == kind) and (q in title(x).lower() or q in x.get("text", "").lower() or in_app and q.replace(" ", "") in x["app"].lower().replace(" ", ""))]
            if not found:
                return "I don't find that in what you copied." if c.list else "I have nothing you copied yet."
            self.ui.set(sheet=self.clip_data(found, m["q"]))
            return "Here it is." if len(found) == 1 else f"I found {len(found)}."
        if m := AGAIN.fullmatch(t):
            one = self._the_one(m)
            if isinstance(one, str):
                return one
            write(one)
            return "Copied."
        if LESS.fullmatch(t):
            if c.list:
                c.drop(c.list[0])
            return "Forgotten."
        if CLEAR.fullmatch(t):
            self._clear_clips()
            return "Cleared. Say undo if you want it back."
        if OFF.fullmatch(t) or ON.fullmatch(t):
            c.on = bool(ON.fullmatch(t)) and not OFF.fullmatch(t)
            self.remember(clips_off=not c.on)
            if not c.on:
                c.clear()
            return "Okay, I keep what you copy, in memory only." if c.on else "Okay, I don't keep what you copy any more, and the list is empty."
        return None


NAMES = {"chrome": "Chrome", "msedge": "Edge", "code": "VS Code", "explorer": "File Explorer", "windowsterminal": "Terminal", "winword": "Word", "excel": "Excel", "powerpnt": "PowerPoint", "whatsapp": "WhatsApp", "whatsapp.root": "WhatsApp",
         "notepad": "Notepad", "snippingtool": "Snipping Tool", "screenclippinghost": "a screenshot", "firefox": "Firefox", "acrobat": "Acrobat", "applicationframehost": "an app"}
