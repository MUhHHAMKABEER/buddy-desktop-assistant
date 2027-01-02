"""He listens only to you: you read six sentences once, and after that other people, and videos, are ignored.

Part of Buddy (see extras.py); whose voice it is, is worked out in voiceprint.py. Clicking him or holding a key always works, whoever it is.
Kept in voice.json on this laptop: 256 numbers for each sentence, no recording. This is for comfort, it is not a lock."""

from __future__ import annotations

import difflib
import json
import re
import threading
import time

import numpy as np

import voiceprint
from assistant import log

READ = [("Read this aloud", "Buddy, open my downloads folder and show me the newest file."),
        ("Read this aloud", "I would like to know how the weather will be tomorrow afternoon."),
        ("Read this aloud", "Please remind me to call my brother when I get home this evening."),
        ("Now a bit faster", "Play some music, turn the volume down, and close all the other tabs."),
        ("Now quietly, like at night", "What is on my list for today, and when is the next thing due?"),
        ("Now lean back, from further away", "Set a timer for twenty minutes, and tell me when it is finished.")]
ENOUGH = 1.6                                                # seconds of speech in each
LIMIT = (0.34, 0.44)                                        # how alike a voice must be, set for each person from how steady their own sentences are
SHARE = 0.62
NAMED = 0.05                                                # he was called by name: most likely you
SHORT = 0.9                                                 # seconds: too little to tell
SURE = 0.55                                                 # so clearly you that it teaches him more about your voice

_LEARN = re.compile(r"(?:(?:please|buddy|can you|i want you to) )*(?:(?:learn|remember|recogni[sz]e|know|train(?: on)?|set ?up|save) my voice(?: again)?|(?:i want to )?teach you my voice|voice (?:training|set ?up))")
_ONLY = re.compile(r"(?:(?:please|buddy|can you|i want you to|you should|from now on|now) )*(?:only (?:listen|answer|respond|talk|react|reply) to (?:me|my voice)|(?:listen|answer|respond|talk|react|reply) (?:only )?to (?:me|my voice) only|(?:listen|answer|respond|react) only to (?:me|my voice)|"
                   r"(?:don't|do not|stop) (?:listen(?:ing)?|answer(?:ing)?|respond(?:ing)?|react(?:ing)?)(?: to)? (?:to )?(?:other people|others|anyone else|anybody else|everyone else|other voices|strangers|videos?|the video))(?: again)?")
_ALL = re.compile(r"(?:(?:please|buddy|can you|you can|from now on|now) )*(?:(?:listen|answer|respond|talk|react) to (?:everyone|everybody|anyone|anybody|all people|other people|others|my friends?)(?: (?:too|again|as well|now))?|stop (?:listening only to me|only listening to me)|don't (?:only listen to me|listen only to me))")
_FORGET = re.compile(r"(?:please )?(?:forget|delete|remove) my voice(?: print)?")
_KNOW = re.compile(r"do you (?:know|recogni[sz]e|remember) (?:my voice|who(?:'s| is) (?:talking|speaking))|(?:is|was) (?:this|that) my voice|who(?:'s| is| am i) (?:talking|speaking)(?: to you)?|whose voice (?:is|was) (?:this|that)|are you (?:only )?listening (?:only )?to (?:me|my voice)(?: only)?")


