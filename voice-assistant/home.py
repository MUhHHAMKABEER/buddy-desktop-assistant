"""The open notch: what plays with its cover, your week, your shelf and newest screenshots; the short "peeks" when one of them is new; the mirror.

Everything here is read on this laptop: covers from Windows' own media list, pictures from your Screenshots folder, days from your calendar
link (.env), deadlines, timetable and reminders. Nothing is sent, and the mirror's pictures exist only while you look at them.
"""

from __future__ import annotations

import base64
import ctypes
import io
import os
import re
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

import brief
import loaders
import notch

SKIP = 10                                                   # seconds, back and forward
WIDE, CAL, TALL, ROW = 560, 214, 122, 92                   # the open notch, the week beside the song, both their height, shelf and screenshots
SEEK_PAD = 6                                                # the line can be caught a little beside its ends
COVER, SHOT, FILE = 94, (70, 46), 46
PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
RUNS = {".exe", ".msi", ".bat", ".cmd", ".com", ".ps1", ".vbs", ".js", ".jse", ".wsf", ".scr", ".reg", ".lnk", ".hta", ".jar", ".msix", ".appx", ".py", ".pyw", ".url", ".iso"}
SIGNS = {"folder": "\ue8b7", ".pdf": "\uea90", ".mp4": "\ue714", ".mov": "\ue714", ".mkv": "\ue714", ".mp3": "\ue8d6", ".wav": "\ue8d6", ".m4a": "\ue8d6", ".zip": "\uf012", "text": "\ue8c8"}
FILED, CAMERA, COPY, NOTE, LYRICS = "\ue8a5", "\ue722", "\ue8c8", "\ue8d6", "\ue8e4"
STAYS = {"song": 4.0, "shot": 7.0, "file": 7.0, "meet": 20.0}
SOON = 5                                                    # minutes before something starts
_JOIN = re.compile(r"https://(?:[\w-]+\.)*(?:zoom\.us|meet\.google\.com|teams\.microsoft\.com|teams\.live\.com|webex\.com)/[^\s\"<>\\,;]+", re.I)


def join_link(text: str) -> str:
    """The first link to a call (Meet, Zoom, Teams, Webex); any other address is left alone."""
    return m[0] if (m := _JOIN.search(text or "")) else ""


# ------------------------------------------------------------------ what it shows
def cover(raw: bytes) -> Image.Image | None:
    """A song's picture as a square; black bars beside a video's picture are left out."""
    try:
        im = Image.open(io.BytesIO(raw)).convert("RGB")
    except (OSError, ValueError):
        return None
    im.thumbnail((400, 400))
    box = im.convert("L").point(lambda v: 255 if v > 18 else 0).getbbox()
    if box and (box[2] - box[0]) * (box[3] - box[1]) > im.width * im.height * 0.3:
        im = im.crop(box)
    n = min(im.size)
    return ImageOps.fit(im, (n, n))


def screenshots_folder() -> Path | None:
    guid, out = (ctypes.c_ubyte * 16)(), ctypes.c_wchar_p()
    ctypes.windll.ole32.CLSIDFromString("{B7BEDE81-DF94-4682-A7D8-57A52620B86F}", guid)
    if ctypes.windll.shell32.SHGetKnownFolderPath(guid, 0, None, ctypes.byref(out)):
        return None
    folder = Path(out.value)
    return folder if folder.is_dir() else None


class Shots:
    """The newest pictures in the Screenshots folder. new(path) for each one that appears later."""

    def __init__(self, folder: Path | None, new=lambda p: None) -> None:
        self.folder, self.new, self.at, self.latest, self.known = folder, new, None, [], None

    def look(self) -> None:
        try:
            at = os.stat(self.folder).st_mtime_ns if self.folder else None
            if at is None or at == self.at:
                return
            with os.scandir(self.folder) as all_:
                found = sorted(((e.stat().st_mtime, e.path) for e in all_ if os.path.splitext(e.name)[1].lower() in PICTURES and e.stat().st_size), reverse=True)
        except OSError:
            return
        self.latest = [p for _, p in found[:4]]
        names = {p for _, p in found}
        fresh = [p for t, p in found[:3] if self.known is not None and p not in self.known and time.time() - t < 60]
        for p in fresh[:1]:
            if not small(p, *SHOT, 1.0):                   # still being written: look again
                return
        self.known, self.at = names, at
        for p in fresh[:1]:
            self.new(p)


_small: dict = {}


def small(path: str, w: int, h: int, s: float) -> Image.Image | None:
    """A file's own picture, filling w x h. None when it has none."""
    try:
        key = path, w, h, round(s, 2), os.stat(path).st_mtime_ns
        if key not in _small:
            if os.path.splitext(path)[1].lower() not in PICTURES:
                return None
            with Image.open(path) as im:
                im.draft("RGB", (w * 4, h * 4))
                _small[key] = ImageOps.fit(im.convert("RGB"), (round(w * s), round(h * s)), Image.LANCZOS)
            while len(_small) > 60:
                _small.pop(next(iter(_small)))
        return _small[key]
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def week(b, today: date) -> dict:
    """{day: [{"at", "end", "what", "link", "all_day"}]} for a week from today: calendar, classes, deadlines and reminders."""
    days = {today + timedelta(days=i): [] for i in range(7)}
    for day, items in days.items():
        for e in brief.agenda(day) or []:
            items.append({"at": e["at"], "end": e["end"], "what": e["what"], "link": join_link(e["more"]), "all_day": e["all_day"]})
        for at, what in b._classes_on(day) if hasattr(b, "_classes_on") else []:
            items.append({"at": at, "end": None, "what": what, "link": "", "all_day": False})
    mine = getattr(b, "mine", {}) or {}
    for x in mine.get("deadlines", []):
        at = datetime.fromisoformat(x["due"])
        if at.date() in days:
            days[at.date()].append({"at": at, "end": None, "what": x["what"], "link": "", "all_day": not x.get("timed"), "due": True})
    for x in (getattr(b, "mem", {}) or {}).get("timers", []):
        at = datetime.fromtimestamp(x["due"])
        if "total" not in x and at.date() in days:
            days[at.date()].append({"at": at, "end": None, "what": (x.get("label") or "Reminder"), "link": "", "all_day": False})
    for items in days.values():
        items.sort(key=lambda e: (e["all_day"], e["at"]))
    return days


