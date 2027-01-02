"""Who used the laptop: one camera photo each time it is unlocked or signed in to, and once a day how often that was.

The photos stay in a folder of your own on this laptop (not in OneDrive), are never sent anywhere, and are deleted after 7 days.
"Stop taking photos when I unlock" switches it off; "delete the unlock photos" removes them at once.
"Remember my face" teaches him who you are (faces.py); "that was Ali" names the person on a photo.
"""

from __future__ import annotations

import ctypes
import json
import os
import re
import threading
import time
from ctypes import wintypes as wt
from datetime import date, datetime, timedelta
from pathlib import Path

import faces

FOLDER = Path.home() / ".buddy" / "visits"
DAYS = 7
LOOK = 8.0                                                  # seconds he looks for a face
NAME = re.compile(r"\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d\.jpg")

_PC = r"(?:(?:my|the|this) )?(?:laptop|computer|pc|system|machine)"
_DAY = r"(?: (?P<day>today|yesterday|this week|so far|last time|last))?"
_PICS = r"(?:the |my |all |all the |those |these )*(?:unlock|log ?in|sign ?in|visitors?|unlocking)(?:'s|s)? (?:photos?|pictures?|pics?|images?)"
_USED = r"(?:used|unlocked|opened|accessed|touched|logged into|logged in to|signed into|signed in to|been using|been on|was on|was using)"
SHOW = re.compile(rf"(?:who|which (?:person|people|one)|whoever)(?: has| have| had| all| else)* {_USED} {_PC}{_DAY}|who(?: has| all| else)* (?:logged|signed) (?:in|on){_DAY.replace('day>', 'day2>')}|"
                  rf"how (?:many times|often) (?:was|is|has|did|have) (?:(?:{_PC}|i|someone|anyone|somebody|people)(?: been)? )?(?:used?|unlock(?:ed)?|open(?:ed)?|log(?:ged)? in(?:to)?)(?: {_PC})?{_DAY.replace('day>', 'day3>')}|"
                  rf"(?:show|open|see|give)(?: me)? {_PICS}(?: (?:from|of))?{_DAY.replace('day>', 'day4>')}")
_WHEN = r"(?: (?:when|whenever|every time|each time|after|at|on|if) .*(?:unlock|log ?in|sign ?in|open|password).*)"
OFF = re.compile(rf"(?:stop|don't|dont|do not|no more|never) (?:tak(?:e|ing) |mak(?:e|ing) )?(?:(?:a |any |my |the )*(?:camera )?(?:photos?|pictures?|pics?)(?: of (?:me|people|anyone|the person))?{_WHEN}|{_PICS})|(?:turn|switch) off {_PICS}")
ON = re.compile(rf"(?:(?:start|keep|begin) )?(?:tak(?:e|ing) )(?:a |my |the )*(?:camera )?(?:photos?|pictures?|pics?)(?: of (?:me|people|anyone|the person))?{_WHEN}|(?:turn|switch) on {_PICS}")
DROP = re.compile(rf"(?:delete|remove|erase|clear|throw away) {_PICS}")


class _One(ctypes.Structure):
    _fields_ = [("id", wt.ULONG), ("state", ctypes.c_int), ("flags", wt.LONG), ("station", wt.WCHAR * 33), ("user", wt.WCHAR * 21), ("domain", wt.WCHAR * 18),
                ("logon", ctypes.c_longlong), ("connect", ctypes.c_longlong), ("gone", ctypes.c_longlong), ("input", ctypes.c_longlong), ("now", ctypes.c_longlong)]


class _Info(ctypes.Structure):
    _fields_ = [("level", wt.DWORD), ("one", _One)]


