"""Your browser tabs: which are open, going to one of them, and searching in the tab you have open instead of a new one.

Windows tells their names (uia.ps1) in Chrome, Edge, Brave and Opera, and lets a tab be shown without touching the mouse.
When several fit, the notch shows a small picture of each with a number. The pictures are taken while you look at a tab; one
you haven't looked at since Buddy started is shown for a moment first. All of it stays in memory: nothing is saved or sent,
and private windows are left out.
"""

from __future__ import annotations

import difflib
import re
import threading
import time
import webbrowser

import aware
import pages
import windows
from assistant import log

BROWSERS = {"chrome", "msedge", "brave", "opera", "vivaldi"}
SMALL = (384, 216)                                          # a remembered picture of a tab
BLANK = re.compile(r"^(?:new tab|about:blank|start page|speed dial)$", re.I)

_TAB = r"(?:tabs?|taps?)"
_NUM = {w: n for n, ws in enumerate((
    "first 1st one 1 won pehla pehli pehle ek aik", "second 2nd two 2 to too tu doosra doosri dusra dusri do", "third 3rd three 3 tree free teesra teesri tisra teen",
    "fourth 4th four 4 for fore forth chautha chauthi char chaar", "fifth 5th five 5 panchwa panchwan paanch panch", "sixth 6th six 6 sixt chata chhe",
    "seventh 7th seven 7", "eighth 8th eight 8 ate", "ninth 9th nine 9", "tenth 10th ten 10", "eleventh 11th eleven 11", "twelfth 12th twelve 12"), 1) for w in ws.split()}
_SURE = {w: n for w, n in _NUM.items() if w not in "won to too tu do for fore forth tree free ate ek char".split()}       # safe inside a longer sentence
_NUMBER = "|".join(sorted(_SURE, key=len, reverse=True))

_OPENED = r"(?:,? ?(?:that |which |what |the one |ones? )*\b(?:i(?:'ve| have| had| am| was)?|is|are|was|were|you have|we have)(?: (?:have|already|just|currently|got|had|been|is|are|it|them))*(?: (?:opened|open|running|using|on|up|there))(?: (?:up|already|right now|there|now|before|earlier|currently))*\b| (?:already|currently) (?:opened|open|running)\b)"
_PLACE = r"(?: (?:on|in|from|of|inside) (?:the |my |this )?(?:google )?(?:chrome|edge|brave|opera|browsers?|window|laptop|computer))"
_OPEN = r"(?:open(?: up)?|show(?: me)?|go (?:back )?(?:to|on)|switch(?: me)?(?: back)? to|switch|change to|bring(?: me)?(?: up| back)?|take me (?:back )?to|get(?: me)?(?: back)?(?: to)?|find(?: me)?|move to|jump to|select|choose|pick|see|pull up|where(?:'s| is)|focus(?: on)?|return to|i want(?: to see)?|give(?: me)?)"
_CLOSE = r"(?:close(?: down| out)?|remove|shut(?: down)?|kill|exit|delete|get rid of|end|quit)"
_LEAD = re.compile(r"^(?:(?:please|now|okay|ok|and|then|hey|buddy|just|so|no|yes|yeah|well|actually|basically|like|i said|i mean|i meant|can you|could you|will you|would you|i want you to|i want to|i need to|i need you to|you should|let's|also) )+")
_TAIL = re.compile(r" (?:please|now|right now|for me|buddy|okay|ok|thanks|again|instead)$")

SAME = re.compile(
    r",? ?(?:\b(?:and|but) )?(?:"
    r"\b(?:in|on|using|with|into|inside|at) (?:the |this |that |my )?(?:very )?(?:same|this|current|present|existing|opened|open|already open(?:ed)?)(?: (?:google|chrome|browser|youtube|exact))* (?:tab|tap|window)\b(?: only| itself)?(?: (?:on|in) (?:google )?chrome)?" + f"(?:{_OPENED})?"
    r"|\b(?:in|on|using|with|into|inside) (?:the |my |that )?(?:chrome |browser |youtube )?(?:tab|tap)" + _OPENED +
    r"|\bwithout (?:opening|making|creating|using) (?:a |an |another |any )?(?:new |other |extra )?(?:tab|tap|window)s?"
    r"|\b(?:don'?t|do not|never|not) (?:open |make |create |use |in |on )*(?:a |an |another |any )?(?:new|another|extra|separate|different) (?:tab|tap|window)s?(?: for (?:it|that|this))?"
    r"|(?<=\w )(?:right )?here$)", re.I)
_ONLY_SAME = re.compile(r"^(?:no |not |i said |i meant |i told you |do it |do that |search |search it |search that |open it |open that |put it |again |please |use |it should be |keep it )*(?:(?:in|on) )?(?:the |this |my )?(?:same|current|this) (?:tab|tap)(?: please| not a new one| not in a new (?:one|tab)| only)*$")
WEB = re.compile(r"^(?:\w+ ){0,3}?(?:search|look up|google|open|go to|play|find|show|watch|take me to|load|visit|type|put on|youtube)\b", re.I)