def clock(t: datetime) -> str:
    return t.strftime("%I:%M %p").lstrip("0")


def when(e: dict, now: datetime) -> str:
    """"in 12 min · 3:00 – 3:30 PM" """
    if e["all_day"]:
        return "Due that day" if e.get("due") else "All day"
    left = (e["at"] - now).total_seconds() / 60
    span = clock(e["at"])
    if e["end"] and e["end"].date() == e["at"].date() and e["end"] > e["at"]:
        same = e["at"].strftime("%p") == e["end"].strftime("%p")
        span = f"{span[:-3] if same else span} \u2013 {clock(e['end'])}"
    return f"in {max(1, round(left))} min \u00b7 {span}" if 0 < left < 60 else f"now \u00b7 {span}" if e["end"] and e["at"] <= now < e["end"] else span


class Home:
    """Gathers what the open notch shows, in threads of its own; the notch only reads it."""

    def __init__(self, b, log=print) -> None:
        self.b, self.log = b, log
        self.cover: Image.Image | None = None
        self.cover_of = self.song_shown = None
        self.days: dict = {}
        self.day: date | None = None                            # the day you clicked; None: today
        self.told: set = set()
        self.seen = 0                                           # grows whenever something changed
        self.shots = Shots(screenshots_folder(), self._shot)

    def start(self) -> None:
        for what in (self._fast, self._slow):
            threading.Thread(target=what, daemon=True).start()

    def _loop(self, step, pause: float) -> None:
        failed = 0
        while failed < 20:
            try:
                step()
                failed = 0
            except Exception as e:                              # only a nicety: never in the way
                failed += 1
                self.log(f"Open notch: {type(e).__name__}: {e}")
            time.sleep(pause)

    def _fast(self) -> None:
        self._loop(self.look, 0.7)

    def _slow(self) -> None:
        self._loop(self.plan, 20)

    def look(self) -> None:
        before = self.shots.latest
        self.shots.look()
        if before != self.shots.latest:
            self.seen += 1
        desk = getattr(self.b, "desk", None)
        song = desk.song() if desk else None
        name = song[:2] if song else None
        if name != self.cover_of:
            self.cover_of, self.cover, self.tries = name, None, 0
            self.seen += 1
        if name and self.cover is None and self.tries < 4:      # the picture comes a moment after the name
            self.tries += 1
            s = desk.ask("art")
            art = s.pop("art", None)
            now_ = desk.song()
            if art and now_ and now_[:2] == name:
                self.cover = cover(base64.b64decode(art))
                self.seen += 1
        if song and song[2] and name != self.song_shown and (self.cover is not None or self.tries >= 2):
            self.song_shown = name
            self.b.ui.set(peek={"kind": "song", "title": song[0], "sub": song[1], "img": self.cover})
        elif not song:
            self.song_shown = None

    def plan(self) -> None:
        now = datetime.now()
        days = week(self.b, now.date())
        if days != self.days:
            self.days = days
            self.seen += 1
        for e in days.get(now.date(), []):
            left = (e["at"] - now).total_seconds() / 60
            if not e["all_day"] and not e.get("due") and 0 < left <= SOON and (e["at"], e["what"]) not in self.told:
                self.told.add((e["at"], e["what"]))
                self.b.ui.set(peek={"kind": "meet", "title": e["what"], "sub": when(e, now), "link": e["link"]})

    def _shot(self, path: str) -> None:
        self.log("A new screenshot")
        self.b.ui.set(peek={"kind": "shot", "title": "New screenshot", "sub": "Drag it out, or click to open", "path": path})

    def arrived(self, path: str) -> None:
        self.b.ui.set(peek={"kind": "file", "title": Path(path).name, "sub": f"Now in your {Path(path).parent.name}", "path": path})

    def files(self) -> list[str]:
        """What lies on the shelf and is still there, newest first."""
        return [x["value"] for x in (getattr(self.b, "mine", {}) or {}).get("shelf", [])[::-1] if x["kind"] == "file" and os.path.exists(x["value"])]

    def pictures(self) -> list[str]:
        """The newest screenshots, without those you took off."""
        hidden = (getattr(self.b, "mine", {}) or {}).get("hidden_shots", [])
        return [p for p in self.shots.latest if p not in hidden and os.path.exists(p)]

    def take_off(self, path: str, shot: bool) -> None:
        """The cross: gone from him, never from the laptop."""
        mine = self.b.mine
        if shot:
            mine["hidden_shots"] = (mine.get("hidden_shots", []) + [path])[-60:]
        else:
            mine["shelf"] = [x for x in mine["shelf"] if x["kind"] != "file" or x["value"] != path]
        self.b.keep_mine()
        self.seen += 1

    def choose(self, day: date) -> None:
        self.day = None if day == date.today() else day
        self.seen += 1

    def list_day(self, day: date) -> None:
        now = datetime.now()
        rows = [(f"{e['what']}  \u00b7  {when(e, now)}", (lambda u=e["link"]: os.startfile(u)) if e["link"] else None, None) for e in self.days.get(day, [])]
        self.b.ui.set(sheet={"title": f"{day:%A}, {day.day} {day:%B}", "rows": rows or [("Nothing planned", None, None)], "buttons": []})

    def spoken(self) -> str:
        """Your week in a sentence or two."""
        today, parts = date.today(), []
        for day, items in self.days.items():
            if items:
                name = "Today" if day == today else "Tomorrow" if day == today + timedelta(days=1) else f"{day:%A}"
                parts.append(f"{name}: {', '.join(e['what'] for e in items[:3])}" + (f" and {len(items) - 3} more" if len(items) > 3 else ""))
        return ". ".join(parts[:4]) + "." if parts else "Nothing planned in the next seven days."


