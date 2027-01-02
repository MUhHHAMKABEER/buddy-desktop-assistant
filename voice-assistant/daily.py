"""Everyday life: who you are, prayer times, the wake-up alarm, what you spent, packing, and the weekly list of what he couldn't do.

Part of Buddy (see extras.py). What is understood is in aboutme.py, prayer.py, alarm.py, money.py, trip.py and missed.py; here he acts on it."""

from __future__ import annotations

import ctypes
import re
import threading
import time
import winsound
from datetime import date, datetime, timedelta
from pathlib import Path

import aboutme
import alarm
import brief
import commands
import contacts
import duedates
import missed
import money
import planner
import prayer
import trip
import watch
from assistant import log
from proactive import busy_screen, idle_seconds

HERE = Path(__file__).resolve().parent
_CITY = re.compile(r"(?:(?:buddy|so|now|actually) )*(?:i(?:'m| am)(?: now| currently)? (?:in|living in|from)|i (?:live|stay|moved) (?:in|to)|(?:set )?my (?:city|location)(?: is| to)?|(?:set|change) (?:the |my )?(?:city|location) to) (?P<a>[a-z ]+?)(?: now| city)?")
_UP = re.compile(r"(?:(?:ok|okay|yes|buddy|alright|please) )*(?:i(?:'m| am) (?:up|awake|already up)|stop(?: it| ringing| the alarm| that)?|awake|i woke up|enough|shut up|quiet|be quiet|good morning|yes|okay|ok|turn (?:it|the alarm) off|off|thanks|thank you)(?: (?:now|buddy|please))*")
RING, AGAIN, ROUNDS = 15 * 60, 5 * 60, 3