def once(t: str) -> str:
    """"open open open my tabs", "click on the images tab click on the images tab": said twice, meant once."""
    for _ in range(3):
        t = re.sub(r"\b([\w']+(?: [\w']+){0,7})(?: (?:and )?\1\b)+", r"\1", t)
    return t


def clean(name: str) -> str:
    """The title of the page, without what Chrome adds to the name of its tab."""
    name = re.sub(r"(?: [-\u2013\u2014] (?:(?:high )?memory usage - [\d.,]+ ?[kmg]b|part of (?:unnamed )?group.*|audio (?:playing|muted)|muted|inactive tab|tab content shared|crashed|network error|camera (?:recording|in use)|microphone (?:recording|in use)|playing audio|unread.*|pinned))+$", "", name.strip(), flags=re.I)
    name = re.sub(r" - (?:Google Chrome|Brave|Opera|Vivaldi)$| - (?:Profile \d+|Personal|Work) - Microsoft\W*Edge$", "", name)
    return re.sub(r"\s+", " ", re.sub(r"^(?:\(\d+\+?\) |\u25b6 ?|\U0001f534 ?|\U0001f50a ?)+", "", name)).strip()


def short(name: str) -> str:
    """"Clip 1 about cats - YouTube" -> "Clip 1 about cats" """
    cut = re.sub(r"\s+[-\u2013\u2014|\u00b7]\s+(?:YouTube|GitHub|Google Search|Google Docs|Google Sheets|Google Slides|Google Drive|Gmail|Wikipedia|LinkedIn|Facebook|Reddit|Stack Overflow)$", "", name)
    return cut or name


_NOISE = set("the a an my your this that it its is are was of in on at for to from with and or page website site web app chrome google browser edge window tab tabs tap taps one ones all every each other open opened opens about "
             "i have had already which what where please called named video videos old new same already".split())
_last: dict = {"at": 0.0}                                   # the last address opened in a new tab, for "no, in the same tab"
want_same = 0.0                                             # until when addresses go into the tab you have open


def _site(t: str) -> tuple[str, str] | None:
    """The site named in a few words: (name, the words that named it)."""
    for site, (said, _, _) in pages.SITES.items():
        m = re.search(rf"\b(?:{said})\b", t)
        if m:
            return site, m.group(0)
    return None


_WHEN = re.compile(r"\b(?:right now|right this (?:second|moment)|at (?:the|this) (?:moment|time|second)|at present|currently|presently|now|right|still|exactly|actually|also|today|please|by the way)\b")
_ASKS = re.compile(r"^(?:(?:tell me|show me|list|name|check|see|find out|do you know|i want to know|let me know|can you (?:tell|show) me)\b ?)?(?:all )?(?:the |my )?"
                   r"(?:(?P<many>how many|the number of|count)|what(?:'s|s| is| are)?|which(?: one| ones| of| is| are)?|do i|did i|have i|are there|is there|are any|is any|have you got|any|if (?:i have|there (?:is|are))|whether)\b")
_ASKING = set("what whats what's which how many number count do does did i have has had are is there any got if whether you me my tell show list name give check see find out know let want can could these those them they ones one of "
              "all some opened open running using up chrome's youtube's related belong belongs belonging type types kind kinds currently".split()) - {"youtube's"}


def _question(t: str) -> dict | None:
    """"Which YouTube tabs do I have open right now?", "are there any tabs from GitHub?": a question about the tabs that are open."""
    t = re.sub(r"\s+", " ", _WHEN.sub(" ", t)).strip()
    asks = _ASKS.match(t)
    if not asks or re.fullmatch(rf"(?:what|which)(?:'s| is| are)? (?:an? |the )?{_TAB}", t) or not re.search(rf"\b{_TAB}\b", t) or re.search(r"\b(?:about|say|says|mean|means|key|wrong|happening|happened|going on|playing|doing|using (?:memory|ram|cpu)|slow|closed?|next|previous)\b", t):
        return None
    what = " ".join(w for w in _words(t).split() if w not in _ASKING)
    many = bool(re.search(r"\b(?:tabs|taps)\b", t))
    if not many and not (_site(what) and re.search(r"\b(?:open|opened|have|there)\b", t)) or len(what.split()) > 4:
        return None
    return {"do": "count" if asks["many"] else "list", "what": what}


