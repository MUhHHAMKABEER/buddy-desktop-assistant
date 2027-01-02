"""Learning from your corrections, continuing where you left off, deadlines, your timetable, and looking after you at night.

Part of Buddy (see extras.py). What is understood, and from what, is in learn.py, leftoff.py and duedates.py; here he acts on it."""

from __future__ import annotations

import ctypes
import os
import re
import subprocess
import threading
import time
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path

import brief
import commands
import duedates
import leftoff
import learn
import places
import windows
from assistant import log
from proactive import idle_seconds

_OFF = re.compile(r"(?:(?:please|buddy) )*(?:(?:stop|don't|do not|quit) (?:telling me to|reminding me to|remind me to|tell me to|asking me to) (?:go to )?(?:sleep|bed|rest|take (?:a )?breaks?|stretch)|(?:stop|don't) (?:looking|look) after me|no more (?:sleep|break) (?:reminders?|advice))(?: anymore| any more)?")
_ON = re.compile(r"(?:(?:please|buddy|you can) )*(?:look after me(?: again)?|(?:remind|tell) me (?:again )?(?:to take (?:a )?breaks?|when it(?:'s| is) (?:too )?late|to (?:go to )?(?:sleep|bed) when it(?:'s| is) late)(?: again)?)")
_TAUGHT = re.compile(r"(?:show(?: me)?|open|what(?:'s| are)?|list) ?(?:my |the )?(?:corrections|what i(?:'ve| have)? (?:taught|corrected)(?: you)?)|what (?:have i|did i) (?:taught|teach|corrected?)(?: you)?")
_UNTEACH = re.compile(r"(?:forget|don't (?:remember|learn)|unlearn) (?:that|it|this|that one|what you (?:just )?learned|(?:that|the last) correction)")
_NO_TRACE = re.compile(r"(?:stop|don't) (?:remember(?:ing)?|sav(?:e|ing)|track(?:ing)?|not(?:e|ing)) (?:what i (?:have|had) open|my (?:windows|tabs|open (?:windows|apps|tabs)))")
_TRACE = re.compile(r"(?:remember|save|track) (?:what i have open|my (?:windows|tabs|open (?:windows|apps|tabs)))(?: again)?")


def started() -> float:
    """When Windows was started."""
    ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_ulonglong
    return time.time() - ctypes.windll.kernel32.GetTickCount64() / 1000


