"""Something connects by Bluetooth: for a moment Buddy shows what it is on the left and its battery on the right.

Read from Windows' own device list; nothing is switched, paired or sent anywhere. Windows says "headset" for everything you wear on your head or in
your ears, so the name has to tell which of the two it is ("Birch Buds 3"); where it doesn't, he asks once and remembers it in memory.json.
"""

from __future__ import annotations

import ctypes
import re
import time
from ctypes import wintypes
from functools import lru_cache

BUDS, OVER, MOUSE, KEYS, PHONE, SPEAKER, PAD, OTHER = "buds", "over", "mouse", "keyboard", "phone", "speaker", "gamepad", "other"
SIGNS = {OVER: "\ue7f6", MOUSE: "\ue962", KEYS: "\ue765", PHONE: "\ue8ea", SPEAKER: "\ue7f5", PAD: "\ue7fc", OTHER: "\ue702"}     # earbuds are drawn: see buds()
SPOKEN = {BUDS: "earbuds", OVER: "headphones", MOUSE: "a mouse", KEYS: "a keyboard", PHONE: "a phone", SPEAKER: "a speaker", PAD: "a game controller", OTHER: "a device"}

_OVER = re.compile(r"airpods max|head ?phones?|over.?ear|on.?ear|\bwh-|quiet ?comfort(?!.*buds)|\bqc ?\d|\bstudio\b(?!.*buds)|\bsolo\b(?!.*buds)|momentum(?!.*true)|\bmajor\b|\bmonitor\b|\bcloud\b", re.I)
_BUDS = re.compile(r"buds?\b|buds?[ \d]|\bair ?bud|pods?\b|\bair ?dots?\b|\btws\b|\bwf-|ear ?phones?|in.?ear|\bdots\b|\btrue wireless\b|\bneckband\b|\bear ?\(", re.I)
_KINDS = (("Input.Mouse", MOUSE), ("Input.Keyboard", KEYS), ("Input.Gam", PAD), ("Communication.Phone", PHONE), ("Communication.Headset", None), ("Audio.Head", None), ("Audio.Speaker", SPEAKER))


def kind(name: str, category: str = "", cod: int = 0, known: dict | None = None) -> tuple[str, bool]:
    """(what it is, sure). `known`: what you told him about things with this name."""
    if name in (known or {}):
        return known[name], True
    major, minor = cod >> 8 & 31, cod >> 2 & 63
    found = next((k for start, k in _KINDS if category.startswith(start)), False)
    if found is False:
        found = PHONE if major == 2 else None if major == 4 and minor in (1, 2, 6) else SPEAKER if major == 4 and minor in (5, 7, 8) else KEYS if major == 5 and minor & 16 else MOUSE if major == 5 and minor & 32 else False
    if found:
        return found, True
    if _OVER.search(name):
        return OVER, True
    if _BUDS.search(name):
        return BUDS, True
    if found is None:
        return OVER, False
    return next((k for k, rx in ((MOUSE, r"mouse"), (KEYS, r"keyboard|\bkb\b|\bkeys\b"), (SPEAKER, r"speaker|sound ?bar")) if re.search(rx, name, re.I)), OTHER), True


# ------------------------------------------------------------------ Windows' device list
class _Key(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8), ("pid", wintypes.DWORD)]


def _key(guid: str, pid: int) -> _Key:
    k = _Key(pid=pid)
    ctypes.windll.ole32.CLSIDFromString(ctypes.c_wchar_p("{" + guid + "}"), ctypes.byref(k))
    k.pid = pid
    return k


CONNECTED = _key("83DA6326-97A6-4088-9453-A1923F573B29", 15)
BATTERY = _key("104EA319-6EE2-4701-BD47-8DDBF425BBE5", 2)
NAME = _key("A45C254E-DF1C-4EFD-8020-67D146A850E0", 14)
CATEGORY = _key("78C34FC8-104A-4ACA-9EA4-524D52996E57", 90)
CLASS = _key("2BD67D8B-8BEB-48D5-87E0-6CDA3428040A", 10)
_cm = ctypes.WinDLL("cfgmgr32")


def _ids(where: str) -> list[str]:
    n = wintypes.ULONG()
    if _cm.CM_Get_Device_ID_List_SizeW(ctypes.byref(n), where, 0x101) or n.value < 2:            # of this kind, and present
        return []
    buf = ctypes.create_unicode_buffer(n.value)
    return [] if _cm.CM_Get_Device_ID_ListW(where, buf, n, 0x101) else [x for x in buf[:n.value].split("\0") if x]


def _node(device_id: str) -> int | None:
    node = wintypes.DWORD()
    return None if _cm.CM_Locate_DevNodeW(ctypes.byref(node), device_id, 0) else node.value


def _read(node: int, key: _Key) -> bytes | None:
    kind_, size, buf = wintypes.ULONG(), wintypes.ULONG(2048), ctypes.create_string_buffer(2048)
    if _cm.CM_Get_DevNode_PropertyW(wintypes.DWORD(node), ctypes.byref(key), ctypes.byref(kind_), buf, ctypes.byref(size), 0):
        return None
    return buf.raw[:size.value]


