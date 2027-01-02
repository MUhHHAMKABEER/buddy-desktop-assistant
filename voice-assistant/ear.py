"""Hears his name: all the time, also when you say it softly, from across the room, or over a video.

Two steps. A first listener that knows little more than the name is very quick to raise its hand (also at "nobody" and
"the body"). Then the last second and a half is checked against all the words that sound like it, and only a clear
"Buddy" counts. Everything happens on this laptop; the sound is forgotten after a few seconds.
"""

from __future__ import annotations

import json
import re
from collections import deque

import numpy as np

HELLO = ("hey", "hi", "hello", "okay")
# what people say that sounds like "buddy": the name has to win against all of these
LIKE = ("body nobody somebody everybody anybody but he study bloody party daddy bunny birdie bobby buddha busy building beautiful bud bodily "
        "bully pretty ready it he's be already lobby hobby copy money honey").split()
# a name not heard for certain, and one of these heard instead: that was it, not the name
OTHER = re.compile(r"\b(?:\w*body|bodies|bodily|bloody|stud\w+|part\w*|daddy|already|ready|pretty|beaut\w+|build\w*|busy|money|honey|copy|hobby|lobby|baby|bully)\b")
QUIET = 0.0012              # below this there is nothing to hear: a silent room
AFTER = 0.30                # the check waits for the end of the word
BEFORE = 1.30
SURE, MAYBE, UNSURE = 0.75, 0.50, 0.40      # the last one: first word said, and the full dictionary heard his name too


def pcm(a: np.ndarray) -> bytes:
    return (np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes()


class Call:
    """He heard his name, said from `start` to `end`. `hello`: a greeting stood before it.
    `amid`: seconds of talking without a pause before the name ("move Buddy to that screen" is about him)."""

    def __init__(self, at: float, sure: float, hello: bool, amid: float, start: float, end: float) -> None:
        self.at, self.sure, self.hello, self.amid = at, sure, hello, amid
        self.start, self.end = start, end

    @property
    def about_him(self) -> bool:
        return not self.hello and self.amid > 0.9


class Ear:
    def __init__(self, model, rate: int, names: list[str]) -> None:
        self.model, self.rate = model, rate
        self.recent: deque = deque(maxlen=80)              # (when, sound, loudness): 4 s
        self.names: list[str] = []
        self.listen_for(names)

    def listen_for(self, names: list[str]) -> bool:
        """False when the speech model has never heard of any of these names."""
        from vosk import KaldiRecognizer
        names = [n.lower().strip() for n in names if n.strip()]
        known = [n for n in names if all(self.model.vosk_model_find_word(w) >= 0 for w in n.split())]
        if known == self.names:
            return bool(known)
        self.names, self.waiting, self.blocks, self.fed, self.heard_at = known, [], 0, 0.0, -9.0
        if not known:
            self.first = self.check = self.free = None
            return False
        said = known + [f"{h} {n}" for h in HELLO for n in known]
        like = (["muddy"] if "buddy" in known else []) + [w for w in LIKE if not any(n in w.split() for n in known)]
        self.first = KaldiRecognizer(self.model, self.rate, json.dumps(said + ["[unk]"]))
        self.check = KaldiRecognizer(self.model, self.rate, json.dumps(said + like + ["[unk]"]))
        self.check.SetWords(True)
        self.free = KaldiRecognizer(self.model, self.rate)
        return True

    def fresh(self) -> None:
        """Forget what was said so far."""
        names, self.names = self.names, []
        self.recent.clear()
        self.listen_for(names)

    def _has(self, text: str) -> bool:
        return any(re.search(rf"\b{re.escape(n)}\b", text) for n in self.names)

    def hear(self, a: np.ndarray, now: float) -> Call | None:
        """One block of sound (0.05 s). Returns a call once the name was said and checked."""
        rms = float(np.sqrt(np.mean(a * a))) if len(a) else 0.0
        before = self.recent[-1][0] if self.recent else now
        self.recent.append((now, a, rms))
        if self.first is None:
            return None
        if rms > QUIET:
            if now - self.heard_at > 1.0 or now - before > 1.0:     # after silence: start fresh, with the lead-in
                self._again(now)
            self.heard_at = now
        if now - self.heard_at <= 1.0:
            self.blocks += 1
            if self.first.AcceptWaveform(pcm(a)):
                text = json.loads(self.first.Result()).get("text", "")
            elif self.blocks % 2 == 0:
                text = json.loads(self.first.PartialResult()).get("partial", "")
            else:
                text = ""
            if self._has(text):
                self.first.Reset()
                self.fed = now
                if not self.waiting:
                    self.waiting.append(now)
            elif now - self.fed > 12:                          # endless talking (a video): don't let it drag on
                self._again(now)
        if self.waiting and now - self.waiting[0] >= AFTER:
            return self._checked(self.waiting.pop(0))
        return None

    def _again(self, now: float) -> None:
        self.first.Reset()
        self.fed = now
        for t, b, _ in list(self.recent)[-17:-1]:
            if now - t < 1.0:
                self.first.AcceptWaveform(pcm(b))

    def _checked(self, at: float) -> Call | None:
        part = [(t, b, r) for t, b, r in self.recent if at - BEFORE < t <= at + AFTER]
        sound = np.concatenate([b for _, b, _ in part])
        sound = np.concatenate([sound * min(20.0, 0.3 / max(1e-4, float(np.abs(sound).max()))), np.zeros(self.rate // 5, np.float32)])
        self.check.Reset()
        self.check.AcceptWaveform(pcm(sound))
        words = json.loads(self.check.FinalResult()).get("result", [])
        last = {n.split()[-1] for n in self.names} | ({"muddy"} if "buddy" in self.names else set())      # nobody says "muddy" to him
        hits = [(w["conf"], i) for i, w in enumerate(words) if w["word"] in last]
        if not hits:
            return None
        sure, i = max(hits)
        if sure < (UNSURE if i == 0 else MAYBE):
            return None
        start = at - BEFORE + words[i]["start"]
        hello = i > 0 and words[i - 1]["word"] in HELLO
        if hello:
            start = at - BEFORE + words[i - 1]["start"]
        amid = self._amid(start)
        if words[i]["word"] == "muddy" and not hello and i > 0:      # "the path was muddy"
            return None
        breath = hello or i == 0 or amid < 0.35                          # a call comes after a pause, "the body of" doesn't
        if sure < SURE or not breath:                          # not certain: what does it sound like among all words?
            self.free.Reset()
            self.free.AcceptWaveform(pcm(sound))
            heard = json.loads(self.free.FinalResult()).get("text", "")
            if sure < MAYBE and not self._has(heard):
                return None
            if breath:
                heard = re.sub(r"^(?:the |but )?(?:body|muddy)\b", "", heard)     # "body search YouTube": that was the name
            if not self._has(heard) and (OTHER.search(heard) or sure < SURE and not breath):
                return None
        return Call(at + AFTER, sure, hello, amid, start, at - BEFORE + words[i]["end"])

    def _amid(self, start: float) -> float:
        """How long there was talking right up to `start`, without a breath of 0.3 s."""
        talk, top = 0.0, max((r for _, _, r in self.recent), default=0.0)
        quiet = 0
        for t, _, r in reversed([x for x in self.recent if x[0] < start]):
            quiet = 0 if r > max(QUIET, 0.12 * top) else quiet + 1
            if quiet >= 6:
                return max(0.0, talk - 0.3)
            talk += 0.05
        return talk
