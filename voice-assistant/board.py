"""Full-screen things: the day board, the hologram, and drawing a circle around something on the screen."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import math
import threading
import time
from datetime import datetime

from PIL import Image, ImageDraw

import screen
import windows

BACK = (11, 12, 15, 240)
STEPS = 24                                                   # pictures in one repeat of the globe's turn


class Boards:
    def __init__(self, notch) -> None:
        self.n = notch
        self.shown, self.layer, self.key = None, None, None
        self.hits: list[tuple] = []
        self.globe: list[Image.Image] = []
        self.ball, self.drawing = None, False              # the turning globe has its own small window
        self.names, self.names_at, self.drawn_step = [], 0.0, -1
        self.ink, self.points, self.drawn = None, None, 0
        self.area = (0, 0, 0, 0)

    def _layer(self, name: str, handler):
        import notch
        return notch.Layer(name, handler)

    def _screen(self) -> tuple:
        screens = screen.monitors()
        return screens[screen.index_at(screens, self.n.anchor[0], self.n.anchor[1] + 1) or 0]["full"]

    # ----------------------------------------------------------- circle something
    def circle(self, on: bool) -> None:
        if on:
            at = wt.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(at))
            screens = screen.monitors()
            self.area = screens[screen.index_at(screens, at.x, at.y) or 0]["full"]
            if self.ink is None:
                self.ink = self._layer("BuddyInk", self._ink_message)
            self.picture = Image.new("RGBA", (self.area[2] - self.area[0], self.area[3] - self.area[1]), (0, 0, 0, 2))
            self.points, self.drawn = [], 0
            self.ink.paint(self.picture, self.area[0], self.area[1])      # all but invisible, but it catches the mouse
            self.ink.raise_top()
        elif self.points is not None:
            self._finish(None)

    def _finish(self, box) -> None:
        self.points = None
        self.ink.hide()
        self.n.b.jobs.put(("call", None, lambda: self.n.b.circled(box)))

    def _ink_message(self, msg: int, wp: int, lp: int):
        import notch
        if msg == 0x0021:
            return 3
        if msg == 0x0020:
            notch.SetCursor(notch.LoadCursor(None, ctypes.c_void_p(32515)))             # a cross
            return 1
        if self.points is None:
            return None
        at = (ctypes.c_short(lp & 0xFFFF).value, ctypes.c_short((lp >> 16) & 0xFFFF).value)
        if msg == 0x0201:
            notch.SetCapture(self.ink.hwnd)
            self.points, self.drawn = [at], 0
            return 0
        if msg == 0x0200 and wp & 1 and self.points:
            self.points.append(at)
            return 0
        if msg == 0x0202:
            notch.ReleaseCapture()
            if not self.points:
                return 0
            xs, ys = [p[0] for p in self.points], [p[1] for p in self.points]
            pad = self.n.px(14)
            w, h = self.picture.size
            box = (max(0, min(xs) - pad), max(0, min(ys) - pad), min(w, max(xs) + pad), min(h, max(ys) + pad))
            if box[2] - box[0] < self.n.px(44) and box[3] - box[1] < self.n.px(44):     # just a click: try again
                self.points = []
                return 0
            self._finish(tuple(v + self.area[i % 2] for i, v in enumerate(box)))
            return 0
        if msg == 0x0205:
            self._finish(None)
            return 0
        return None

    # ----------------------------------------------------------- day board and hologram
    def open(self, what: str | None) -> None:
        if what is None:
            self.shown = None
            if self.layer:
                self.layer.hide()
            if self.ball:
                self.ball.hide()
            return
        if self.layer is None:
            self.layer = self._layer("BuddyBoard", self._message)
        self.shown, self.key, self.area = what, None, self._screen()
        self.names_at = 0.0
        if what == "day" and self.ball:
            self.ball.hide()
        self.layer.hide_from_recordings(bool(self.n.b.mine["look"].get("hidden")))

    def _message(self, msg: int, wp: int, lp: int):
        if msg == 0x0021:
            return 3
        if msg == 0x0202:
            x, y = ctypes.c_short(lp & 0xFFFF).value, ctypes.c_short((lp >> 16) & 0xFFFF).value
            hit = next((w for box, w in self.hits if box[0] <= x < box[2] and box[1] <= y < box[3]), None)
            self.open(None)
            if hit:
                self.n.b.jobs.put(("call", None, lambda: windows.focus(hit)))
            return 0
        return None

    def tick(self, now: float) -> None:
        if self.points and len(self.points) > self.drawn + 1:
            d = ImageDraw.Draw(self.picture)
            d.line(self.points[max(0, self.drawn - 1):], fill=(110, 182, 255, 255), width=self.n.px(4), joint="curve")
            self.drawn = len(self.points)
            self.ink.paint(self.picture, self.area[0], self.area[1])
        if not self.shown:
            return
        if now > self.names_at:
            self.names_at, self.names = now + 2, windows.open_windows()[:8]
        names = tuple((w["app"], w["title"]) for w in self.names)
        if self.shown == "day":
            b = self.n.b
            key = ("day", datetime.now().strftime("%H:%M"), names, repr(b.mine["todos"]), len(b.mine["notes"]),
                   repr(b.mine["habits"]), repr(b.mem.get("timers")))
            if key != self.key:
                self.key = key
                self.layer.paint(self._day(), self.area[0], self.area[1])
        else:
            mid = (self.area[0] + self.area[2]) // 2, (self.area[1] + self.area[3]) // 2
            if names != self.key:
                self.key = names
                picture = self._hologram()
                self.layer.paint(picture, mid[0] - picture.width // 2, mid[1] - picture.height // 2)
            if not self.globe:
                if not self.drawing:
                    self.drawing = True
                    threading.Thread(target=self._globe, daemon=True).start()
                return
            if self.ball is None:
                import notch
                self.ball = notch.Layer("BuddyGlobe", through=True)
            step = int(now * 12) % STEPS if not self.n.reduced else 0
            if step != self.drawn_step or not self.ball.shown:
                self.drawn_step, picture = step, self.globe[step]
                self.ball.paint(picture, mid[0] - picture.width // 2, mid[1] - picture.height // 2)

    def _day(self) -> Image.Image:
        from notch import SECOND, WHITE, clip, font
        P, b = self.n.px, self.n.b
        w, h = self.area[2] - self.area[0], self.area[3] - self.area[1]
        img = Image.new("RGBA", (w, h), BACK)
        d = ImageDraw.Draw(img)
        now = datetime.now()
        left, top = P(72), P(88)
        d.text((left, top), now.strftime("%I:%M").lstrip("0"), font=font("segoeuil.ttf", P(104)), fill=WHITE)
        d.text((left + P(4), top + P(136)), f"{now:%A}, {now.day} {now:%B}", font=font("segoeui.ttf", P(20)), fill=SECOND)
        today = now.date().isoformat()
        timers = [f"{datetime.fromtimestamp(t['due']).strftime('%I:%M %p').lstrip('0')}  {t['label'] or 'Timer'}"
                  for t in b.mem.get("timers", [])]
        blocks = [("To do", [x["text"] for x in b.mine["todos"] if not x["done"]], "Nothing left"),
                  ("Reminders", timers, "None set"),
                  ("Habits", [f"{n}: {'done' if today in days else 'not yet'}" for n, days in b.mine["habits"].items()], "None yet"),
                  ("Notes", [n["text"] for n in b.mine["notes"][::-1]], "None yet")]
        head, body = font("seguisb.ttf", P(16)), font("segoeui.ttf", P(16))
        wide = (w - 2 * left - 3 * P(40)) // 4
        for i, (title, lines, empty) in enumerate(blocks):
            x, y = left + i * (wide + P(40)), top + P(216)
            d.text((x, y), title, font=head, fill=WHITE)
            for line in lines[:9] or [empty]:
                y += P(30)
                d.text((x, y), clip(line, body, wide), font=body, fill=SECOND)
        self.hits, x, y = [], left, h - P(104)
        d.text((left, y - P(34)), "Open now", font=head, fill=WHITE)
        for win in self.names:
            words = clip(win["app"], body, P(180))
            box = (x, y, x + int(body.getlength(words)) + P(28), y + P(36))
            if box[2] > w - left:
                break
            d.rounded_rectangle(box, P(18), fill=(38, 39, 43, 255))
            d.text((box[0] + P(14), y + P(18)), words, font=body, fill=WHITE, anchor="lm")
            self.hits.append((box, win))
            x = box[2] + P(8)
        return img

    def _globe(self) -> None:
        """The globe looks the same after 30 degrees, so a few pictures are enough for endless turning."""
        size = self.n.px(300)
        k, r, ready = 2, size * 0.94, []
        for step in range(STEPS):
            big = Image.new("RGBA", (size * k, size * k), (110, 182, 255, 0))
            d = ImageDraw.Draw(big)

            def curve(points) -> None:
                for (x0, y0, z0), (x1, y1, z1) in zip(points, points[1:]):
                    d.line((size + x0 * r, size + y0 * r, size + x1 * r, size + y1 * r),
                           fill=(110, 182, 255, int(60 + 150 * max(0, (z0 + z1) / 2))), width=max(2, self.n.px(2)))

            def spin(lat: float, lon: float):
                x, y, z = math.cos(lat) * math.sin(lon), math.sin(lat), math.cos(lat) * math.cos(lon)
                tilt = 0.38
                return x, y * math.cos(tilt) - z * math.sin(tilt), y * math.sin(tilt) + z * math.cos(tilt)
            turn = math.radians(30 * step / STEPS)
            for m in range(12):
                curve([spin(math.radians(a), math.radians(30 * m) + turn) for a in range(-90, 91, 10)])
            for lat in (-60, -30, 0, 30, 60):
                curve([spin(math.radians(lat), math.radians(a)) for a in range(0, 361, 10)])
            ready.append(big.resize((size, size), Image.Resampling.LANCZOS))
            time.sleep(0.01)                                  # leave room for everything else
        self.globe = ready

    def _hologram(self) -> Image.Image:
        from notch import SECOND, WHITE, clip, font
        P = self.n.px
        w, h = P(960), P(600)
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        head, body, self.hits = font("seguisb.ttf", P(14)), font("segoeui.ttf", P(12)), []
        for i, win in enumerate(self.names):
            right, row = i % 2, i // 2
            rows = (len(self.names) + 1 - right) // 2
            y = h / 2 + (row - (rows - 1) / 2) * P(92)
            x = w - P(248) if right else P(8)
            box = (x, int(y - P(28)), x + P(240), int(y + P(28)))
            edge = (box[0] if right else box[2], y)
            reach = P(300) * 0.47 + P(6)
            angle = math.atan2((y - h / 2) * 0.7, edge[0] - w / 2)
            d.line((edge, (w / 2 + reach * math.cos(angle), h / 2 + reach * math.sin(angle))), fill=(110, 182, 255, 150), width=P(1))
            d.rounded_rectangle(box, P(14), fill=(11, 12, 15, 225), outline=(110, 182, 255, 120), width=max(1, P(1)))
            d.text((x + P(16), y - P(10)), clip(win["app"], head, P(208)), font=head, fill=WHITE, anchor="lm")
            d.text((x + P(16), y + P(11)), clip(win["title"], body, P(208)), font=body, fill=SECOND, anchor="lm")
            self.hits.append((box, win))
        return img