def parse(t: str) -> dict | None:
    """What a normalised sentence wants with tabs: {do: open/close/list/count/step/reopen, what, n, every, mine}. None: not about tabs."""
    t = once(re.sub(r"[,.!?]+", " ", t.lower()).strip())
    t = re.sub(r"\s+", " ", t)
    for _ in range(3):
        t = _TAIL.sub("", _LEAD.sub("", t))
    if len(t.split()) > 16 or re.search(r"\b(?:new|another|separate|different|extra|more|incognito|private) (?:chrome |browser |google |youtube )?(?:tab|tap)\b", t) and not re.match(r"(?:close|remove)\b", t):
        return None
    if re.fullmatch(rf"(?:re ?open|restore|undo close|bring back|open(?: again| back)?|get back)(?: up)?(?: me)? (?:the |my )?(?:last |recently |just )*(?:closed )?{_TAB}(?: (?:i|you|we) (?:just |have |accidentally |by mistake )*closed(?: by mistake| by accident)?)?", t) and "clos" in t:
        return {"do": "reopen"}
    if SAME.search(t) and not re.match(rf"{_CLOSE}\b", t):         # "open GitHub in this tab": a page, not a tab
        return None
    asked = _question(t)
    if asked:
        return asked
    if re.match(r"(?:what|which)\b", t):                     # "which tab is playing?": not a list
        return None
    t = re.sub(r"\s+", " ", _WHEN.sub(" ", t)).strip()
    mine = bool(re.search(_OPENED, t))
    tab = bool(re.search(rf"\b{_TAB}\b", t))
    if not tab and not (mine and re.search(r"\balready\b", t)):
        return None
    bare = re.sub(_PLACE, "", re.sub(_OPENED, "", t)).strip()
    bare = re.sub(r" (?:do|are|there)$", "", re.sub(_PLACE, "", bare).strip())
    m = re.fullmatch(rf"how many (?:(?P<a>.+?) )?{_TAB}(?: do i have| are there| are| have i got| i have)?(?: open(?:ed)?)?", bare) or re.fullmatch(rf"how many (?:(?P<a>.+?) )?{_TAB}", bare)
    if m:
        return {"do": "count", "what": _words(m["a"] or "")}
    m = re.fullmatch(rf"(?:what|which|list|name|tell me|show me|show|see|read|what are|which are)(?: are| me)?(?: all)?(?: of)?(?: the| my)?(?: open| opened| current)* ?(?P<a>.+? )?(?:{_TAB})(?: do i have| are| have i got)?(?: open(?:ed)?)?", bare)
    if m and re.match(r"(?:what|which|list|name|tell)\b", bare) or re.fullmatch(rf"(?:show(?: me)?|open|see|list|go to|switch|change) (?:all )?(?:of )?(?:the |my )?(?:open |opened )*(?:tabs|taps)", bare):
        return {"do": "list", "what": _words((m["a"] if m else "") or "")}
    m = re.fullmatch(rf"(?:{_OPEN} )?(?:the |my )?(?P<w>next|previous|last one|other) {_TAB}", bare)
    if m:
        return {"do": "step", "way": 1 if m["w"] in ("next", "other") else -1}
    m = re.match(rf"(?P<v>{_CLOSE}|{_OPEN})\b ?", bare)
    if not m:
        m2 = re.fullmatch(rf"{_TAB} (?:number )?(?P<n>{_NUMBER})|(?:the )?(?P<k>{_NUMBER}|last) {_TAB}", bare)
        if m2:
            return {"do": "open", "what": "", "n": _SURE.get(m2["n"] or m2["k"], -1)}
        m2 = re.fullmatch(r"(?:the |my )?(?P<a>[\w .'-]{2,40}?) (?:tabs?)", bare)
        site = m2 and _site(m2["a"])
        return {"do": "open", "what": _words(m2["a"]), "sure": True} if site else None
    do = "close" if re.fullmatch(_CLOSE, m["v"]) else "open"
    rest = bare[m.end():].strip()
    if re.search(r"\b(?:and|then|search|click|type|write|send|read|summari[sz]e|folder|file|settings?|session)\b", rest) and not re.fullmatch(r"(?:all|every|both)\b.*", rest):
        return None
    if do == "close" and re.fullmatch(rf"(?:the |my )?(?:this|current|it|that|same)(?: {_TAB})?(?: here)?|(?:the )?{_TAB}", rest):
        return {"do": "close", "what": "", "this": True}
    if do == "open" and re.fullmatch(rf"(?:this|the same|the current|current|same|that|a|the) {_TAB}|{_TAB}", rest):
        return None
    other = re.fullmatch(rf"(?:all )?(?:of )?(?:the |my )?(?:other|others|rest(?: of (?:the|my))?|every other|everything else|all others?)(?: {_TAB})?(?: (?:except|but) this(?: one)?)?|(?:all|every|everything)(?: the| my)?(?: {_TAB})? (?:except|but|other than) (?:this|the current)(?: one| {_TAB})?", rest)
    if do == "close" and other:
        return {"do": "close", "what": "", "others": True}
    every = bool(re.match(r"(?:all|every|both|each)\b", rest))
    rest = re.sub(r"^(?:all|every|both|each)(?: of)?(?: the| my)? ?", "", rest)
    k = re.fullmatch(rf"(?:the |my )?(?:{_TAB} (?:number )?(?P<n>{_NUMBER})|(?:number )?(?P<k>{_NUMBER}|last) (?P<w>.*?) ?{_TAB}(?: (?:of|from|for|on|in) (?P<o>.+))?)", rest)
    if k:
        n = _SURE.get(k["n"] or k["k"], -1)
        return {"do": do, "what": _words(" ".join(x for x in (k["w"], k["o"]) if x)), "n": n}
    return {"do": do, "what": _words(re.sub(r"\b(?:previous|last|latest|old|older)\b", " ", rest)), "every": every, "mine": mine,
            "last": bool(re.search(r"\b(?:previous|last|latest)\b", rest)), "sure": bool(_site(rest))}


