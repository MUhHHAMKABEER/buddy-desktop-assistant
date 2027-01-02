"""The Wi-Fi networks around you: which are there, which Windows knows the password of, and joining one of those.

Everything happens on this laptop, straight with Windows, so it also works when the internet is gone. Passwords are never read, asked for or
stored here: a network Windows doesn't know yet is opened in Windows' own list, where you type it."""

from __future__ import annotations

import ctypes
import difflib
import re
import time
from ctypes import wintypes

from signals import GUID
from tabs import _NUM, _SURE

P = ctypes.c_void_p


class _Ssid(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("text", ctypes.c_ubyte * 32)]


class _Network(ctypes.Structure):
    _fields_ = [("profile", ctypes.c_wchar * 256), ("ssid", _Ssid), ("kind", ctypes.c_int), ("bssids", ctypes.c_ulong), ("can", wintypes.BOOL), ("why_not", ctypes.c_ulong),
                ("phys", ctypes.c_ulong), ("phy", ctypes.c_int * 8), ("more", wintypes.BOOL), ("signal", ctypes.c_ulong), ("locked", wintypes.BOOL), ("auth", ctypes.c_int),
                ("cipher", ctypes.c_int), ("flags", ctypes.c_ulong), ("reserved", ctypes.c_ulong)]


class _Interface(ctypes.Structure):
    _fields_ = [("id", GUID), ("name", ctypes.c_wchar * 256), ("state", ctypes.c_int)]


class _Connect(ctypes.Structure):
    _fields_ = [("mode", ctypes.c_int), ("profile", ctypes.c_wchar_p), ("ssid", P), ("bssids", P), ("kind", ctypes.c_int), ("flags", wintypes.DWORD)]


class _Radio(ctypes.Structure):
    _fields_ = [("n", ctypes.c_ulong), ("one", ctypes.c_ulong * 3 * 64)]


class Wifi:
    def __init__(self) -> None:
        self.api, self.h = ctypes.WinDLL("wlanapi"), P()
        for name in ("WlanFreeMemory", "WlanOpenHandle", "WlanEnumInterfaces", "WlanScan", "WlanGetAvailableNetworkList", "WlanConnect", "WlanQueryInterface", "WlanGetProfileList"):
            getattr(self.api, name).restype = ctypes.c_ulong
        if self.api.WlanOpenHandle(2, None, ctypes.byref(ctypes.c_ulong()), ctypes.byref(self.h)):
            raise OSError("no Wi-Fi service")

    def _adapter(self) -> tuple[GUID, int] | None:
        got = P()
        if self.api.WlanEnumInterfaces(self.h, None, ctypes.byref(got)):
            return None
        try:
            if not ctypes.cast(got, ctypes.POINTER(ctypes.c_ulong))[0]:
                return None
            one = _Interface.from_address(got.value + 8)
            return GUID.from_buffer_copy(one.id), one.state
        finally:
            self.api.WlanFreeMemory(got)

    def off(self) -> bool:
        """Wi-Fi is switched off, or aeroplane mode is on."""
        a = self._adapter()
        if not a:
            return False
        size, data = ctypes.c_ulong(), P()
        if self.api.WlanQueryInterface(self.h, ctypes.byref(a[0]), 4, None, ctypes.byref(size), ctypes.byref(data), None):
            return False
        radio = _Radio.from_buffer_copy(ctypes.string_at(data, size.value).ljust(ctypes.sizeof(_Radio), b"\0"))
        self.api.WlanFreeMemory(data)
        return bool(radio.n) and all(2 in (radio.one[i][1], radio.one[i][2]) for i in range(min(radio.n, 64)))

    def look(self, fresh: bool = True) -> list[dict]:
        """[{"name", "profile": Windows' name for it if it is known, "signal": 0-100, "locked", "here": joined now}], the strongest first."""
        a = self._adapter()
        if not a:
            return []
        if fresh and not self.api.WlanScan(self.h, ctypes.byref(a[0]), None, None, None):
            time.sleep(4)                                   # Windows promises an answer within four seconds
        got = P()
        if self.api.WlanGetAvailableNetworkList(self.h, ctypes.byref(a[0]), 0, None, ctypes.byref(got)):
            return []
        found: dict[str, dict] = {}
        try:
            for i in range(ctypes.cast(got, ctypes.POINTER(ctypes.c_ulong))[0]):
                x = _Network.from_address(got.value + 8 + i * ctypes.sizeof(_Network))
                name = bytes(x.ssid.text[:x.ssid.size]).decode("utf-8", "replace").strip()
                if not name:
                    continue                                # hidden
                old = found.get(name, {"name": name, "profile": "", "signal": 0, "locked": bool(x.locked), "here": False})
                found[name] = {**old, "profile": old["profile"] or x.profile, "signal": max(old["signal"], x.signal), "here": old["here"] or bool(x.flags & 1)}
        finally:
            self.api.WlanFreeMemory(got)
        return sorted(found.values(), key=lambda x: -x["signal"])

    def known(self) -> list[str]:
        """Every network Windows has the password of, near or not."""
        a, got = self._adapter(), P()
        if not a or self.api.WlanGetProfileList(self.h, ctypes.byref(a[0]), None, ctypes.byref(got)):
            return []
        try:
            return [ctypes.wstring_at(got.value + 8 + i * 516) for i in range(ctypes.cast(got, ctypes.POINTER(ctypes.c_ulong))[0])]
        finally:
            self.api.WlanFreeMemory(got)

    def join(self, profile: str) -> bool:
        """Asks Windows to join a network it knows. True when it is joined within 15 seconds."""
        a = self._adapter()
        if not a or self.api.WlanConnect(self.h, ctypes.byref(a[0]), ctypes.byref(_Connect(0, profile, None, None, 1, 0)), None):
            return False
        for _ in range(30):
            time.sleep(0.5)
            if any(x["here"] and x["profile"] == profile for x in self.look(fresh=False)):
                return True
        return False


