"""The timer card and the activity tiles. Sizes, colours and references: DESIGN.md, "Timer" and "Activity"."""

from __future__ import annotations

import time
from datetime import datetime

from PIL import Image, ImageDraw, ImageOps

import activity
import loaders
import notch
import urdu

DEEP, CYAN, DARK, DEEPER = "#1B4F6B", "#14DDF7", "#163D52", "#22607F"
PRESETS = (5, 10, 20)
SOON = "coming soon"


def clock(seconds: float) -> str:
    s = max(0, round(seconds))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def timer(P, t: dict, do: dict, over, pressed) -> dict:
    """`t`: {"left", "total", "label", "paused"}; `do`: what each button does."""
    w, top, tall = P(400), P(44), P(138)
    h = top + tall + P(10)
    img = Image.new("RGB", (w, h), notch.BLACK)
    d, bold = ImageDraw.Draw(img), notch.font("seguisb.ttf", P(12))
    hits, x = [], (w - 3 * P(84) - 2 * P(8)) // 2
    for m in PRESETS:
        box, lit = (x, P(8), x + P(84), P(36)), round(t["total"]) == m * 60
        fill = (notch.PRESSED if pressed == do[m] else notch.HOVER if over == do[m] else notch.CHIP) if not lit else DEEPER if over == do[m] else DEEP
        notch.rounded(img, box, P(10), fill)
        d.text(((box[0] + box[2]) / 2, P(22)), f"{m} mins", font=bold, fill=CYAN if lit else notch.WHITE, anchor="mm")
        hits.append((box, do[m]))
        x += P(92)
    split = w - P(10) - P(160)
    face = notch.font("segoeui.ttf", P(13))
    d.text((P(24), top + P(20)), notch.clip((t["label"] or "Timer").capitalize() + (" \u00b7 paused" if t["paused"] else ""), face, split - P(36)), font=face, fill=notch.SECOND, anchor="lm")
    words = clock(t["left"])
    step = P(6) if len(words) <= 5 else P(4.4)
    digits = loaders.number(words, step, notch.SECOND if t["paused"] else notch.WHITE)
    img.paste(digits, (P(24), top + P(60) - digits.height // 2))
    box = (P(24), top + tall - P(40), P(24) + P(92), top + tall - P(8))
    notch.rounded(img, box, P(10), notch.PRESSED if pressed == do["stop"] else notch.HOVER if over == do["stop"] else notch.CHIP)
    d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), "Stop", font=bold, fill=notch.WHITE, anchor="mm")
    hits.append((box, do["stop"]))
    panel, size = (split, top, w - P(10), top + tall), P(112)
    notch.rounded(img, panel, P(22), notch.CARD)
    cx, cy = (panel[0] + panel[2]) // 2, (panel[1] + panel[3]) // 2
    img.paste(loaders.ring(size, round(t["left"] / max(1, t["total"]), 3), P(11), CYAN, DARK, notch.CARD), (cx - size // 2, cy - size // 2))
    r = P(36)
    notch.rounded(img, (cx - r, cy - r, cx + r, cy + r), r, notch.PRESSED if pressed == do["pause"] else notch.CHIP if over == do["pause"] else notch.BLACK)
    if t["paused"]:
        d.polygon(((cx - P(6), cy - P(10)), (cx - P(6), cy + P(10)), (cx + P(11), cy)), fill=notch.WHITE)
    else:
        for side in (-1, 1):
            notch.rounded(img, (cx + side * P(6) - P(3), cy - P(10), cx + side * P(6) + P(3), cy + P(10)), P(2), notch.WHITE)
    hits.append(((cx - size // 2, cy - size // 2, cx + size // 2, cy + size // 2), do["pause"]))
    return {"img": img, "w": w, "h": h, "r": P(notch.OPEN_R), "eyes": (w / 2, -P(12), notch.BLACK), "mark_at": w / 2 + P(52), "hits": hits}


def guide(P, sheet: dict, over, pressed, wide_: int = 0, flat: bool = False) -> dict:
    """What he can do now: the newest thing large, at most four others as small tiles. Each: {"sign", "name", "lines": [one sentence], "short", "say": [words]}."""
    pages = -(-len(sheet["guide"]) // 5)                       # more than five new things: the next five on a page of their own
    page = sheet.get("page", 0) % pages
    first, *others = sheet["guide"][page * 5:page * 5 + 5]
    w, edge, gap, top = P(wide_ or notch.OPEN_W), P(8), P(8), P(52)
    big, small = P(104), P(62)
    line, chip = notch.font("segoeui.ttf", P(12)), notch.font("seguisb.ttf", P(12))
    rows = -(-len(others) // 2)
    h = top + big + rows * (small + gap) + edge
    img = Image.new("RGB", (w, h), notch.BLACK)
    d, hits = ImageDraw.Draw(img), []
    title, grey = notch.font("seguisb.ttf", P(15)), notch.font("segoeui.ttf", P(13))
    name, number = sheet.get("version") or (sheet["title"], "")  # the version's name, then its number
    lead = P(18 if flat else 76)                               # beside the eyes, or alone
    d.text((lead, P(27)), name, font=title, fill=notch.WHITE, anchor="lm")
    d.text((lead + P(8) + title.getlength(name), P(28)), number, font=grey, fill=notch.SECOND, anchor="lm")

    if pages > 1:
        label = f"More   {page + 1} of {pages}"
        box = (w - edge - P(24) - int(chip.getlength(label)), P(13), w - edge, P(41))
        notch.rounded(img, box, P(14), notch.PRESSED if pressed == "more" else notch.HOVER if over == "more" else notch.CHIP)
        d.text(((box[0] + box[2]) / 2, P(27)), label, font=chip, fill=notch.WHITE, anchor="mm")
        hits.append((box, "more"))

    notch.rounded(img, (edge, top, w - edge, top + big), P(18), notch.CARD)
    words, x = (first["say"] or [""])[0], P(82)               # not everything can be tried by a click
    wide = int(chip.getlength(words)) + P(24) if words else 0
    box, action = (w - edge - P(14) - wide, top + P(14), w - edge - P(14), top + P(42)), ("say", words)
    notch.rounded(img, (P(22), top + P(14), P(66), top + P(58)), P(22), notch.BLACK)
    d.text((P(44), top + P(36)), first["sign"], font=notch.font("SegoeIcons.ttf", P(18)), fill=notch.WHITE, anchor="mm")
    d.text((x, top + P(20)), "New", font=notch.font("seguisb.ttf", P(11)), fill="#6EA0FF", anchor="lm")
    d.text((x, top + P(39)), notch.clip(first["name"], notch.font("seguisb.ttf", P(17)), box[0] - x - P(8)), font=notch.font("seguisb.ttf", P(17)), fill=notch.WHITE, anchor="lm")
    for n, text in enumerate(notch.wrap(first["lines"][0], line, w - edge - P(16) - x)[:2]):
        d.text((x, top + P(63) + n * P(18)), text, font=line, fill=notch.SECOND, anchor="lm")
    if words:
        notch.rounded(img, box, P(14), notch.PRESSED if pressed == action else notch.HOVER if over == action else notch.CHIP)
        d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), words, font=chip, fill=notch.WHITE, anchor="mm")
        hits.append((box, action))

    half = (w - 2 * edge - gap) // 2
    for n, p in enumerate(others):
        alone = n == len(others) - 1 and not n % 2             # an odd one takes the whole line
        x, y = edge + n % 2 * (half + gap), top + big + gap + n // 2 * (small + gap)
        box, action = (x, y, w - edge if alone else x + half, y + small), ("say", (p["say"] or [""])[0])
        notch.rounded(img, box, P(16), notch.PRESSED if pressed == action else notch.CHIP if over == action else notch.CARD)
        d.text((x + P(26), y + small / 2), p["sign"], font=notch.font("SegoeIcons.ttf", P(17)), fill=notch.WHITE, anchor="mm")
        room = box[2] - x - P(48) - P(26)
        d.text((x + P(48), y + P(21)), notch.clip(p["name"], notch.font("seguisb.ttf", P(13)), room), font=notch.font("seguisb.ttf", P(13)), fill=notch.WHITE, anchor="lm")
        d.text((x + P(48), y + P(41)), notch.clip(p.get("short") or p["lines"][0], notch.font("segoeui.ttf", P(11)), room + P(14)), font=notch.font("segoeui.ttf", P(11)), fill=notch.SECOND, anchor="lm")
        if not p["say"]:
            continue
        d.text((box[2] - P(15), y + P(21)), "\ue76c", font=notch.font("SegoeIcons.ttf", P(9)), fill=notch.SECOND, anchor="mm")
        hits.append((box, action))
    return {"img": img, "w": w, "h": h, "r": P(notch.OPEN_R), "eyes": (P(42), P(27), notch.BLACK), "hits": hits}


def networks(P, sheet: dict, over, pressed) -> dict:
    """Wi-Fi to choose from: number, name, whether the password is known, strength. `networks`: [(name, known, signal, action)]"""
    w, bold, small = P(notch.OPEN_W), notch.font("seguisb.ttf", P(14)), notch.font("segoeui.ttf", P(12))
    chip, signs = notch.font("seguisb.ttf", P(12)), notch.font("SegoeIcons.ttf", P(16))
    rows, top, tall = sheet["networks"], P(68), P(46)
    h = top + tall * max(1, len(rows)) + P(56)
    img = Image.new("RGB", (w, h), notch.BLACK)
    d, hits = ImageDraw.Draw(img), []
    notch.rounded(img, (P(8), P(8), w - P(8), h - P(8)), P(18), notch.CARD)
    notch.rounded(img, (P(16), P(16), P(80), P(56)), P(20), notch.BLACK, notch.RIM)
    d.text((P(94), P(27)), sheet["title"], font=notch.font("seguisb.ttf", P(16)), fill=notch.WHITE, anchor="lm")
    d.text((P(94), P(46)), notch.clip(sheet["note"], small, w - P(118)), font=small, fill=notch.SECOND, anchor="lm")
    for n, (name, known, signal, action) in enumerate(rows):
        y = top + n * tall
        if over == action:
            notch.rounded(img, (P(14), y, w - P(14), y + tall), P(12), notch.PRESSED if pressed == action else notch.CHIP)
        mid = y + tall // 2
        notch.rounded(img, (P(22), mid - P(12), P(46), mid + P(12)), P(12), notch.BLUE if known else notch.HOVER)
        d.text((P(34), mid), str(n + 1), font=chip, fill=notch.WHITE, anchor="mm")
        d.text((P(58), mid - P(8)), urdu.visual(notch.clip(name, bold, w - P(130))), font=bold, fill=notch.WHITE, anchor="lm")
        d.text((P(58), mid + P(10)), "Password saved" if known else "Needs the password", font=small, fill=notch.SECOND, anchor="lm")
        for sign, colour in (("\ue701", "#3A3C42"), ("\ue701" if signal > 70 else "\ue874" if signal > 45 else "\ue873" if signal > 20 else "\ue872", notch.WHITE)):
            d.text((w - P(36), mid), sign, font=signs, fill=colour, anchor="mm")
        hits.append(((P(14), y, w - P(14), y + tall), action))
    if not rows:
        d.text((P(22), top + tall // 2), "No networks here", font=small, fill=notch.SECOND, anchor="lm")
    right = w - P(16)
    for label, action in (("Close", "close"), ("Refresh", sheet["refresh"])):
        box = (right - int(chip.getlength(label)) - P(28), h - P(46), right, h - P(16))
        notch.rounded(img, box, P(15), notch.PRESSED if pressed == action else notch.HOVER if over == action else notch.CHIP)
        d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), label, font=chip, fill=notch.WHITE, anchor="mm")
        hits.append((box, action))
        right = box[0] - P(6)
    return {"img": img, "w": w, "h": h, "r": P(notch.OPEN_R), "eyes": (P(48), P(36), notch.BLACK), "hits": hits}


def tile(P, img, box: tuple, name: str, note: str, value: str | None, signs: tuple, ends: tuple | None = None) -> tuple:
    """The frame every tile shares. Returns the room for its graph."""
    d, (x0, y0, x1, y1) = ImageDraw.Draw(img), box
    notch.rounded(img, box, P(18), notch.CARD)
    d.text((x0 + P(14), y0 + P(20)), name, font=notch.font("segoeui.ttf", P(16)), fill=notch.WHITE, anchor="lm")
    small = notch.font("segoeui.ttf", P(11))
    d.text((x0 + P(14), y0 + P(37)), note, font=small, fill=notch.SECOND, anchor="lm")
    wide = x1 - x0 > P(300)
    digits = loaders.number(value or "--", P(5)).convert("L")
    pill = (x1 - P(40), y0 + P(50 if not wide else 12), x1 - P(12), y0 + P(92 if not wide else 54))
    notch.rounded(img, pill, P(9), notch.BLACK)
    mid = (pill[0] + pill[2]) / 2
    d.text((mid, pill[1] + P(14)), signs[0], font=notch.font("SegoeIcons.ttf", P(11)), fill=notch.WHITE if value else notch.SECOND, anchor="mm")
    d.text((mid, pill[1] + P(30)), signs[1], font=notch.font("segoeui.ttf", P(9)), fill=notch.WHITE if value else notch.SECOND, anchor="mm")
    left, top = (x0 + P(14), y0 + P(53)) if not wide else (pill[0] - P(12) - digits.width, y0 + P(15))
    img.paste(notch.WHITE if value else loaders.DIM, (left, top, left + digits.width, top + digits.height), digits)
    if ends:
        tiny = notch.font("segoeui.ttf", P(10))
        d.text((x0 + P(14), y1 - P(11)), ends[0], font=tiny, fill=notch.SECOND, anchor="lm")
        d.text((x1 - P(14), y1 - P(11)), ends[1], font=tiny, fill=notch.SECOND, anchor="rm")
    return x0 + P(14), y1 - P(37), x1 - P(14), y1 - P(22)


def graph(P, img, room: tuple, parts: list) -> None:
    """One bar for each part of the day, 0 to 1; None or 0 is only a mark on the line."""
    d, (x0, y0, x1, y1) = ImageDraw.Draw(img), room
    step = (x1 - x0) / len(parts)
    for i, v in enumerate(parts):
        x = x0 + i * step
        if v:
            d.rectangle((round(x), round(y1 - max(P(2), (y1 - y0) * v)), round(x + step) - (2 if step > 3 else 1), y1), fill=notch.WHITE)
        elif i % 4 == 0:
            d.rectangle((round(x), y1 - P(5), round(x), y1), fill=loaders.DIM)


def tiles(P, got: dict, battery: tuple | None, health: dict | None = None, wide_: int = 0) -> dict:
    """`health`: {"sleep" / "heart" / "stress": {"value", "note", "line"}} once something measures them."""
    health = health or {}
    w, side, gap, tall = P(wide_ or notch.OPEN_W), P(10), P(8), P(138)
    half, top = (w - 2 * side - gap) // 2, P(4)
    h = top + 3 * tall + 2 * gap + P(12)
    img = Image.new("RGB", (w, h), notch.BLACK)
    left, right = (side, side + half), (w - side - half, w - side)
    day = ("12 AM", "11:59 PM")
    of = lambda kind: (health.get(kind) or {}).get("value")
    say = lambda kind: (health.get(kind) or {}).get("note") or SOON

    def box(row, cols):
        y = top + row * (tall + gap)
        return cols[0], y, cols[1], y + tall

    m = got["minutes"]
    graph(P, img, tile(P, img, box(0, left), "Activity", f"laptop on, {got['note']}" if got["known"] else "no record", activity.clock(m) if got["known"] else None,
                       ("\ue945", "min" if m < 60 else "h"), day), got["slots"])
    graph(P, img, tile(P, img, box(0, right), "Sleep time", say("sleep"), of("sleep"), ("\ue708", "h"), ("9 PM", "9 AM")), (health.get("sleep") or {}).get("line") or [0] * 48)
    wide = box(1, (left[0], right[1]))
    tile(P, img, wide, "Heart rate", say("heart"), of("heart"), ("\ueb52", "bpm"))
    d, tiny = ImageDraw.Draw(img), notch.font("segoeui.ttf", P(10))
    x0, x1, y0, y1 = wide[0] + P(44), wide[2] - P(14), wide[1] + P(66), wide[3] - P(26)
    for n, mark in enumerate((130, 90, 50)):
        d.text((wide[0] + P(14), y0 + (y1 - y0) * n / 2), str(mark), font=tiny, fill=notch.SECOND, anchor="lm")
    line = (health.get("heart") or {}).get("line") or []
    for i in range(48):
        x = x0 + (x1 - x0) * i / 47
        if i < len(line) and line[i]:
            y = y1 - (y1 - y0) * (min(130, max(50, line[i])) - 50) / 80
            d.rounded_rectangle((x - P(1), y - P(5), x + P(1), y + P(5)), P(1), fill=notch.WHITE)
        else:
            d.ellipse((x - P(1), y1 - P(1), x + P(1), y1 + P(1)), fill=loaders.DIM)
    for x, words, anchor in ((x0, "12 AM", "lm"), ((x0 + x1) / 2, "12 PM", "mm"), (x1, "11:59 PM", "rm")):
        d.text((x, wide[3] - P(11)), words, font=tiny, fill=notch.SECOND, anchor=anchor)
    graph(P, img, tile(P, img, box(2, left), "Stress", say("stress"), of("stress"), ("\ue95e", "%"), day), (health.get("stress") or {}).get("line") or [0] * 48)
    pct = battery[0] if battery else None
    note = "laptop battery" + (", charging" if battery and battery[1] else ", low" if pct is not None and pct <= 20 else "")
    graph(P, img, tile(P, img, box(2, right), "Energy", note, None if pct is None else str(pct), ("\ue83f", "%"), day), [b and b / 100 for b in got["battery"]])
    return {"img": img, "w": w, "h": h, "r": P(notch.OPEN_R), "eyes": (w / 2, -P(12), notch.BLACK), "mark_at": w / 2 + P(52), "hits": []}

def _money(n: int | None) -> tuple:
    """(dots, what the pill says)"""
    return (None, "Rs") if n is None else (str(n // 1000), "k Rs") if n >= 100000 else (str(n), "Rs")


def money(P, got: dict, do: dict, over, pressed, wide_: int = 0) -> dict:
    """What you spent. `got`: money.picture(); `do`: {"add"}."""
    w, side, gap, tall = P(wide_ or notch.OPEN_W), P(10), P(8), P(138)
    half, top = (w - 2 * side - gap) // 2, P(4)
    rows = got["kinds"]
    last = P(46) + P(26) * max(1, len(rows)) + P(44)
    h = top + 2 * (tall + gap) + last + P(12)
    img = Image.new("RGB", (w, h), notch.BLACK)
    d = ImageDraw.Draw(img)
    bars = lambda line: [v / max(1, *line) for v in line]
    small, face = notch.font("segoeui.ttf", P(11)), notch.font("segoeui.ttf", P(13))
    things = got["things"]
    value, unit = _money(got["today"])
    note = "nothing noted yet" if got["today"] is None else "nothing spent" if not things else f"{len(things)} thing{'s' if len(things) != 1 else ''}"
    box = (side, top, side + half, top + tall)
    tile(P, img, box, "Today", note, value, ("\ue8c7", unit))
    words = ", ".join(x["what"] for x in things[::-1]) if things else ""
    d.text((box[0] + P(14), box[3] - P(20)), notch.clip(words, small, half - P(28)), font=small, fill=notch.SECOND, anchor="lm")
    week = sum(got["week"])
    value, unit = _money(week if got["any_week"] else None)
    graph(P, img, tile(P, img, (w - side - half, top, w - side, top + tall), "This week", "since Monday", value, ("\ue8c7", unit), ("Mon", "Sun")), bars(got["week"]))
    y = top + tall + gap
    month, limit = sum(got["month"]), got.get("limit")
    value, unit = _money(month if got["any_month"] else None)
    if limit and limit.get("n"):
        used = month if limit["per"] == "month" else week
        note = f"{limit['n'] - used:,} left this {limit['per']}" if used <= limit["n"] else f"{used - limit['n']:,} over your limit this {limit['per']}"
    else:
        note = f"about {round(month / got['noted_days']):,} a day" if got["noted_days"] else "nothing noted yet"
    first, days = got["first"], len(got["month"])
    x0, _, x1, y1 = tile(P, img, (side, y, w - side, y + tall), "This month", note, value, ("\ue787", unit), (f"1 {first:%B}", f"{days} {first:%B}"))
    graph(P, img, (x0, y + P(66), x1, y1), bars(got["month"]))
    y += tall + gap
    notch.rounded(img, (side, y, w - side, y + last), P(18), notch.CARD)
    d.text((side + P(14), y + P(22)), "Where it went", font=notch.font("segoeui.ttf", P(16)), fill=notch.WHITE, anchor="lm")
    at, x0, x1, most = y + P(46), side + P(150), w - side - P(84), max([v for _, v in rows], default=1)
    for name, amount in rows:
        mid = at + P(13)
        d.text((side + P(14), mid), notch.clip(name, face, P(132)), font=face, fill=notch.WHITE, anchor="lm")
        notch.rounded(img, (x0, mid - P(3), x1, mid + P(3)), P(3), notch.CHIP)
        notch.rounded(img, (x0, mid - P(3), x0 + max(P(6), round((x1 - x0) * amount / most)), mid + P(3)), P(3), notch.WHITE)
        d.text((w - side - P(14), mid), f"{amount:,}", font=notch.font("segoeui.ttf", P(12)), fill=notch.SECOND, anchor="rm")
        at += P(26)
    if not rows:
        d.text((side + P(14), at + P(13)), "Say: I spent 500 on food.", font=face, fill=notch.SECOND, anchor="lm")
    chip, action = notch.font("seguisb.ttf", P(12)), do["add"]
    box = (w - side - P(14) - int(chip.getlength("Add")) - P(28), y + last - P(38), w - side - P(14), y + last - P(10))
    notch.rounded(img, box, P(14), notch.PRESSED if pressed == action else notch.HOVER if over == action else notch.CHIP)
    d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), "Add", font=chip, fill=notch.WHITE, anchor="mm")
    return {"img": img, "w": w, "h": h, "r": P(notch.OPEN_R), "eyes": (w / 2, -P(12), notch.BLACK), "mark_at": w / 2 + P(52), "hits": [(box, action)]}


def prayers(P, got: dict, wide_: int = 0) -> dict:
    """`got`: {"next": (name, time), "left": "in 25 min", "city", "times": [(name, time)]}"""
    w, side, top, tall = P(wide_ or notch.OPEN_W), P(10), P(4), P(206 if got.get("extra") else 138)
    h = top + tall + P(12)
    img = Image.new("RGB", (w, h), notch.BLACK)
    d, (name, at) = ImageDraw.Draw(img), got["next"]
    tile(P, img, (side, top, w - side, top + tall), name, f"{got['left']}, {got['city']}", f"{at:%I:%M}".lstrip("0"), ("\ue823", f"{at:%p}"))
    wide = (w - 2 * side - P(20)) / len(got["times"])
    for n, (label, when) in enumerate(got["times"]):
        x = side + P(10) + n * wide
        if label == name:
            notch.rounded(img, (round(x + P(2)), top + P(76), round(x + wide - P(2)), top + P(126)), P(10), notch.CHIP)
        d.text((x + wide / 2, top + P(91)), label, font=notch.font("segoeui.ttf", P(11)), fill=notch.SECOND, anchor="mm")
        d.text((x + wide / 2, top + P(111)), f"{when:%I:%M %p}".lstrip("0"), font=notch.font("segoeui.ttf", P(13)), fill=notch.WHITE, anchor="mm")
    wide = (w - 2 * side - P(20)) / 3
    for n, (label, when, hint) in enumerate(got.get("extra", ())):                # the optional ones, under a thin line
        x = side + P(10) + n * wide
        if not n:
            d.line((side + P(16), top + P(136), w - side - P(16), top + P(136)), fill=notch.TILE_RIM)
        d.text((x + wide / 2, top + P(151)), label, font=notch.font("segoeui.ttf", P(11)), fill=notch.SECOND, anchor="mm")
        d.text((x + wide / 2, top + P(170)), f"{when:%I:%M %p}".lstrip("0"), font=notch.font("segoeui.ttf", P(13)), fill=notch.WHITE, anchor="mm")
        d.text((x + wide / 2, top + P(188)), hint, font=notch.font("segoeui.ttf", P(10)), fill=notch.SECOND, anchor="mm")
    return {"img": img, "w": w, "h": h, "r": P(notch.OPEN_R), "eyes": (w / 2, -P(12), notch.BLACK), "mark_at": w / 2 + P(52), "hits": []}


def faced(path: str, face: list | None, w: int, h: int) -> Image.Image | None:
    """A photo cut to w x h around the face, with room for head and shoulders."""
    key = path, tuple(face or ()), w, h
    if key not in _faced:
        try:
            with Image.open(path) as im:
                im = im.convert("RGB")
        except (OSError, ValueError, SyntaxError):
            return None
        if face:
            x, y, fw, fh = face
            tall = min(im.height, im.width * h / w, max(fh * 2.4, 120))
            wide = tall * w / h
            left = min(max(0, x + fw / 2 - wide / 2), im.width - wide)
            up = min(max(0, y + fh / 2 - tall * 0.46), im.height - tall)
            im = im.crop((round(left), round(up), round(left + wide), round(up + tall)))
        _faced[key] = ImageOps.fit(im, (w, h), Image.LANCZOS)
        while len(_faced) > 24:
            _faced.pop(next(iter(_faced)))
    return _faced[key]


_faced: dict = {}


def clocks(P, rows: list[dict], timer_: dict | None, do: dict, over, pressed, wide_: int = 0) -> dict:
    """`rows`: see clocks.Clocks.clock_rows. A tile for each city, two in a row; its bars are the day there, the last one is now. Under them the timer."""
    import home
    w, side, gap, tall, top, strip = P(wide_ or notch.OPEN_W), P(10), P(8), P(138), P(4), P(62)
    half, lines = (w - 2 * side - gap) // 2, max(1, -(-len(rows) // 2))
    h = top + lines * (tall + gap) + strip + P(12)
    img, hits = Image.new("RGB", (w, h), notch.BLACK), []
    d, bold, small = ImageDraw.Draw(img), notch.font("seguisb.ttf", P(12)), notch.font("segoeui.ttf", P(11))
    for i, row in enumerate(rows):
        x, y, t = side + i % 2 * (half + gap), top + i // 2 * (tall + gap), row["time"]
        box = (x, y, x + half, y + tall)
        now = t.hour * 2 + t.minute // 30
        room = tile(P, img, box, row["name"], row["note"], f"{t:%I:%M}".lstrip("0"), ("\ue706" if 6 <= t.hour < 18 else "\ue708", f"{t:%p}"), ("12 AM", "11:59 PM"))
        graph(P, img, room, [0.4] * now + [1.0] + [0] * (47 - now))
        off = do["off"].get(row["city"])
        if off:
            hits.append((home.cross(img, P, (box[0], box[1] + P(6), box[2] - P(8), box[3]), over == off), off))
    if len(rows) % 2 or not rows:                              # the free half says how to fill it
        x, y = side + len(rows) % 2 * (half + gap), top + (lines - 1) * (tall + gap)
        notch.rounded(img, (x, y, x + half if rows else w - side, y + tall), P(18), notch.CARD)
        d.text((x + P(14), y + P(20)), "Another city" if rows else "No city yet", font=notch.font("segoeui.ttf", P(16)), fill=notch.WHITE, anchor="lm")
        d.text((x + P(14), y + P(37)), "Say \u201cadd Tokyo to my clocks\u201d", font=small, fill=notch.SECOND, anchor="lm")
    y = top + lines * (tall + gap)
    notch.rounded(img, (side, y, w - side, y + strip), P(18), notch.CARD)
    left = side + P(14)
    d.text((left, y + P(22)), notch.clip((timer_ and timer_["label"] or "Timer").capitalize(), notch.font("segoeui.ttf", P(16)), P(110)), font=notch.font("segoeui.ttf", P(16)), fill=notch.WHITE, anchor="lm")
    d.text((left, y + P(41)), "not running" if not timer_ else "paused" if timer_["paused"] else "time left", font=small, fill=notch.SECOND, anchor="lm")
    buttons = [("Stop", do["timer"]["stop"]), ("Go on" if timer_["paused"] else "Pause", do["timer"]["pause"])] if timer_ else [(f"{m} mins", do["timer"][m]) for m in reversed(PRESETS)]
    right = w - side - P(14)
    for label, action in buttons:
        box = (right - int(bold.getlength(label)) - P(24), y + P(16), right, y + P(46))
        notch.rounded(img, box, P(15), notch.PRESSED if pressed is action else notch.HOVER if over is action else notch.CHIP)
        d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), label, font=bold, fill=notch.WHITE, anchor="mm")
        hits.append((box, action))
        right = box[0] - P(6)
    if timer_:
        digits = loaders.number(clock(timer_["left"]), P(4), notch.SECOND if timer_["paused"] else notch.WHITE)
        img.paste(digits, (right - P(14) - digits.width, y + (strip - digits.height) // 2))
    return {"img": img, "w": w, "h": h, "r": P(notch.OPEN_R), "eyes": (w / 2, -P(12), notch.BLACK), "mark_at": w / 2 + P(52), "hits": hits}


def clips(P, rows: list[dict], sheet: dict, over, pressed, wide_: int = 0) -> dict:
    """What you copied, newest first (see clips.py). A click copies it again, the cross forgets it."""
    import clips as c
    import home
    got = sheet["clips"]
    pages = max(1, -(-len(rows) // c.PAGE))
    page = sheet.get("page", 0) % pages
    many = rows[page * c.PAGE:(page + 1) * c.PAGE]
    w, side, top, inner, row_h = P(wide_ or notch.OPEN_W), P(10), P(4), P(14), P(44)
    h = top + P(46) + max(2, len(many)) * row_h + P(8) + P(12)
    img, hits = Image.new("RGB", (w, h), notch.BLACK), []
    d = ImageDraw.Draw(img)
    name, words, small, bold = (notch.font(f, P(s)) for f, s in (("segoeui.ttf", 16), ("segoeui.ttf", 13), ("segoeui.ttf", 11), ("seguisb.ttf", 12)))
    notch.rounded(img, (side, top, w - side, h - P(12)), P(18), notch.CARD)
    right = w - side - P(10)
    for label, action in ((("Clear", got["clear"]),) if rows and got["found"] is None else ()) + ((("More", "more"),) if pages > 1 else ()):
        box = (right - int(bold.getlength(label)) - P(24), top + P(8), right, top + P(34))
        notch.rounded(img, box, P(13), notch.PRESSED if pressed is action else notch.HOVER if over is action else notch.CHIP)
        d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), label, font=bold, fill=notch.WHITE, anchor="mm")
        hits.append((box, action))
        right = box[0] - P(6)
    d.text((side + inner, top + P(20)), "Copied", font=name, fill=notch.WHITE, anchor="lm")
    left = side + inner + int(name.getlength("Copied")) + P(10)
    d.text((left, top + P(21)), notch.clip(notch.urdu.visual(f"\u201c{got['words']}\u201d") if got["found"] is not None else "click one to copy it again", small, right - left - P(6)), font=small, fill=notch.SECOND, anchor="lm")
    if not many:
        y = top + P(46) + row_h
        d.text((w / 2, y - P(10)), "Nothing yet", font=words, fill=notch.WHITE, anchor="mm")
        d.text((w / 2, y + P(10)), "What you copy shows up here, until I'm restarted. Passwords are left out as far as I can see.", font=small, fill=notch.SECOND, anchor="mm")
    for i, one in enumerate(many):
        y = top + P(42) + i * row_h
        box = (side + P(6), y, w - side - P(6), y + row_h - P(2))
        if over in (one["do"], one["off"]):
            notch.rounded(img, box, P(12), notch.PRESSED if pressed is one["do"] else notch.CHIP)
        mid, x = y + (row_h - P(2)) / 2, side + P(6)
        d.text((x + P(18), mid), str(one["n"]), font=small, fill=notch.SECOND, anchor="mm")
        x += P(36)
        if one["small"]:
            pic = one["small"]
            k = min(P(52) / pic.width, P(32) / pic.height)
            pic = pic.resize((max(1, round(pic.width * k)), max(1, round(pic.height * k))), Image.LANCZOS)
            home.put(img, pic, (round(x), round(mid - pic.height / 2), round(x) + pic.width, round(mid - pic.height / 2) + pic.height), P(5))
            x += P(62)
        end = box[2] - P(40)
        d.text((x, mid - P(8)), notch.urdu.visual(notch.clip(one["title"], words, end - x)), font=words, fill=notch.WHITE, anchor="lm")
        d.text((x, mid + P(10)), notch.clip(one["note"], small, end - x), font=small, fill=notch.SECOND, anchor="lm")
        hits += [(home.cross(img, P, (box[0], y + P(6), box[2] - P(6), box[3]), over is one["off"]), one["off"]), (box, one["do"])]
    return {"img": img, "w": w, "h": h, "r": P(notch.OPEN_R), "eyes": (w / 2, -P(12), notch.BLACK), "mark_at": w / 2 + P(52), "hits": hits}


def net(P, now: dict | None, test, over, pressed, wide_: int = 0) -> dict:
    """What goes through the internet right now, the last minute of it, how much today, and the last real test. `now`: netspeed.Meter.now()"""
    import netspeed
    now = now or {"on": False, "down": 0, "up": 0, "downs": [0] * 60, "ups": [0] * 60, "today": [0, 0], "last": None, "testing": ""}
    w, side, gap, tall, top = P(wide_ or notch.OPEN_W), P(10), P(8), P(138), P(4)
    half, h = (w - 2 * side - gap) // 2, top + 2 * tall + gap + P(12)
    img = Image.new("RGB", (w, h), notch.BLACK)
    for name, x, rate, line, sign in (("Download", side, now["down"], now["downs"], "\ue74b"), ("Upload", w - side - half, now["up"], now["ups"], "\ue74a")):
        value, unit = netspeed.short(rate) if now["on"] else (None, "KB/s")
        most = max(100_000, *line)
        graph(P, img, tile(P, img, (x, top, x + half, top + tall), name, "right now" if now["on"] else "no internet", value, (sign, unit), ("a minute ago", "now")), [v / most if v > most * 0.02 else 0 for v in line])
    y, total = top + tall + gap, sum(now["today"])
    value, unit = netspeed.size(total)
    (down, du), (up, uu) = netspeed.size(now["today"][0]), netspeed.size(now["today"][1])
    tile(P, img, (side, y, w - side, y + tall), "Today", f"{down} {du} down, {up} {uu} up", value, ("\ue774", unit))
    d, small, bold = ImageDraw.Draw(img), notch.font("segoeui.ttf", P(11)), notch.font("seguisb.ttf", P(12))
    d.line((side + P(14), y + P(74), w - side - P(14), y + P(74)), fill=notch.TILE_RIM)
    last, hits = now["last"], []
    words, note = ({"ping": "Asking for an answer\u2026", "down": "Measuring the download\u2026", "up": "Measuring the upload\u2026"}[now["testing"]], "takes ten seconds") if now["testing"] else \
        (f"{netspeed.mbit(last['down'])} down, {netspeed.mbit(last['up'])} up, {last['ping']} ms", f"Mbit/s, tested {time.strftime('%d %b, %I:%M %p', time.localtime(last['at'])).lstrip('0').replace(' 0', ' ')}") if last else ("How fast is the line?", "a real test, ten seconds")
    d.text((side + P(14), y + P(97)), words, font=notch.font("segoeui.ttf", P(13)), fill=notch.WHITE, anchor="lm")
    d.text((side + P(14), y + P(115)), note, font=small, fill=notch.SECOND, anchor="lm")
    if not now["testing"]:
        label = "Test again" if last else "Test speed"
        box = (w - side - P(38) - int(bold.getlength(label)), y + P(91), w - side - P(14), y + P(121))
        notch.rounded(img, box, P(15), notch.PRESSED if pressed is test else notch.HOVER if over is test else notch.CHIP)
        d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), label, font=bold, fill=notch.WHITE, anchor="mm")
        hits.append((box, test))
    return {"img": img, "w": w, "h": h, "r": P(notch.OPEN_R), "eyes": (w / 2, -P(12), notch.BLACK), "mark_at": w / 2 + P(52), "hits": hits}


def visits(P, got: dict, over, pressed, wide_: int = 0) -> dict:
    """`got`: see visits.visits_data. The number of the chosen day, the last seven days to choose from, and that day's photos."""
    from visits import clock as at_clock
    w, side, top, tall = P(wide_ or notch.OPEN_W), P(10), P(4), P(138)
    seen, n = got["list"][:8], len(got["list"])
    inner = P(14)
    rows, cell_h = -(-len(seen) // 4), P(112)
    below = P(18) + rows * cell_h if seen else P(54)
    h = top + tall + P(8) + below + P(12)
    img = Image.new("RGB", (w, h), notch.BLACK)
    d, hits = ImageDraw.Draw(img), []
    small, tiny, body = notch.font("segoeui.ttf", P(11)), notch.font("segoeui.ttf", P(10)), notch.font("segoeui.ttf", P(13))
    back = (got["today"] - got["day"]).days
    name = "Today" if not back else "Yesterday" if back == 1 else f"{got['day']:%A}"
    note = "switched off" if got["off"] and not n else "not unlocked" if not n else f"unlocked at {at_clock(got['list'][0]['at'])}" if n == 1 else f"unlocked, {at_clock(got['list'][-1]['at'])} to {at_clock(got['list'][0]['at'])}"
    tile(P, img, (side, top, w - side, top + tall), name, note, str(n) if n else None, ("\ue785", "time" if n == 1 else "times"))
    step = (w - 2 * side - P(20)) / len(got["days"])
    for i, (day, count, do) in enumerate(got["days"]):
        x = side + P(10) + i * step
        box = (round(x + P(2)), top + P(76), round(x + step - P(2)), top + P(126))
        if day == got["day"] or over is do:
            notch.rounded(img, box, P(10), notch.PRESSED if pressed is do else notch.CHIP)
        d.text((x + step / 2, top + P(91)), f"{day:%a}", font=small, fill=notch.SECOND, anchor="mm")
        d.text((x + step / 2, top + P(111)), str(count) if count else "\u2013", font=body, fill=notch.WHITE if count else notch.SECOND, anchor="mm")
        hits.append((box, do))
    y = top + tall + P(8)
    notch.rounded(img, (side, y, w - side, y + below), P(18), notch.CARD)
    if not seen:
        words = "Say \u201ctake a photo when I unlock\u201d to switch it on" if got["off"] else "Photos of who unlocks the laptop appear here, for 7 days"
        d.text((side + inner, y + below // 2), words, font=small, fill=notch.SECOND, anchor="lm")
    gap = P(8)
    cw = (w - 2 * side - 2 * inner - 3 * gap) // 4
    for i, one in enumerate(seen):
        x, yy = side + inner + i % 4 * (cw + gap), y + inner + i // 4 * cell_h
        box = (x, yy, x + cw, yy + P(84))
        last = i == 7 and n > 8
        action = got["all"] if last else ("file", one["file"]) if one["file"] else None
        lit = action is not None and over == action
        picture = faced(one["file"], one["face"], box[2] - box[0], box[3] - box[1]) if one["file"] else None
        if picture:
            if last:
                picture = Image.blend(picture, Image.new("RGB", picture.size, notch.BLACK), 0.6)
            elif lit:
                picture = Image.blend(picture, Image.new("RGB", picture.size, notch.WHITE), 0.12)
            img.paste(picture, box[:2], notch._round_mask(box[2] - box[0], box[3] - box[1], P(10)))
        else:
            notch.rounded(img, box, P(10), notch.CHIP)
        mid = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        if last:
            d.text(mid, f"+{n - 7}", font=notch.font("segoeui.ttf", P(16)), fill=notch.WHITE, anchor="mm")
        elif not picture:
            d.text(mid, one["trouble"] or ("no photo" if time.time() - one["at"] > 20 else "one moment\u2026"), font=tiny, fill=notch.SECOND, anchor="mm")
        d.text((x, yy + P(95)), "All photos" if last else (f"{one['name']}, " if one.get("name") else "") + at_clock(one["at"]), font=small, fill=notch.WHITE, anchor="lm")
        if action is not None:
            hits.append((box, action))
    return {"img": img, "w": w, "h": h, "r": P(notch.OPEN_R), "eyes": (w / 2, -P(12), notch.BLACK), "mark_at": w / 2 + P(52), "hits": hits}


def shelf(P, got: dict, over, pressed, wide_: int = 0) -> dict:
    """`got`: {"list": [{"path" or "text", "name", "off": take it off, "copy": for text}], "empty": what the button does}. Every file can be pulled out or opened."""
    import home
    w, side, top, inner, gap = P(wide_ or notch.OPEN_W), P(10), P(4), P(14), P(8)
    many = got["list"][:12]
    rows, cell_h = max(1, -(-len(many) // 4)), P(92)
    h = top + P(46) + rows * cell_h + P(12)
    img = Image.new("RGB", (w, h), notch.BLACK)
    d, hits = ImageDraw.Draw(img), []
    small, bold = notch.font("segoeui.ttf", P(11)), notch.font("seguisb.ttf", P(12))
    notch.rounded(img, (side, top, w - side, h - P(12)), P(18), notch.CARD)
    d.text((side + inner, top + P(20)), "Shelf", font=notch.font("segoeui.ttf", P(16)), fill=notch.WHITE, anchor="lm")
    if many:
        d.text((side + inner + P(46), top + P(21)), "pull a file into any app", font=small, fill=notch.SECOND, anchor="lm")
        box = (w - side - P(66), top + P(8), w - side - P(10), top + P(34))
        notch.rounded(img, box, P(13), notch.PRESSED if pressed is got["empty"] else notch.HOVER if over is got["empty"] else notch.CHIP)
        d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), "Empty", font=bold, fill=notch.WHITE, anchor="mm")
        hits.append((box, got["empty"]))
    else:
        d.text((w / 2, top + P(46) + cell_h / 2 - P(6)), "Drop files on me and they stay here", font=small, fill=notch.SECOND, anchor="mm")
    cw = (w - 2 * side - 2 * inner - 3 * gap) // 4
    for i, one in enumerate(many):
        path, off = one.get("path"), one["off"]
        x, y = side + inner + i % 4 * (cw + gap), top + P(42) + i // 4 * cell_h
        box, action = (x, y, x + cw, y + P(64)), ("file", path) if path else one["copy"]
        if path:
            home.tile(img, P, path, box, over == action)
        else:
            notch.rounded(img, box, P(9), notch.HOVER if over is action else notch.CHIP)
            for n, line in enumerate(notch.wrap(one["text"], small, cw - P(16))[:3]):
                d.text((box[0] + P(8), y + P(14 + 17 * n)), notch.urdu.visual(notch.clip(line, small, cw - P(16))), font=small, fill=notch.WHITE, anchor="lm")
        at = home.cross(img, P, box, over is off)
        d.text((x, y + P(75)), notch.urdu.visual(notch.clip(one["name"], small, cw)), font=small, fill=notch.WHITE, anchor="lm")
        hits += [(at, off), (box, action)]
    return {"img": img, "w": w, "h": h, "r": P(notch.OPEN_R), "eyes": (w / 2, -P(12), notch.BLACK), "mark_at": w / 2 + P(52), "hits": hits}