def open_file(path: str) -> None:
    """Opens it; a program is only shown in its folder."""
    if os.path.splitext(path)[1].lower() in RUNS:
        import subprocess
        subprocess.Popen(["explorer", f"/select,{os.path.normpath(path)}"])
    else:
        try:
            os.startfile(path)
        except OSError as e:                                    # Windows says "Application not found" to him now and then; Explorer opens it as your own double click
            import subprocess
            from assistant import log
            log(f"Opening a file: {getattr(e, 'winerror', '')}, so through Explorer")
            subprocess.Popen(["explorer", os.path.normpath(path)])


def copy_file(path: str) -> None:
    import subprocess
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", "Set-Clipboard -LiteralPath $env:BUDDY_FILE"], timeout=20,
                   env=dict(os.environ, BUDDY_FILE=path), creationflags=subprocess.CREATE_NO_WINDOW)


# ------------------------------------------------------------------ dragging a file out
class _Guid(ctypes.Structure):
    _fields_ = [("b", ctypes.c_ubyte * 16)]


def _guid(s: str) -> _Guid:
    import uuid
    return _Guid((ctypes.c_ubyte * 16)(*uuid.UUID(s).bytes_le))


def _com(obj, slot: int, *args, types=()) -> int:
    table = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(table[slot])(obj, *args)


def drag_out(hwnd: int, path: str) -> bool:
    """The file hangs on your mouse until you let go: a copy for whatever you drop it on. Call it in the window's own thread, with the
    button down. True when something took it."""
    P, B, shell = ctypes.c_void_p, ctypes.byref, ctypes.WinDLL("shell32")
    ctypes.windll.ole32.OleInitialize(None)
    item, data, done = P(), P(), ctypes.c_ulong()
    shell.SHCreateItemFromParsingName.argtypes = [ctypes.c_wchar_p, P, P, P]
    shell.SHDoDragDrop.argtypes = [ctypes.c_void_p, P, P, ctypes.c_ulong, P]
    if shell.SHCreateItemFromParsingName(os.path.normpath(path), None, B(_guid("43826d1e-e718-42ee-bc55-a1e261c37bfe")), B(item)):
        return False
    try:
        if _com(item, 3, None, B(_guid("b8c0bd9f-ed24-455c-83e6-d5390c4fe8c4")), B(_guid("0000010e-0000-0000-c000-000000000046")), B(data), types=(P, P, P, P)):
            return False
        try:
            return shell.SHDoDragDrop(hwnd, data, None, 1, B(done)) == 0x00040100 and bool(done.value)        # 0x40100: dropped
        finally:
            _com(data, 2)
    finally:
        _com(item, 2)


# ------------------------------------------------------------------ the mirror
class Mirror:
    """The camera, the other way round, for as long as wanted() says so."""
    SIZE, MOST = (444, 250), 120                                # seconds, so the camera is never forgotten

    def __init__(self, name: str, wanted, log=print, scale: float = 1.0) -> None:
        self.name, self.wanted, self.log = name, wanted, log
        self.size = tuple(round(v * scale) for v in self.SIZE)
        self.picture, self.n, self.trouble = None, 0, ""
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        import eye
        end, camera, over = time.time() + self.MOST, None, "The mirror is off"
        try:
            camera = eye.Camera(self.name)
            self.log("Mirror: camera on")
            while self.wanted() and time.time() < end:
                seen = camera.read(True, colour=True)
                if seen is not None:
                    dark = int(seen[::16, ::16].max()) < 45
                    self.trouble = "I only see black. Is the camera's cover open?" if dark else ""
                    self.picture = None if dark else ImageOps.mirror(ImageOps.fit(Image.fromarray(seen, "RGB"), self.size, Image.BILINEAR))
                    self.n += 1
        except OSError as e:
            over = "I can't open the camera"
            self.log(f"Mirror: {e}")
        finally:
            if camera:
                camera.close()
                self.log("Mirror: camera off")
            self.picture = None
            self.n += 1
            self.trouble = over


def mirror_card(P, sheet: dict) -> dict:
    """Only the place for the picture; the notch paints each new one into it."""
    w, h = P(notch.OPEN_W), P(Mirror.SIZE[1] + 16)
    img = Image.new("RGB", (w, h), notch.BLACK)
    box = (P(8), P(8), P(8) + P(Mirror.SIZE[0]), P(8) + P(Mirror.SIZE[1]))
    notch.rounded(img, box, P(18), notch.CARD)
    ImageDraw.Draw(img).text((w / 2, h / 2), "Opening the camera\u2026", font=notch.font("segoeui.ttf", P(11)), fill=notch.SECOND, anchor="mm")
    return {"img": img, "w": w, "h": h, "r": P(notch.OPEN_R), "eyes": (w / 2, -P(12), notch.BLACK), "mark_at": w / 2 + P(60), "hits": [], "mirror": box}


