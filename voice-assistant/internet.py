"""The internet is gone: he says so, shows the Wi-Fi networks that are here, and joins the one you name, now or as soon as it appears.

Part of Buddy (see extras.py). Needs no internet itself: hearing, understanding and speaking happen on the laptop. What the networks are and
what you say about them is in wifi.py. Names of networks stay out of the log."""

from __future__ import annotations

import os
import threading
import time

import wifi
from assistant import log

GONE, DEAD = 5, 15                                          # seconds without a connection / connected but no internet, before he says so
AGAIN = 120                                                 # and not more often than this
LONGEST = 180                                               # how long he waits for a network you named
HOW = "Say a name or number, \u201crefresh\u201d, or \u201cwait for\u201d and a name"
MOST = 6                                                    # on the card


def listing(networks: list[dict], without_here: bool) -> list[dict]:
    """As on the card: known ones first, the strongest first."""
    left = [x for x in networks if not (without_here and x["here"])]
    return sorted(left, key=lambda x: (not x["profile"], -x["signal"]))[:MOST]


def names(networks: list[dict]) -> str:
    got = [wifi.said(x["name"]) for x in networks]
    return got[0] if len(got) == 1 else ", ".join(got[:-1]) + " and " + got[-1] if got else ""


def question(kind: str, shown: list[dict], me: str = "", off: bool = False, here: str = "") -> str:
    hello = f"{me}, the" if me else "The"
    if off:
        return f"{hello} internet is disconnected, because Wi-Fi is switched off."
    say = [f"{hello} internet is disconnected." if kind == "gone" else f"{hello} internet stopped working" + (f". You're still on {wifi.said(here)}." if here else ".")]
    known, other = [x for x in shown if x["profile"]], [x for x in shown if not x["profile"]]
    if len(known) == 1:
        say.append(f"I can connect to {names(known)}. Shall I?" if not other else f"I can connect to {names(known)}. Shall I, or do you want another one?")
    elif known:
        say.append(f"These are here: {names(known[:4])}. Which one do you want?")
    elif other:
        say.append(f"I can see {names(other[:3])}, but they need a password. Pick one, or tell me to wait for another.")
    else:
        say.append("I can't see any Wi-Fi here. Tell me to refresh, or which one to wait for.")
    return " ".join(say)