class More:
    left_off = learned = None
    before: tuple | None = None                             # (when, the last thing you asked, as he heard it)
    taught: tuple = (0.0, "")

    def start_more(self) -> None:
        for name, empty in (("learned", {}), ("deadlines", []), ("classes", [])):
            self.mine.setdefault(name, empty)
        self.learned = learn.Learned(self.mine["learned"])
        self.left_off = leftoff.LeftOff()

    # ------------------------------------------------------------ you put him right
    def put_right(self, text: str, request) -> str:
        """The request itself when you correct him, and what you taught him in place of words he always mishears."""
        if not self.learned:
            return text
        last, self.before = self.before, (time.time(), text)
        said = learn.correction(text)
        if said:
            rest = said[0]
            if not last or time.time() - last[0] > 90 or not request(rest):
                return text
            self.before = (time.time(), last[1])            # corrected once more: still about the words he got wrong
            if self.learned.corrected(last[1], rest, commands.parse(last[1], self.cfg).kind != "unknown"):
                self.taught = (time.time(), learn.key(last[1]))
                self.later("Got it. I'll know that next time.")
                log("Learned from a correction")
            self.keep_mine()
            return rest
        meant = self.learned.meant(text)
        if meant:
            log("Understood the way you taught him")
        return meant or text

    def _corrections(self) -> None:
        known = self.learned.s["known"]
        if not known:
            self.reply("Nothing yet. When I mishear you, say: no, I meant, and then what you said.")
            return

        def drop(k: str) -> None:
            known.pop(k, None)
            self.keep_mine()
            self._corrections()
        self.sheet("You taught me (click to forget)", [(f"\u201c{k}\u201d is \u201c{v}\u201d", lambda k=k: drop(k), None) for k, v in list(known.items())[::-1][:12]],
                   f"You corrected me {len(known)} time{'s' if len(known) != 1 else ''}. Click one and I forget it.", private=True)

    # ------------------------------------------------------------ everything you can ask for here
    def more_request(self, text: str, t: str) -> bool:
        if not self.learned:
            return False
        now = datetime.now()
        if _TAUGHT.fullmatch(t):
            self._corrections()
        elif _UNTEACH.fullmatch(t) and time.time() - self.taught[0] < 600:
            self.learned.s["known"].pop(self.taught[1], None)
            self.taught = (0.0, "")
            self.keep_mine()
            self.reply("Okay, forgotten.", follow_up=True)
        elif _OFF.fullmatch(t) or _ON.fullmatch(t):
            on = bool(_ON.fullmatch(t))
            self.remember(care=on)
            self.reply("Okay. I'll tell you when it's late, and when you need a break." if on else "Okay, I won't tell you to sleep or take breaks.", follow_up=True)
        elif _NO_TRACE.fullmatch(t):
            self.remember(note_open=False)
            self.left_off.sittings = []
            self.left_off.path.unlink(missing_ok=True)
            self.reply("Okay. I've forgotten what you had open, and I won't note it anymore.", follow_up=True)
        elif _TRACE.fullmatch(t):
            self.remember(note_open=True)
            self.reply("Okay, I'll remember what you have open.", follow_up=True)
        else:
            return self._left_request(t) or self._class_request(text, now) or self._due_request(text, now)
        log("Feature: more")
        return True

    # ------------------------------------------------------------ continue where you left off
    def _open_now(self) -> dict:
        return leftoff.items(windows.open_windows(), self.tabs.list())

    def watch_open(self) -> None:
        """Every two minutes the names of what is open, so it can be brought back."""
        time.sleep(40)
        while True:
            try:
                if self.mem.get("note_open", True) and idle_seconds() < 300:
                    self._note(self._open_now())
            except Exception as e:
                log(f"Noting what is open: {type(e).__name__}: {e}")
            time.sleep(leftoff.EVERY)

    def _note(self, now_open: dict) -> None:
        s = self.left_off.sittings
        self.left_off.note(now_open, time.time(), bool(s) and s[-1]["end"] < started())

    def _left_request(self, t: str) -> bool:
        want = leftoff.asked(t)
        if not want:
            return False
        now = datetime.now()
        day = now.date() - timedelta(days=want["day"]) if want["day"] is not None else None
        if want["words"] and not self.left_off.find({}, day, want["words"], started()):
            return False                                    # nothing of that name: perhaps a file or a folder is meant
        log("Feature: left off")

        def work() -> None:
            open_now = self._open_now()
            got = self.left_off.find(open_now, day, want["words"], started())
            if not got:
                self.reply("I don't know what you had open then. I started noting it on my last update, so ask me again next time." if len(self.left_off.sittings) < 2 else
                           "I don't know what you had open then.", mood="sad", follow_up=True)
                return
            things, at = got
            if not things:
                self.reply(f"Everything from {leftoff.when(at, now)} is still open.", follow_up=True)
                return
            done = self._bring_back(things)
            lost = len(things) - len(done)
            say = f"Back to {leftoff.when(at, now)}: {leftoff.spoken(done)}." if done else "I know what you had open, but I couldn't open it again."
            if done and lost:
                say += f" {lost} thing{'s' if lost != 1 else ''} I couldn't open again."
            self.reply(say, private=True)
        self.background("Opening what you had...", work)
        return True

    def _bring_back(self, things: list[dict]) -> list[dict]:
        pages = sorted((x for x in things if x["kind"] == "tab"), key=lambda x: -x["seen"])[:leftoff.MOST_TABS]
        done = []
        for x in sorted((x for x in things if x["kind"] != "tab"), key=lambda x: ("app", "folder", "file", "project").index(x["kind"])):
            try:
                if self._open_one(x):
                    done.append(x)
                    time.sleep(0.4)
            except OSError:
                continue
        found = leftoff.addresses([x["name"] for x in pages]) if pages else {}
        for x in pages[::-1]:
            if x["name"] in found and webbrowser.open(found[x["name"]]):
                done.append(x)
                time.sleep(0.3)
        return done

    def _open_one(self, x: dict) -> bool:
        exe = Path(x.get("exe") or "")
        here = exe.is_file() and "windowsapps" not in str(exe).lower()
        if x["kind"] in ("folder", "project"):
            path = places.folder(x["name"])
            if not path:
                return False
            if x["kind"] == "folder":
                os.startfile(path)
            elif here:
                subprocess.Popen([str(exe), str(path)])
            return x["kind"] == "folder" or here
        if x["kind"] == "file":
            link = leftoff.recent(x["name"])
            if link:
                os.startfile(link)
            return bool(link)
        if here:
            os.startfile(exe)
            return True
        action = commands.parse(f"open {x['name']}", self.cfg)
        return action.kind in ("app", "shortcut") and commands.run(action) is not False

    # ------------------------------------------------------------ timetable
    def _class_request(self, text: str, now: datetime) -> bool:
        got = duedates.timetable(text, now)
        if not got:
            return False
        log(f"Feature: timetable ({got['do']})")
        classes = self.mine["classes"]
        before = [dict(x) for x in classes]

        def back() -> str:
            classes[:] = before
            self.keep_mine()
            return "Your timetable is as it was."
        if got["do"] == "ask":
            def answer(said: str) -> None:
                again = f"{text.strip(' .!?')} at {re.sub(r'^(?:at|it is|it starts at|from) ', '', duedates.plain(said))}"
                if (duedates.timetable(again, datetime.now()) or {}).get("do") == "add":
                    self._class_request(again, datetime.now())
                else:
                    self.reply("I didn't get the time. Say it like: I have a class on Monday at nine.", follow_up=True)
            self.expect = (answer, time.time() + 40, False)
            self.reply("At what time?", mood="listen", follow_up=True)
        elif got["do"] == "add":
            self.undos.append(back)
            for at in got["at"]:
                for x in list(classes):                     # said again with the same time: the newer one counts
                    if x["at"] == at and "days" in x and "days" in got:
                        x["days"] = [d for d in x["days"] if d not in got["days"]]
                        if not x["days"]:
                            classes.remove(x)
                classes.append({"what": got["what"], "at": at, **({"days": got["days"]} if "days" in got else {"date": got["date"]})})
            self.keep_mine()
            day = duedates.said_days(got["days"]) if "days" in got else duedates.said_day(datetime.fromisoformat(got["date"]).date(), now.date())
            times = " and ".join(duedates.clock(datetime.strptime(a, "%H:%M")) for a in got["at"])
            self.reply(f"Noted: {got['what']}, {day} at {times}. I'll tell you 15 minutes before.", follow_up=True)
        elif got["do"] == "remove":
            self.undos.append(back)
            if got["date"]:                                 # "no class tomorrow": that day is free, the week stays
                hit = duedates.on(classes, got["date"])
                self.mine["free_days"] = sorted(set(self.mine.get("free_days", [])) | {got["date"].isoformat()})[-20:]
            else:
                hit = [x for x in classes if not got["days"] or set(x.get("days", ())) & set(got["days"])]
                for x in hit:
                    x["days"] = [d for d in x.get("days", ()) if got["days"] and d not in got["days"]]
                classes[:] = [x for x in classes if x.get("days") or x.get("date") and got["days"]]
            self.keep_mine()
            self.reply("Okay, no classes " + (duedates.said_day(got["date"], now.date()) if got["date"] else "on " + duedates.said_days(got["days"]) if got["days"] else "at all") + "."
                       if hit or got["date"] else "There were none.", follow_up=True)
        else:
            self._timetable(got["day"], now)
        return True

    def _classes_on(self, day) -> list:
        return [] if day.isoformat() in self.mine.get("free_days", []) else duedates.on(self.mine["classes"], day)

    def _timetable(self, day, now: datetime) -> None:
        if not self.mine["classes"]:
            self.reply("I don't know your timetable yet. Say: I have a class on Monday at nine.", follow_up=True)
            return
        if day:
            got = self._classes_on(day)
            when = duedates.said_day(day, now.date())
            self.reply(f"{when[0].upper() + when[1:]}: " + ", ".join(f"{what} at {duedates.clock(at)}" for at, what in got) + "." if got else f"You have no classes {when}.", follow_up=True)
            return
        rows = []
        for n in range(7):
            day = now.date() + timedelta(days=n)
            got = self._classes_on(day)
            if got:
                rows.append((f"{day:%A}: " + ", ".join(f"{duedates.clock(at)} {what}" for at, what in got), None, None))
        self.sheet("Your next 7 days", rows, f"You have classes on {len(rows)} day{'s' if len(rows) != 1 else ''} in the next week." if rows else "No classes in the next 7 days.")

    # ------------------------------------------------------------ deadlines
    def _due_request(self, text: str, now: datetime) -> bool:
        have = self.mine["deadlines"]
        gone = duedates.finished(text, have)
        got = None if gone else duedates.deadline(text, now)
        if not gone and not got:
            return False
        log(f"Feature: deadlines ({'done' if gone else got['do']})")
        before = [dict(x) for x in have]

        def back() -> str:
            have[:] = before
            self.keep_mine()
            return "Your deadlines are as they were."
        if gone:
            self.undos.append(back)
            have.remove(gone)
            self.keep_mine()
            removed = re.match(r"\W*(?:remove|delete|cancel|forget|clear|drop)\b", text, re.I)
            self.reply(f"Okay, {gone['what']} is off your list." if removed else f"Well done. {gone['what'][0].upper() + gone['what'][1:]} is off your list.", mood="happy", follow_up=True)
        elif got["do"] == "ask":
            def answer(said: str) -> None:
                again = duedates.deadline(f"my {got['what']} is due {said}", datetime.now())
                if again and again["do"] == "add":
                    self._due_request(f"my {got['what']} is due {said}", datetime.now())
                else:
                    self.reply("I didn't get the day. Say it like: on Friday at five.", follow_up=True)
            self.expect = (answer, time.time() + 40, False)
            self.reply("When is it due?", mood="listen", follow_up=True)
        elif got["do"] == "add":
            self.undos.append(back)
            have[:] = sorted([x for x in have if not duedates.same(x["what"], got["what"]) or got["what"] == "something"] + [duedates.new(got["what"], got["due"], got["timed"], now)], key=lambda x: x["due"])
            self.keep_mine()
            day = duedates.said_day(got["due"].date(), now.date()) + (f" at {duedates.clock(got['due'])}" if got["timed"] and got["due"].minute != 59 else "")
            first = "" if self.mem.get("due_told") else " I'll remind you three days before, the evening before, and on the day."
            self.remember(due_told=True)
            self.reply(f"Noted: {got['what']}, {day}.{first}", follow_up=True)
        else:
            self._deadlines(got, now)
        return True

    def _deadlines(self, got: dict, now: datetime) -> None:
        have = [x for x in self.mine["deadlines"] if (not got["what"] or duedates.same(x["what"], got["what"])) and (not got["day"] or datetime.fromisoformat(x["due"]).date() <= got["day"])]
        if not have:
            about = f"about {got['what']}" if got["what"] else f"due {duedates.said_day(got['day'], now.date())}" if got["day"] else "due"
            self.reply(f"I know of nothing {about}. Say: my lab is due on Friday.", follow_up=True)
            return

        def done(x: dict) -> None:
            self._due_request(f"I finished {x['what']}", datetime.now())
        rows, say = [], []
        for x in have[:8]:
            due = datetime.fromisoformat(x["due"])
            when = duedates.left(due, now)
            rows.append((f"{x['what'][0].upper() + x['what'][1:]}: {due:%A}, {due.day} {due:%B}, {when}" if when.startswith("in ") and "day" in when else f"{x['what'][0].upper() + x['what'][1:]}: {when}", lambda x=x: done(x), False))
            say.append(f"{x['what']} {when}")
        self.sheet("Deadlines (click when done)", rows, f"{len(have)} deadline{'s' if len(have) != 1 else ''}: {', '.join(say[:4])}." if len(have) > 1 else f"{say[0][0].upper() + say[0][1:]}.", private=True)

    # ------------------------------------------------------------ what he says by himself
    def speak_up(self, now: datetime) -> list[tuple[str, str, bool]]:
        """Called once a minute while you are here: deadlines that come near, a class in 15 minutes, and that it is late."""
        if not self.learned:
            return []
        out = []
        say, changed = duedates.remind(self.mine["deadlines"], now)
        out += [(x, "surprised", True) for x in say]
        if changed:
            self.keep_mine()
        today = self._classes_on(now.date())
        told = self.mem.get("class_told")
        for at, what in today:
            mark, wait = at.isoformat(), (at - now).total_seconds() / 60
            if 0 < wait <= 15 and told != mark:
                self.remember(class_told=mark)
                out.append((f"Your {what} starts in {max(1, round(wait))} minutes.", "surprised", False))
        if self.mem.get("care", True) and 0 <= now.hour < 5 and idle_seconds() < 300:
            timed = [(datetime.fromisoformat(x["due"]), x["what"]) for x in self.mine["deadlines"] if x.get("timed") and not x["due"].endswith("23:59:00")]
            diary = [(a, title) for a, title, all_day in brief.calendar_today() or [] if not all_day]
            nights = self.mem.get("night_told") or []
            line = duedates.night(now, today + timed + diary, nights)
            if line:
                self.remember(night_told=(nights + [now.timestamp()])[-4:])
                out.append((line, "love", True))
        return out

    def day_ahead(self, now: datetime) -> str:
        """For the morning briefing."""
        if not self.learned:
            return ""
        today = [x for x in self._classes_on(now.date()) if x[0] > now]
        near = [x for x in self.mine["deadlines"] if timedelta(0) < datetime.fromisoformat(x["due"]) - now < timedelta(days=4)]
        parts = ["Classes: " + ", ".join(f"{what} at {duedates.clock(at)}" for at, what in today[:4]) + "."] if today else []
        parts += ["Coming up: " + ", ".join(f"{x['what']} {duedates.left(datetime.fromisoformat(x['due']), now)}" for x in near[:3]) + "."] if near else []
        return " ".join(parts + [x for x in (self.life_ahead(now),) if x])