def say_over(P, img: Image.Image, box: tuple, down: int, words: str) -> None:
    box = tuple(v + (down if i % 2 else 0) for i, v in enumerate(box))
    notch.rounded(img, box, P(18), notch.CARD)
    ImageDraw.Draw(img).text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), words, font=notch.font("segoeui.ttf", P(11)), fill=notch.SECOND, anchor="mm")


# ------------------------------------------------------------------ painting
def faces(P) -> tuple:
    """The letters of the activity card (see STYLE.md): names, grey lines, small marks, words on buttons."""
    return notch.font("segoeui.ttf", P(16)), notch.font("segoeui.ttf", P(11)), notch.font("segoeui.ttf", P(10)), notch.font("seguisb.ttf", P(12))


def dots(img: Image.Image, text: str, step: float, at: tuple, colour: str, anchor: str = "lm") -> int:
    """A number made of dots, like every number on the activity card. Returns its width."""
    shape = loaders.number(text, step).convert("L")
    x = round(at[0] - (shape.width / 2 if anchor == "mm" else shape.width if anchor == "rm" else 0))
    y = round(at[1] - shape.height / 2)
    img.paste(colour, (x, y, x + shape.width, y + shape.height), shape)
    return shape.width


def put(img: Image.Image, picture: Image.Image, box: tuple, r: int) -> None:
    """A picture with round corners."""
    size = box[2] - box[0], box[3] - box[1]
    if picture.size != size:
        picture = ImageOps.fit(picture, size, Image.LANCZOS)
    img.paste(picture, box[:2], notch._round_mask(*size, r))


def tile(img: Image.Image, P, path: str, box: tuple, over: bool) -> None:
    """A file: its own picture, or a sign for its kind."""
    picture = small(path, box[2] - box[0], box[3] - box[1], 1.0)
    if picture:
        put(img, picture, box, P(9))
    else:
        notch.rounded(img, box, P(9), notch.HOVER if over else notch.CHIP)
        ext = os.path.splitext(path)[1].lower()
        ImageDraw.Draw(img).text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), SIGNS["folder"] if os.path.isdir(path) else SIGNS.get(ext, FILED),
                                 font=notch.font("SegoeIcons.ttf", P(18)), fill=notch.WHITE, anchor="mm")
    if over:
        ImageDraw.Draw(img).rounded_rectangle((box[0], box[1], box[2] - 1, box[3] - 1), P(9), outline=notch.WHITE, width=max(1, P(1.5)))


