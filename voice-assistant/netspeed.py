"""How fast the internet is: what goes through it right now (read from Windows, nothing is sent), how much today, and a real test when asked.

The test loads and sends empty data at Cloudflare's public speed test for a few seconds (at most about 120 MB on a fast line). It only
runs when you ask for it or press the button."""

from __future__ import annotations

import collections
import ctypes
import http.client
import json
import re
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

BOOK = Path.home() / ".buddy" / "network.json"
SECONDS, HOST = 60, "speed.cloudflare.com"
_NET = r"(?:internet|network|net|wi-?fi|wi fi|connection|line|broadband)"
TEST = re.compile(rf"(?:(?:run|do|start|make|try) )?(?:a |an |the |my )*(?:{_NET} )?speed ?test(?: (?:my|the|this) {_NET})?|(?:test|measure|check) (?:the |my |this |our )?{_NET}(?:'s)?(?: speed)?|(?:test|measure) (?:the |my )?speed|"
                  rf"how (?:fast|slow|quick|good) (?:is|are) (?:the |my |this |our )?{_NET}(?: right now| now| today)?|(?:what(?:'s| is)|tell me) (?:the |my )?speed of (?:the |my |this )?{_NET}|why is (?:the |my |this )?{_NET} (?:so |very )?slow")
SHOW = re.compile(rf"(?:(?:show|open|see|what(?:'s| is)|tell)(?: me)? )?(?:the |my |your )*(?:current |live )?{_NET} (?:speed|usage|traffic|meter|data)(?: right now| now)?")
USED = re.compile(rf"how (?:much|many) (?:{_NET} )?(?:data|internet|gigabytes?|gb|mbs?|megabytes?) (?:did|have|has|was|is|do) ?(?:i |we |been |my laptop |this laptop |the laptop )?(?:use[ds]?|using|downloaded?|consumed?)?(?: today| so far| yesterday)*|(?:my |today's )?data usage(?: today)?")


class _Row(ctypes.Structure):
    _fields_ = [("luid", ctypes.c_uint64), ("index", ctypes.c_uint32), ("guid", ctypes.c_ubyte * 16), ("alias", ctypes.c_wchar * 257), ("about", ctypes.c_wchar * 257),
                ("mac_n", ctypes.c_uint32), ("mac", ctypes.c_ubyte * 32), ("mac2", ctypes.c_ubyte * 32), ("mtu", ctypes.c_uint32), ("type", ctypes.c_uint32), ("tunnel", ctypes.c_uint32),
                ("media", ctypes.c_uint32), ("medium", ctypes.c_uint32), ("access", ctypes.c_uint32), ("direction", ctypes.c_uint32), ("flags", ctypes.c_ubyte), ("oper", ctypes.c_uint32),
                ("admin", ctypes.c_uint32), ("connected", ctypes.c_uint32), ("net", ctypes.c_ubyte * 16), ("kind", ctypes.c_uint32), ("up_speed", ctypes.c_uint64), ("down_speed", ctypes.c_uint64),
                ("got", ctypes.c_uint64), ("in_", ctypes.c_uint64 * 8), ("sent", ctypes.c_uint64), ("out_", ctypes.c_uint64 * 8)]


def counters() -> tuple[int, int, int] | None:
    """(which adapter, bytes received, bytes sent) of the one that leads to the internet."""
    ip, which = ctypes.WinDLL("iphlpapi"), ctypes.c_uint32()
    if ip.GetBestInterface(0x08080808, ctypes.byref(which)):     # only looks the way up, nothing is sent
        return None
    row = _Row(index=which.value)
    if ip.GetIfEntry2(ctypes.byref(row)):
        return None
    return which.value, row.got, row.sent


def short(rate: float) -> tuple[str, str]:
    """Bytes a second for the dots: ("2.4", "MB/s")"""
    k = rate / 1000
    return (str(round(k)), "KB/s") if k < 999.5 else (f"{k / 1000:.1f}", "MB/s") if k < 99950 else (str(round(k / 1000)), "MB/s")


def size(n: float) -> tuple[str, str]:
    return (str(round(n / 1e6)), "MB") if n < 999.5e6 else (f"{n / 1e9:.1f}", "GB") if n < 99.95e9 else (str(round(n / 1e9)), "GB")