def _words(s: str) -> str:
    """"of youtube about cats" -> "youtube cats" """
    return " ".join(w for w in re.sub(r"[^\w' ]", " ", s).split() if w not in _NOISE or w in ("google",) and "google" in s).strip()


def choice(t: str, n: int) -> int | str | None:
    """The answer to "which one?": a number from 1, "all", "none", "more", or None when it names no number."""
    t = re.sub(r"[^\w' ]", " ", t.lower())
    t = " ".join(w for w in once(" ".join(t.split())).split() if w not in "buddy please the open show me go uh um okay ok hey i want would like take select choose pick that this it's its say said give lets let's go with to_ think maybe".split())
    if re.fullmatch(r"(?:no|nope|none|nothing|cancel|never ?mind|stop|leave it|forget it|no one|neither|none of (?:them|these|those)|koi nahi|close|close it)(?: .{0,12})?", t):
        return "none"
    if re.fullmatch(r"(?:all|all of them|every one|everyone|everything|both|both of them|sab|all three|all two|all four)", t):
        return "all"
    if re.fullmatch(r"(?:more|next|next page|others?|the rest|show more)", t):
        return "more"
    words = [w for w in t.split() if w not in "number no tab tap tabs one's picture video option index with at on in a an and wala wali".split()]
    if re.fullmatch(r"(?:last|last one|aakhri|akhri)", " ".join(words)):
        return n
    if len(words) > 1 and words[-1] in ("one", "ones"):        # "second one"
        words = words[:-1]
    found = list(dict.fromkeys(_NUM.get(w) for w in words))      # nothing but the number is left
    if len(found) == 1 and found[0] and found[0] <= n:
        return found[0]
    return None


def fits(tabs: list[dict], what: str) -> list[dict]:
    """The tabs that words like "youtube" or "youtube cats" mean; all of them for no words at all."""
    if not what:
        return tabs
    site = _site(what)
    rest = what
    if site:
        name = site[0].replace("google drive", "drive")
        hit = [x for x in tabs if re.search(rf"\b(?:{pages.SITES[site[0]][0]})\b", x["name"].lower()) or re.search(rf"(?:^|\.){re.escape(name.replace(' ', ''))}\.|^mail\.google" if site[0] == "gmail" else rf"(?:^|\.){re.escape(name)}\.", x.get("host") or "")]
        if site[0] == "google":                              # Google itself, not its mail or its files
            hit = [x for x in hit if not re.search(r"(?:mail|docs|drive|calendar|photos|meet)\.google", x.get("host") or "") or "google" in x["name"].lower()]
        rest = " ".join(w for w in what.replace(site[1], " ").split() if w not in _NOISE)
        if not rest or not hit:
            return hit
        tabs = hit
    want = [w for w in rest.split() if len(w) > 1 or w.isdigit()]
    if not want:
        return tabs if site else []
    scored = []
    for x in tabs:
        have = re.findall(r"[a-z0-9']+", x["name"].lower()) + re.findall(r"[a-z0-9]+", (x.get("host") or "").lower())
        joined = "".join(have)
        near = lambda w: max([1.0 if len(w) > 3 and w.replace("'", "") in joined else 0.0] + [difflib.SequenceMatcher(None, w, h).ratio() for h in have if abs(len(h) - len(w)) < 4])
        if len(rest) > 3 and re.sub(r"[^a-z0-9]", "", rest) in re.sub(r"[^a-z0-9]", "", x["name"].lower() + " " + (x.get("host") or "")):      # "mr beast": MrBeast
            scored.append((1.0, x))
            continue
        scored.append((sum(r for w in want if (r := near(w)) >= 0.78) / len(want), x))
    top = max((s for s, _ in scored), default=0)
    return [x for s, x in scored if s >= max(0.6, top - 0.05)]


def windows_open() -> list[dict]:
    """Browser windows, the front one first, without private ones."""
    return [w for w in windows.open_windows() if w["exe"] in BROWSERS and not aware.PRIVATE.search(w["title"])]


def _go_there(win: dict, url: str) -> bool:
    """The address into the tab in front of this window."""
    from hands import Hands
    if not windows.focus(win):
        return False
    hands = Hands()
    hands.press("ctrl+l")
    time.sleep(0.12)
    hands.type(url)
    hands.press("enter")
    return True


def open_url(url: str) -> bool:
    """Every web page Buddy opens goes through here: a new tab, or the one you have open when you said so or it is empty."""
    if re.match(r"https?://", url):
        win = next(iter(windows_open()), None)
        title = clean(win["title"]) if win else ""
        if win and (time.time() < want_same or BLANK.match(title)) and _go_there(win, url):
            log("Opened in the same tab")
            _last.clear()
            _last.update(at=0.0)
            return True
        _last.update(at=time.time(), url=url, hwnd=win and win["hwnd"], title=title)
    return webbrowser.open(url)