class Known:
    """Your voice, as numbers."""

    def __init__(self, path=voiceprint.FILE) -> None:
        self.path, self.read, self.more = path, [], []
        try:
            got = json.loads(path.read_text(encoding="utf-8"))
            self.read, self.more = [np.array(x, dtype=np.float32) for x in got["read"]], [np.array(x, dtype=np.float32) for x in got.get("more", [])]
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def save(self) -> None:
        new = self.path.with_suffix(".new")
        new.write_text(json.dumps({"read": [[round(float(v), 5) for v in x] for x in self.read], "more": [[round(float(v), 5) for v in x] for x in self.more]}), encoding="utf-8")
        new.replace(self.path)

    def like(self, e: np.ndarray) -> float:
        """How alike, -1 to 1: to the sentences you read, or to those and what he heard of you since."""
        def to(of: list) -> float:
            m = np.mean(of, axis=0)
            return float(m @ e / (np.linalg.norm(m) + 1e-9))
        return max(to(self.read), to(self.read + self.more)) if self.more else to(self.read)

    def limit(self) -> float:
        """Each sentence you read against the others: that is how alike you are to yourself."""
        if len(self.read) < 3:
            return LIMIT[0]
        own = []
        for i, e in enumerate(self.read):
            m = np.mean(self.read[:i] + self.read[i + 1:], axis=0)
            own.append(float(m @ e / (np.linalg.norm(m) + 1e-9)))
        return float(np.clip(SHARE * np.median(own), *LIMIT))

    def add(self, e: np.ndarray) -> None:
        self.more = (self.more + [e])[-20:]