def cross(img: Image.Image, P, box: tuple, over: bool) -> tuple:
    """A small cross in the top right corner of a tile. Returns where it is."""
    n, off = P(16), P(3)
    at = (box[2] - off - n, box[1] + off, box[2] - off, box[1] + off + n)
    notch.rounded(img, at, n // 2, notch.WHITE if over else notch.BLACK)
    ImageDraw.Draw(img).text(((at[0] + at[2]) / 2, (at[1] + at[3]) / 2), "\ue711", font=notch.font("SegoeIcons.ttf", P(7)), fill=notch.BLACK if over else notch.WHITE, anchor="mm")
    return at


def skip_sign(size: int, ahead: bool) -> Image.Image:
    """A round arrow with the seconds in it, as a mask."""
    import math
    k = 4
    n, im = size * k, Image.new("L", (size * k, size * k), 0)
    d, c, r, wide = ImageDraw.Draw(im), n / 2, n * 0.43, max(k, round(n * 0.075))
    d.arc((c - r, c - r, c + r, c + r), -50, 250, fill=255, width=wide)            # open at the top, its arrow to the right
    a, m = math.radians(250), r - wide / 2
    x, y, t = c + m * math.cos(a), c + m * math.sin(a), n * 0.15
    d.polygon(((x + t * 1.25, y - t * 0.45), (x - t * 0.35, y - t * 1.1), (x - t * 0.1, y + t * 1.0)), fill=255)
    if not ahead:
        im = ImageOps.mirror(im)
    ImageDraw.Draw(im).text((c, c + n * 0.03), str(SKIP), font=notch.font("seguisb.ttf", round(n * 0.42)), fill=255, anchor="mm")
    return im.resize((size, size), Image.LANCZOS)


def draw(P, home: Home, song: tuple | None, at: float | None, length: float, over, pressed, top: int, now: datetime, can: tuple = (True, True, True)) -> dict:
    """song: (title, artist, playing, lyrics shown); can: (jump, previous, next), what the player allows; at: seconds into it. `top`: where the cards begin."""
    w, edge, gap, pad = P(WIDE), P(8), P(6), P(12)
    shelf, shots = home.files(), home.pictures()
    h = top + P(TALL) + gap + P(ROW) + edge
    img, hits = Image.new("RGB", (w, h), notch.BLACK), []
    d = ImageDraw.Draw(img)
    title, grey, tiny, bold = faces(P)
    icons = notch.font("SegoeIcons.ttf", P(13))
    look = lambda action, plain=notch.CHIP: notch.PRESSED if pressed == action else notch.HOVER if over == action else plain

    # what plays, or that he is ready
    x0, x1, y0, y1 = edge, w - edge - P(CAL) - gap, top, top + P(TALL)
    notch.rounded(img, (x0, y0, x1, y1), P(18), notch.CARD)
    if song:
        name, artist, playing, lyrics = song
        box = (x0 + pad, y0 + pad, x0 + pad + P(COVER), y0 + pad + P(COVER))
        if home.cover is not None:
            put(img, home.cover, box, P(10))
        else:
            notch.rounded(img, box, P(10), notch.CHIP)
            d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), NOTE, font=notch.font("SegoeIcons.ttf", P(26)), fill=notch.SECOND, anchor="mm")
        left, right = box[2] + pad, x1 - P(14)
        d.text((left, y0 + P(21)), notch.urdu.visual(notch.clip(name, title, right - left)), font=title, fill=notch.WHITE, anchor="lm")
        d.text((left, y0 + P(38)), notch.urdu.visual(notch.clip(artist, grey, right - left)), font=grey, fill=notch.SECOND, anchor="lm")
        if at is not None:
            held = can[0] and "seek" in (over, pressed)
            y, t = y0 + P(54) - (P(1) if held else 0), P(5) if held else max(2, P(3))
            d.rounded_rectangle((left, y, right, y + t - 1), t / 2, fill=notch.TRACK)
            part = round((right - left) * max(0.0, min(1.0, at / length)))
            if part >= t:
                d.rounded_rectangle((left, y, left + part, y + t - 1), t / 2, fill=notch.WHITE)
            if can[0]:                                          # click anywhere on it, or pull
                hits.append(((left - P(SEEK_PAD), y0 + P(46), right + P(SEEK_PAD), y0 + P(66)), "seek"))
                if held:
                    r, cx, cy = P(6), left + part, y + t / 2
                    notch.rounded(img, (round(cx - r), round(cy - r), round(cx + r), round(cy + r)), r, notch.WHITE)
            say = lambda s: f"{int(s) // 3600}:{int(s) % 3600 // 60:02}:{int(s) % 60:02}" if s >= 3600 else f"{int(s) // 60}:{int(s) % 60:02}"
            d.text((left, y + P(12)), say(at), font=tiny, fill=notch.SECOND, anchor="lm")
            d.text((right, y + P(12)), say(length), font=tiny, fill=notch.SECOND, anchor="rm")
        x = left
        jump = can[0] and at is not None
        for action, glyph, there in ((("say", "previous song"), notch.PREV, can[1]), (("say", "back 10 seconds"), False, jump), (("say", "pause"), notch.PAUSE if playing else notch.PLAY, True),
                                     (("say", "forward 10 seconds"), True, jump), (("say", "next song"), notch.NEXT, can[2])):
            if not there:
                continue
            box = (x, y1 - P(39), x + P(29), y1 - P(10))
            notch.rounded(img, box, P(14.5), look(action))
            if isinstance(glyph, bool):
                n = P(18)
                img.paste(notch.WHITE, (round((box[0] + box[2] - n) / 2), round((box[1] + box[3] - n) / 2)), skip_sign(n, glyph))
            else:
                d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), glyph, font=icons, fill=notch.WHITE, anchor="mm")
            hits.append((box, action))
            x = box[2] + P(3)
        action = ("say", "hide lyrics" if lyrics else "show lyrics")
        box = (right - P(29), y1 - P(39), right, y1 - P(10))
        notch.rounded(img, box, P(14.5), notch.WHITE if lyrics else look(action))
        d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), LYRICS, font=icons, fill=notch.BLACK if lyrics else notch.WHITE, anchor="mm")
        hits.append((box, action))
    else:
        d.text((x0 + P(16), y0 + P(22)), "Ready. Say \u201cBuddy\u201d.", font=title, fill=notch.WHITE, anchor="lm")
        for i, (label, words) in enumerate(notch.CHIPS):
            action, col, row = ("say", words), i % 2, i // 2
            wide = (x1 - x0 - P(32) - P(6)) // 2
            bx, by = x0 + P(16) + col * (wide + P(6)), y0 + P(40) + row * P(34)
            box = (bx, by, bx + wide, by + P(28))
            notch.rounded(img, box, P(14), look(action))
            d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), label, font=bold, fill=notch.WHITE, anchor="mm")
            hits.append((box, action))

    # the week
    x0, x1 = w - edge - P(CAL), w - edge
    notch.rounded(img, (x0, y0, x1, y1), P(18), notch.CARD)
    today = now.date()
    day = home.day if home.day and today <= home.day <= today + timedelta(days=6) else today
    d.text((x0 + pad, y0 + P(17)), f"{day:%B}", font=title, fill=notch.WHITE, anchor="lm")
    d.text((x1 - pad, y0 + P(18)), f"{day:%A}", font=grey, fill=notch.SECOND, anchor="rm")
    cell = (x1 - x0 - P(12)) / 7
    for i in range(7):
        one = today + timedelta(days=i)
        cx, action = x0 + P(6) + cell * (i + 0.5), ("day", one)
        cy, r = y0 + P(54), P(12)
        d.text((cx, y0 + P(35)), f"{one:%a}"[:2], font=tiny, fill=notch.SECOND, anchor="mm")
        if one == day or over == action:
            notch.rounded(img, (round(cx) - r, cy - r, round(cx) + r, cy + r), r, notch.WHITE if one == day else notch.HOVER)
        dots(img, str(one.day), P(1.5), (cx, cy), notch.BLACK if one == day else notch.WHITE, "mm")
        if home.days.get(one):
            d.ellipse((cx - P(1.5), y0 + P(69), cx + P(1.5), y0 + P(72)), fill=notch.WHITE)
        hits.append(((int(cx - cell / 2), y0 + P(25), int(cx + cell / 2), y0 + P(74)), action))
    face = notch.font("segoeui.ttf", P(13))
    items = [e for e in home.days.get(day, []) if e["all_day"] or e["at"] > now or e["end"] and e["end"] > now]
    y = y0 + P(97)
    if items:
        e = items[0]
        d.rounded_rectangle((x0 + pad, y - P(14), x0 + pad + P(2.5), y + P(14)), P(1), fill=notch.WHITE)
        right, left = x1 - pad, x0 + pad + P(9)
        link = e["link"] if not e["all_day"] and (e["at"] - now).total_seconds() < 900 else ""
        if link:
            box = (right - P(44), y - P(13), right, y + P(13))
            _join(img, d, P, box, link, over, pressed)
            hits.append((box, ("link", link)))
            right = box[0] - P(6)
        else:
            hits.append(((x0, y0 + P(76), x1, y1), ("list", day)))
        more = f"  +{len(items) - 1}" if len(items) > 1 else ""
        d.text((left, y - P(8)), notch.urdu.visual(notch.clip(e["what"], face, right - left - face.getlength(more))) + more, font=face, fill=notch.WHITE, anchor="lm")
        d.text((left, y + P(8)), notch.clip(when(e, now), grey, right - left), font=grey, fill=notch.SECOND, anchor="lm")
    else:
        d.text((x0 + pad, y), "Nothing planned" if day != today else "Nothing more today", font=grey, fill=notch.SECOND, anchor="lm")

    # shelf and screenshots
    y0 = y1 + gap
    y1 = y0 + P(ROW)
    split = edge + (2 * pad + 3 * P(FILE) + 2 * P(6) if shots else w - 2 * edge)
    for label, list_, x0, x1, wide in (("Shelf", shelf, edge, split, FILE), ("Screenshots", shots, split + gap, w - edge, SHOT[0])):
        if label == "Screenshots" and not list_:
            continue
        extra = len(list_) - 3 if label == "Shelf" and len(list_) > 3 and shots else 0
        if label == "Shelf" and list_:                      # all of it, with names
            box = (x1 - pad - P(34), y0 + P(8), x1 - P(6), y0 + P(28))
        notch.rounded(img, (x0, y0, x1, y1), P(18), notch.CARD)
        d.text((x0 + pad, y0 + P(18)), label, font=title, fill=notch.WHITE, anchor="lm")
        if label == "Shelf" and list_:
            notch.rounded(img, box, P(10), look(("tab", "shelf")))
            d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), f"+{extra}" if extra else "All", font=grey, fill=notch.WHITE, anchor="mm")
            hits.append((box, ("tab", "shelf")))
        elif label == "Shelf":                              # says what it is for
            box = (x0 + pad, y0 + P(34), x1 - pad, y0 + P(34) + P(SHOT[1]))
            notch.rounded(img, box, P(10), notch.CHIP)
            d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), "Drop files here", font=grey, fill=notch.SECOND, anchor="mm")
        x = x0 + pad
        for p in list_:
            box, action = (x, y0 + P(34), x + P(wide), y0 + P(34) + P(SHOT[1])), ("file", p)
            if box[2] > x1 - P(6):
                break
            off = ("unshelve" if label == "Shelf" else "hide", p)
            tile(img, P, p, box, over == action)
            hits += [(cross(img, P, box, over == off), off), (box, action)]      # the cross lies on top
            x = box[2] + P(6)
    return {"img": img, "w": w, "h": h, "r": P(notch.OPEN_R), "hits": hits}