def session() -> tuple[bool, float] | None:
    """(locked, when this person signed in). Windows' own word for it: an administrator question doesn't count as locked."""
    w, p, n = ctypes.WinDLL("wtsapi32"), ctypes.c_void_p(), wt.DWORD()
    w.WTSQuerySessionInformationW.argtypes = [ctypes.c_void_p, wt.DWORD, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
    w.WTSFreeMemory.argtypes = [ctypes.c_void_p]
    if not w.WTSQuerySessionInformationW(None, 0xFFFFFFFF, 25, ctypes.byref(p), ctypes.byref(n)):
        return None
    try:
        x = _Info.from_address(p.value).one
        return (x.flags == 0, x.logon / 1e7 - 11644473600) if x.flags in (0, 1) else None
    finally:
        w.WTSFreeMemory(p)


def photograph(name: str, log=print, seconds: float = LOOK, make=None, finder=None) -> tuple:
    """(picture, face box, trouble). The clearest face of the first seconds; without one, the last picture that isn't black."""
    import eye
    end, camera, best, last, n = time.time() + seconds, None, None, None, 0
    try:
        while camera is None:
            try:
                camera = (make or eye.Camera)(name)
            except OSError as e:
                if time.time() > end:
                    log(f"Unlocked: {e}")
                    return None, None, "camera busy"
                time.sleep(0.7)
        finder = finder or eye.Finder()
        found_at = 0.0
        end = max(end, time.time() + 3)
        while time.time() < end and not (found_at and time.time() - found_at > 0.8):
            seen = camera.read(True, colour=True)
            n += 1
            if seen is None or n < 6 or n % 3:                  # the first ones are dark; then every third is enough
                continue
            if int(seen[::16, ::16].max()) < 45:
                continue
            last = seen
            face = finder.find(seen.mean(axis=2).astype("uint8"))
            if face and face["sure"] > 0.7:
                found_at = found_at or time.time()
                if best is None or face["sure"] * face["w"] > best[0]:
                    best = face["sure"] * face["w"], seen, [round(float(face[k])) for k in ("x", "y", "w", "h")]
    except OSError as e:
        log(f"Unlocked: {e}")
    finally:
        if camera:
            camera.close()
    if best:
        return best[1], best[2], ""
    return last, None, "" if last is not None else "camera covered"


class Visits:
    """What happened, and the photos. Everything lives in one folder."""

    def __init__(self, folder: Path = FOLDER, log=print) -> None:
        self.folder, self.log, self.lock = folder, log, threading.Lock()
        self.book = folder / "visits.json"
        try:
            got = json.loads(self.book.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            got = {}
        self.list: list[dict] = got.get("list", [])
        self.logon: float = got.get("logon", 0.0)
        self.day = date.today()                                 # the one on the card
        self.faces = faces.Faces(folder / "faces.json", log)

    def save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        new = self.book.with_suffix(".new")
        new.write_text(json.dumps({"list": self.list, "logon": self.logon}), encoding="utf-8")
        os.replace(new, self.book)

    def add(self, kind: str, at: float) -> dict:
        """Counted at once; the photo follows."""
        one = {"at": at, "kind": kind, "photo": "", "face": None, "trouble": "", "who": ""}
        with self.lock:
            self.list.append(one)
            self.save()
        return one

    def picture(self, one: dict, seen, face, trouble: str) -> None:
        with self.lock:
            if one not in self.list:                            # deleted meanwhile
                return
            one.update(face=face, trouble=trouble)
            if seen is not None:
                from PIL import Image
                self.folder.mkdir(parents=True, exist_ok=True)
                name = f"{datetime.fromtimestamp(one['at']):%Y-%m-%d_%H-%M-%S}.jpg"
                Image.fromarray(seen, "RGB").save(self.folder / name, quality=88)
                one["photo"] = name
            self.save()

    def name_all(self, only: dict | None = None) -> None:
        """Whose face is on the photos: "me", a name, "?" for somebody he doesn't know, "" when nobody is known to him or no face is seen."""
        import numpy as np
        from PIL import Image
        for one in [only] if only else list(self.list):
            who = ""
            if self.faces.people and one["photo"] and one["face"] and (p := self.path(one)):
                with Image.open(p) as im:
                    v = self.faces.look(np.asarray(im.convert("RGB")))
                who = (self.faces.who(v)[0] or "?") if v is not None else ""
            one["who"] = who
        self.faces.rest()
        with self.lock:
            self.save()

    def tidy(self, now: float | None = None, everything: bool = False) -> int:
        """Photos and notes older than 7 days go. Only his own files, by their names."""
        line, gone = (now or time.time()) - DAYS * 86400, 0
        with self.lock:
            keep = [] if everything else [x for x in self.list if x["at"] > line]
            names = {x["photo"] for x in keep}
            for f in self.folder.glob("*.jpg") if self.folder.exists() else ():
                if NAME.fullmatch(f.name) and f.name not in names:
                    try:
                        f.unlink()
                        gone += 1
                    except OSError as e:                        # open somewhere: next time
                        self.log(f"Unlock photos: {type(e).__name__}")
            if len(keep) != len(self.list):
                self.list = keep
                self.save()
        return gone

    def of(self, day: date) -> list[dict]:
        return sorted((x for x in list(self.list) if datetime.fromtimestamp(x["at"]).date() == day), key=lambda x: x["at"])

    def path(self, one: dict) -> str:
        p = self.folder / one["photo"] if one["photo"] else None
        return str(p) if p and p.exists() else ""


def clock(at: float) -> str:
    return f"{datetime.fromtimestamp(at):%I:%M %p}".lstrip("0")


def people(got: list[dict]) -> str:
    """"7 times it was you, twice somebody I don't know." """
    count: dict = {}
    for x in got:
        if who := x.get("who"):
            count[who] = count.get(who, 0) + 1
    if not count:
        return ""
    call = lambda w: "you" if w == "me" else "somebody I don't know" if w == "?" else w
    if len(count) == 1 and sum(count.values()) == len(got):
        who = call(next(iter(count)))
        return f"It was {who}." if len(got) == 1 else f"It was {who} every time." if who != "somebody I don't know" else "Each time it was somebody I don't know."
    times = lambda n: "once" if n == 1 else "twice" if n == 2 else f"{n} times"
    order = sorted(count, key=lambda w: (w != "me", w == "?", -count[w]))
    say = ", ".join(f"{times(count[w])} {'it was ' if not i else ''}{call(w)}" for i, w in enumerate(order))
    rest = len(got) - sum(count.values())
    return say[0].upper() + say[1:] + (f", and {times(rest)} I couldn't tell" if rest else "") + "."


def said(got: list[dict], day: date, today: date) -> str:
    """"Yesterday your laptop was unlocked 9 times, from 8:10 AM to 11:40 PM." """
    name = "Today" if day == today else "Yesterday" if day == today - timedelta(days=1) else f"On {day:%A}"
    if not got:
        return f"{name} I haven't seen your laptop being unlocked." if day == today else f"{name} your laptop wasn't unlocked while I was running."
    n, seen = len(got), sum(bool(x["face"]) for x in got)
    say = f"{name} your laptop was unlocked {'once' if n == 1 else 'twice' if n == 2 else f'{n} times'}"
    say += f", at {clock(got[0]['at'])}." if n == 1 else f", from {clock(got[0]['at'])} to {clock(got[-1]['at'])}."
    if all(x["trouble"] == "camera covered" for x in got):
        return say + " The camera's cover was closed, so there are no photos."
    if who := people(got):
        return f"{say} {who}"
    if seen == n:
        return say + (" I have a photo of the person." if n == 1 else " I have a photo of the person each time.")
    return say + f" I saw a face {'once' if seen == 1 else f'{seen} times' if seen else 'in none of them'}."


class Visitors:
    """Part of Buddy (see extras.py)."""
    visits: Visits | None = None
    visits_at = 0.0

    def start_visits(self) -> None:
        from assistant import log
        if not self.cfg.get("unlock_photos", True):
            return
        self.visits = Visits(log=log)
        if not os.environ.get("BUDDY_TEST"):
            threading.Thread(target=self._watch_door, daemon=True).start()

    def _watch_door(self) -> None:
        was, tidied = None, 0.0
        while True:
            try:
                now = session()
                if now:
                    self.door(was, now)
                    was = now
                if time.time() - tidied > 3600:
                    tidied = time.time()
                    if gone := self.visits.tidy():
                        self.visits.log(f"Unlock photos: {gone} older than {DAYS} days deleted")
            except Exception as e:
                self.visits.log(f"Unlock photos: {type(e).__name__}: {e}")
            time.sleep(1)

    def door(self, was: tuple | None, now: tuple) -> str | None:
        """Compares two looks at Windows. A new sign-in counts once, also when he was started a little later."""
        v, (locked, logon) = self.visits, now
        kind = None
        if abs(logon - v.logon) > 5:
            fresh, v.logon = bool(v.logon) or time.time() - logon < 600, logon
            v.save()
            kind = "sign in" if fresh else None
        if was and was[0] and not locked:
            kind = kind or "unlock"
        if kind and not locked and self.mem.get("unlock_photos", True):
            one = v.add(kind, time.time())
            threading.Thread(target=self._photo, args=(one,), daemon=True).start()
            return kind
        return None

    def _photo(self, one: dict) -> None:
        try:
            seen, face, trouble = photograph(self.cfg.get("camera", ""), self.visits.log)
            self.visits.picture(one, seen, face, trouble)
            if face and self.visits.faces.people:
                self.visits.name_all(one)
            self.visits.log(f"Unlocked ({one['kind']}): " + (trouble or ("photo with a face" if face else "photo, no face seen")))
        except Exception as e:
            self.visits.log(f"Unlocked, but no photo: {type(e).__name__}: {e}")

    # ------------------------------------------------------------ showing and telling
    def visits_data(self) -> dict:
        v, today = self.visits, date.today()
        if v is None:
            return {"title": "Unlocks are off", "rows": [], "buttons": []}
        if not today - timedelta(days=DAYS) < v.day <= today:
            v.day = today

        def choose(day: date) -> None:
            v.day = day
            self.ui.set(sheet=self.visits_data())
        days = [today - timedelta(days=i) for i in range(DAYS - 1, -1, -1)]
        call = {"me": "You", "?": "Unknown", "": ""}
        got = [dict(x, file=v.path(x), name=call.get(x.get("who", ""), x.get("who", ""))) for x in v.of(v.day)]
        self.visits_at = time.time()                            # "that was Ali" is about this card
        return {"title": "Unlocks", "rows": [], "buttons": [], "stay": 60,
                "visits": {"day": v.day, "today": today, "days": [(d, len(v.of(d)), lambda d=d: choose(d)) for d in days], "list": got[::-1], "off": not self.mem.get("unlock_photos", True),
                           "all": lambda: os.startfile(v.folder)}}

    def visits_request(self, t: str) -> bool:
        if self.visits is None:
            return False
        if re.fullmatch(r"(?:turn|switch) (?:off (?:the |your |my )?camera|(?:the |your |my )?camera off)", t):
            self.remember(unlock_photos=False, follow_face=False)
            self.reply("Okay, my camera is off: I don't follow your face, and I take no photos when you unlock.", follow_up=True)
        elif OFF.fullmatch(t):
            self.remember(unlock_photos=False)
            self.reply("Okay, no more photos when the laptop is unlocked. I don't count it either.", follow_up=True)
        elif ON.fullmatch(t):
            self.remember(unlock_photos=True)
            self.reply("Okay, I'll take a photo each time the laptop is unlocked, and keep it for 7 days.", follow_up=True)
        elif DROP.fullmatch(t):
            def go() -> None:
                n = self.visits.tidy(everything=True)
                self.reply(f"Done. {n} photo{'s' * (n != 1)} deleted.", follow_up=True)
            self.ask_first("Delete all unlock photos for good?", go)
        elif faces.LEARN.fullmatch(t):
            self.background("Look at me for a moment...", lambda: self._learn_face("me"))
        elif m := faces.FORGET.fullmatch(t):
            n = self.visits.faces.forget(None if m["all"] else "me" if m["my"] else m["who"])
            self.visits.name_all()
            self.reply("Okay, forgotten." if n else "I don't have that face.", follow_up=True)
        elif (m := faces.THAT.fullmatch(t)) and (time.time() - self.visits_at < 180 or "unlocked" in t or "used" in t or "person" in t or "face" in t):
            return self._name_photo("me" if m["me"] else m["who"].title())
        elif m := SHOW.fullmatch(t):
            word, today = next((x for x in m.groupdict().values() if x), ""), date.today()
            self.visits.day = today - timedelta(days=word == "yesterday")
            self.ui.set(sheet=self.visits_data())
            self.reply(said(self.visits.of(self.visits.day), self.visits.day, today), follow_up=True)
        else:
            return False
        return True

    def _learn_face(self, name: str, seconds: float = 7.0, make=None) -> None:
        """Some looks at whoever sits there. Nothing but 128 numbers for each look is kept."""
        import eye
        import numpy as np
        f, marks, end, camera, at = self.visits.faces, [], time.time() + seconds, None, 0.0
        try:
            while camera is None:
                try:
                    camera = (make or eye.Camera)(self.cfg.get("camera", ""))
                except OSError:
                    if time.time() > end:
                        return self.reply("I can't reach the camera right now. Try again in a moment.", mood="sad", follow_up=True)
                    time.sleep(0.5)
            end = time.time() + seconds
            while time.time() < end and len(marks) < 10:
                seen = camera.read(True, colour=True)
                if seen is None or time.time() - at < 0.3 or int(seen[::16, ::16].max()) < 45:
                    continue
                at = time.time()
                if (v := f.look(seen)) is not None:
                    marks.append(v)
        finally:
            if camera:
                camera.close()
        if marks:                                                # someone walking past doesn't count
            m = np.mean(marks, axis=0)
            marks = [v for v in marks if float(v @ m / np.linalg.norm(m)) > 0.6]
        if len(marks) < 4:
            f.rest()
            return self.reply("I couldn't see your face well. Sit in front of the camera with some light, and say it again.", mood="sad", follow_up=True)
        f.learn(name, marks)
        self.visits.log(f"Faces: one learned, {len(marks)} looks")
        self.visits.name_all()
        self.reply("Got it. From now on I can tell if it was you who unlocked the laptop.", mood="happy", follow_up=True)

    def _name_photo(self, name: str) -> bool:
        """The newest photo of that day with somebody he doesn't know. He asks first: a wrong name would stay."""
        v = self.visits
        got = [x for x in v.of(v.day)[::-1] if x["photo"] and x["face"] and v.path(x)]
        one = next((x for x in got if x.get("who") in ("?", "", None)), got[0] if len(got) == 1 else None)
        if one is None:
            return False                                         # then it wasn't about a photo
        self.ask_first(f"Is the person at {clock(one['at'])} {'you' if name == 'me' else name}?", lambda: self._named(one, name))
        return True

    def _named(self, one: dict, name: str) -> None:
        import numpy as np
        from PIL import Image
        v = self.visits
        with Image.open(v.path(one)) as im:
            mark = v.faces.look(np.asarray(im.convert("RGB")))
        if mark is None:
            return self.reply("The face on that photo isn't clear enough.", mood="sad", follow_up=True)
        v.faces.learn(name, [mark])
        v.name_all()
        self.ui.set(sheet=self.visits_data())
        self.reply(f"Okay, the person at {clock(one['at'])} is {'you' if name == 'me' else name}.", follow_up=True)

    def _visits_tick(self, now: datetime) -> None:
        """Once a day, at the first quiet moment: the day before."""
        if self.visits is None or now.hour < 5 or not self.mem.get("unlock_photos", True) or self.mem.get("visits_told") == now.date().isoformat():
            return
        day = now.date() - timedelta(days=1)
        got = self.visits.of(day)
        if got and (not self.quiet_moment() or self.desk.mic_taken() or self._busy_screen()):
            return                                              # photos don't pop up in a call or over a film
        self.remember(visits_told=now.date().isoformat())
        if got:
            self.visits.day = day
            self.ui.set(sheet=self.visits_data())
            self.announce(said(got, day, now.date()), "surprised")

    @staticmethod
    def _busy_screen() -> bool:
        from notch import busy_screen
        return busy_screen()
