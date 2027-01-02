"""Requests from your iPhone: done on the laptop, answered on the phone. The laptop shows them but stays silent."""

from __future__ import annotations

import ctypes
import threading
import time
import webbrowser

import remote
from assistant import log


def locked() -> bool:
    """True while Windows shows its lock screen: nothing can be clicked or typed then."""
    user = ctypes.WinDLL("user32")
    user.OpenInputDesktop.restype = ctypes.c_void_p
    user.OpenInputDesktop.argtypes = [ctypes.c_uint, ctypes.c_bool, ctypes.c_uint]
    user.CloseDesktop.argtypes = [ctypes.c_void_p]
    desk = user.OpenInputDesktop(0, False, 0x0100)
    if desk:
        user.CloseDesktop(desk)
    return not desk


class Phone:
    """Part of Buddy. Every request has a turn; `phone_turn` is the one that came from the phone."""

    phone_turn, remote = -1, None

    def start_phone(self) -> None:
        if not self.cfg.get("phone", True):
            return
        try:
            self.remote = remote.Remote(remote.load_code(), self.from_phone, self.stop_from_phone, self.phone_state, self.phone_speech,
                                        int(self.cfg.get("phone_port", 8765)), log)
            self.remote.start()
        except OSError as e:
            self.remote = None
            log(f"Phone link could not start: {e}")

    def on_phone(self) -> bool:
        return self.remote is not None and getattr(self.local, "turn", self.turn) == self.phone_turn

    def from_phone(self, what) -> None:                        # words, or the sound of your voice; called by the web server
        self.jobs.put(("phone", None, what))

    def phone_request(self, what) -> None:                     # worker thread
        if self.say_timer:
            self.say_timer.cancel()
        self.voice.stop()
        self.stop_task()
        self.turn += 1
        self.phone_turn = self.local.turn = self.turn
        self.cap, self.following, self.follow_up, self.keep, self.hushed = None, False, False, False, False
        self.last_audio, self.confidence, self.said = None, 0.0, None
        self.state = "think"
        self.ui.set(mood="think", bubble="From your phone...", talking=False)
        self.remote.stir()
        if not isinstance(what, str):
            self.cap_words = "phone"                           # a spoken "bye" is meant, not noise
            what = self.transcribe(what, "command")
            if not what.strip():
                self.reply("I didn't catch that.", mood="sad")
                return
        self.remote.note(what, me=True)
        log("From the phone")
        self.task(what)

    def phone_reply(self, text: str, private: bool) -> None:
        self.remote.note(text, speak=True, private=private)

    def phone_rows(self, sheet: dict | None) -> None:
        """A list shown on the laptop is shown on the phone too."""
        rows = [str(r[0]) for r in (sheet or {}).get("rows", []) if r and r[0]]
        if rows and self.on_phone():
            self.remote.note(str(sheet.get("title") or ""), rows=rows[:60], private=True)

    def phone_done(self) -> None:
        """He is free again: what he says next is not for the phone."""
        self.phone_turn = -1
        if self.remote:
            self.remote.stir()

    def stop_from_phone(self) -> None:
        log("Stopped from the phone")
        self.stop_task()
        self.pending, self.expect, self.asked = None, None, []
        self.dismiss()

    def phone_state(self) -> dict:
        busy = self.state in ("think", "agent", "hotkey", "boot")
        return {"busy": busy, "asking": bool(not busy and self.pending and time.time() - self.pending[1] < 55), "locked": locked()}

    def phone_speech(self, text: str):
        try:
            return self.voice.make(text)
        except Exception as e:
            log(f"Voice for the phone failed: {type(e).__name__}: {e}")
            return None

    # ------------------------------------------------------------- connecting
    def phone_asked(self, t: str) -> bool:
        if remote.FORGET.search(t):
            if self.remote:
                self.remote.new_code(remote.load_code(new=True))
            self.reply("Done. No phone can reach me now. Say connect my phone to add one again.")
            return True
        if not remote.CONNECT.search(t):
            return False
        if self.on_phone():
            self.reply("This phone is already connected.")
        elif self.remote is None:
            self.reply("The phone link isn't running. Restart me and try again.", mood="sad")
        else:
            self.ui.set(mood="think", bubble="Getting the phone link ready...")
            self.state, turn = "think", self.turn

            def work() -> None:
                self.local.turn = turn
                self.connect_phone()
            threading.Thread(target=work, daemon=True).start()
        return True

    def connect_phone(self) -> None:
        how, info = remote.link(self.remote.port)
        log(f"Phone link: {how}")
        if how == "ok":
            self.ui.set(phone=(info, self.remote.code))
            self.reply("Point your iPhone's camera at the picture on the screen.", follow_up=False, then_sleep=True)
        elif how == "missing":
            self.reply("Your phone reaches me through Tailscale, and that isn't installed on this laptop yet.", mood="sad")
        elif how == "signin":
            if info:
                webbrowser.open(info)
            self.reply("Sign in to Tailscale first. " + ("I opened its page. " if info else "Open it from the Start menu. ") + "Use the same account on your iPhone. Then ask me again.")
        elif how == "off":
            self.reply("Tailscale is switched off on this laptop. Switch it on, then ask me again.", mood="sad")
        elif how == "allow":
            webbrowser.open(info)
            self.reply("Tailscale wants you to allow this once. I opened its page. Allow it there, then ask me again.")
        else:
            log(f"Tailscale said: {info}")
            self.reply("I couldn't set up the phone link. Is Tailscale running on this laptop?", mood="sad")