class Internet:
    wifi, net_hint, net_job, net_talk = None, "", 0, (0.0, [])

    def start_net(self) -> None:
        self.net_talk: tuple = (0.0, [])                    # (when he asked, the networks on the card)
        self.net_hint = ""
        self.net_job = 0                                    # a newer wish ends the older waiting
        self.net_lock = threading.Lock()
        try:
            self.wifi = wifi.Wifi()
        except OSError:
            self.wifi = None

    def net_state(self) -> str | None:
        """None: fine or not known. "gone": not connected. "dead": connected, but no internet."""
        s = self.desk.state
        return None if s.get("net") is None else "gone" if s["net"] == -1 else "dead" if s.get("online") is False else None

    def net_watch(self) -> None:
        last, since, kind, told, told_at = time.time(), 0.0, None, False, 0.0
        quiet = last + 15                                   # just started, or just woken up: Windows joins by itself
        while True:
            time.sleep(1)
            try:
                now, state = time.time(), self.net_state()
                if now - last > 10:
                    quiet = now + 20
                last = now
                if state != kind:
                    if state is None and kind:              # back
                        self.net_over()
                    kind, since = state, now
                if state is None:
                    if now - since > 20:
                        told = False
                    continue
                if told or now < quiet or now - since < (GONE if state == "gone" else DEAD) or now - told_at < AGAIN or not self.cfg.get("tell_offline", True):
                    continue
                told, told_at = True, now
                log("The internet is gone: " + ("not connected" if state == "gone" else "connected, but nothing comes through"))
                self.net_offer(state)
            except Exception as e:
                log(f"Internet watch: {type(e).__name__}: {e}")
                time.sleep(5)

    def net_offer(self, kind: str) -> None:
        """Looks around and asks which one."""
        found = self.wifi.look() if self.wifi else []
        job = self.net_job
        if self.net_state() is None:                        # it came back by itself
            return
        shown, off = listing(found, True), bool(self.wifi) and self.wifi.off()
        here = next((x["name"] for x in found if x["here"]), "")
        text = question(kind, shown, self.mem.get("call_me") or "", off, here)
        if not self.net_free() or job != self.net_job or self.net_state() is None:
            return
        self.pending = self.expect = self.options = None    # your next "yes" is about this
        if off:
            self.announce(text, "sad", private=True)
            return
        self.net_card(shown)
        self.announce(text, "surprised", private=True, ask=True)

    def net_free(self, patience: float = 60) -> bool:
        """Waits until he isn't busy with you. False when that takes too long."""
        end = time.time() + patience
        while time.time() < end:
            if self.state in ("idle", "sleep") and self.cap is None and not self.voice.busy():
                return True
            time.sleep(0.3)
        return False

    def net_over(self) -> None:
        """Settled: short answers mean other things again."""
        self.net_job += 1
        self.net_talk = (0.0, [])
        self.net_hint = ""
        if (getattr(self.ui, "sheet", None) or {}).get("networks") is not None:
            self.ui.set(sheet=None)

    def net_card(self, shown: list[dict], note: str = HOW) -> None:
        self.net_talk = (time.time(), shown)
        self.net_hint = f"Wi-Fi networks: {', '.join(x['name'] for x in shown)}. Refresh. Wait for. Connect to. " if self.net_state() else ""      # offline only: the names stay here
        rows = [(wifi.said(x["name"]), bool(x["profile"]), x["signal"], (lambda x=x: self.net_join(x))) for x in shown]
        self.ui.set(sheet={"title": "No internet" if self.net_state() else "Wi-Fi", "note": note, "networks": rows, "refresh": self.net_refresh, "buttons": [], "stay": 90,
                           "rows": [(f"{n}. {r[0]}", None, None) for n, r in enumerate(rows, 1)]})

    def net_refresh(self) -> None:
        self.net_job += 1
        self.background("Looking for networks...", lambda: self._ask_again("I looked again."))

    def _ask_again(self, lead: str) -> None:
        shown = listing(self.wifi.look() if self.wifi else [], self.net_state() == "dead")
        self.net_card(shown)
        self.reply(f"{lead} {question('gone', shown).split('. ', 1)[-1]}", follow_up=True, private=True)

    # ------------------------------------------------------- what you answer
    def net_request(self, t: str) -> bool:
        if not self.wifi or self.on_phone():
            return False
        active = time.time() - self.net_talk[0] < wifi.ACTIVE and not (self.pending or self.expect or self.options)
        if not active and not wifi._NET.search(t) and not wifi._JOIN.search(t):
            return False
        shown = self.net_talk[1] if active else listing(self.wifi.look(fresh=False), False)
        want = wifi.asked(t, shown, self.wifi.known(), active)
        if not want:
            return False
        log(f"Networks: {want['do']}")
        if want["do"] == "no":
            self.net_over()
            self.reply("Okay, staying offline." if self.net_state() else "Okay.", then_sleep=True)
        elif want["do"] == "list":
            self.net_refresh()
        elif want["do"] == "join":
            self.net_join(want["net"])
        else:
            self.net_wait(want["name"], want["seconds"])
        return True

    def net_join(self, net: dict) -> None:
        self.net_job += 1
        name = wifi.said(net["name"])
        if not net["profile"]:
            os.startfile("ms-availablenetworks:")
            self.reply(f"{name} needs its password. Type it in the list I opened. I never handle passwords.", private=True)
            return

        def work() -> None:
            with self.net_lock:
                ok = self.wifi.join(net["profile"])
            if not ok:
                self._ask_again(f"I couldn't get into {name}. It may be too far away, or its password changed.")
                return
            for _ in range(24):                             # joined; does anything come through?
                if self.net_state() is None and self.desk.state.get("online"):
                    break
                time.sleep(0.5)
            if self.net_state() is None:
                self.net_over()
                self.reply(f"Connected to {name}. The internet is back.", private=True, follow_up=True)
            else:
                self._ask_again(f"I'm on {name}, but it has no internet.")
        self.background(f"Connecting to {name}...", work)

    def net_wait(self, name: str, seconds: int | None) -> None:
        """"Wait ten seconds and refresh", "when Pixel 9 appears, connect to it"."""
        self.net_job += 1
        job, online = self.net_job, self.net_state() is None
        before = {x["name"] for x in self.net_talk[1]}
        called = wifi.said(name)
        pause = min(seconds or 10, 600)
        self.net_card(self.net_talk[1], f"Waiting for {called}\u2026" if name else f"Looking again in {pause} seconds\u2026")
        self.net_talk = (time.time() + (LONGEST if name else pause), self.net_talk[1])       # your next short answer is still about this
        self.reply(f"Okay, I'm waiting for {called}. I'll connect as soon as it shows up." if name else f"Okay, I'll look again in {pause} seconds.", private=True, then_sleep=True)

        def work() -> None:
            end = time.time() + (max(LONGEST, pause + 60) if name else pause)
            while True:
                time.sleep(2 if name else max(0.1, end - time.time()))
                if job != self.net_job or not online and self.net_state() is None:            # you chose something else, or it came back
                    return
                found = self.wifi.look()
                net = wifi.match(name, found) if name else None
                if net and job == self.net_job:
                    if self.net_free() and job == self.net_job:
                        self.net_join(net)
                    return
                if not name:
                    break
                if time.time() > end:
                    break
            if not self.net_free() or job != self.net_job:
                return
            shown = listing(found, self.net_state() == "dead")
            new = [x for x in shown if x["name"] not in before]
            self.net_card(shown)
            self.announce(f"{called} didn't show up. Shall I use another one, or keep waiting?" if name else
                          f"New here: {names(new[:3])}. Which one do you want?" if new else "Nothing new yet. Which one do you want, or shall I wait again?", "surprised", private=True, ask=True)
        threading.Thread(target=work, daemon=True).start()