class Tabs:
    """Reads the tabs, and remembers what each looked like."""

    def __init__(self, ask, playing=lambda: [], pause=lambda names: None) -> None:
        self.ask, self.playing, self.pause = ask, playing, pause
        self.lock = threading.Lock()
        self.pictures: dict[tuple, tuple] = {}              # (window, title) -> (picture, when)
        self.hosts: dict[str, str] = {}                     # title -> "github.com"

    def list(self) -> list[dict]:
        """Every tab, the front window first: {id, name, on, hwnd, app, host}."""
        wins = {w["hwnd"]: w for w in windows_open()}
        if not wins:
            return []
        found = self.ask("tabs " + " ".join(map(str, wins))).get("tabs") or []
        found = [found] if isinstance(found, dict) else found
        out = [{**x, "name": clean(x["name"]), "app": wins[x["hwnd"]]["app"]} for x in found if x.get("hwnd") in wins]
        return [{**x, "host": self.hosts.get(x["name"], "")} for x in out]

    def show(self, tab: dict, front: bool = True) -> bool:
        win = next((w for w in windows.open_windows() if w["hwnd"] == tab["hwnd"]), None)
        if not win or front and not windows.focus(win):
            return False
        return bool(self.ask("pick " + tab["id"]).get("ok"))

    # -------------------------------------------------- what they look like
    def snap(self, hwnd: int, name: str) -> bool:
        """A small picture of the page in this window, kept under its title."""
        shot = page_picture(hwnd)
        if shot is None:
            return False
        with self.lock:
            self.pictures[(hwnd, name)] = (shot, time.time())
            for old in sorted(self.pictures, key=lambda k: self.pictures[k][1])[:-60]:
                del self.pictures[old]
        return True

    def picture(self, tab: dict):
        with self.lock:
            hit = self.pictures.get((tab["hwnd"], tab["name"])) or next((v for (h, n), v in self.pictures.items() if n == tab["name"]), None)
        return hit and hit[0]

    def watch(self) -> None:
        """Remembers the tab in front of each browser window that can be seen, when it changes and now and then."""
        before: dict[int, tuple] = {}
        while True:
            time.sleep(1.5)
            try:
                for w in windows_open()[:3]:
                    name = clean(w["title"])
                    if windows.user32.IsIconic(w["hwnd"]) or BLANK.match(name):
                        continue
                    same, at = before.get(w["hwnd"], ("", 0.0))
                    if same != name:                         # new: give it a moment to load
                        before[w["hwnd"]] = (name, 0.0)
                    elif time.time() - at > (45 if at else 0) and (w["active"] or not at):
                        before[w["hwnd"]] = (name, time.time())
                        self.snap(w["hwnd"], name)
                        if name not in self.hosts:
                            self.hosts[name] = str(self.ask(f"site {w['hwnd']}").get("site") or "").lower()
                            if len(self.hosts) > 300:
                                self.hosts.pop(next(iter(self.hosts)))
            except Exception as e:
                log(f"Looking at the tabs failed: {type(e).__name__}: {e}")
                time.sleep(20)

    def fill(self, tabs: list[dict]) -> None:
        """A picture of each of these: a tab not seen yet is shown for a moment, then yours comes back."""
        missing = [x for x in tabs if self.picture(x) is None][:6]
        if not missing:
            return
        playing = set(self.playing())
        for hwnd in dict.fromkeys(x["hwnd"] for x in missing):
            win = next((w for w in windows_open() if w["hwnd"] == hwnd), None)
            if not win or not windows.focus(win):
                continue
            yours = next((x for x in self.list() if x["hwnd"] == hwnd and x["on"]), None)
            for x in (x for x in missing if x["hwnd"] == hwnd):
                if not self.show(x, front=False):
                    continue
                end = time.time() + 0.8
                while time.time() < end and clean(_title(hwnd)) != x["name"]:
                    time.sleep(0.03)
                time.sleep(0.3)                              # painted
                self.snap(hwnd, clean(_title(hwnd)) if clean(_title(hwnd)) != x["name"] and time.time() >= end else x["name"])
            if yours:
                self.show(yours, front=False)
        names = [x["name"] for x in missing]
        threading.Thread(target=self._hush, args=(names, playing), daemon=True).start()

    def _hush(self, names: list[str], before: set) -> None:
        """A video that started only because its tab was shown for a moment is paused again."""
        end = time.time() + 8
        while time.time() < end:
            new = [p for p in self.playing() if p not in before and any(p.lower() in n.lower() for n in names)]
            if new:
                log("Paused a video that started by itself")
                self.pause(new)
                return
            time.sleep(0.5)


def _title(hwnd: int) -> str:
    import ctypes
    size = windows.user32.GetWindowTextLengthW(hwnd)
    text = ctypes.create_unicode_buffer(size + 1)
    windows.user32.GetWindowTextW(hwnd, text, size + 1)
    return text.value