TABS = (("home", "Control"), ("activity", "Activity"), ("money", "Money"), ("prayers", "Prayers"), ("timer", "Clock"), ("todo", "To do"), ("net", "Network"), ("visits", "Unlocks"), ("news", "News"))


def with_tabs(P, c: dict, chosen: str, over, pressed, top: int) -> dict:
    """The same picture with the tabs above it, the chosen one white. `top`: how much stays free above them."""
    bold, tall, w = notch.font("seguisb.ttf", P(12)), P(28), P(WIDE)
    up = top + tall + P(4)
    img = Image.new("RGB", (w, c["h"] + up), notch.BLACK)
    aside = (w - c["w"]) // 2                                  # a smaller card stands in the middle
    img.paste(c["img"], (aside, up))
    mine = "home" if chosen in ("shelf", "copied") else chosen      # these two belong to Control
    d, hits = ImageDraw.Draw(img), [((x0 + aside, y0 + up, x1 + aside, y1 + up), a) for (x0, y0, x1, y1), a in c["hits"]]
    wide = [int(bold.getlength(name)) + P(20) for _, name in TABS]
    gap = P(2)
    x = (w - sum(wide) - gap * (len(TABS) - 1)) // 2
    for (tab, name), n in zip(TABS, wide):
        box, action = (x, top, x + n, top + tall), ("tab", tab)
        if tab == mine:
            notch.rounded(img, box, tall // 2, notch.WHITE)
        elif action in (over, pressed):
            notch.rounded(img, box, tall // 2, notch.PRESSED if pressed == action else notch.CHIP)
        d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), name, font=bold, fill=notch.BLACK if tab == mine else notch.WHITE if over == action else notch.SECOND, anchor="mm")
        hits.append((box, action))
        x = box[2] + gap
    return {**c, "img": img, "w": w, "h": c["h"] + up, "hits": hits}


def _join(img, d, P, box, link, over, pressed) -> None:
    action = ("link", link)
    notch.rounded(img, box, (box[3] - box[1]) // 2, notch.GREEN if over != action and pressed != action else notch.HOVER)
    d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), "Join", font=notch.font("seguisb.ttf", P(12)), fill=notch.WHITE, anchor="mm")