# ------------------------------------------------------------------ what you say about them

ACTIVE = 180                                                # seconds a short answer ("the second one", "wait") still means the networks
_UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "ninety": 90}
_NET = re.compile(r"\b(?:wi-?fis?|wi fi|internets?|networks?|hotspots?)\b")
_JOIN = re.compile(r"\b(?:connect(?: me| us| it| yourself)?(?: back)? (?:to|with)|join|switch (?:me )?(?:over )?to|use|pick|choose|take|try|go (?:with|for)|connect)\b")
_WAIT = re.compile(r"\b(?:wait|hold on|refresh|re-?scan|scan|look again|check again|search again|try again|in a (?:moment|minute)|later|appears?|comes?|shows? up|turn(?:s|ing)? (?:it )?on|visible)\b")
_NAMED = re.compile(r"\b(?:(?:it(?:'s| is)|its|the|whose)? ?name(?: of (?:it|that|the (?:network|wifi|internet)))?(?: is| will be|'s)|(?:it(?:'s| is) )?(?:named|called))\s+(.+)$")
_PLAIN = set("""a about after again and another any appear appears available be buddy by call called can check come comes connect connected connecting could do for from get go hey hold hotspot i i'll i'm in
 internet is it it's its join just let list look me minute minutes moment my name named network networks new now of ok okay on one open or please refresh rescan scan search second seconds see show shows
 so some that that's the them then there this to try turn turning up us use visible wait want we when which while whose wi-fi wifi wi fi will with would yes you your number pick choose take has have been
 if as soon back automatically itself until till one's here not no yet later ten select option""".split())


def said(name: str) -> str:
    """A network's name as he says it."""
    plain = re.sub(r"[_\-.]+", " ", name).strip()
    return " ".join(w.capitalize() if w.isupper() and len(w) > 3 and w.isalpha() else w for w in plain.split())


def _digits(t: str) -> str:
    """"pixel nine pro" -> "pixel 9 pro"; "twenty five" -> "25" """
    out: list[str] = []
    for w in t.split():
        if w in _TENS:
            out.append(str(_TENS[w]))
        elif w in _UNITS:
            n = _UNITS.index(w)
            if out and out[-1] in {str(x) for x in _TENS.values()} and 0 < n < 10:
                out[-1] = str(int(out[-1]) + n)
            else:
                out.append(str(n))
        else:
            out.append(w)
    return " ".join(out)


def _sound(t: str) -> str:
    """Spelled the way it sounds, so "Samir" finds SAMEER and "Shah Zeb" finds Shahzaib."""
    t = re.sub(r"[^a-z0-9\u0600-\u06ff]", "", _digits(t.lower()) if " " in t else t.lower())
    for a, b in (("ee", "i"), ("ea", "i"), ("ie", "i"), ("ei", "e"), ("ai", "e"), ("oo", "u"), ("ou", "u"), ("ph", "f"), ("ck", "k"), ("q", "k"), ("z", "s"), ("w", "v"), ("y", "i")):
        t = t.replace(a, b)
    t = re.sub(r"c(?![h0-9])", "k", t)
    return re.sub(r"([a-z])\1+", r"\1", t)


def match(words: str, networks: list[dict], sure: float = 0.74, part_of: bool = True) -> dict | None:
    """The network these words name: as a whole, or by a word of its name that no other one has."""
    spoken = [w for w in re.sub(r"[^\w' ]", " ", words.lower()).split()]
    while spoken and spoken[0] in _PLAIN:
        spoken.pop(0)
    while spoken and spoken[-1] in _PLAIN:
        spoken.pop()
    if not spoken:
        return None
    best, top = None, (0.0,)
    for x in networks:
        name = _sound(re.sub(r"[_\-.]+", " ", x["name"]))
        if not name:
            continue
        good = 0.0
        for a in range(len(spoken)):
            for b in range(a + 1, min(len(spoken), a + 7) + 1):
                part = _sound(" ".join(spoken[a:b]))
                if not part or all(w in _PLAIN for w in spoken[a:b]):
                    continue
                r = 1.0 if part == name else 0.0 if min(len(name), len(part)) < 4 else difflib.SequenceMatcher(None, part, name, autojunk=False).ratio()
                good = max(good, r + 0.001 * (b - a) if r == 1 else r)
        if part_of and good < sure:                                     # "the pixel one": one word of a longer name
            own = {_sound(w) for w in re.split(r"[\s_\-.]+", x["name"]) if len(w) > 3}
            if any(len(w) > 3 and w not in _PLAIN and _sound(w) in own for w in spoken):
                good = 0.8
        rank = (good, bool(x.get("signal")), bool(x.get("profile")), x.get("signal", 0))
        if good >= sure and rank > top:
            best, top = x, rank
    return best