def page_picture(hwnd: int):
    """The page itself (no tab strip and address bar), small."""
    import ctypes
    from ctypes import wintypes
    from PIL import Image
    import screen
    whole = screen._picture(hwnd)
    if whole is None:
        return None
    u = ctypes.WinDLL("user32")
    u.FindWindowExW.restype, u.FindWindowExW.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
    u.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    outer, page = wintypes.RECT(), wintypes.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(outer))
    child = u.FindWindowExW(hwnd, None, "Chrome_RenderWidgetHostHWND", None)
    if child and u.GetWindowRect(child, ctypes.byref(page)):
        box = (max(0, page.left - outer.left), max(0, page.top - outer.top), min(whole.width, page.right - outer.left), min(whole.height, page.bottom - outer.top))
        if box[2] - box[0] > 200 and box[3] - box[1] > 150:
            whole = whole.crop(box)
    w, h = whole.size
    tall = min(h, round(w * SMALL[1] / SMALL[0]))             # the top of the page, in the shape of the picture
    return whole.crop((0, 0, w, tall)).resize(SMALL, Image.LANCZOS)


NUMBER_WORDS = "no one two three four five six seven eight nine ten eleven twelve".split()


def spoken(n: int) -> str:
    return NUMBER_WORDS[n] if n < len(NUMBER_WORDS) else str(n)