def _text(raw: bytes | None) -> str:
    return (raw or b"").decode("utf-16-le", "ignore").split("\0")[0]


def devices() -> dict[str, dict]:
    """Everything paired with this laptop: {address: {"name", "category", "class", "nodes"}}"""
    found = {}
    for where in ("BTHENUM", "BTHLE"):
        for i in _ids(where):
            if m := re.match(r"BTH(?:ENUM|LE)\\DEV_([0-9A-F]{12})\\", i, re.I):
                node = _node(i)
                if node is not None and (name := _text(_read(node, NAME))):
                    one = found.setdefault(m[1].upper(), {"name": name, "category": "", "class": 0, "nodes": []})          # a phone can be there twice
                    one["nodes"].append(node)
                    one["class"] = one["class"] or int.from_bytes(_read(node, CLASS) or b"", "little")
                    if one["category"] in ("", "Unknown"):
                        one["category"] = _text(_read(node, CATEGORY))
    return found


def connected(device: dict) -> bool:
    return any((_read(n, CONNECTED) or b"\0")[0] for n in device["nodes"])


def battery(address: str) -> int | None:
    """In percent; None while the device hasn't said it (many never do)."""
    for where in ("BTHENUM", "BTHLE", "BTHLEDEVICE", "BTHHFENUM"):
        for i in _ids(where):
            if address in i.upper() and (node := _node(i)) is not None and (raw := _read(node, BATTERY)) and 0 <= raw[0] <= 100:
                return raw[0]
    return None


# ------------------------------------------------------------------ noticing
class Watch:
    """Calls came(name, kind, sure, battery) when something connects, and again when its battery becomes known a little later."""
    LIST, LATER = 15, 6                                         # seconds: a fresh list of devices; how long the battery may take
    AGAIN = {MOUSE: 3600, KEYS: 3600}                           # these sleep and come back all day: only once an hour

    def __init__(self, came, known=lambda: {}, log=print, list_=devices, is_on=connected, charge=battery) -> None:
        self.came, self.known, self.log, self._list, self._on, self._charge = came, known, log, list_, is_on, charge
        self.all: dict[str, dict] = {}
        self.on: dict[str, bool] = {}
        self.shown: dict[str, float] = {}
        self.waiting: dict[str, float] = {}
        self.listed = None

    def look(self, now: float) -> None:
        if self.listed is None or now - self.listed > self.LIST:
            self.all, first, self.listed = self._list(), self.listed is None, now
            self.on = {a: self.on.get(a, self._on(d) if first else False) for a, d in self.all.items()}      # what is connected already is no news
        for a, d in self.all.items():
            was, self.on[a] = self.on[a], self._on(d)
            what, sure = kind(d["name"], d["category"], d["class"], self.known())
            if self.on[a] and not was and now - self.shown.get(a, -1e9) > self.AGAIN.get(what, 20):
                level = self._charge(a)
                self.shown[a] = now
                if level is None:
                    self.waiting[a] = now
                self.log(f"Bluetooth: {SPOKEN[what]} connected, battery {'not known yet' if level is None else level}")
                self.came(d["name"], what, sure, level)
            elif a in self.waiting:
                if not self.on[a] or now - self.waiting[a] > self.LATER:
                    del self.waiting[a]
                elif (level := self._charge(a)) is not None:
                    del self.waiting[a]
                    self.came(d["name"], what, True, level)     # asked about it already

    def now(self) -> list[tuple]:
        """What is connected at this moment: [(name, kind, battery)]"""
        return [(d["name"], kind(d["name"], d["category"], d["class"], self.known())[0], self._charge(a)) for a, d in self._list().items() if self._on(d)]

    def run(self) -> None:
        failed = 0
        while failed < 10:
            try:
                self.look(time.time())
                failed = 0
            except Exception as e:                              # only a nicety: never in the way
                failed += 1
                self.log(f"Bluetooth: {type(e).__name__}: {e}")
            time.sleep(0.7)


# ------------------------------------------------------------------ the sign for earbuds
@lru_cache(maxsize=8)
def buds(size: int, colour: str = "#FFFFFF"):
    """Two earbuds, side by side and mirrored: a round head, a short stem, and the tip that goes into the ear."""
    from PIL import Image, ImageChops, ImageDraw
    k = 8
    n = size * k
    one = Image.new("L", (n, n), 0)
    d, u = ImageDraw.Draw(one), n / 24
    d.ellipse((1.6 * u, 4 * u, 10 * u, 12.4 * u), fill=255)
    d.rounded_rectangle((6.3 * u, 7 * u, 10 * u, 20.5 * u), 1.85 * u, fill=255)
    d.ellipse((0.2 * u, 6.2 * u, 4.6 * u, 11.4 * u), fill=255)
    both = ImageChops.lighter(one, one.transpose(Image.FLIP_LEFT_RIGHT)).resize((size, size), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), colour)
    out.putalpha(both)
    return out