class YourVoice:
    known = print_ = None
    enrolling: list | None = None                           # what was read so far, while you read
    heard_audio = None                                      # the sound of the request being worked on; replaced by the next one
    by_hand = by_name = False
    last_like: float | None = None

    def start_voice(self) -> None:
        self.print_, self.known = voiceprint.Print(), Known()
        if self.known.read and self.mem.get("only_me", True):
            threading.Thread(target=lambda: self.print_.of(np.random.default_rng(0).normal(0, 0.1, 16000)), daemon=True).start()        # loaded before you need it

    def only_me(self) -> bool:
        return bool(self.known and self.known.read and self.print_.ready() and self.mem.get("only_me", True))

    def is_you(self, audio: np.ndarray, named: bool = False, learn: bool = False) -> bool | None:
        """None: too short to tell."""
        e, long = self.print_.of(audio)
        if e is None or long < SHORT:
            self.last_like = None
            return None
        like, limit = self.known.like(e), self.known.limit() - (NAMED if named else 0)
        if like < limit and long > 3.5:                     # someone else spoke before or after you: look at each part
            said = voiceprint.speech(audio)
            n, step = int(2.5 * voiceprint.RATE), int(1.25 * voiceprint.RATE)
            parts = [self.print_.of(said[i:i + n])[0] for i in range(0, len(said) - n // 2, step)][:8]
            like = max([like] + [self.known.like(p) - 0.06 for p in parts if p is not None])
        self.last_like = like
        if learn and like >= SURE and long > 2:
            self.known.add(e)
            self.known.save()
        return like >= limit

    def someone_else(self, audio: np.ndarray) -> bool:
        """Asked before a request is even understood. True: not your voice, nothing happens."""
        self.heard_audio = audio
        if not self.expect:
            self.enrolling = None                           # the reading was broken off
        if self.enrolling is not None or self.by_hand or self.ringing or not self.only_me():
            return False
        started = time.time()
        you = self.is_you(audio, self.by_name, learn=True)
        if you is not False:
            return False
        log(f"Not your voice ({self.last_like:.2f}), ignored ({1000 * (time.time() - started):.0f} ms)")
        named, self.said = self.by_name, None
        self.dismiss()
        if named:                                           # you may have been taken for someone else: how to get through
            self.ui.set(mood="awake", bubble="That didn't sound like you. Click me or hold Right Ctrl to talk.")
            turn = self.turn
            threading.Timer(4, lambda: self.ui.set(bubble=None) if self.state == "idle" and self.turn == turn else None).start()
        return True

    def not_over_him(self, said: list) -> bool:
        """Someone talks while he talks, and it clearly isn't you: he goes on."""
        if not self.only_me() or not said:
            return False
        if self.is_you(np.concatenate(said)) is False:
            log(f"Someone else is talking ({self.last_like:.2f}): he goes on")
            return True
        return False

    # ------------------------------------------------------------ what you say about it
    def voice_request(self, t: str) -> bool:
        if not self.print_:
            return False
        if _FORGET.fullmatch(t):
            if not self.known.read:
                self.reply("I don't know your voice.", follow_up=True)
                return True

            def forget() -> None:
                self.known.read, self.known.more = [], []
                self.known.path.unlink(missing_ok=True)
                self.reply("Forgotten. I listen to everyone now.", follow_up=True)
            self.ask_first("Shall I forget your voice? Then I listen to everyone again.", forget)
        elif _ALL.fullmatch(t):
            self.remember(only_me=False)
            self.reply("Okay, I listen to everyone. Say, only listen to me, to change it back.", follow_up=True)
        elif _KNOW.fullmatch(t):
            if not self.known.read:
                self.reply("I don't know your voice yet. Say: learn my voice.", follow_up=True)
            else:
                you = self.is_you(self.heard_audio) if self.heard_audio is not None else None
                self.reply(("That's you. " if you else "That was too short to tell. " if you is None else "That doesn't sound like you. ") + ("I only listen to you." if self.only_me() else "I listen to everyone at the moment."), follow_up=True)
        elif _ONLY.fullmatch(t) and self.known.read:
            self.remember(only_me=True)
            self.reply("Okay, from now on I only listen to you.", follow_up=True)
        elif _ONLY.fullmatch(t) or _LEARN.fullmatch(t):
            if not self.print_.ready():
                self.reply("The part that tells voices apart is missing on this laptop.", mood="sad", follow_up=True)
            elif self.on_phone():
                self.reply("You need to be at the laptop for that.", follow_up=True)
            else:
                self.enrolling = []
                self._read_next("I'll show you six sentences. Read each one aloud, and it's better if nobody else is talking.")
        else:
            return False
        log("Feature: your voice")
        return True

    def _read_next(self, say: str) -> None:
        n = len(self.enrolling)
        how, words = READ[n]
        self.ui.set(sheet={"title": f"{how} ({n + 1} of {len(READ)})", "rows": [(words, None, None)], "buttons": [], "stay": 60})
        self.expect = (self._read, time.time() + 60, True)
        self.reply(say, mood="listen", follow_up=True, speak=n == 0 or say.startswith("Once more"), private=True)

    def _read(self, heard: str) -> None:
        """One sentence was read."""
        if self.enrolling is None:
            return
        plain = lambda s: re.sub(r"[^a-z ]", "", s.lower())
        if re.fullmatch(r"(?:no |please |buddy )*(?:stop|cancel|never ?mind|forget it|not now|later)(?: please| it| that)*", plain(heard).strip()):
            self.enrolling = None
            self.ui.set(sheet=None)
            self.reply("Okay, we'll do it another time. I listen to everyone until then.", follow_up=True)
            return
        want = READ[len(self.enrolling)][1]
        e, long = self.print_.of(self.heard_audio) if self.heard_audio is not None else (None, 0)
        ok = difflib.SequenceMatcher(None, plain(heard), plain(want)).ratio() >= 0.5
        if ok and e is not None and long >= ENOUGH and self.enrolling:
            m = np.mean(self.enrolling, axis=0)
            ok = float(m @ e / np.linalg.norm(m)) >= 0.3    # somebody else, or a video over it
        if not ok or e is None or long < ENOUGH:
            self._read_next("Once more, please: read the sentence on the card.")
            return
        self.enrolling.append(e)
        if len(self.enrolling) < len(READ):
            self._read_next("Good. The next one.")
            return
        self.known.read, self.known.more, self.enrolling = self.enrolling, [], None
        self.known.save()
        self.remember(only_me=True)
        log("Knows your voice now")
        self.ui.set(sheet=None)
        self.reply("Thank you. From now on I only listen to you. If I ever ignore you, click me, or hold Right Control.", follow_up=True)