class TabWork:
    """Mixed into Buddy: what he does when you talk about tabs."""
    options = None                                          # the numbered tabs on show: {"tabs", "close", "until", "label"}

    def start_tabs(self) -> None:
        def ask(line: str) -> dict:
            self.make_agent()
            return self.agent.screen.ask(line)
        self.tabs = Tabs(ask, lambda: self.desk.playing(), lambda names: self.desk.pause())

    def same_tab(self, text: str, t: str) -> str | None:
        """"Search for cats on the same tab": what is left of the sentence, with the page going into the tab you have open.
        None: the sentence was only "no, on the same tab" and is done."""
        global want_same
        want_same = 0.0
        if _ONLY_SAME.match(t) and time.time() - _last["at"] < 120 and _last.get("hwnd"):
            self.background("Moving it over...", self._redo_same)
            return None
        plain = once(re.sub(r"\s+", " ", re.sub(r"[,!?]+", " ", text)).strip(" ."))
        if re.match(r"\W*(?:type|write|message|tell|send|remind|note|when i say|remember)\b", plain, re.I) or not SAME.search(plain):
            return text
        rest = re.sub(r"\s+", " ", SAME.sub(" ", plain)).strip(" ,.")
        rest = re.sub(r"(?: (?:and|but|on|in|only))+$", "", rest, flags=re.I)
        if len(rest.split()) < 2 or not WEB.match(_LEAD.sub("", rest.lower())):
            return text
        want_same = time.time() + 45
        # "search for cats here" on YouTube means YouTube
        front = next(iter(windows_open()), None)
        looking = re.match(r"(?:\w+ ){0,3}?(?:search|look up|find)\b", rest, re.I)
        if front and looking and not _site(rest.lower()) and not re.search(r"\b(?:google|wikipedia|maps)\b", rest, re.I):
            name = clean(front["title"])
            on = next((s for s in ("youtube", "amazon", "github", "wikipedia") if re.search(rf"[-\u2013|\u00b7] {s}\b|^{s}(?:\.com)?\b", name, re.I) or s in self.tabs.hosts.get(name, "")), None)
            if on:
                rest += f" on {on}"
        log("In the tab you have open")
        return rest

    def tab_facts(self, t: str) -> str:
        """The names of your tabs for the planner, only when you talk about the browser."""
        if not re.search(r"\b(?:tabs?|taps?|chrome|browser|edge|website|web ?page|web ?site|open|opened)\b", t) and not _site(t):
            return ""
        try:
            found = self.tabs.list()
        except Exception as e:
            log(f"Reading the tabs failed: {type(e).__name__}: {e}")
            return ""
        return "".join(f"\n- browser tab{', in front' if x['on'] else ''}: {aware.clean(x['name'])[:70]}" for x in found[:15] if not aware.PRIVATE.search(x["name"]))

    def _redo_same(self) -> None:
        """The page he just opened in a new tab goes into the tab you had, and the new one is closed."""
        was = dict(_last)
        _last.update(at=0.0)
        mine = [x for x in self.tabs.list() if x["hwnd"] == was["hwnd"]]
        yours = next((x for x in mine if x["name"] == was["title"]), None)
        new = next((x for x in mine if x["on"]), None)
        win = next((w for w in windows_open() if w["hwnd"] == was["hwnd"]), None)
        if not win or not yours or not new:
            self.reply("I can't find the tab you had before.", mood="sad", follow_up=True)
            return
        if new["id"] != yours["id"]:
            self._close([new])
            self.tabs.show(yours)
            time.sleep(0.2)
        _go_there(win, was["url"])
        self.reply("Done, it's in the same tab now.", follow_up=True)

    def tab_request(self, t: str) -> bool:
        """True when the sentence was about your tabs and is taken care of."""
        want = parse(t)
        if not want:
            return False
        front = windows.front()
        if want.get("this") and (not front or front["exe"] not in BROWSERS):
            return False
        found = self.tabs.list()
        if not found:
            if want.get("sure") and want["do"] == "open" and not want.get("mine"):
                return False
            if want["do"] == "open" and want.get("what") and not want.get("mine"):
                return False
            self.reply("You don't have a browser window open." if not windows_open() else "I can't read the tabs of this browser.", follow_up=True)
            return True
        do, what = want["do"], want.get("what", "")
        mine = [x for x in found if x["hwnd"] == found[0]["hwnd"]]
        label = self._label(what)
        log(f"Tabs: {do}, {len(found)} open")
        if do == "reopen":
            self._keys(found[0]["hwnd"], "ctrl+shift+t")
            self.reply("It's back.", follow_up=True)
        elif do == "step":
            at = next((i for i, x in enumerate(mine) if x["on"]), 0)
            self.tabs.show(mine[(at + want["way"]) % len(mine)])
            self.reply("Done." if len(mine) > 1 else "You only have one tab open.", follow_up=True)
        elif do in ("count", "list"):
            hits = fits(found, what)
            if not hits:
                self.reply(f"You don't have {label.strip() and 'a ' + label}tab open.", follow_up=True)
            elif do == "count":
                self.reply(f"You have {spoken(len(hits))} {label}tab{'s' if len(hits) != 1 else ''} open.", follow_up=True)
            else:
                self.offer_tabs(hits, label)
        elif do == "close" and want.get("this"):
            self._close_say([next((x for x in mine if x["on"]), mine[0])], "Closed it.")
        elif do == "close" and want.get("others"):
            rest = [x for x in mine if not x["on"]]
            if rest:
                self.ask_first(f"Do you want me to close the other {spoken(len(rest))} tab{'s' if len(rest) != 1 else ''}?", lambda: self._close_say(rest))
            else:
                self.reply("There are no other tabs.", follow_up=True)
        else:
            return self._pick_tab(want, found, mine, what, label)
        return True

    def _pick_tab(self, want: dict, found: list, mine: list, what: str, label: str) -> bool:
        closing, n = want["do"] == "close", want.get("n")
        hits = fits(found, what) if what else mine if n else found
        if not hits:
            site = _site(what)
            if not closing and site:                         # none open: then a new one
                open_url(pages.SITES[site[0]][1])
                self.reply(f"You had no {label}tab open, so I opened one.", follow_up=True)
                return True
            if want.get("mine") or closing:
                self.reply(f"I can't find a {label}tab.", mood="sad", follow_up=True)
                return True
            return False                                     # "the images tab": something on the page itself
        if n:
            if n > len(hits):
                self.reply(f"You only have {spoken(len(hits))} {label}tab{'s' if len(hits) != 1 else ''} open.", follow_up=True)
                return True
            hits = [hits[n - 1 if n > 0 else -1]]
        elif closing and want.get("every") and len(hits) > 1:
            self.ask_first(f"Do you want me to close {'both' if len(hits) == 2 else 'all ' + spoken(len(hits))} {label}tabs?", lambda: self._close_say(hits))
            return True
        if len(hits) > 1:
            self.offer_tabs(hits, label, closing)
        elif closing:
            self._close_say(hits, f"Closed the {label}tab.")
        else:
            self._show_tab(hits[0], label)
        return True

    @staticmethod
    def _label(what: str) -> str:
        """"youtube cats" -> "YouTube cats " """
        site = _site(what) if what else None
        if site:
            what = re.sub(rf"\b{re.escape(site[1])}\b", pages.NAMES.get(site[0], site[0].title()), what)
        return what + " " if what else ""

    def _show_tab(self, tab: dict, label: str = "") -> None:
        there = tab["on"] and (windows.front() or {}).get("hwnd") == tab["hwnd"]
        ok = self.tabs.show(tab)
        self.reply("You're already on it." if there else f"Here's your {label}tab." if ok else "That tab is gone.", mood="happy" if ok else "sad", follow_up=True)

    def offer_tabs(self, hits: list[dict], label: str = "", closing: bool = False) -> None:
        """Pictures with numbers, and a question."""
        def work() -> None:
            self.tabs.fill(hits)
            self.show_options({"tabs": hits, "close": closing, "label": label, "until": time.time() + 90})
            much = f"You have {spoken(len(hits))} {label}tab{'s' if len(hits) != 1 else ''} open."
            self.reply(f"{much} Which number should I {'close' if closing else 'open'}?" if len(hits) > 1 else much, follow_up=True)
        self.background("Looking at your tabs...", work)

    def show_options(self, options: dict, page: int = 0) -> None:
        self.options = {**options, "page": page}
        hits = options["tabs"]

        def take(x):
            return lambda: self.take_option(options, x)
        self.ui.set(sheet={"title": f"{len(hits)} {options['label']}tab{'s' if len(hits) != 1 else ''} open", "buttons": [], "stay": 90, "page": page,
                           "rows": [(f"{i}. {short(x['name'])}", take(x), None) for i, x in enumerate(hits, 1)],
                           "tiles": [{"picture": self.tabs.picture(x), "name": short(x["name"]), "on": x["on"]} for x in hits]})

    def take_option(self, options: dict, tab: dict) -> None:
        self.options = None
        self.ui.set(sheet=None)
        if options["close"]:
            self._close_say([tab], "Closed it.")
        else:
            self._show_tab(tab)

    def option_answer(self, options: dict, text: str) -> bool:
        """"Two", "the second one", "the cats one": what you chose. False: you asked for something else."""
        hits = options["tabs"]
        said = choice(text, len(hits))
        log(f"Chosen from the list: {said}")
        if isinstance(said, int):
            self.take_option(options, hits[said - 1])
        elif said == "none":
            self.reply("Okay.", follow_up=True)
        elif said == "more":
            pages_ = -(-len(hits) // 6)
            self.show_options(options, (options.get("page", 0) + 1) % pages_)
            self.reply("Which number?", follow_up=True)
        elif said == "all":
            if options["close"]:
                self._close_say(hits)
            else:
                self.show_options(options, options.get("page", 0))
                self.reply("I can only show one at a time. Which number?", follow_up=True)
        else:
            words = text.lower().strip(" .!?,")
            some = self.narrow(hits, words)
            if some is not None:
                label = self._label(_site(words)[1]) if _site(words) else ""
                if some:
                    self.offer_tabs(some, label, options["close"])
                else:
                    self.show_options(options, options.get("page", 0))
                    self.reply(f"None of these is a {label}tab. Which number?", follow_up=True)
                return True
            new = parse(words)
            if new and (new["do"] != "open" or new.get("n") is None and not new.get("what")):
                return False
            named = fits(hits, _words(re.sub(rf"^{_OPEN}\b", "", words))) if len(words.split()) <= 8 and not WEB.match(words.replace("open", "")) else []
            if len(named) == 1:
                self.take_option(options, named[0])
            elif len(words.split()) <= 2 and not re.match(_CLOSE + r"|play|pause|stop|scroll|mute|volume|open|search", words):
                self.show_options(options, options.get("page", 0))
                self.reply(f"Which number? One to {spoken(len(hits))}.", follow_up=True)
            else:
                return False
        return True

    @staticmethod
    def narrow(hits: list[dict], words: str) -> list[dict] | None:
        """"Which one of these are for YouTube?", "only the YouTube ones": a shorter list. None: it isn't about the list."""
        t = re.sub(r"\s+", " ", _WHEN.sub(" ", re.sub(r"[^\w' ]", " ", words))).strip()
        t = re.sub(r"^(?:(?:no|and|but|so|okay|ok|i said|i mean|i meant|buddy) )+", "", t)
        about = re.search(r"\b(?:these|those|them|ones?|tabs?|list)\b", t)
        begins = re.match(r"(?:which|what|how many|are|is|any|only|just|show|the|tell me|list|i want|give me)\b", t)
        if not begins or not (about or _site(t)) or len(t.split()) > 14 or WEB.match(t) and not about:
            return None
        what = " ".join(w for w in _words(t).split() if w not in _ASKING and w not in ("only", "just", "belong", "come", "comes", "ones"))
        if not what:
            return None
        some = fits(hits, what)
        if not some and not _site(what):
            return None
        return None if len(some) == 1 and not re.match(r"(?:which|what|how many|are|is|any)\b", t) else some      # "the cats one" is a choice

    def _keys(self, hwnd: int, keys: str) -> bool:
        """A shortcut for this browser window, and for nothing else."""
        from hands import Hands
        win = next((w for w in windows_open() if w["hwnd"] == hwnd), None)
        if not win or not windows.focus(win):
            return False
        Hands().press(keys)
        return True

    def _close(self, tabs_: list[dict]) -> int:
        """Closes exactly these tabs; stops when one can't be brought to the front."""
        done = 0
        for x in tabs_:
            if not self.tabs.show(x):
                break
            time.sleep(0.12)
            if not any(y["id"] == x["id"] and y["on"] for y in self.tabs.list()) or not self._keys(x["hwnd"], "ctrl+w"):
                break
            done += 1
            time.sleep(0.25)
        return done

    def _close_say(self, tabs_: list[dict], say: str = "") -> None:
        before = next((x for x in self.tabs.list() if x["on"]), None)
        done = self._close(tabs_)
        if before and before["id"] not in {x["id"] for x in tabs_}:
            self.tabs.show(before)
        if done:
            hwnd = tabs_[0]["hwnd"]

            def back() -> str:
                for _ in range(done):
                    self._keys(hwnd, "ctrl+shift+t")
                    time.sleep(0.3)
                return "Opened again."
            self.undos = self.undos[-9:] + [back]
        if done < len(tabs_):
            self.reply(f"I closed {spoken(done)} of {spoken(len(tabs_))}." if done else "I couldn't close it.", mood="sad", follow_up=True)
        else:
            self.reply(say or f"Closed {spoken(done)} tabs. Say undo to get them back.", follow_up=True)