def aloud(rate: float) -> str:
    n, unit = short(rate)
    return f"{n} {'kilobytes' if unit == 'KB/s' else 'megabytes'} a second"


class Meter:
    """Looks once a second. now() is what the card shows."""

    def __init__(self, book: Path = BOOK, read=counters, log=print) -> None:
        self.book, self.read, self.log = book, read, log
        self.down, self.up = collections.deque([0.0] * SECONDS, SECONDS), collections.deque([0.0] * SECONDS, SECONDS)
        self.n, self.before, self.at, self.saved, self.on = 0, None, 0.0, time.time(), True
        self.testing = ""
        try:
            got = json.loads(book.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            got = {}
        self.days, self.last = got.get("days", {}), got.get("last")

    def look(self, now: float | None = None) -> None:
        now, c = now or time.time(), self.read()
        d = u = 0.0
        self.on = c is not None
        if c and self.before and c[0] == self.before[0] and c[1] >= self.before[1] and c[2] >= self.before[2] and 0 < now - self.at:
            got, sent, gap = c[1] - self.before[1], c[2] - self.before[2], now - self.at
            if gap < 30:                                         # after sleep: counted for the day, but no speed
                d, u = got / gap, sent / gap
            day = self.days.setdefault(datetime.fromtimestamp(now).date().isoformat(), [0, 0])
            day[0] += got
            day[1] += sent
        self.before, self.at = c, now
        self.down.append(d)
        self.up.append(u)
        self.n += 1
        if now - self.saved > 120:
            self.save(now)

    def save(self, now: float | None = None) -> None:
        self.saved = now or time.time()
        old = (datetime.fromtimestamp(self.saved).date() - timedelta(days=31)).isoformat()
        self.days = {k: v for k, v in self.days.items() if k > old}
        self.book.parent.mkdir(parents=True, exist_ok=True)
        new = self.book.with_suffix(".new")
        new.write_text(json.dumps({"days": self.days, "last": self.last}), encoding="utf-8")
        new.replace(self.book)

    def run(self) -> None:
        failed = 0
        while failed < 30:
            try:
                self.look()
                failed = 0
            except Exception as e:
                failed += 1
                self.log(f"Network speed: {type(e).__name__}: {e}")
            time.sleep(1)

    def now(self) -> dict:
        calm = lambda q: sum(list(q)[-3:]) / 3                   # three seconds together, so the number can be read
        return {"n": self.n, "on": self.on, "down": calm(self.down), "up": calm(self.up), "downs": list(self.down), "ups": list(self.up),
                "today": self.days.get(date.today().isoformat(), [0, 0]), "last": self.last, "testing": self.testing}


def _worker(up: bool, end: float, counts: list, i: int, most: int, host: str) -> None:
    empty = bytes(1 << 18)
    while time.time() < end and sum(counts) < most:
        c = http.client.HTTPSConnection(host, timeout=6)
        try:
            while time.time() < end and sum(counts) < most:
                if up:
                    c.putrequest("POST", "/__up")
                    c.putheader("Content-Length", str(len(empty) * 8))
                    c.putheader("Content-Type", "application/octet-stream")
                    c.endheaders()
                    for _ in range(8):
                        c.send(empty)
                        counts[i] += len(empty)
                    c.getresponse().read()
                else:
                    c.request("GET", "/__down?bytes=25000000", headers={"User-Agent": "Mozilla/5.0"})
                    r = c.getresponse()
                    if r.status != 200:
                        raise OSError(f"answered {r.status}")
                    while time.time() < end and sum(counts) < most and (b := r.read(1 << 16)):
                        counts[i] += len(b)
                    if r.length:                                 # not finished: this connection can't be used again
                        break
        except (OSError, http.client.HTTPException):
            time.sleep(0.3)
        finally:
            c.close()


def _rate(up: bool, seconds: float, most: int, host: str) -> float:
    """Bytes a second over four connections, without the first second, in which they get going."""
    counts, start = [0] * 4, time.time()
    for i in range(4):
        threading.Thread(target=_worker, args=(up, start + seconds, counts, i, most, host), daemon=True).start()
    marks = []
    while time.time() < start + seconds and sum(counts) < most:
        time.sleep(0.1)
        marks.append((time.time(), sum(counts)))
    marks.append((time.time(), sum(counts)))
    late = [m for m in marks if m[0] - start > 1.0]
    late = late if len(late) > 1 else marks
    (a, n), (b, m) = late[0], late[-1]
    return (m - n) / (b - a) if b - a > 0.3 else m / max(0.001, b - start)


def measure(say=lambda w: None, host: str = HOST) -> dict:
    """{"down", "up" in bits a second, "ping" in ms, "at"}. Raises OSError when nobody answers."""
    say("ping")
    c, times = http.client.HTTPSConnection(host, timeout=6), []
    try:
        for _ in range(6):
            t = time.perf_counter()
            c.request("GET", "/__down?bytes=0", headers={"User-Agent": "Mozilla/5.0"})
            c.getresponse().read()
            times.append((time.perf_counter() - t) * 1000)
    except http.client.HTTPException as e:
        raise OSError(str(e)) from e
    finally:
        c.close()
    say("down")
    down = _rate(False, 6, 90_000_000, host)
    say("up")
    up = _rate(True, 4, 30_000_000, host)
    if not down:
        raise OSError("nothing came")
    return {"down": down * 8, "up": up * 8, "ping": round(sorted(times[1:])[len(times[1:]) // 2]), "at": time.time()}


def mbit(bits: float) -> str:
    n = bits / 1e6
    return f"{n:.1f}" if n < 10 else str(round(n))


def verdict(r: dict) -> str:
    d = r["down"] / 1e6
    good = ("That's very slow: pages will take their time." if d < 2 else "Enough for browsing and normal video." if d < 10 else "Good for HD video and calls." if d < 50 else "That's fast.")
    return f"{mbit(r['down'])} megabits a second down, {mbit(r['up'])} up. {good}" + (" But the answers come late, so calls may stutter." if r["ping"] > 200 else "")


class NetSpeed:
    """Part of Buddy (see extras.py)."""
    meter: Meter | None = None

    def start_meter(self) -> None:
        import os
        from assistant import log
        self.meter = Meter(log=log)
        if not os.environ.get("BUDDY_TEST"):
            threading.Thread(target=self.meter.run, daemon=True).start()

    def net_speed(self) -> dict | None:
        return self.meter.now() if self.meter else None

    def speed_data(self) -> dict:
        now = self.net_speed()
        if not now:
            return {"title": "Network speed", "rows": [("Not measured right now", None, None)], "buttons": []}
        return {"title": "Network", "rows": [], "buttons": [], "stay": 60, "net": {"test": self.speed_test}}

    def speed_test(self, aloud_: bool = False) -> None:
        """The button (quiet, the card shows it) or the question (he also says it)."""
        from assistant import log
        if self.meter.testing:
            return

        def work() -> None:
            self.meter.testing = "ping"
            try:
                self.meter.last = measure(lambda w: setattr(self.meter, "testing", w))
                self.meter.save()
                log("Network speed: tested")
                if aloud_:
                    self.ui.set(sheet=self.speed_data())
                    self.reply(verdict(self.meter.last), follow_up=True)
            except OSError as e:
                log(f"Network speed: {type(e).__name__}")
                if aloud_:
                    self.reply("I can't reach the speed test. Is the internet working?", mood="sad", follow_up=True)
                else:
                    self.ui.set(level=("No answer from the internet", None))
            finally:
                self.meter.testing = ""
        if aloud_:
            self.background("Measuring your internet, ten seconds...", work)
            return
        threading.Thread(target=work, daemon=True).start()

    def speed_request(self, t: str) -> bool:
        if self.meter is None:
            return False
        now = self.meter.now()
        if TEST.fullmatch(t):
            self.speed_test(True)
        elif USED.fullmatch(t):
            day = date.today() - timedelta(days="yesterday" in t)
            got, sent = self.meter.days.get(day.isoformat(), [0, 0])
            self.ui.set(sheet=self.speed_data())
            n, unit = size(got + sent)
            self.reply(f"{n} {'megabytes' if unit == 'MB' else 'gigabytes'} {'yesterday' if 'yesterday' in t else 'so far today'}, counted while I was running.", follow_up=True)
        elif SHOW.fullmatch(t):
            self.ui.set(sheet=self.speed_data())
            self.reply(f"Right now {aloud(now['down'])} down and {aloud(now['up'])} up." if now["on"] else "There is no internet right now.", follow_up=True)
        else:
            return False
        return True