def seconds(t: str) -> int | None:
    m = re.search(r"\b(?:(half) an?|an?|(\d+)) (?:more )?(sec|min)", _digits(t))
    if not m:
        return None
    return int((0.5 if m[1] else int(m[2] or 1)) * (60 if m[3] == "min" else 1))


def asked(t: str, networks: list[dict], known: list[str], active: bool = False) -> dict | None:
    """What you want with the networks: {"do": "join" | "wait" | "list" | "no", "net", "name", "seconds"}. None: about something else.
    `networks`: as on the card; `known`: names Windows has the password of; `active`: he has just asked you."""
    t = re.sub(r"[^\w' \-]", " ", t.lower().replace("\u2019", "'")).strip()
    t = re.sub(r"\s+", " ", t)
    if re.match(r"(?:open|play|search|remind|message|set|create|close|tell (?!me)|write|type|what time|call|add|note)\b", t):
        return None                                         # something else altogether
    about, join, wait = _NET.search(t), _JOIN.search(t), _WAIT.search(t)
    every = networks + [{"name": k, "profile": k, "signal": 0} for k in known if k not in {x["name"] for x in networks}]
    long = seconds(t)
    if active and re.fullmatch(r"(?:no|nope|none|none of them|leave it|never ?mind|cancel|stop|forget it|not now|nothing|no thanks|no thank you|don't|don't connect)", t):
        return {"do": "no"}
    if not active and not (about and (join or wait or re.search(r"\b(?:disconnected|available|list|show|which|what)\b", t)) or join and re.search(r"\bconnect|\bjoin", t)):
        return None
    named = _NAMED.search(t)
    wanted = named[1] if named else t
    if join and not named:
        wanted = t[join.end():] or t[:join.start()]
    net = match(wanted, every, part_of=bool(about or active)) or (match(t, every) if about or active else None)
    near = net is not None and net.get("signal", 0) > 0
    number = None
    if active and not net and not long:
        plain = [w for w in t.split() if w not in ("the", "one", "number", "please", "option", "network", "connect", "to", "pick", "choose", "with", "use", "take", "go", "me", "it", "wifi", "join", "yes", "buddy", "okay", "on", "that", "try")]
        ones = [w for w in t.split() if w in _SURE or w in ("one", "1")] or [w for w in t.split() if w in _NUM]
        if len(plain) <= 1 and ones and all(w in _NUM for w in plain):
            number = _NUM[plain[0] if plain else ones[-1]]
        elif re.fullmatch(r"(?:the )?(?:strongest|best|fastest|closest|nearest)(?: one| network| wifi)?|any(?: one| of them)?|whichever|you (?:choose|pick|decide)", t):
            number = 1
        elif re.fullmatch(r"(?:the )?last(?: one)?", t):
            number = len(networks)
        elif len(networks) == 1 and re.fullmatch(r"(?:yes|yeah|yep|sure|okay|ok|do it|go ahead|connect|please)(?: (?:please|connect|do it|to (?:it|that)))*", t):
            number = 1
    if number and 1 <= number <= len(networks):
        return {"do": "join", "net": networks[number - 1]}
    if (wait or active and long) and (long or not near or re.search(r"\b(?:wait|when|refresh|appear|will)\b", t)) and (about or active):
        name = net["name"] if net else named[1].strip() if named else ""
        if not name and join and join.end() < len(t):       # "wait, then connect to Ahmed's phone"
            left = [w for w in re.split(r"\b(?:when|after|once|as soon|if|in|and|then)\b", t[join.end():])[0].split()]
            while left and left[0] in _PLAIN:
                left.pop(0)
            name = " ".join(left) if left and not all(w in _PLAIN for w in left) else ""
        name = re.split(r"\s+(?:and|then|so|connect|when|once)\b", name)[0].strip() if not net else name
        return {"do": "wait", "name": name, "seconds": long}
    if net and (join or active):
        return {"do": "join", "net": net} if near else {"do": "wait", "name": net["name"], "seconds": long}
    if active and re.search(r"\b(?:list|show|which|what|repeat|again|available)\b", t) and (about or re.fullmatch(r"(?:(?:show|tell|read|list|give|say|repeat)(?: me)? )?(?:(?:them|the list|the names|that|it|which ones?|which|what|what ones?|the options)(?: (?:are|is) (?:there|they|here|available|it|those))?)(?: again)?", t)):
        return {"do": "list"}
    if join and about and (named or re.search(r"\bconnect", t)) and active:
        left = [w for w in wanted.split() if w not in _PLAIN]
        return {"do": "wait", "name": " ".join(left), "seconds": long} if left else {"do": "list"}
    return None