# ------------------------------------------------------------------ asking about it
_Q = r"(?:please |hey |so |and )*"
NOW = re.compile(_Q + r"(?:what(?:'s| is| do i have| devices? (?:is|are)| things? (?:is|are))?(?: currently| now)? (?:connected|paired)(?: (?:to|with|by|over|on|through|via))?(?: the| my)?(?: bluetooth| laptop)*(?: by bluetooth)?"
                 r"|(?:show|list)(?: me)?(?: my| the)? (?:connected )?bluetooth(?: devices?)?|what (?:bluetooth devices?|head ?phones?|ear ?phones?|ear ?buds?) (?:is|are|am i|do i have)(?: (?:connected|wearing|using|on))?|(?:what|which)(?: (?:kind|type|sort) of)? (?:head ?phones?|ear ?phones?|ear ?buds?) (?:am i|are these|i am)(?: wearing| using)?)(?: right(?: now)?| now| at the moment)?")
LEVEL = re.compile(_Q + r"(?:how much (?:battery|charge|charging)(?: is left)? (?:do(?:es)? |is |is left )?(?:in |on |of )?(?:my |the )?(?:head ?phones?|ear ?phones?|ear ?buds?|air ?pods?|headset|mouse|keyboard)(?: have| has| got)?(?: left)?"
                   r"|(?:what(?:'s| is) )?(?:the |my )?(?:head ?phones?|ear ?phones?|ear ?buds?|air ?pods?|headset|mouse|keyboard)(?:'s|s')? (?:battery|charge|charging)(?: level)?|(?:what(?:'s| is) )?the (?:battery|charge)(?: level)? (?:of|in|on) (?:my |the )?(?:head ?phones?|ear ?phones?|ear ?buds?|air ?pods?|headset|mouse|keyboard))(?: right(?: now)?| now)?")
THESE = re.compile(_Q + r"(?:no )?(?:these|those|they|my (?:head ?phones?|ear ?phones?|headset)|the (?:head ?phones?|ear ?phones?|headset))(?: are|'re| is) (?:actually )?(?P<a>.+)")


def which(t: str) -> str | None:
    """"Over my ears", "the big ones" -> over; "in my ears", "earbuds" -> buds."""
    if re.search(r"\b(?:over|around|on|full|big|large|head ?phones?)\b", t) and not re.search(r"\b(?:in (?:my|the|your) ears?|ear ?buds?|buds?|ear ?phones?|small)\b", t):
        return OVER
    return BUDS if re.search(r"\b(?:in|inside|small|ear ?buds?|buds?|ear ?phones?|air ?pods?)\b", t) else None


class Paired:
    """Part of Buddy (see extras.py)."""
    paired: Watch | None = None
    worn = ""                                                   # the name of what was last connected to your ears

    def start_paired(self) -> None:
        import threading

        from assistant import log
        if self.cfg.get("show_bluetooth", True):
            self.paired = Watch(self.paired_came, lambda: self.mem.get("ear_kinds") or {}, log)
            threading.Thread(target=self.paired.run, daemon=True).start()

    def paired_came(self, name: str, what: str, sure: bool, level: int | None) -> None:
        if what in (BUDS, OVER):
            self.worn = name
        self.ui.set(link=(what, level))
        if not sure and self.quiet_moment():
            self.reply(f"{name} is connected. Does it go over your ears, or in your ears?", follow_up=True)
            self.expect_next(self._ear_kind, 40)

    def _ear_kind(self, t: str) -> None:
        what = which(t)
        if what and self.worn:
            self.remember(ear_kinds={**(self.mem.get("ear_kinds") or {}), self.worn: what})
            self.ui.set(link=(what, None))
        self.reply({BUDS: "Earbuds, got it.", OVER: "Headphones, got it."}.get(what, "Okay, never mind."))

    def paired_request(self, t: str) -> bool:
        if self.paired is None or getattr(self, "pending", None) or getattr(self, "expect", None):
            return False
        if NOW.fullmatch(t) or LEVEL.fullmatch(t):
            self.background("Checking...", lambda: self._paired_say(bool(LEVEL.fullmatch(t)), t))
        elif self.worn and (m := THESE.fullmatch(t)) and which(m["a"]):
            self._ear_kind(m["a"])
        else:
            return False
        return True

    def _paired_say(self, level: bool, t: str) -> None:
        all_ = self.paired.now()
        if level:
            want = (MOUSE,) if "mouse" in t else (KEYS,) if "keyboard" in t else (BUDS, OVER)
            mine = [x for x in all_ if x[1] in want]
            if not mine:
                self.reply("They aren't connected right now." if want == (BUDS, OVER) else "It isn't connected by Bluetooth right now.", follow_up=True)
            elif mine[0][2] is None:
                self.reply(f"{mine[0][0]} doesn't tell Windows its battery.", follow_up=True)
            else:
                self.ui.set(link=(mine[0][1], mine[0][2]))
                self.reply(f"{mine[0][2]} percent.", follow_up=True)
        elif not all_:
            self.reply("Nothing is connected by Bluetooth right now.", follow_up=True)
        else:
            self.reply("Connected: " + "; ".join(f"{n}, {SPOKEN[k]}" + (f", {b} percent" if b is not None else "") for n, k, b in all_) + ".", follow_up=True)
