"""Everything about your screens: moving a window, all windows or Buddy from one to another, Buddy on all of them at once,
and duplicating or extending the picture. Where each screen stands comes from Windows' own display settings."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import re

import screen

_S = r"(?:screens?|monitors?|displays?|tv|projector)"
_ADJ = (r"(?:next|other|second|2nd|first|1st|third|3rd|previous|another|main|primary|laptop(?:'s)?|original|old|same|current|left|right|upper|top|lower|bottom|"
        r"big|bigger|small|external|extended|hand|side|whole)")
_WHERE = (rf"(?P<where>(?:here|there)|(?:(?P<det>the|my|this|that|your|an?|it's|its) )?(?P<adj>(?:{_ADJ} )*){_S}(?P<side>,? (?:which is |that is |that's )?(?:(?:on|to|at) (?:the |my )?(?:right|left|top|bottom)(?: side| of .*)?|above|below|under(?:neath)?)(?: .*)?)?)"
          r"(?P<which>,? (?:like |the one )?(?:which|that|where|i'm|i am)\b.*)?")
_GO = r"(?:move|bring|put|send|take|drag|shift|throw|push|get|pull|open|show|go|come|jump|switch|hop|place|transfer)"
MOVE = re.compile(rf"^{_GO}(?: (?P<what>.+?))??(?: (?:back|over|up|down|now|again))*(?: (?:to|on|onto|in|into|at|towards))? {_WHERE}$")
REST = re.compile(rf"^(?:back )?(?:to|on|onto) {_WHERE}$")                     # the end of a sentence he only half heard
COME = re.compile(r"^(?:come|move) back$|^(?:come|move) (?:over )?here$")
BOTH = re.compile(rf"^(?:appear|show(?: up| yourself)?|stay|be|come|sit|i want (?:you|to see you)|i (?:want|need) you to (?:be|appear|show(?: up)?|stay)|(?:put|show) (?:yourself|the notch|buddy)|mirror yourself|duplicate yourself)"
                  rf"(?: up)?(?: (?:to|on|in|at|across))+ (?:both|all|every|each|the two|two)(?: of)?(?: the| my)?(?: {_S})?(?: at (?:once|the same time))?$")
ONE = re.compile(rf"^(?:only |just )?(?:appear|show(?: up| yourself)?|stay|be|come|i want you|put yourself)(?: only| just)? (?:on|in) (?:only |just )?(?:one|a single|this|the main|a) {_S}(?: only)?$|^(?:don'?t|do not|stop) (?:appear(?:ing)?|show(?:ing)?(?: yourself)?|stay(?:ing)?)(?: up)? on (?:both|all|every)(?: the| my)? {_S}$")
_PIC = rf"(?: (?:the|my|this|both|all))*(?: (?:laptop|computer|pc))?(?: {_S})+"
MODES = [(re.compile(p), m) for p, m in (
    (rf"^(?:duplicate|mirror|clone|copy)(?:{_PIC})(?: (?:on|to|in|across) (?:both|all|the other|my other|the second|another)(?: {_S})?)?$|^(?:show|have|put) the same (?:thing|picture|screen) on (?:both|all)(?: the| my)?(?: {_S})?$|^(?:duplicate|mirror) mode(?: on)?$", "clone"),
    (rf"^(?:extend)(?:{_PIC})(?: (?:on|to|across|over) .*)?$|^(?:(?:stop|undo|don'?t) (?:duplicat(?:e|ing)|mirror(?:ing)?|clon(?:e|ing))(?:{_PIC})?)$|^extend(?:ed)? mode(?: on)?$|^(?:use|make)(?:{_PIC}) (?:as )?(?:two|separate|different)(?: {_S})?$", "extend"),
    (rf"^(?:use |show |turn on |keep )?(?:only|just) (?:use )?(?:the |my )?(?:laptop|main|first|pc|computer)(?:'s)?(?: {_S})?(?: only)?$|^(?:use |show )?(?:the |my )?(?:laptop|pc|computer|main|first) {_S} only$|^(?:turn|switch) off (?:the |my )?(?:second|other|external|big) {_S}$", "internal"),
    (rf"^(?:use |show |turn on |keep )?(?:only|just) (?:use )?(?:the |my )?(?:second|other|external|big)(?: {_S})?(?: only)?$|^(?:use |show )?(?:the |my )?(?:second|other|external) {_S} only$|^(?:turn|switch) off (?:the |my )?laptop(?:'s)? {_S}$", "external"))]
HIM = re.compile(r"^(?:you|yourself|your self|your ?self|buddy|(?:the |your )?(?:notch|island|bar)|him|over|back)$")
THIS = re.compile(r"^(?:this|it|that|this (?:window|app|tab|one|thing|page|video)|the (?:window|app|tab|page|video)|the current (?:window|app))$")
ALL = re.compile(r"^(?:all|everything|(?:all|every)(?: of)?(?: the| my)?(?: open)? (?:windows?|apps?|tabs?|things?|of (?:them|it)))$")
NOT = re.compile(r"\b(?:picture|photo|screenshot|screen ?shot|brightness|volume|of|recording|video of|time|message|reminder|sleep|what|who|how|play|search|type|write)\b")
_LEAD = re.compile(r"^(?:(?:please|now|okay|ok|and|then|hey|buddy|just|so|can you|could you|will you|would you|i want you to|i want to|i need you to|you should|let's) )+")


def parse(t: str) -> dict | None:
    """What a normalised sentence wants with the screens, or None."""
    t = re.sub(r" (?:please|now|right now|for me|buddy|okay|ok|thanks)$", "", _LEAD.sub("", t.strip()))
    if BOTH.match(t):
        return {"do": "both", "on": True}
    if ONE.match(t):
        return {"do": "both", "on": False}
    for pattern, mode in MODES:
        if pattern.match(t):
            return {"do": "mode", "mode": mode}
    if re.match(rf"^(?:how many|which|what) {_S} (?:do i have|are (?:there|connected|you on|u on)|am i (?:on|using))\b", t):
        return {"do": "tell"}
    if COME.match(t):
        return {"do": "move", "what": "you", "where": "original" if "back" in t else "this", "open": False}
    m = MOVE.match(t) or REST.match(t)
    if not m:
        return None
    what = (m.groupdict().get("what") or "").strip()
    verb = t.split()[0]
    what = re.sub(r"^(?:the|my) (?=\w+(?: \w+)?$)", "", re.sub(r" (?:window|app|application)$", "", what)) if not THIS.match(what) and not ALL.match(what) else what
    where = " ".join(x for x in (m["where"], m["side"] or "", m["which"] or "") if x)
    place = bool((m["adj"] or "").strip() or m["side"] or m["which"] or m["det"] in ("this", "that") or m["where"] in ("here", "there"))
    if NOT.search(what) or verb == "show" and not what or " and " in f" {what} " and "and" not in what.split()[:-1]:
        return None
    if not place and not (m["det"] == "my" and verb in ("move", "bring", "drag", "shift") and what):
        return None
    if m["where"] in ("here", "there") and (not what or verb not in ("move", "bring", "drag", "shift", "pull")):
        return None
    half = not MOVE.match(t)
    if not what and not half and verb not in ("move", "go", "come", "jump", "switch", "hop", "shift"):
        return None
    kind = "last" if half else "you" if not what or HIM.match(what) else "this" if THIS.match(what) else "all" if ALL.match(what) else what
    return {"do": "move", "what": kind, "where": where, "open": verb in ("open", "show")}


def beside(screens: list[dict], here: int, way: str) -> int | None:
    """The screen on that side, as they stand in the display settings."""
    x0, y0, x1, y1 = screens[here]["full"]
    best = None
    for i, s in enumerate(screens):
        a0, b0, a1, b1 = s["full"]
        gap = {"right": a0 - x1, "left": x0 - a1, "above": y0 - b1, "below": b0 - y1}[way]
        off = abs((b0 + b1) - (y0 + y1)) if way in ("left", "right") else abs((a0 + a1) - (x0 + x1))
        if i != here and gap > -60 and (best is None or (gap, off) < best[0]):
            best = ((gap, off), i)
    return best[1] if best else None


def resolve(screens: list[dict], here: int, where: str, using: int, origin: int | None = None) -> int | str:
    """The number of the screen meant, or a sentence saying why there is none."""
    w = f" {where} "
    main = next((i for i, s in enumerate(screens) if s["primary"]), 0)
    if re.search(r"\b(?:original|old|same|back)\b", w):
        return origin if origin is not None and origin < len(screens) and origin != here else using if using != here else main
    if re.search(r"\b(?:this|here|current|using|looking|working)\b", w):
        return using
    if re.search(r"\b(?:main|primary|first|1st|laptop(?:'s)?)\b", w):
        return main
    if re.search(r"\b(?:third|3rd)\b", w):
        return 2 if len(screens) > 2 else "You don't have a third screen connected."
    for way, words in (("right", "right"), ("left", "left"), ("above", "top|upper|above"), ("below", "bottom|lower|below|under(?:neath)?")):
        if re.search(rf"\b(?:{words})\b", w):
            there = beside(screens, here, way)
            if there is None:                                   # already there, or there is none on that side
                back = {"right": "left", "left": "right", "above": "below", "below": "above"}[way]
                return here if beside(screens, here, back) is not None else f"There is no screen {name_side(way)}."
            return there
    if re.search(r"\b(?:second|2nd|external|extended|big|bigger|tv|projector)\b", w):
        return next((i for i in range(len(screens)) if i != main), main)
    return (here + (-1 if "previous" in w else 1)) % len(screens)


def name_side(way: str) -> str:
    return {"right": "on the right", "left": "on the left", "above": "above", "below": "below"}[way]


def name(screens: list[dict], i: int) -> str:
    """"the main screen", "the screen on the right" """
    if screens[i]["primary"]:
        return "the main screen"
    main = next((n for n, s in enumerate(screens) if s["primary"]), 0)
    way = next((w for w in ("right", "left", "above", "below") if beside(screens, main, w) == i), None)
    return f"the screen {name_side(way)}" if way else "the other screen"


def using(screens: list[dict]) -> int:
    """The screen you are working on: where the mouse is."""
    at = ctypes.wintypes.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(at))
    i = screen.index_at(screens, at.x, at.y)
    return i if i is not None else next((n for n, s in enumerate(screens) if s["primary"]), 0)


TOPOLOGY = {"internal": 1, "clone": 2, "extend": 4, "external": 8}


def set_mode(mode: str, only_ask: bool = False) -> bool:
    """Duplicate, extend, or one screen only: the same as Windows + P. `only_ask`: would it work?"""
    return ctypes.windll.user32.SetDisplayConfig(0, None, 0, None, (0x40 if only_ask else 0x80) | TOPOLOGY[mode]) == 0


def connected() -> int:
    """How many screens are plugged in, also when only one of them is on."""
    paths, modes = ctypes.c_uint32(), ctypes.c_uint32()
    if ctypes.windll.user32.GetDisplayConfigBufferSizes(2, ctypes.byref(paths), ctypes.byref(modes)):
        return len(screen.monitors())
    return paths.value


def where_are_they() -> str:
    """One line for the planner and for questions: "2 screens: main 1920x1080; one on the right 1920x1080"."""
    s = screen.monitors()
    size = lambda m: f"{m['full'][2] - m['full'][0]}x{m['full'][3] - m['full'][1]}"
    return f"{len(s)} screen{'s' if len(s) != 1 else ''}: " + "; ".join(f"{name(s, i)} {size(m)}" for i, m in enumerate(s))