def peek(P, e: dict, over, pressed) -> dict:
    """One new thing: its picture on the left, what it is, his eyes, and what you can do with it on the right."""
    w, h = P(400), P(66)
    img, hits = Image.new("RGB", (w, h), notch.BLACK), []
    d = ImageDraw.Draw(img)
    path, kind = e.get("path"), e["kind"]
    wide = 0 if kind == "meet" else SHOT[0] if kind == "shot" else FILE
    box = (P(12), (h - P(FILE)) // 2, P(12) + P(wide), (h - P(FILE)) // 2 + P(FILE))
    if kind == "song":
        if e.get("img") is not None:
            put(img, e["img"], box, P(9))
        else:
            notch.rounded(img, box, P(9), notch.CHIP)
            d.text(((box[0] + box[2]) / 2, h / 2), NOTE, font=notch.font("SegoeIcons.ttf", P(18)), fill=notch.SECOND, anchor="mm")
    elif path:
        tile(img, P, path, box, over == ("file", path))
    else:
        d.rounded_rectangle((P(14), h / 2 - P(17), P(17), h / 2 + P(17)), P(1), fill=notch.WHITE)
    left, eyes = (box[2] if wide else P(14)) + P(12), w - P(78)
    bold, grey, *_ = faces(P)
    right = w - P(14)
    if kind == "meet" and e.get("link"):
        b = (right - P(46), (h - P(28)) // 2, right, (h + P(28)) // 2)
        _join(img, d, P, b, e["link"], over, pressed)
        hits.append((b, ("link", e["link"])))
        eyes = b[0] - P(30)
    elif path:
        b, action = (right - P(30), (h - P(30)) // 2, right, (h + P(30)) // 2), ("copy", path)
        notch.rounded(img, b, P(15), notch.PRESSED if pressed == action else notch.HOVER if over == action else notch.CHIP)
        d.text(((b[0] + b[2]) / 2, h / 2), COPY, font=notch.font("SegoeIcons.ttf", P(13)), fill=notch.WHITE, anchor="mm")
        hits += [(b, action), ((0, 0, b[0], h), ("file", path))]
    else:
        eyes = w - P(36) if kind == "meet" else eyes
    room = eyes - P(26) - left
    d.text((left, h / 2 - P(9)), notch.urdu.visual(notch.clip(e["title"], bold, room)), font=bold, fill=notch.WHITE, anchor="lm")
    d.text((left, h / 2 + P(10)), notch.urdu.visual(notch.clip(e.get("sub") or "", grey, room)), font=grey, fill=notch.SECOND, anchor="lm")
    c = {"img": img, "w": w, "h": h, "r": P(22), "eyes": (eyes, h / 2, notch.BLACK), "hits": hits}
    return {**c, "beat": (w - P(28), h / 2)} if kind == "song" else c


def beat(P, img: Image.Image, at: tuple, t: float) -> None:
    """Four small bars that move while a song begins."""
    import math
    d, x, y = ImageDraw.Draw(img), *at
    for i, (fast, off) in enumerate(((5.1, 0), (7.3, 1.7), (6.2, 3.1), (8.4, 4.6))):
        tall = P(4) + P(10) * (0.5 + 0.5 * math.sin(t * fast + off))
        x0 = x + (i - 2) * P(5)
        d.rounded_rectangle((x0, y - tall / 2, x0 + P(2.5), y + tall / 2), P(1), fill=notch.WHITE)


# ------------------------------------------------------------------ asking for it
_Q = r"(?:please |hey |so |can you |could you )*"
OPEN = re.compile(_Q + r"(?:(?:open|show|expand)(?: me)?(?: up)? (?:the|your|my) (?:notch|panel|dashboard)|open yourself(?: up)?|open up|show(?: me)? (?:the |my )?(?:music|song) (?:card|player|controls?)|(?:expand|unfold)(?: yourself)?)(?: please)?")
WEEK = re.compile(_Q + r"(?:show(?: me)? my (?:week|schedule)(?: in (?:the|your) notch)?|what(?:'s| is)(?: on| in)? my (?:week|schedule)(?: like| look like)?|what does my week look like|how(?:'s| is| does) my week(?: look(?:ing)?)?)(?: please)?")
MIRROR = re.compile(_Q + r"(?:(?:open|show|start|turn on|give|be)(?: me)?(?: the| a| my| your)? mirror(?: on)?|mirror(?: on| mode)?|be my mirror|let me (?:see|check|look at) (?:myself|my (?:face|hair)|me)(?: in the (?:mirror|camera|notch))?|show me myself|(?:can|could) i see myself)(?: please)?")
UNMIRROR = re.compile(_Q + r"(?:close|stop|hide|turn off|switch off)(?: the| my)? mirror(?: off)?|mirror off")


_V = r"(?: (?:the|this|that|my))? ?(?:video|song|music|movie|film|clip|track|lecture|it|youtube|podcast|episode)"
_N = r"(?P<n>\d+|a|an|one|two|three|four|five|ten|fifteen|twenty|thirty|forty|forty five|sixty|half a|a few|a couple of)"
_T = _N + r" ?(?P<unit>seconds?|secs?|minutes?|mins?|hours?)"
_BACK = r"back(?:wards?)?|rewind|behind"
_AHEAD = r"forwards?|ahead|fast forward"
BY = re.compile(_Q + rf"(?:(?:skip|go|jump|move|wind|play|bring|take|seek|scrub)(?:{_V})? (?P<a>{_BACK}|{_AHEAD})|(?P<b>rewind|fast forward|forward|back|skip))(?:{_V})?(?P<amount>(?: (?:by|for))? {_T}| a (?:bit|little)(?: bit)?)?(?: (?:in|on|of){_V}|{_V})?(?: please)?")
TO = re.compile(_Q + rf"(?:skip|go|jump|move|seek|take|bring|play|start)(?:{_V})? (?:to|at|from) (?:(?P<h>\d+):)?(?:(?P<m>\d+):(?P<s>\d\d)|minute (?P<m2>\d+)|(?:the )?(?P<first>\d+) ?(?P<u1>hours?|minutes?|mins?|seconds?|secs?)(?:(?: and)? (?P<second>\d+)(?: ?(?:minutes?|mins?|seconds?|secs?))?)?)(?: (?:mark|in))?(?: (?:in|on|of){_V})?(?: please)?")
PART = re.compile(_Q + rf"(?:(?:skip|go|jump|move|seek|take|bring)(?:{_V})? (?:back )?to (?:the )?(?P<p>middle|half|start|beginning|end)(?: of{_V}| in{_V})|(?P<r>restart|replay){_V}|(?:start|play){_V} (?:again|over|from the (?:start|beginning))(?: again)?)(?: please)?")
_COUNT = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty five": 45, "sixty": 60, "half a": 0.5, "a few": 10, "a couple of": 2}


def _unit(u: str) -> int:
    return 3600 if u[0] == "h" else 60 if u[0] == "m" else 1


def moves(t: str) -> tuple | None:
    """("by", seconds), ("to", second) or ("part", 0 to 1): where in the song or video you want to be."""
    if m := PART.fullmatch(t):
        return "part", {"middle": 0.5, "half": 0.5, "end": 0.97}.get(m["p"], 0.0)
    if m := TO.fullmatch(t):
        if m["m2"]:
            return "to", int(m["m2"]) * 60
        if m["m"]:
            return "to", int(m["h"] or 0) * 3600 + int(m["m"]) * 60 + int(m["s"])
        one = _unit(m["u1"])
        return "to", int(m["first"]) * one + int(m["second"] or 0) * max(1, one // 60)
    if m := BY.fullmatch(t):
        way, amount = m["a"] or m["b"], m["amount"]
        named = re.search(rf"{_V}(?:$| )", t)
        if way in ("back", "skip", "forward", "forwards", "ahead", "backward", "backwards", "behind") and not (amount and m["n"]) and not named and not t.startswith("skip "):
            return None                                         # "go back", "move forward": not about a video
        if re.match(r"(?:\w+ )?(?:bring|take|play|go|move) it ", t) and not (amount and m["n"]):
            return None                                         # "bring it back": whatever that is
        if way == "skip" and not (amount and m["n"]):
            return None                                         # "skip", "skip this song": the next one
        n = (float(m["n"]) if m["n"].isdigit() else _COUNT[m["n"]]) * _unit(m["unit"]) if amount and m["n"] else SKIP
        return "by", -n if re.match(r"back|rewind|behind", way) else n
    return None


class AtHome:
    """Part of Buddy (see extras.py)."""
    home: Home | None = None

    def tab_sheet(self, tab: str) -> dict:
        """What a tab of the control panel shows; the same cards he shows when asked, without a word."""
        import whatsnew
        try:
            return {"activity": self.activity_data, "money": self.money_data, "prayers": self.prayer_data, "timer": self.clock_data, "todo": self.todo_data, "visits": self.visits_data, "net": self.speed_data, "shelf": self.shelf_data, "copied": self.clip_data,
                    "news": lambda: whatsnew.sheet(60)}[tab]()
        except Exception as e:                                  # one broken card must not close the others
            self.home.log(f"Control panel, {tab}: {type(e).__name__}: {e}")
            return {"title": "That doesn't work right now", "rows": [], "buttons": []}

    def media(self, what: str) -> None:
        """A button under the song: done quietly, the notch stays open."""
        import commands
        if what == "pause":
            self.desk.ask("pause" if (self.desk.song() or ("", "", False))[2] else "play")
        elif isinstance(what, float):                           # a place on the line, 0 to 1
            self.desk.seek(what * float(self.desk.state.get("length") or 0))
        elif what in ("back 10 seconds", "forward 10 seconds"):
            self.desk.seek(self.desk.position() + (SKIP if what[0] == "f" else -SKIP))
        else:
            commands.run(commands.Action("keys", "next" if what == "next song" else "previous", ""))

    def start_home(self) -> None:
        from assistant import log
        if self.cfg.get("open_notch", True):
            self.home = Home(self, log)
            self.home.start()

    def home_request(self, t: str) -> bool:
        if getattr(self, "pending", None) or getattr(self, "expect", None):
            return False
        if MIRROR.fullmatch(t):
            self.ui.set(sheet={"title": "Mirror", "mirror": True, "rows": [], "buttons": [], "stay": 60})
            self.reply("Here you are.", follow_up=True)
        elif UNMIRROR.fullmatch(t):
            self.ui.set(sheet=None)
            self.reply("Okay.", follow_up=True)
        elif hasattr(self, "desk") and (to := moves(t)):
            desk, (how, n) = self.desk, to
            desk.ask()                                          # where it is now
            if not desk.song():
                self.reply("Nothing is playing right now.", follow_up=True)
            elif desk.seek(desk.position() + n if how == "by" else n if how == "to" else n * float(desk.state.get("length") or 0)):
                self.reply("Done.", follow_up=True)
            else:
                self.reply("This player doesn't let me move in it.", mood="sad", follow_up=True)
        elif self.home and OPEN.fullmatch(t):
            self.ui.set(sheet={"title": "Home", "home": True, "rows": [], "buttons": [], "stay": 30})
            self.reply("Here.", follow_up=True)
        elif self.home and WEEK.fullmatch(t):
            self.home.plan()
            self.ui.set(sheet={"title": "Home", "home": True, "rows": [], "buttons": [], "stay": 30})
            self.reply(self.home.spoken(), private=True, follow_up=True)
        else:
            return False
        return True
