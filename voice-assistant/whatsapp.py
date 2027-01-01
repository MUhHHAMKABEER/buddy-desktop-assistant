"""Your recent WhatsApp chats, read from the WhatsApp window on this laptop with Windows' own text reader.

Nothing is sent anywhere, no chat is opened, so nothing is marked as read. Only what the chat list shows: who, when, and
the beginning of the last message.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import screen
import windows

HERE = Path(__file__).resolve().parent
APP = r"shell:AppsFolder\5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"
WHEN = re.compile(r"(?:\d{1,2}[:.]\d{2}(?: ?[ap]\.?m\.?)?|yesterday|today|(?:mon|tues|wednes|thurs|fri|satur|sun)day|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})", re.I)


def read_picture(image, wait: float = 25) -> list[dict]:
    """Every word in a picture with its place."""
    out = io.BytesIO()
    image.save(out, "PNG")
    p = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "ocr.ps1")],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    watchdog = threading.Timer(wait, p.kill)
    watchdog.start()
    try:
        data, _ = p.communicate(base64.b64encode(out.getvalue()) + b"\n")
        got = json.loads(data.decode("utf-8") or "{}")
        return [{"text": str(w[0]), "x": w[1], "y": w[2], "w": w[3], "h": w[4]} for w in got.get("words") or []]
    except ValueError:
        return []
    finally:
        watchdog.cancel()


def read_list(picture) -> list[dict]:
    """The left part, twice as large and dark on light: small text is read much better that way."""
    from PIL import Image, ImageOps, ImageStat
    part = picture.crop((0, 0, int(picture.width * 0.62), picture.height)).convert("L")
    if ImageStat.Stat(part).mean[0] < 110:
        part = ImageOps.invert(part)
    words = read_picture(part.resize((part.width * 2, part.height * 2), Image.LANCZOS))
    return [{**w, "x": w["x"] / 2, "y": w["y"] / 2, "w": w["w"] / 2, "h": w["h"] / 2} for w in words]


def lines_of(words: list[dict], gap: float) -> list[dict]:
    """Words that stand side by side on one line, joined; a wide gap starts a new piece."""
    lines: list[dict] = []
    for w in sorted(words, key=lambda w: (w["y"] + w["h"] / 2, w["x"])):
        mid = w["y"] + w["h"] / 2
        row = next((r for r in lines if abs(r["mid"] - mid) < 0.55 * max(r["h"], w["h"])), None)
        if row:
            row["words"].append(w)
        else:
            lines.append({"mid": mid, "h": w["h"], "words": [w]})
    pieces = []
    for row in lines:
        part: list[dict] = []
        for w in sorted(row["words"], key=lambda w: w["x"]) + [None]:
            if part and (w is None or w["x"] - (part[-1]["x"] + part[-1]["w"]) > gap):
                pieces.append({"text": " ".join(p["text"] for p in part), "x": part[0]["x"], "right": part[-1]["x"] + part[-1]["w"],
                               "y": row["mid"], "h": max(p["h"] for p in part)})
                part = []
            if w:
                part.append(w)
    return pieces


def chats(words: list[dict], picture, scale: float) -> list[dict]:
    """The chat list. Each chat has its time at the right edge of the list, so the times tell where the rows are; the rows
    are evenly spaced, so one whose time was misread is found too. Unread chats have a green badge."""
    width, pieces = picture.width, lines_of(words, 14 * scale)
    times = [p for p in pieces if WHEN.fullmatch(p["text"].strip()) and p["right"] < 0.62 * width]
    groups = [[t for t in times if abs(t["right"] - a["right"]) < 7 * scale] for a in times]
    groups = [g for g in groups if len(g) >= 2]
    if not groups:
        return []
    column = sorted(max(groups, key=lambda g: (len(g), -g[0]["right"])), key=lambda t: t["y"])
    edge, pitch = max(t["right"] for t in column), 76 * scale
    steps = [b["y"] - a["y"] for a, b in zip(column, column[1:])]
    near = [s / round(s / pitch) for s in steps if s > pitch / 2 and abs(s / pitch - round(s / pitch)) < 0.2]
    pitch = sum(near) / len(near) if near else pitch
    first = column[0]["y"] - int((column[0]["y"] - 130 * scale) // pitch) * pitch
    green = _green(picture)
    found = []
    for n in range(int((picture.height - first) // pitch) + 1):
        y = first + n * pitch
        at = next((t for t in column if abs(t["y"] - y) < 14 * scale), None)
        y = at["y"] if at else y
        inside = [p for p in pieces if p["x"] > 110 * scale and p["right"] < edge + 9 * scale]
        name = [p for p in inside if abs(p["y"] - y) < 9 * scale and p["right"] < edge - 24 * scale]
        text = [p for p in inside if 11 * scale < p["y"] - y < 38 * scale and p["x"] < edge - 36 * scale]
        if not name and not (at and text):
            continue
        join = lambda ps: " ".join(p["text"] for p in sorted(ps, key=lambda p: (round(p["y"] / (9 * scale)), p["x"])))
        box = (int(edge - 34 * scale), int(y + 13 * scale), int(edge + 2 * scale), int(y + 36 * scale))
        badge = sum(green.crop(box).histogram()[128:]) > 60 * scale * scale
        found.append({"name": join(name), "when": at["text"] if at else "", "text": join(text), "unread": badge, "y": y})
    missed = [c for c in found if not c["name"]]
    if missed:                                               # short names on their own are skipped: look again, much closer
        start = min((p["x"] for p in pieces if p["x"] > 110 * scale and p["right"] < edge), default=150 * scale)
        for c, name in zip(missed, _closer(picture, [(start - 4, c["y"] - 12 * scale, edge - 50 * scale, c["y"] + 12 * scale) for c in missed])):
            c["name"] = name
    return found


def _closer(picture, boxes: list[tuple]) -> list[str]:
    """What stands in each of these strips, read one under the other at three times the size."""
    from PIL import Image, ImageOps, ImageStat
    strips = []
    for box in boxes:
        part = picture.crop(tuple(int(v) for v in box)).convert("L")
        part = ImageOps.invert(part) if ImageStat.Stat(part).mean[0] < 110 else part
        strips.append(ImageOps.autocontrast(part).resize((part.width * 3, part.height * 3), Image.LANCZOS))
    step = max(x.height for x in strips) + 60
    sheet = Image.new("L", (max(x.width for x in strips) + 120, step * len(strips) + 60), 255)
    for n, x in enumerate(strips):
        sheet.paste(x, (60, 60 + n * step))
    words = read_picture(sheet)
    return [" ".join(w["text"] for w in sorted((w for w in words if 60 + n * step - 20 < w["y"] + w["h"] / 2 < 60 + (n + 1) * step - 40),
                                               key=lambda w: w["x"])) for n in range(len(strips))]


def _green(picture):
    """Where WhatsApp's green is."""
    from PIL import ImageChops
    r, g, b = picture.split()
    return ImageChops.darker(ImageChops.subtract(g, r).point(lambda v: 255 if v > 70 else 0),
                             ImageChops.subtract(g, b).point(lambda v: 255 if v > 30 else 0))


def window() -> dict | None:
    return next((w for w in windows.open_windows() if w["exe"].startswith("whatsapp")), None)


def bring_up() -> dict | None:
    """The WhatsApp window, opened or un-minimised if needed."""
    win = window()
    if win is None or windows.user32.IsIconic(win["hwnd"]):
        os.startfile(APP)
        end = time.time() + 12
        while time.time() < end and ((win := window()) is None or windows.user32.IsIconic(win["hwnd"])):
            if win and time.time() > end - 9:
                windows.user32.ShowWindow(win["hwnd"], 9)
            time.sleep(0.3)
        time.sleep(1.5)
    return win


def recent(scale: float) -> list[dict] | None:
    """None when WhatsApp can't be brought up."""
    win = bring_up()
    if win is None:
        return None
    for _ in range(4):                                       # it may still be loading its chats
        picture = screen._picture(win["hwnd"])
        if picture:
            found = chats(read_list(picture), picture, scale)
            if found:
                return found
        time.sleep(1.5)
    return []