class Daily:
    missed = ringing = None
    asked_now: tuple | None = None                          # (when, what you asked), until he has answered it
    snooze = (0.0, 0)                                       # (when he rings again, which round)
    sky: tuple = ("", None)                                 # (which day and city, the weather)

    def start_daily(self) -> None:
        for name, empty in (("money", []), ("alarms", []), ("me", {}), ("trip", None), ("limit", None)):
            self.mine.setdefault(name, empty)
        self.missed = missed.Missed()
        self.contacts = contacts.Contacts()

    # ------------------------------------------------------------ everything you can ask for here
    def daily_request(self, text: str, t: str) -> bool:
        if self.missed is None:
            return False
        now = datetime.now()
        for name, part in (("about you", self._me_request), ("prayer", self._prayer_request), ("alarm", self._alarm_request), ("money", self._money_request),
                           ("trip", self._trip_request), ("missed", self._missed_request)):
            if part(text, t, now):
                log(f"Feature: {name}")
                return True
        return False

    def quiet_moment(self) -> bool:
        """You are there, and he isn't in the middle of something."""
        return not (self.teaching or self.mem.get("quiet") or self.hushed or self.state not in ("idle", "sleep") or self.cap is not None or self.voice.busy() or self.ringing
                    or idle_seconds() > 600 or self.focus and self.focus["kind"] == "focus" or self.pending or self.expect)

    # ------------------------------------------------------------ who you are
    def _me_request(self, text: str, t: str, now: datetime) -> bool:
        me = self.mine["me"]
        if (m := _CITY.fullmatch(t)) and (found := prayer.city(m["a"])):
            me["city"] = found.title()
            self.keep_mine()
            self.reply(f"Okay, you're in {me['city']}. Prayer times and the weather are for there now.", follow_up=True)
            return True
        if aboutme.ALL.fullmatch(t) and me:
            def drop(x: str) -> None:
                self.fact_remove(x)
                self._me_request(text, t, now)
            rows = [(x, None, None) for x in aboutme.lines(me)] + [(f"{x} (click to forget)", lambda x=x: drop(x), None) for x in self.mine["facts"]]
            self.sheet("What I know about you", rows, f"You're {me.get('name', 'you')}, and I know {len(rows)} things about you.", private=True)
            return True
        say = aboutme.answer(t, me, now)
        if say:
            self.reply(say, follow_up=True, private=True)
        return bool(say)

    def about_user(self, question: str) -> str:
        return aboutme.for_ai(self.mine["me"], question, date.today())

    def prayer_data(self, here=None, today: dict | None = None, now: datetime | None = None) -> dict:
        now, here = now or datetime.now(), here or self._where()
        if not here:
            return {"title": "Prayer times", "buttons": [], "rows": [("Tell me your city first. Say: I'm in Multan.", None, None)]}
        today = today or prayer.times(now.date(), here[1])
        name, at = prayer.next_one(now, here[1])
        return {"title": "Prayer times", "buttons": [], "stay": 40, "rows": [(f"{prayer.called(k, v)}: {duedates.clock(v)}", None, None) for k, v in today.items()],
                "prayers": {"next": (prayer.called(name, at), at), "left": duedates.clock(at) if at < now else f"in {self._span(at - now)}", "city": here[0],
                            "times": [(prayer.called(k, v), v) for k, v in today.items()],
                            "extra": [(k, v, prayer.EXTRA[k]) for k, v in prayer.extra(today["Fajr"].date(), here[1]).items()]}}

    def _where(self) -> tuple[str, tuple[float, float]] | None:
        name = (self.mine["me"].get("city") or "").lower()
        return (name.title(), prayer.CITIES[name]) if name in prayer.CITIES else None

    # ------------------------------------------------------------ prayer times
    def _prayer_request(self, text: str, t: str, now: datetime) -> bool:
        got = prayer.asked(t)
        if not got:
            return False
        if got[0] != "show":
            self.remember(prayer=got[0] == "on")
            self.reply("Okay, I'll tell you when it's time to pray." if got[0] == "on" else "Okay, no more prayer reminders. Ask me for the times whenever you like.", follow_up=True)
            return True
        here = self._where()
        if not here:
            self.reply("Which city are you in? Say: I'm in Multan.", follow_up=True)
            return True
        tomorrow = "tomorrow" in t.split()
        today = prayer.times(now.date() + timedelta(days=tomorrow), here[1])
        name, at = prayer.next_one(now, here[1])
        if got[1]:
            name, at = got[1], {**today, **prayer.extra(today["Fajr"].date(), here[1])}[got[1]]
            if at < now and not re.search(r"\b(?:was|did|today)\b", t):
                after = now.date() + timedelta(days=1)
                at = {**prayer.times(after, here[1]), **prayer.extra(after, here[1])}[name]
        self.ui.set(sheet=self.prayer_data(here, today, now))
        label = prayer.called(name, at)
        if at < now:
            self.reply(f"{label} was at {duedates.clock(at)}.", follow_up=True)
        else:
            day = " tomorrow" if at.date() > now.date() else ""
            self.reply(f"{label} is at {duedates.clock(at)}{day}, in {self._span(at - now)}.", follow_up=True)
        return True

    @staticmethod
    def _span(d: timedelta) -> str:
        m = max(1, round(d.total_seconds() / 60))
        h, m = divmod(m, 60)
        return " and ".join(f"{n} {w}{'s' if n != 1 else ''}" for n, w in ((h, "hour"), (m, "minute")) if n)

    def _prayer_tick(self, now: datetime) -> None:
        here = self._where()
        if not here or not self.mem.get("prayer", True):
            return
        for name, at in prayer.times(now.date(), here[1]).items():
            wait = (at - now).total_seconds()
            mark = f"{at:%Y-%m-%d} {name}"
            label = prayer.called(name, at)
            if 300 < wait <= 600 and self.mem.get("prayer_soon") != mark and self.quiet_moment():
                self.remember(prayer_soon=mark)
                self.announce(f"{label} is in {round(wait / 60)} minutes.", "awake", silent=True, stay=8)
            elif -300 < wait <= 0 and self.mem.get("prayer_told") != mark and self.quiet_moment():
                self.remember(prayer_told=mark)
                self._hold_videos()
                self.announce(f"It's time for {label}.", "awake", silent=busy_screen())

        for name, at in prayer.extra(now.date(), here[1]).items():     # the optional ones: only shown, once, and nothing is paused
            since, mark = (now - at).total_seconds() - (900 if name == "Awwabin" else 0), f"{now:%Y-%m-%d} {name}"
            if 0 <= since < 300 and self.mem.get("prayer_extra") != mark and self.quiet_moment():
                self.remember(prayer_extra=mark)
                self.announce(f"{name} can be prayed now, {'until Isha' if name == 'Awwabin' else 'before Chasht' if name == 'Ishraq' else 'until before noon'}.", "awake", silent=True, stay=8)

    def _hold_videos(self) -> None:
        """What plays is paused for three minutes, and goes on by itself if you left it alone."""
        song = self.desk.song()
        if not song or not song[2]:
            return
        self.desk.pause()
        log("Paused what was playing for the call to prayer")

        def go_on() -> None:
            again = self.desk.song()
            if again and again[0] == song[0] and not again[2]:
                self.desk.ask("play")
        threading.Timer(180, go_on).start()

    # ------------------------------------------------------------ the alarm
    def _alarm_request(self, text: str, t: str, now: datetime) -> bool:
        got = alarm.asked(text, now)
        if not got:
            return False
        have = self.mine["alarms"]
        before = [dict(x) for x in have]

        def back() -> str:
            have[:] = before
            self.keep_mine()
            return "Your alarms are as they were."
        if got["do"] == "ask":
            def answer(said: str) -> None:
                if not self._alarm_request(f"wake me at {re.sub(r'^(?:at|for) ', '', duedates.plain(said))}", "", datetime.now()):
                    self.reply("I didn't get the time. Say: wake me at five.", follow_up=True)
            self.expect = (answer, time.time() + 40, False)
            self.reply("At what time?", mood="listen", follow_up=True)
        elif got["do"] == "off":
            had = bool(have or self.snooze[0])
            self.undos.append(back)
            have.clear()
            self.snooze = (0.0, 0)
            self.keep_mine()
            self.reply("Okay, no alarm." if had else "You have no alarm set.", follow_up=True)
        elif got["do"] == "show":
            self.reply("Your alarm is set for " + " and ".join(alarm.spoken(a, now) for a in have) + "." if have else "You have no alarm set. Say: wake me at five.", follow_up=True)
        else:
            new = {k: v for k, v in got.items() if k != "do"}
            self.undos.append(back)
            have[:] = [a for a in have if a["at"] != new["at"] and not ("days" in a and "days" in new and set(a["days"]) & set(new["days"]))] + [new]
            self.keep_mine()
            self.reply(f"Alarm set for {alarm.spoken(new, now)}. Keep the charger in and the lid open, so I'm awake to ring.", follow_up=True)
        return True

    def _alarm_tick(self, last: datetime, now: datetime) -> None:
        if self.ringing:
            return
        if self.snooze[0] and time.time() >= self.snooze[0]:
            self._start_ringing(now, self.snooze[1])
            return
        at = alarm.rang(self.mine["alarms"], last, now)
        if at and self.mem.get("alarm_rang") != at.isoformat():
            self.remember(alarm_rang=at.isoformat())
            if now - at < timedelta(minutes=30):
                self._start_ringing(at, 1)
            else:
                self._drop_once(at)
                self.later(f"I missed your {duedates.clock(at)} alarm: the laptop was asleep.", "sad")
        soon = alarm.next_ring(self.mine["alarms"], now)
        if soon and soon - now < timedelta(hours=12):
            power = self.ui.battery_state()
            if power and power[1]:
                ctypes.windll.kernel32.SetThreadExecutionState(0x1)            # plugged in: Windows stays awake until then
            elif power and (now.hour >= 20 or now.hour < 4) and self.mem.get("alarm_warned") != soon.isoformat() and self.quiet_moment():
                self.remember(alarm_warned=soon.isoformat())
                self.announce(f"Your alarm is at {duedates.clock(soon)}. Plug in the charger and leave the lid open, or I'll be asleep too.", "surprised")

    def _drop_once(self, at: datetime) -> None:
        self.mine["alarms"][:] = [a for a in self.mine["alarms"] if not a.get("date") or datetime.fromisoformat(f"{a['date']}T{a['at']}") > at]
        self.keep_mine()

    def _start_ringing(self, at: datetime, turn: int) -> None:
        log(f"Alarm rings (round {turn})")
        self.snooze = (0.0, 0)
        self._drop_once(at)
        self.ringing = {"at": at, "round": turn, "volume": self.desk.state.get("volume"), "muted": self.desk.state.get("muted")}
        threading.Thread(target=self._ring, args=(self.ringing,), daemon=True).start()

    def _alarm_card(self, job: dict) -> None:
        self.ui.set(mood="awake", bubble=None, sheet={"title": "Wake up", "rows": [(f"It's {duedates.clock(datetime.now())}", None, None)], "stay": 7200,
                                                      "buttons": [("5 more minutes", lambda: self.alarm_answer(True)), ("I'm awake", lambda: self.alarm_answer(False))]})
        job["card"] = self.ui.sheet

    def _ring(self, job: dict) -> None:
        bell, began, shown = alarm.sound(HERE / "sounds" / "alarm.wav"), time.time(), False
        if job["muted"]:
            self.desk.ask("unmute")
        if (job["volume"] or 0) < 70:
            self.desk.ask("vol 70")
        while self.ringing is job:
            if time.time() - began > RING:
                self._hush()
                log("Alarm: nobody answered")
                if job["round"] < ROUNDS:
                    self.snooze = (time.time() + AGAIN, job["round"] + 1)
                else:
                    self.later(f"I rang three times from {duedates.clock(job['at'])}, but you slept on.", "sad")
                return
            if self.state in ("idle", "sleep") and self.cap is None and not self.voice.busy():
                if shown and self.ui.sheet is None:           # you closed the card: that is an answer
                    self.alarm_answer(False)
                    return
                if not shown or self.ui.sheet is not job.get("card"):
                    self._alarm_card(job)
                    shown = True
                winsound.PlaySound(str(bell), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            else:
                shown = False                                 # he is listening to you: the card comes back afterwards
            for _ in range(28):                               # the bell, then quiet long enough to hear you
                time.sleep(0.2)
                if self.ringing is not job or self.state not in ("idle", "sleep"):
                    break

    def _hush(self) -> dict | None:
        job, self.ringing = self.ringing, None
        if job:
            winsound.PlaySound(None, 0)
            if (self.ui.sheet or {}).get("title") == "Wake up":
                self.ui.set(sheet=None)
            if job["volume"] is not None and job["volume"] < 70:
                self.desk.ask(f"vol {job['volume']}")
            if job["muted"]:
                self.desk.ask("mute")
        return job

    def alarm_answer(self, more_sleep: bool) -> None:
        job = self._hush()
        if not job:
            return
        if more_sleep:
            self.snooze = (time.time() + AGAIN, 1)
            self.reply("Okay, five more minutes.", then_sleep=True)
            return
        self.remember(briefed=datetime.now().strftime("%Y-%m-%d"))
        name = self.mem.get("call_me")

        def work() -> None:
            words = brief.compose(self.ui.battery_state(), self.mem.get("timers", []), more=self.day_ahead(datetime.now()))
            self.reply(words.replace("Good morning.", f"Good morning, {name}.", 1) if name else words, private=True)
        self.background("Good morning", work)

    def ring_request(self, t: str) -> bool:
        """Anything you say stops the bell. True when that was all you meant."""
        if not self.ringing or not t:
            return False
        if alarm.SNOOZE.fullmatch(t):
            self.alarm_answer(True)
            return True
        if _UP.fullmatch(t) or not self.is_request(t):
            self.alarm_answer(False)
            return True
        self._hush()
        return False

    # ------------------------------------------------------------ money
    def _money_request(self, text: str, t: str, now: datetime) -> bool:
        got = money.asked(t)
        if got is None:
            new = money.spent(text)
            if not new:
                return False
            day = now.date() - timedelta(days=1 if re.search(r"\byesterday\b", text, re.I) else 0)
            self._money_add(new, day)
            return True
        items, today = self.mine["money"], now.date()
        if got["do"] == "ask":
            self._money_ask("What did you spend, and on what?", today)
        elif got["do"] in ("ask_on", "ask_off"):
            self.remember(ask_money=got["do"] == "ask_on")
            self.reply("Okay, I'll ask you every evening what you spent." if got["do"] == "ask_on" else "Okay, I won't ask. You can still tell me what you spent.", follow_up=True)
        elif got["do"] == "drop":
            real = [x for x in items if x["amount"]]
            if not real:
                self.reply("There is nothing to remove.", follow_up=True)
                return True
            last = real[-1]
            items.remove(last)
            self.undos.append(lambda: (items.append(last), self.keep_mine(), "It's back.")[2])
            self.keep_mine()
            self._money_card()
            self.reply(f"Removed: {money.spoken([last])}.", follow_up=True, private=True)
        elif got["do"] == "limit":
            self.mine["limit"] = {"n": got["n"], "per": got["per"]} if got["n"] else None
            self.keep_mine()
            self.reply(f"Okay. I'll tell you when you come close to {got['n']:,} a {got['per']}." if got["n"] else "Okay, no limit.", follow_up=True, private=True)
        else:
            when = got["when"] or ("this month" if got["on"] or not re.match(r"(?:how much|what)\b", t) else "today")
            some = money.within(items, *money.span(when, today))
            if got["on"]:
                some = money.about(some, got["on"])
            self._money_card()
            n, on = money.total(some), f" on {got['on']}" if got["on"] else ""
            when = "" if when == "in total" else f" {when}"
            self.reply(f"You spent {money.rupees(n)}{on}{when}." if n else f"You noted nothing{on}{when}.", follow_up=True, private=True)
        return True

    def _money_add(self, new: list[dict], day: date) -> None:
        items, mark = self.mine["money"], time.time()
        for x in new:
            items.append({"day": day.isoformat(), "amount": x["amount"], "what": x["what"], "kind": money.kind(x["what"]), "at": mark})
        self.keep_mine()

        def back() -> str:
            items[:] = [x for x in items if x.get("at") != mark]
            self.keep_mine()
            return "Taken off again."
        self.undos.append(back)
        added, today = money.total(new), date.today()
        sum_ = money.total(money.within(items, day, day))
        self._money_card()
        self.reply(f"Noted: {money.spoken(new)}." + (f" That's {sum_:,} {'today' if day == today else 'yesterday'}." if sum_ != added else "") + money.over(items, self.mine["limit"], today, added), follow_up=True, private=True)

    def _money_card(self) -> None:
        self.ui.set(sheet=self.money_data())

    def money_data(self) -> dict:
        got = money.picture(self.mine["money"], date.today(), self.mine["limit"])
        rows = [(f"Today: {got['today'] or 0:,} rupees", None, None), (f"This week: {sum(got['week']):,} rupees", None, None), (f"This month: {sum(got['month']):,} rupees", None, None)]
        rows += [(f"{k}: {v:,}", None, None) for k, v in got["kinds"]]
        return {"title": "Money", "rows": rows, "buttons": [], "money": got, "do": {"add": self._money_add_click}, "stay": 40}

    def _money_add_click(self) -> None:
        self._money_ask("What did you spend, and on what?", date.today())

    def _money_ask(self, question: str, day: date, by_himself: bool = False) -> None:
        self.pending = self.options = None
        self.expect = (lambda said: self._money_answer(said, day, by_himself), time.time() + 60, False)
        if by_himself:
            self.announce(question, "listen", private=True, ask=True)
        else:
            self.reply(question, mood="listen", follow_up=True, private=True)

    def _money_answer(self, said: str, day: date, last: bool = False) -> None:
        t, new = commands.normalize(said), money.spent(said, answering=True)
        if new:
            self._money_add(new, day)
        elif money.NOTHING.fullmatch(t):
            if not money.within(self.mine["money"], day, day):
                self.mine["money"].append({"day": day.isoformat(), "amount": 0, "what": "nothing", "kind": "Nothing", "at": time.time()})
                self.keep_mine()
                self.reply("Nothing spent. Noted.", then_sleep=True)
            else:
                self.reply("Okay.", then_sleep=True)
        elif re.search(r"\b(?:later|not now|busy|skip|leave it|cancel|never ?mind|stop)\b", t):
            self.reply("Okay, tell me later.", then_sleep=True)
        elif self.is_request(t):                             # you wanted something else
            self.task(said)
        else:
            self._money_ask("I didn't get the amount. Say it like: 500 on food, 200 on petrol.", day)

    def _money_tick(self, now: datetime) -> None:
        """Once in the evening, and once more an hour later when there was no answer."""
        at = datetime.strptime(str(self.cfg.get("money_time", "21:30")), "%H:%M").time()
        day = now.date() - timedelta(days=1) if now.hour < 2 else now.date()
        if not self.mem.get("ask_money", True) or now < datetime.combine(day, at):
            return
        asked = self.mem.get("money_asked") or ["", 0, 0.0]
        if asked[0] != day.isoformat():
            asked = [day.isoformat(), 0, 0.0]
        noted = money.within(self.mine["money"], day, day)
        answered = any(x.get("at", 0) > asked[2] for x in noted) if asked[1] else False
        if asked[1] >= 2 or answered or asked[1] and time.time() - asked[2] < 3600 or not self.quiet_moment() or self.desk.mic_taken() or busy_screen():
            return
        self.remember(money_asked=[day.isoformat(), asked[1] + 1, time.time()])
        sum_ = money.total(noted)
        self._money_ask(f"You noted {sum_:,} rupees today. Anything else?" if sum_ else "How much money did you spend today, and on what?", day, by_himself=True)

    # ------------------------------------------------------------ packing and leaving
    def _trip_request(self, text: str, t: str, now: datetime) -> bool:
        got = trip.asked(text, t, now.date())
        if not got:
            return False
        have = self.mine["trip"]
        if got["do"] == "leave":
            extra = [x["text"] for x in have["items"] if not x["done"]] if have and trip.when(have["date"]) == now.date() else []
            self.sheet("Before you go", [(x, None, None) for x in trip.OUT + extra], "Wallet, phone, keys, ID card." + (f" And {len(extra)} thing{'s are' if len(extra) != 1 else ' is'} not packed yet." if extra else ""))
        elif got["do"] == "new":
            def work() -> None:
                city = prayer.city(got["to"])
                sky = trip.weather(prayer.CITIES[city], got["date"] or date.today()) if city else None
                self.mine["trip"] = {"to": got["to"], "date": got["date"].isoformat() if got["date"] else None, "items": [{"text": x, "done": False} for x in trip.pack(sky)], "sky": trip.said(sky)}
                self.keep_mine()
                day = f" {duedates.said_day(got['date'], now.date())}" if got["date"] else ""
                self._trip_card(f"{got['to']}{day}." + (f" {trip.said(sky)}.".capitalize() if sky else "") + " Here's what to pack. Click what's in the bag.")
            self.background("Making your packing list...", work)
        elif not have and got["do"] in ("show", "add", "done", "off"):
            if got["do"] in ("done", "off"):
                return False                                  # "I'm back", "I packed ..." without a trip: not about this
            self.reply("You have no trip planned. Say: I'm going to Lahore tomorrow.", follow_up=True)
        elif got["do"] == "off":
            self.mine["trip"] = None
            self.undos.append(lambda: (self.mine.update(trip=have), self.keep_mine(), "Your trip is back.")[2])
            self.keep_mine()
            self.reply("Okay, the trip is off your list.", follow_up=True)
        elif got["do"] == "add":
            have["items"].append({"text": got["what"][0].upper() + got["what"][1:], "done": False})
            self.keep_mine()
            self._trip_card(f"Added {got['what']}.")
        elif got["do"] == "done":
            words = set(re.findall(r"[a-z]+", got["what"])) - {"and", "my", "the"}
            hit = [x for x in have["items"] if words & set(re.findall(r"[a-z]+", x["text"].lower()))] if got["what"] not in ("everything", "all", "it all") else have["items"]
            if not hit:
                return False
            for x in hit:
                x["done"] = True
            self.keep_mine()
            self._trip_card(self._unpacked())
        else:
            self._trip_card(self._unpacked())
        return True

    def _unpacked(self) -> str:
        left = [x["text"].lower() for x in self.mine["trip"]["items"] if not x["done"]]
        return "Everything is packed." if not left else f"Still to pack: {', '.join(left[:4])}" + (f" and {len(left) - 4} more." if len(left) > 4 else ".")

    def _trip_card(self, say: str) -> None:
        have = self.mine["trip"]

        def tick(x: dict) -> None:
            x["done"] = not x["done"]
            self.keep_mine()
            show()

        def show() -> None:
            self.ui.set(sheet={"title": f"Packing for {have['to']}", "buttons": [], "stay": 60, "most": 12, "rows": [(x["text"], lambda x=x: tick(x), x["done"]) for x in have["items"]]})
        show()
        self.reply(say, follow_up=True)

    def _trip_tick(self, now: datetime) -> None:
        have = self.mine["trip"]
        day = trip.when(have["date"]) if have else None
        if not day:
            return
        if day < now.date() - timedelta(days=1):
            self.mine["trip"] = None
            self.keep_mine()
        elif day == now.date() + timedelta(days=1) and now.hour >= 19 and self.mem.get("trip_told") != have["date"] and self.quiet_moment():
            self.remember(trip_told=have["date"])
            self.announce(f"You leave for {have['to']} tomorrow. {self._unpacked()} And charge your phone and laptop tonight.", "surprised")

    # ------------------------------------------------------------ the morning
    def life_ahead(self, now: datetime) -> str:
        """For the briefing: the weather, your exams, a trip."""
        if self.missed is None:
            return ""
        parts, here = [], self._where()
        if here:
            mark = f"{now.date()} {here[0]}"
            if self.sky[0] != mark:
                got = trip.weather(here[1], now.date())
                self.sky = (mark if got else "", got)
            if self.sky[1]:
                parts.append(f"{here[0]}: {trip.said(self.sky[1])}." + (" Take an umbrella." if self.sky[1]["rain"] >= 50 else ""))
        parts.append(aboutme.exam_line(self.mine["me"], now.date()))
        have = self.mine["trip"]
        if have and trip.when(have["date"]) == now.date():
            parts.append(f"You leave for {have['to']} today. {self._unpacked()}")
        return " ".join(x for x in parts if x)

    def _birthday_tick(self, now: datetime) -> None:
        if aboutme.birthday(self.mine["me"], now.date()) == 0 and now.hour >= 5 and self.mem.get("birthday_told") != now.year and self.quiet_moment():
            self.remember(birthday_told=now.year)
            self.announce(f"Happy birthday{', ' + self.mem['call_me'] if self.mem.get('call_me') else ''}! I hope it's a good year.", "love")

    # ------------------------------------------------------------ what he couldn't do
    def note_missed(self, reply: str, mood: str, private: bool) -> None:
        """Called with every answer."""
        asked = self.asked_now
        if self.missed is None or not asked or self.on_phone() and private:
            return
        if not reply.rstrip().endswith("?"):
            self.asked_now = None
        if time.time() - asked[0] < 150:
            got = self.missed.answered(asked[1], reply, mood, private)
            if got:
                log("Noted for the weekly list" if got == "missed" else "Works now: off the weekly list")

    def _missed_request(self, text: str, t: str, now: datetime) -> bool:
        if missed.SEND.fullmatch(t):
            if not self.missed.open():
                self.reply("There is nothing on the list.", follow_up=True)
            else:
                self.missed.write(now)
                self.send_missed()
            return True
        if not missed.ASKED.fullmatch(t):
            return False
        have = sorted(self.missed.open(), key=lambda x: -x["at"])
        if not have:
            self.reply("Nothing since the last list.", follow_up=True)
            return True
        self.ui.set(sheet={"title": "What I couldn't do", "rows": [(f"\u201c{x['said']}\u201d" + (f", {x['times']} times" if x["times"] > 1 else ""), None, None) for x in have[:12]],
                           "buttons": [("Send to Claude", lambda: (self.missed.write(datetime.now()), self.send_missed()))], "stay": 60})
        self.reply(f"{len(have)} thing{'s' if len(have) != 1 else ''}. I send the list to Claude once a week.", follow_up=True, private=True)
        return True

    def report_session(self) -> str | None:
        """The name of the chat that builds him. Its title may change, its file doesn't."""
        path = Path(self.mine.get("report_to") or "-")
        try:
            return watch.state_of(path)[0]
        except OSError:
            return None

    def send_missed(self) -> None:
        name = self.report_session()
        if not name:
            self.reply("I don't know which Claude chat to send it to. The list is in missed.md.", mood="sad")
            return
        self.make_agent()
        self.state, self.said, turn = "agent", None, self.turn
        self.ui.set(mood="think", sheet=None, bubble=f"Writing to {name}... (Esc to stop)")
        words = missed.message(len(self.missed.open()))

        def work() -> None:
            self.local.turn = turn
            problem = self.agent.write_to_session(name, words)
            if turn != self.turn or self.agent.stop.is_set():
                return
            if not problem and self.agent.send_to_session(name):
                self.remember(missed_sent=time.time())
                self.reply("Sent.")
            else:
                self.reply(problem or "That chat isn't in front any more, so I didn't send it.", mood="sad")
        threading.Thread(target=work, daemon=True).start()

    def _missed_tick(self, now: datetime) -> None:
        if not self.missed.due(self.mem.get("missed_sent") or 0, now.timestamp()) or not 9 <= now.hour < 23 or self.mem.get("missed_asked") == now.date().isoformat() or not self.quiet_moment():
            return
        self.remember(missed_asked=now.date().isoformat())

        def work() -> None:
            changed = max(p.stat().st_mtime for p in HERE.glob("*.py"))
            fine = self.missed.check(changed, lambda said: planner.plan(said, self.cfg, [], self.know.facts(said)))
            n = self.missed.write(datetime.now())
            log(f"Weekly list: {n} left, {fine} work by now")
            if not n:
                self.remember(missed_sent=time.time())
                return
            end = time.time() + 3600
            while not self.quiet_moment() or self.desk.mic_taken() or busy_screen():
                if time.time() > end:
                    return
                time.sleep(5)
            self.pending, self.expect, self.options = (self.send_missed, time.time() + 10), None, None
            self.announce(f"There {'are' if n != 1 else 'is'} {n} thing{'s' if n != 1 else ''} I couldn't do this week. Shall I send the list to the {self.report_session() or 'Claude'} chat?", "surprised", ask=True)
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ the clock
    def daily_watch(self) -> None:
        last, slow = datetime.now() - timedelta(seconds=100), 0.0
        alarm.sound(HERE / "sounds" / "alarm.wav")           # made once, so it is there when it must ring
        while True:
            time.sleep(1)
            now = datetime.now()
            for part in (lambda: self._alarm_tick(last, now),) + (tuple((lambda f=f: f(now)) for f in (self._prayer_tick, self._birthday_tick, self._trip_tick, self._money_tick, self._missed_tick, self._visits_tick))
                                                                  if time.time() - slow > 20 else ()):
                try:
                    part()
                except Exception as e:                        # one bad check must not stop the others, least of all the alarm
                    log(f"Daily check: {type(e).__name__}: {e}")
            if time.time() - slow > 20:
                slow = time.time()
            last = now
