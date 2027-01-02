"""Buddy - a voice assistant that lives in a notch at the top of the screen.

Say "Buddy" (or click him) and give a task: "open YouTube", "what time is it",
"search Google for cheap flights", "volume up", "lock my laptop"...
The notch opens, does it, and answers out loud. Every move has its own sound.

The push-to-talk keys from assistant.py still work too:
  hold Right Alt = dictation (types where your cursor is)
  hold Right Ctrl = command

Vosk listens for the name, faster-whisper understands the task and a British voice
(tts.py) speaks, all on this PC. General questions are sent as text to Groq (ai.py).
"""

from __future__ import annotations

import ctypes
import difflib
import json
import os
import queue
import random
import re
import threading
import urllib.parse
import webbrowser
import time
import wave
from collections import deque
from datetime import datetime
from pathlib import Path

os.environ.setdefault("CT2_USE_MKL", "0")                   # the offline speech model: 150 MB instead of 1,060, just as fast
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")          # numpy would set aside 230 MB for threads he never needs
import numpy as np

import actions
import agent
import ai
import aware
import brief
import proactive
import watch
import whatsapp
import camera
import commands
import displays
import duedates
import ear
import extras
import facts as known
import files
import follow
import know
import internet
import leave
import lock
import visits
import clips
import clocks
import netspeed
import more
import lower
import ambient
import messages
import phone
import pages
import paired
import picked
import speaker
import places
import hearing
import home
import humor
import notch
import pace
import planner
import recall
import power
import windows
import reminders
import screen
import tabs
import yourvoice
import contacts
import daily
import showme
import tts
import writing
from assistant import LOG, TARGET_RATE, Assistant, log, single_instance, HALLUCINATIONS
from extras import Extras
from hands import Hands
from paster import paste_text
from phone import Phone
from sound import Bars, sd

HERE = Path(__file__).resolve().parent
SOUNDS = HERE / "sounds"
MEMORY = HERE / "memory.json"
VOSK_MODEL = HERE / "models" / "vosk-model-small-en-us-0.15"


# ------------------------------------------------------------------ sounds

def _synth(segments, rate=22050):
    """segments: list of (f_start, f_end, seconds, volume, kind) -> float array."""
    out = []
    for f0, f1, dur, vol, kind in segments:
        n = int(rate * dur)
        t = np.arange(n) / rate
        f = np.linspace(f0, f1, n)
        ph = 2 * np.pi * np.cumsum(f) / rate
        if kind == "sine":
            w = np.sin(ph)
        elif kind == "square":
            w = np.sign(np.sin(ph)) * 0.5
        elif kind == "servo":  # buzzy motor: square-ish tone + a little noise, wobbling
            w = 0.6 * np.sign(np.sin(ph)) * 0.4 + 0.25 * np.random.default_rng(1).uniform(-1, 1, n)
            w *= 0.7 + 0.3 * np.sin(2 * np.pi * 38 * t)
        elif kind == "silence":
            w = np.zeros(n)
        else:
            raise ValueError(kind)
        env = np.minimum(1, np.minimum(t / 0.006, (dur - t) / 0.03).clip(0))
        out.append(w * env * vol)
    return np.concatenate(out)


SOUND_DEFS = {
    "boot":   [(300, 600, .10, .35, "servo"), (660, 660, .07, .4, "sine"), (880, 880, .07, .4, "sine"),
               (1320, 1320, .12, .4, "sine")],
    "wake":   [(380, 1250, .16, .45, "sine"), (1500, 1500, .06, .35, "sine")],
    "sleep":  [(1000, 260, .38, .35, "sine"), (180, 120, .12, .25, "servo")],
    "listen": [(1050, 1050, .05, .35, "sine"), (0, 0, .03, 0, "silence"), (1400, 1400, .06, .35, "sine")],
    "think":  [(620, 760, .04, .25, "sine"), (0, 0, .03, 0, "silence"), (720, 900, .04, .25, "sine"),
               (0, 0, .03, 0, "silence"), (840, 1050, .05, .25, "sine")],
    "happy":  [(784, 784, .07, .38, "sine"), (988, 988, .07, .38, "sine"), (1319, 1319, .12, .38, "sine")],
    "sad":    [(520, 300, .3, .4, "square")],
    "hop":    [(260, 620, .09, .38, "sine"), (620, 300, .1, .3, "sine")],
    "blink":  [(2400, 2200, .018, .08, "sine")],
    "servo":  [(160, 240, .14, .28, "servo")],
    "drop":   [(140, 60, .09, .45, "sine")],
    "laugh":  [(880, 700, .07, .36, "sine"), (0, 0, .04, 0, "silence")] * 2 + [(980, 760, .07, .36, "sine"),
               (0, 0, .04, 0, "silence"), (820, 600, .12, .36, "sine")],
    "love":   [(660, 880, .14, .3, "sine"), (880, 1175, .14, .3, "sine"), (1175, 1320, .22, .3, "sine")],
    "surprised": [(420, 1600, .16, .4, "sine")],
    "shy":    [(900, 820, .1, .22, "sine"), (0, 0, .05, 0, "silence"), (980, 900, .14, .2, "sine")],
    "typed":  [(1200, 1200, .04, .3, "sine"), (1600, 1600, .05, .3, "sine")],
}


def build_sounds() -> None:
    SOUNDS.mkdir(exist_ok=True)
    for name, segs in SOUND_DEFS.items():
        path = SOUNDS / f"{name}.wav"
        data = (_synth(segs) * 32767).astype(np.int16)
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(data.tobytes())


class Sfx:
    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled
        build_sounds()

    def play(self, name: str) -> None:
        if self.enabled:
            speaker.play(str(SOUNDS / f"{name}.wav"), log)


REPEAT = re.compile(r"^(?:(?:can|could|will) you |please |sorry |wait )*(?:repeat|say)(?: (?:that|it|this|yourself|what you (?:just )?(?:said|were saying|told me)|"
                    r"(?:your|the) (?:last )?(?:message|answer|reply|sentence)|the last (?:thing|one)|everything))*(?: (?:again|once more|one more time|please|for me))*$"
                    r"|\bwhat (?:did|were|are) you (?:just )?(?:say|saying|tell|telling)\b|^(?:sorry )?come again$|^(?:say|tell me) (?:that|it) again\b"
                    r"|^(?:go on|carry on|continue|keep going|finish what you were saying)(?: please)?$", re.I)
LOOK_BACK = re.compile(r"^(?:(?:can you |could you |please |do you remember |tell me |show me |list |repeat |remind me )*)(?:"
                       r"(?:what|which)(?: (?:things|questions))? (?:did|have|had|was|were) (?:i|we|you and i)(?: been)? (?:just )?(?:ask(?:ed|ing)?|sa(?:y|id|ying)|t(?:ell|old|elling)|talk(?:ed|ing)?|discuss(?:ed|ing)?|sp(?:eak|oke)).*\b(?:before|earlier|yesterday|today|morning|night|week|ago|about|last|first|on \w+day)\b.*|"
                       r"(?:what (?:was|were|is|are) )?(?:all )?(?:my |our |the )(?:last |previous |recent |earlier |old |past )+(?:few |two |three |four |five |ten |\d+ )?(?:messages|questions|commands|requests|conversations?|chats?)\b.*|"
                       r"(?:what (?:was|is) )my (?:previous|earlier) (?:message|question|command|request)\b.*|"
                       r"(?:when|how many times) did (?:i|we) (?:last )?(?:ask|say|tell|talk|mention).*|did i (?:ever )?(?:ask|tell|mention|say).*|"
                       r"(?:search|look|check)(?: in| through)? (?:your|my) (?:memory|notes|documents|files) for .+|"
                       r"what (?:do|does) (?:my|the) .{2,60}(?:file|document|pdf|notes?|report|assignment|presentation|slides?|doc)s? say.*)$", re.I)
USAGE = re.compile(r"(?=.*\b(?:claude|cloud|claud|claw|claws|clod|clawed|klaud|cloth|plan|my|weekly|session)\b)(?=.*\b(?:usage|limits?|quota)\b)(?=.*\b(?:how much|what|whats|what's|left|remaining|check|show|tell|when)\b)"
                   r"(?!.*\b(?:battery|data|disk|storage|cpu|memory|ram|speed|screen|groq)\b)", re.I)
WHATSAPP = re.compile(r"(?=.*\bwhats ?app\b)(?=.*\b(?:messages?|msgs?|chats?|check|new|unread|recent|latest|texted|said|says|read|see|anyone|who|any)\b)", re.I)

# ------------------------------------------------------------------ replies

FEELINGS = [                                  # what you said -> how he feels about it
    ("love", r"\b(?:i love you|love you|thank you|thanks|good job|well done|you(?:'re| are) (?:the best|great|amazing|awesome))\b"),
    ("shy", r"\byou(?:'re| are) (?:so )?(?:cute|sweet|adorable|handsome|pretty)\b"),
    ("sad", r"\b(?:you(?:'re| are) (?:so )?(?:stupid|useless|bad|dumb|slow|annoying)|i hate you|i(?:'m| am) (?:sad|tired|upset|stressed)|i failed|passed away|broke up with me|i lost my|i feel (?:sad|bad|alone|lonely|terrible))\b"),
    ("laugh", r"\b(?:ha ha|haha|hehe|lol|joke|make me laugh|funny)\b"),
    ("surprised", r"\b(?:wow|oh my god|guess what|you won't believe|no way)\b"),
]


def feeling(said: str | None, reply: str, mood: str) -> str:
    for name, pattern in FEELINGS:
        if said and re.search(pattern, said.lower()):
            return name
    return "laugh" if re.search(r"\b(?:ha ha|haha|hehe)\b", reply.lower()) else mood


VERBS = (r"(?:open|launch|start|search|google|find|look up|play|watch|click|double click|type|write|change|set|turn|"
         r"keep|create|make|close|take|mute|unmute|switch|go to|show|lock|pause|scroll|select|press|send|read|check|"
         r"remind|new tab|volume)\b")


# how a request to him begins, also the ones he has no feature for
REQUEST = (VERBS[:-3] + r"|move|bring|put|drag|shift|extend|duplicate|mirror|use|start|stop|add|remove|rename|copy|paste|save|run|install|connect|disconnect|restart|shut down|make|get|give|tell|call|message|"
           r"download|upload|print|scan|translate|summari[sz]e|explain|hide|appear|come|go|increase|decrease|raise|lower|enable|disable|snap|minimi[sz]e|maximi[sz]e|arrange|sort|zoom|refresh|reload|skip|next|previous)\b")


# "No, I'm saying you to change your voice", "I told you to open Chrome": what you want is the rest
AGAIN = re.compile(r"^\W*(?:(?:no+|hey|buddy|bro|yes|but|and|so|listen|look)[\s,.!]+)*(?:"
                   r"i(?:'m| am| was|'ve been| have been)? (?:just |only |already )?(?:say(?:ing)?|said|tell(?:ing)?|told|ask(?:ing|ed)?|want(?:ed|ing)?|need(?:ed)?)(?: to)? you (?:to|should|can|must|for|that you(?: should)?)|"
                   r"i (?:just |only |already )?(?:said|meant|mean|say)(?: to| that| you)?|what i (?:said|meant|want(?:ed)?) (?:is|was)(?: to| for you to)?)[\s,:]+(?=\S)", re.I)
# said twice, these undo themselves: the second time he only heard you repeat it
FLIPS = re.compile(r"(?:can you |could you |i want you to )?(?:(?:change|switch|swap|toggle)\b.{0,24}\bvoices?|(?:pause|play|resume|mute|unmute)(?: (?:it|this|that|the |my )?(?:video|music|song|sound)?)?|"
                   r"(?:move|go|come|switch|jump|send|put|shift|take|bring)\b.{0,40}\b(?:other|another|next|second) (?:screen|monitor|display))")


PATIENCE = 2.0                                               # seconds he waits for the online speech service before he also starts his own


def asked_again(text: str) -> str:
    """The request inside "no, I said ...", or the sentence as it was."""
    m = AGAIN.match(text)
    rest = text[m.end():].strip() if m else ""
    return rest if rest and re.match(REQUEST, commands.normalize(rest)) else text


def split_steps(t: str, cfg: dict) -> tuple[str, str] | None:
    """('chrome', 'search for x') from "open chrome and search for x", only when the first part really is an app."""
    m = re.match(r"(?:open|launch|start|go to|switch to)(?: up)? (?:the |my )?(.+?)(?: app)?"
                 r"(?: (?:and then|and|then|also|after that))+ (.+)$", t)
    if not m or commands.parse(t, cfg).kind in ("url", "file", "folder", "keys"):   # one command already does it all
        return None
    app, rest = m.group(1), m.group(2)
    first = commands.parse(f"open {app}", cfg)
    if not (windows.find(app) or first.kind in ("app", "shortcut")):
        return None
    return app, rest


def battery_state() -> tuple[int, bool] | None:
    """(percent, plugged in), or None when Windows can't tell."""
    class SPS(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                    ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                    ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
    s = SPS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)) or s.BatteryLifePercent > 100:
        return None
    return s.BatteryLifePercent, s.ACLineStatus == 1


def battery_text() -> str:
    class SPS(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
                    ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
                    ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
    s = SPS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)) or s.BatteryLifePercent in (-1, 255):
        return "I can't read the battery right now."
    pct = s.BatteryLifePercent & 0xFF
    return f"Battery is at {pct} percent" + (", and charging." if s.ACLineStatus == 1 else ".")


KEY_REPLIES = {
    "volume_up": "Turning it up.", "volume_down": "Turning it down.", "mute": "Done.",
    "play_pause": "Okay.", "next": "Next track.", "previous": "Previous track.",
    "show_desktop": "Here's your desktop.", "screenshot": "Grab your screenshot.",
    "close_window": "Closing it.", "alt_tab": "Switching.", "new_tab": "New tab.",
}


def friendly(action: commands.Action, ok: bool) -> str:
    if action.kind == "folder" and ok:
        state, name, where = action.say.split("|")
        spot = "on your desktop" if where == "desktop" else f"in your {where}"
        if state.startswith("exists"):
            return f"You already have a folder called {name} {spot}."
        return f"Created the folder {name} {spot}."
    if action.kind == "file" and ok:
        return f"Opening {action.say[11:][:60]}."
    if action.kind == "unknown":
        if action.target == "file":
            return action.say
        if action.target == "folder":
            return "What should I call the folder? Say the name, or spell it."
        m = re.match(r"Couldn't find an app called '(.+)'", action.say)
        return f"Sorry, I couldn't find {m.group(1)}." if m else "Sorry, I can't do that yet."
    if not ok:
        return "Something went wrong, sorry."
    s = action.say
    if s.startswith("YouTube search: "):
        return f"Searching YouTube for {s[16:]}."
    if s.startswith("Google search: "):
        return f"Searching Google for {s[15:]}."
    if s.startswith("Open "):
        return f"Opening {s[5:]}."
    if action.kind == "keys":
        return KEY_REPLIES.get(action.target, "Done.")
    if action.kind == "lock":
        return "Locking your laptop. See you soon."
    if action.kind == "type":
        return "Typed it."
    return "Done."


# words the name-listener often hears instead of "buddy"; accepted only after "hey/hi/ok" or said on their own
NOISE = ("the", "huh", "a", "ah", "oh")                      # what the recogniser makes of a cough
SOUNDS_LIKE = r"(?:body|bodie|birdie|buddha|bunny|bobby)"


def wants_stop(text: str) -> bool:
    return bool(re.search(r"\bno\W+no\b|\bstop\W+stop\b|\bwait\W+wait\b|\bbuddy\W+(?:stop|wait)\b", text))


def talking_over(heard: str, saying: str, answering: bool = False, numbers: bool = False) -> bool:
    """Real words that are not his own coming back through the speakers. One word is enough to answer his question."""
    his = re.findall(r"[a-z']+", saying)
    words = [w for w in heard.split() if w not in ("the", "huh", "a", "ah", "oh", "uh", "um", "hm")]
    like = lambda w, h: difflib.SequenceMatcher(None, w, h).ratio() > 0.75
    yours = [w for w in words if not any(like(w, h) for h in set(his))]
    # his sentence badly heard still runs along his words; yours may use one of them but in another order
    runs = any(all(like(w, h) for w, h in zip(words, his[n:])) for n in range(len(his)) if len(his) - n >= len(words))
    if not answering and his_own(" ".join(words), " ".join(his)):
        return False
    return len(yours) >= 2 or len(words) >= 3 and len(yours) >= 1 and not runs or answering and any(w in ("yes", "yeah", "yep", "no", "nope", "sure", "okay", "cancel") or numbers and w in tabs._SURE for w in yours)


def his_own(heard: str, saying: str) -> bool:
    """Close, as a whole, to some part of what he is saying: his own voice from the speakers, badly heard."""
    words, his = heard.split(), saying.split()
    if len(words) < 3 or not his:
        return False
    for long in range(max(2, len(words) - 2), len(words) + 3):
        for n in range(max(1, len(his) - long + 1)):
            if difflib.SequenceMatcher(None, heard, " ".join(his[n:n + long]), autojunk=False).ratio() >= 0.66:
                return True
    return False


_ABOUT_BUDDY = re.compile(r"\b(?:move|bring|put|take|send|get|drag|shift|push|pull|open|close|start|restart|stop|quit|show|hide|make|made|about|is|was|with|for|to|of|the|my|your|our|this|that|on|in|and|or|"
                          r"from|by|named|called|tell|ask|call|does|can|will|should|has|like|than)\W+$", re.I)


def after_name(text: str) -> str:
    """"Get a drop of it. Buddy, repeat that": what matters comes after the name. But "move Buddy to that screen" is one sentence."""
    start = 0
    for m in re.finditer(r"\bbuddy\b\W+(?=\w+\W+\w+)", text, flags=re.I):
        if not _ABOUT_BUDDY.search(text[:m.start()]):
            start = m.end()
    return text[start:]


# ------------------------------------------------------------------ the buddy

def before_all(before: list, text: str, question: str) -> list:
    """The open request with the questions asked about it, so your answer is understood."""
    return [(*x, time.time()) for x in before] + [(text, question, time.time())]


QUESTION = re.compile(r"^(?:and |so |but |do you know |tell me |can you tell me )*(?:what|who|whose|when|where|which|why|how|is|are|was|were|does|did|do|will|has|have|should|am)\b"
                      )
# things only somebody with a body or a heart does: talk, not a job for the computer
TALK = re.compile(r"^(?:and |so |but )*(?:are you (?:(?:even|really|actually|a|an|the) )*(?:smarter|better|faster|cooler|funnier|stronger|older|real|alive|human|robot|person|ghost|single|married|happy|okay|tired|bored|lonely|jealous|hungry|scared|ai|chat ?gpt|siri|alexa|jarvis|man|woman|boy|girl)\b"
                  r"|what do you (?:really )?think (?:of|about) (?:me|yourself|siri|alexa|chat ?gpt|humans|people)\b|(?:how old are|where (?:do you live|are you from)|when(?:'s| is) your birthday|who(?:'s| is) your (?:best )?(?:friend|girlfriend|boyfriend|father|dad|mother|mom))\b)|"
                  r"^(?:and |so |but )*(?:can|could|would|do|don't) (?:you|robots?) (?:(?:even|ever|actually|really|also|please) )*(?:rather|dance|sing|drive|swim|run|walk|jump|fly|cook|eat|drink|sleep|dream|laugh|cry|smell|taste|feel|love|like|hate|fight|"
                  r"marry|date|get (?:tired|bored|angry|jealous|hungry|scared|lonely)|have (?:feelings|friends|a (?:girlfriend|boyfriend|family|body|heart|soul|favou?rite\b.*))|beat me|be my friend|rap|whistle|wink|juggle|play (?:football|cricket|sports?)|think (?:for yourself|about me))\b(?! (?:chrome|youtube|spotify|this|that|the|my|it|a command|a program)\b)", re.I)


class Buddy(Phone, showme.Show, paired.Paired, home.AtHome, lock.Lock, visits.Visitors, netspeed.NetSpeed, clocks.Clocks, clips.Copied, picked.Picked, contacts.People, daily.Daily, yourvoice.YourVoice, more.More, internet.Internet, tabs.TabWork, Extras, Assistant):
    together = had_sheet = 0.0
    mic_elsewhere = cap_by_hand = False                    # another app has the microphone; you clicked him or pressed the key
    """Assistant + wake word + the notch + talking + the features in extras.py."""

    def __init__(self, cfg: dict) -> None:  # noqa: D401 - models load later, in boot()
        self.cfg = cfg
        self.state = "boot"
        self.ui_q: queue.Queue = queue.Queue()
        self.mic_open = threading.Event()
        self.announcing = False                                # what he says now is his own idea, not an answer
        self.hushed = False                                    # you sent him away: not a word until you call him
        self.did: deque = deque(maxlen=3)                      # (when, what you said, what he did), so corrections make sense
        self.greeting = False                                  # his "good morning" after starting, which you may talk through
        self.flip = None                                       # (a request that undoes itself the second time, when)
        self.last_said, self.talked = None, None              # his last answer; (when, what you asked)
        self.leak = 0.0                                        # how often the microphone hears his own voice
        try:
            self.recall = recall.Recall(log=log)
        except Exception as e:                                 # he works without it
            log(f"Memory could not be opened: {e}")
            self.recall = None
        self.over, self.over_at, self.over_from, self.over_loud = deque(maxlen=80), 0.0, 0.0, 0.0    # you, while he talks
        self.follow_up = False
        self.sfx = Sfx(bool(cfg.get("sounds", True)))
        self.wake_words = [w.lower() for w in cfg.get("wake_words", ["buddy"])]
        self.gate = float(cfg.get("mic_gate", 0.006))
        self.gate_max = float(cfg.get("mic_gate_max", 0.015))
        self.strays, self.old_sheet = 0, None            # stray words in a row; the list that was open
        self.asked: list = []                            # (what you asked, his question, when)
        self.listen_seconds = float(cfg.get("listen_seconds", 5))     # quiet for this long: he stops listening
        self.following = False
        self.said = None
        self.awaiting_folder = None
        self.turn, self.local = 0, threading.local()
        self.saying, self.say_timer = "", None
        self.awaiting_screen = 0.0
        self.pending, self.undos, self.confidence = None, [], 0.0
        self.last_audio = None
        self.agent = None
        self.lower = lower.Lower(log)
        try:                                     # what was said last, kept across restarts
            self.mem = json.loads(MEMORY.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.mem = {}
        if isinstance(self.mem.get("humour"), int):
            self.cfg["humour"] = self.mem["humour"]
        apps = ", ".join(dict.fromkeys(list(cfg.get("sites", {})) + list(cfg.get("apps", {}))))
        self.prompt = (f"Voice commands for Buddy: open, search, Chrome, YouTube, MrBeast, video, downloads folder, camera, what am I holding, Claude app, Claude session, cloud storage, set a timer, remind me, create a folder named, show me my activity, heart rate, show my timer, what's new, play, volume, screenshot, battery, time, "
                       f"{apps}.")
        self.cap: list[np.ndarray] | None = None   # audio captured after waking
        self.cap_t0 = 0.0
        self.cap_speech = False
        self.cap_last_loud = 0.0
        self.mic_q: queue.Queue = queue.Queue()
        self.follow = follow.Follow(self, self.cfg, phone.locked, log)
        self.know = know.Know(log)                         # your folders, projects, repositories, apps, the laptop, and himself
        self.aware = aware.Aware(log, self.laptop_now, self.know.about_title)
        self.ui = notch.NotchWindow(self, cfg, battery_state, log)
        self.bars, self.hearing = (0.0,) * 4, Bars()       # your voice, for the sound bars
        self.cap_words, self.cap_words_at, self.pace = "", 0.0, pace.Pace()
        self.cut, self.over_text = None, ""                # the request just ended, in case you go on
        self.taps, self.claps = (0, 0.0), []
        self.presses, self.key_off, self.scolded = [], 0.0, (0.0, 0)        # Right Ctrl: when it was pressed, ignored until, last told off
        self.start_extras()
        self.voice = tts.Voice(dict(cfg, voice_name=self.mine["look"].get("voice") or cfg.get("voice_name", "peter")),
                               lambda: self.ui.set(talking=True), self._speech_done, log)

    # ----------------------------------------------------------- start-up
    def boot(self) -> None:
        """Hearing his name comes first. Everything slow loads while you can already talk to him."""
        try:
            self.ui.set(mood="think", bubble="Starting up...")
            Assistant.__init__(self, dict(self.cfg, beeps=False), load=False)
            commands.remember_apps()
            threading.Thread(target=self.open_mic, daemon=True).start()       # what you say from here on is kept for wake_loop
            from vosk import KaldiRecognizer, Model, SetLogLevel
            SetLogLevel(-1)
            self.vosk = Model(str(VOSK_MODEL))
            self.rec = KaldiRecognizer(self.vosk, TARGET_RATE)
            # a second listener for while he is busy (full vocabulary: a tiny word list hears "no no" everywhere)
            self.stopper = KaldiRecognizer(self.vosk, TARGET_RATE)
            self.ear = ear.Ear(self.vosk, TARGET_RATE, self.wake_words)       # his name, always
            threading.Thread(target=self.worker, daemon=True).start()
            from pynput import keyboard
            self.listener = keyboard.Listener(win32_event_filter=self.win32_filter)
            self.listener.start()
            self.run_extras()
            threading.Thread(target=self.aware.run, daemon=True).start()
            threading.Thread(target=self.keep_reading, daemon=True).start()
            self.mic_open.wait(60)
            self.state = "idle"
            threading.Thread(target=self.wake_loop, daemon=True).start()
            threading.Thread(target=self.lower.run, args=(self.talking_together, lambda: set(self.desk.state.get("mic") or [])), daemon=True).start()
            threading.Thread(target=self.timer_loop, daemon=True).start()
            self.start_phone()
            messages.Messages(self, self.cfg, phone.locked, log).start()
            self.follow.start()
            log(f"Buddy ready, {running_for():.1f}s after he was started. Say 'Buddy', click him, or hold Right Alt / Right Ctrl.")
            threading.Thread(target=self.greet, daemon=True).start()
            self.load_models()
            self.prepare()
        except Exception as e:
            log(f"Start-up failed: {type(e).__name__}: {e}")
            self.ui.set(mood="sad", bubble=f"Start-up failed: {e}")

    def keep_reading(self) -> None:
        """Keeps his memory up to date in the background: earlier questions, your sessions and your documents."""
        if self.recall is None:
            return
        time.sleep(20)                                         # starting up comes first
        ctypes.windll.kernel32.SetThreadPriority(ctypes.c_void_p(ctypes.windll.kernel32.GetCurrentThread()), -2)
        while True:
            try:
                self.recall.old_log(LOG)
                self.recall.read_sessions(watch.recent(24 * 30), lambda p: watch.state_of(p)[0], watch.details, aware.clean)
                if self.cfg.get("read_documents", True):
                    self.recall.read_files([Path(commands.user_folder(x)) for x in ("desktop", "documents", "downloads")], extras.read_document)
            except Exception as e:
                log(f"Memory update failed: {type(e).__name__}: {e}")
            time.sleep(600)

    def remembering(self, question: str, about: str = "") -> None:
        """Answers from what he remembers: your earlier questions, notes, Claude sessions and documents."""
        self.ui.set(mood="think", bubble="Let me think back...")
        span, t = recall.when(question), commands.normalize(question)
        self.recall.notes(self.mine)
        talk = re.search(r"\b(?:previous|last|earlier|recent|before)\b.*\b(?:messages?|questions?|commands?|requests?|conversations?|chats?)\b|"
                         r"\bi (?:ask|asked|say|said|tell|told)\b|\b(?:we|you and i) (?:talk|talked|discuss|discussed|say|said|speak|spoke)\b|\bdid (?:i|we)\b", t)
        rest = re.sub(r"\b(?:what|which|when|did|were|was|have|has|my|previous|last|earlier|recent|before|messages?|questions?|commands?|requests?|"
                      r"conversations?|chats?|asked|ask|say|said|tell|told|talked?|discuss(?:ed)?|speak|spoke|about|yesterday|today|this|morning|night|"
                      r"days?|weeks?|months?|hours?|minutes?|seconds?|ago|since|then|so|far|at|a|an|past|few|two|three|five|ten|\d+|remember|you|we|i|me|to|the|on|in|of|for|buddy|things?|all|"
                      r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|just|now|show|list|repeat|are|is|first|do|does|can|could)\b", " ", t)
        # the question being answered right now is not part of the past
        older = [x for x in self.recall.recent(13, span) if not self.talked or abs(x["at"] - self.talked[0]) > 0.02]
        hits = []
        if re.search(r"\w{2}", rest) or not talk:
            hits = [x for x in self.recall.search(about or question, ("talk",) if talk else (), 8, span if talk else None)
                    if not self.talked or abs(x["at"] - self.talked[0]) > 0.02]
        found = hits or (older if talk else [])
        log(f"Looked in memory: {len(found)} found ({', '.join(sorted({x['kind'] for x in found})) or 'nothing'})")
        if not found and talk and span:                         # you simply weren't talking then
            last = self.recall.recent(1, (0, span[0]))
            when = re.search(r"day before yesterday|yesterday|last night|this morning|today|last (?:\d+ )?(?:hours?|minutes?|week)|this week|(?:on|last) \w+day", t)
            self.reply(f"You didn't ask me anything {('in the ' if re.match(r'last .*(?:hour|minute)', when.group(0)) else '') + when.group(0) if when else 'then'}." + (
                f" The last time before that was {datetime.fromtimestamp(last[-1]['at']).strftime(('today' if datetime.fromtimestamp(last[-1]['at']).date() == datetime.now().date() else '%A') + ' at %I:%M %p').replace(' 0', ' ')}, when you said: {last[-1]['title']}" if last else ""))
            return
        if not found:
            self.reply("I can't find anything about that in what I remember, your notes, your sessions or your documents.", mood="sad")
            return
        day = lambda at: datetime.fromtimestamp(at).strftime("%A %d %B, %I:%M %p")
        lines = [(f"On {day(x['at'])} they asked: {x['title']}" + (f" / the answer was: {x['text'][:400]}" if x["text"] else "")) if x["kind"] == "talk"
                 else f"{x['kind']} \"{x['title']}\", {day(x['at'])}: {x['text'][:900]}" for x in found]
        if talk and not hits:                                  # a plain list of what was said: no need to ask anyone
            total = len([x for x in self.recall.recent(1000, span) if not self.talked or abs(x["at"] - self.talked[0]) > 0.02]) if span else 0
            last = list(dict.fromkeys(x["title"].strip(" .?!") for x in found))[-4:]
            when_ = datetime.fromtimestamp(found[-1]["at"]).strftime("%A") if span and span[1] - span[0] <= 90000 and span[1] <= time.time() else ""
            ok, say = True, ((f"{'Today you' if 'today' in t else 'On ' + when_ + ' you' if when_ else 'You'} asked me {total} thing{'s' if total != 1 else ''}. The last {'ones were' if len(last) > 1 else 'one was'}: "
                              if span else "Your last questions were: ") + "; ".join(last) + ".")
        else:
            ok, say = ai.ask(question, [], self.cfg, found=aware.clean("\n".join(lines)))
        rows = [(f"{datetime.fromtimestamp(x['at']).strftime('%d %b %H:%M')}  {x['title']}"[:90],
                 (lambda p=x["key"][5:].split("#")[0]: subprocess.Popen(["explorer", "/select,", p])) if x["kind"] == "file" else None, None) for x in found]
        if not ok:                                             # no internet, or the free questions are used up
            say = "You asked: " + "; ".join(x["title"] for x in found[-3:]) + "." if talk else f"The closest I found is {found[0]['title']}."
        self.ui.set(sheet={"title": "From memory", "rows": list({r[0]: r for r in rows}.values()), "buttons": [], "stay": 30})
        self.reply(say, private=any(x["kind"] in ("file", "session", "note") for x in found))

    def greet(self) -> None:
        """You can call him while this is on the notch; only the two spoken words are in the way."""
        hour, turn = datetime.now().hour, self.turn
        hello = "Good morning" if 4 <= hour < 12 else "Good afternoon" if 12 <= hour < 17 else "Good evening"
        self.sfx.play("boot")
        self.ui.set(mood="wave", bubble=f"{hello}. Say {self.wake_words[0].title()} when you need me.", effect="hop")
        free = lambda: self.state == "idle" and self.cap is None and self.turn == turn
        end = time.time() + 4
        while free() and time.time() < end and not self.voice.engine_name:
            time.sleep(0.05)
        if free() and self.voice.engine_name and self.cfg.get("speak_replies", True) and not self.mine["look"].get("silent"):
            self.greeting = True
            self.voice.say(f"{hello}.", "wave")
        time.sleep(max(2.5, end - time.time()))
        self.greeting = False
        if free():
            self.rest()

    # ----------------------------------------------------------- microphone
    def open_mic(self) -> None:
        """Just after signing in, Windows' sound may not be up yet: keep trying."""
        for n in range(600):
            try:
                self.start_mic()
                break
            except Exception as e:
                if not n:
                    log(f"Microphone not there yet: {type(e).__name__}: {e}")
                    self.mic_open.set()                       # the keys and clicks work without it
                time.sleep(1)
                if not self.voice.busy() and speaker.forget():     # the list of microphones is only read when it starts
                    sd._terminate()
                    sd._initialize()
        else:
            self.ui.set(mood="sad", bubble="I can't find a microphone.")
            return
        if n:
            log(f"Microphone found after {n}s")
        self.mic_open.set()

    def start_mic(self) -> None:
        test = os.environ.get("BUDDY_TEST_WAV")
        if test:  # automated test: play a 16 kHz wav file in instead of the microphone
            def feed():
                time.sleep(float(os.environ.get("BUDDY_TEST_DELAY", "9")))
                with wave.open(test) as w:
                    data = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32767
                data = np.concatenate([data, np.zeros(TARGET_RATE * 12, np.float32)])
                for i in range(0, len(data), 800):
                    self.mic_q.put((time.time(), data[i:i + 800]))
                    time.sleep(0.05)
            threading.Thread(target=feed, daemon=True).start()
            return
        dev = sd.query_devices(kind="input")
        rate = int(dev["default_samplerate"])
        block = int(rate * 0.05)

        def cb(data, *_):
            a = data[:, 0]
            if rate != TARGET_RATE:
                n = int(len(a) * TARGET_RATE / rate)
                a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a)
            self.mic_q.put((time.time(), a.astype(np.float32)))

        self.mic = sd.InputStream(samplerate=rate, channels=1, dtype="float32", blocksize=block, callback=cb)
        self.mic.start()

    def wake_loop(self) -> None:
        """Hears everything first: his name (always, whatever he is doing), your request, "stop"."""
        levels: deque = deque(maxlen=200)   # last 10 s of loudness, to learn the room's noise level
        gate = self.gate
        stat_t, stat_n, stat_open = time.time(), 0, 0
        while True:
            try:
                now, a = self.mic_q.get(timeout=5)      # when it was said, even if the laptop is busy and we are behind
            except queue.Empty:
                self.mic_again()
                continue
            if self.tape:
                self.tape_block(a)
            rms = float(np.sqrt(np.mean(a * a))) if len(a) else 0.0
            levels.append(rms)
            if len(levels) == levels.maxlen and stat_n % 20 == 0:   # adapt once a second
                gate = min(self.gate_max, max(self.gate, float(np.percentile(levels, 40)) * 2.5))
            loud = rms > gate
            if self.desk.mic_taken() != self.mic_elsewhere:
                self.mic_given(not self.mic_elsewhere)
            stat_n, stat_open = stat_n + 1, stat_open + (rms > ear.QUIET)
            if now - stat_t > 300:
                log(f"Sound in the room {100 * stat_open / max(1, stat_n):.0f}% of the last 5 min (threshold {gate:.4f})")
                stat_t, stat_n, stat_open = now, 0, 0

            if self.cap is not None or self.state == "hotkey":
                self.bars = self.hearing.of(a, TARGET_RATE, 0.6 * gate)
            elif any(self.bars):
                self.bars = (0.0,) * 4
            if self.mic_elsewhere and not (self.cap is not None and self.cap_by_hand):      # another app listens to you: he hears nothing
                continue
            call = self.ear.hear(a, now)
            if self.cap is not None:          # capturing a task after waking
                self.capture_block(a, now, loud)
                continue
            if call and self.called(call, now):
                continue
            if self.state in ("reply", "agent", "think"):        # busy: listen only for "no no no" / "stop stop"
                self.listen_for_stop(a, now, loud)
                self.went_on(a, now, loud)
                continue
            if self.state not in ("sleep", "idle") or self.voice.busy() and not self.greeting:
                continue
            if self.clap and self.clapped(a, now):
                log("Two claps heard")
                self.start_capture()

    def mic_given(self, away: bool) -> None:
        """Another app opened the microphone (dictation, a call, a recording), or the last one closed it. Until then he isn't there."""
        self.mic_elsewhere = away
        log("Another app uses the microphone: not listening" if away else "The microphone is free: listening for his name again")
        if not away:
            self.ear.fresh()                                   # nothing of before counts
            if self.state == "idle":
                self.ui.set(mood="awake")
            return
        self.cut, self.claps = None, []
        if self.cap is not None and not self.cap_by_hand or self.state == "reply" or self.voice.busy():
            self.dismiss()                                     # he stops listening, and stops talking into it
        if self.state == "idle":
            self.ui.set(mood="sleep")

    def called(self, call, now: float) -> bool:
        """His name was said. True when he listens now."""
        if self.state not in ("idle", "sleep", "reply", "think", "agent"):
            return False
        talking = self.voice.busy()
        if talking and any(re.search(rf"\b{re.escape(w)}\b", self.saying) for w in self.wake_words):
            return False                                       # he is saying it himself
        if self.desk.mic_taken():                              # said to another app
            return False
        was = self.state
        log("Wake word heard" + (f" while he was {'talking' if talking or was == 'reply' else 'busy'}" if was in ("reply", "think", "agent") or talking else ""))
        if was in ("reply", "think", "agent") or talking:      # whatever he was saying or doing ends here
            self.turn += 1
            if self.say_timer:
                self.say_timer.cancel()
            self.voice.hush()
            self.stop_task()
            self.follow_up = self.sleep_after = self.keep = False
            self.ui.set(talking=False, pointer=None)
        kept = [b for t, b, _ in self.ear.recent if t > call.start - 0.25]
        after = [b for t, b, _ in self.ear.recent if t > call.end]
        self.start_capture(kept, at=now, after=after)
        return True

    def went_on(self, a: np.ndarray, now: float, loud: bool) -> None:
        """You were only thinking: what you say right after the end still belongs to the same request."""
        if not self.cut:
            return
        at, audio, words, by_name, following, was = self.cut
        if self.state != "think" or self.turn != was or now - at > 1.8:
            self.cut = None
            return
        audio.append(a)
        new = [w for w in self.over_text.split() if w not in NOISE]
        if not new or not loud and now - self.over_loud > 0.5:
            return
        self.cut = None
        log("You went on talking: still listening")
        self.turn += 1                                         # what was understood so far is thrown away
        gap = now - at
        self.start_capture(audio, follow=following, at=now, silent=True)
        self.cap_by_name = by_name
        self.cap_speech, self.cap_words, self.cap_words_at = True, f"{words} {self.over_text}", now
        self.cap_before, self.pace.gap = self.cap_words, gap + 0.6
        self.pace.heard(self.cap_words, now)

    def mic_again(self) -> None:
        """No sound at all for seconds: the laptop slept, or the microphone was unplugged. Open it again."""
        if os.environ.get("BUDDY_TEST_WAV") or not self.mic_open.is_set() or self.recorder_busy():
            return
        try:
            if getattr(self, "mic", None) is not None:
                self.mic.close()
        except Exception:
            pass
        try:
            if not self.voice.busy() and speaker.forget():
                sd._terminate()
                sd._initialize()
            self.start_mic()
            log("The microphone had gone silent: opened it again")
        except Exception as e:
            log(f"Microphone is away: {type(e).__name__}")

    def recorder_busy(self) -> bool:
        return self.state == "hotkey"

    def clapped(self, a: np.ndarray, now: float) -> bool:
        """Exactly two sharp, loud knocks 0.15 to 0.7 s apart, with quiet before, between and after them."""
        peak, rms = float(np.abs(a).max()), float(np.sqrt(np.mean(a * a)))
        self.claps = [c for c in self.claps if now - c[0] < 1.7] + [(now, rms, peak > 0.2 and peak > 3.5 * rms)]
        hits = [c for k, c in enumerate(self.claps) if c[2] and not (k and self.claps[k - 1][2])]
        if len(hits) != 2 or not 0.15 < hits[1][0] - hits[0][0] < 0.7 or now - hits[1][0] < 0.4 \
                or hits[0][0] - self.claps[0][0] < 0.3:
            return False
        rest = [c[1] for c in self.claps if all(not 0 <= c[0] - h[0] < 0.11 for h in hits)]      # the echo may ring a moment
        if max(rest, default=0.0) > 0.2 * min(h[1] for h in hits):
            return False
        self.claps = []
        return True

    def listen_for_stop(self, a: np.ndarray, now: float = 0.0, loud: bool = False) -> None:
        """While he talks: start talking and he fades out and listens. While he works: only "no no" or "stop stop"."""
        if now - self.over_at > 0.3:                         # he has just begun: forget what was heard before
            self.stopper.Reset()
            self.over, self.over_from = deque(maxlen=80), 0.0
        self.over_at = now
        self.over.append((now, a))
        if self.state == "reply" and self.voice.busy():
            self.leak += (loud - self.leak) * 0.005            # speakers without echo removal: his own voice comes back in
        if loud:
            self.over_from = self.over_from if now - self.over_loud < 0.9 else now
            self.over_loud = now
        if self.stopper.AcceptWaveform((a * 32767).astype(np.int16).tobytes()):
            text = json.loads(self.stopper.Result()).get("text", "")
        else:
            text = json.loads(self.stopper.PartialResult()).get("partial", "")
        self.over_text = text
        one = re.fullmatch(r"(?:(?:hey|buddy|okay|no|please|just) )*(?:stop|wait|hold on|cancel)"
                           r"(?: (?:it|that|now|please|talking|buddy|there))*", text.strip()) and self.over_from and now - self.over_loud < 1.2 \
            and not re.search(r"\b(?:stop|wait|hold on|cancel)\b", self.saying)
        if self.over_from and now - self.over_loud < 1.2 and leave.wants_quiet(text) and not leave.wants_quiet(self.saying) \
                and not (words := re.sub(r"[^a-z' ]", "", text)) in self.saying:
            self.stopper.Reset()
            self.leave_you_alone(text)
        elif one or wants_stop(text) and not wants_stop(self.saying):     # not his own voice saying it
            self.stopper.Reset()
            self.interrupt()
        elif self.state == "reply" and self.over_from and now - self.over_loud < 0.9 and talking_over(text, self.saying, bool(self.pending or self.expect or self.options), bool(self.options)) \
                and (self.leak < 0.3 or self.voice_of_yours(text)):
            self.stopper.Reset()
            self.give_way([b for t, b in self.over if t > self.over_from - 0.4], text)

    def voice_of_yours(self, text: str) -> bool:
        """Stricter, for loudspeakers he hears himself through: several words in a row that he isn't saying."""
        his = set(re.findall(r"[a-z']+", self.saying))
        return sum(not any(difflib.SequenceMatcher(None, w, h).ratio() > 0.5 for h in his) for w in text.split() if len(w) > 2) >= 3

    def leave_you_alone(self, words: str = "") -> None:
        """"Bye", "leave me alone", "shut up": silent at once. No answer, no sound, nothing on his own until you call him."""
        log("You sent him away: silent until called")
        self.stop_task()
        self.pending, self.asked, self.said, self.old_sheet = None, [], None, None
        self.saying, self.hushed, self.following = "", True, False
        self.dismiss()
        self.ui.set(sheet=None, bubble=None, pointer=None)

    def give_way(self, said: list, words: str) -> None:
        """You talked over him: he stops, and what you said so far is the start of your next question."""
        if self.desk.mic_taken() or self.announcing and not self.pending:      # you are dictating, in a call, or busy with someone: not for him
            log("You are talking somewhere else: quiet")
            self.dismiss()
            return
        if self.not_over_him(said):
            self.over_from = 0.0
            return
        log("You talked over him: listening")
        self.turn += 1
        if self.say_timer:
            self.say_timer.cancel()
        self.voice.hush()
        self.follow_up = self.sleep_after = False
        self.ui.set(talking=False)
        self.start_capture(said, follow=True)
        self.cap_words, self.cap_words_at = words, time.time()

    def interrupt(self) -> None:
        """Drop what he is doing and take the next instruction."""
        log("Interrupted by you")
        self.turn += 1                    # anything still being worked out is thrown away
        if self.say_timer:
            self.say_timer.cancel()
        self.voice.stop()
        self.stop_task()
        self.follow_up = self.sleep_after = self.keep = False
        self.asked = []
        self.expect = None
        self.saying = ""
        self.ui.set(talking=False, pointer=None)
        self.start_capture()
        self.ui.set(bubble="Okay, stopping. I'm listening.")

    def start_capture(self, lead_in: list | None = None, follow: bool = False, at: float | None = None,
                      after: list | None = None, silent: bool = False, by_hand: bool = False) -> None:
        """`lead_in`: sound that already belongs to the request. `after`: the part of it that came after his name."""
        self.cut = None
        if not follow:
            self.hushed = False                  # you called him
        self.following = follow                  # listening for the next question, no name needed
        self.cap_by_name, self.cap_by_hand = bool(lead_in), by_hand
        self.cap_t0, self.chirp_until = at or time.time(), time.time() + 0.35
        self.cap_speech = False
        self.cap_last_loud = self.cap_t0
        self.cap_peak = 0.0
        self.cap_words, self.cap_words_at = "", self.cap_t0
        self.cap_before, self.cap_after = "", list(after or [])
        self.pace = pace.Pace(float(self.cfg.get("end_silence", 0.8)))
        self.cap_fresh = True
        self.cap = list(lead_in or [])              # last: from here on the microphone loop fills it
        if not follow:
            if getattr(self.ui, "sheet", None):
                self.had_sheet = time.time()     # "Buddy, close it" means the card that was there
            self.ui.set(sheet=None)
        self.state = "listen"
        if silent:
            self.ui.set(mood="listen", bubble="I'm listening...")
        elif follow:
            if not self.strays and not lead_in:
                self.sfx.play("listen")
            last = self.mem.get("heard")
            self.ui.set(mood="listen", bubble=f'You: "{last}"\n\nI\'m listening...' if last else "I'm listening...")
        else:
            self.sfx.play("wake")
            self.ui.set(mood="listen", bubble="Yes?", effect="hop")

    def capture_block(self, a: np.ndarray, now: float, loud: bool) -> None:
        self.cap.append(a)
        after_chirp = now > self.chirp_until   # ignore our own wake sound
        rms = float(np.sqrt(np.mean(a * a))) if len(a) else 0.0
        if after_chirp:
            self.cap_peak = max(self.cap_peak, rms)
        if self.cap_by_name and loud and not after_chirp:
            self.cap_last_loud = now
        if loud and after_chirp and rms > 0.25 * self.cap_peak:   # background noise after you stop doesn't count
            self.cap_speech = True
            self.cap_last_loud = now
        # noise is not speech: real words must be heard, and a few seconds without any ends the listening
        pcm = (a * 32767).astype(np.int16).tobytes()
        if self.cap_fresh:
            self.cap_fresh = False
            self.rec.Reset()
            for b in self.cap_after:                           # "Buddy, open Chrome" in one breath: these words count too
                self.rec.AcceptWaveform((b * 32767).astype(np.int16).tobytes())
        done = self.rec.AcceptWaveform(pcm)
        words = json.loads(self.rec.Result()).get("text", "") if done else json.loads(self.rec.PartialResult()).get("partial", "")
        if (after_chirp or self.cap_by_name) and words and words not in NOISE:
            words = f"{self.cap_before} {words}".strip()
            if words != self.cap_words:
                self.cap_words, self.cap_words_at = words, now
                self.pace.heard(words, now)
        if done and words and words not in NOISE:             # a pause: the recogniser starts a new line, the request goes on
            self.cap_before = self.cap_words
        long = bool(self.expect and self.expect[2])           # answering an interview question takes longer
        pause, limit = (2.2, 90) if long else (self.pace.patience(), 30 if self.pace.slow() else 18)
        # soft voices stay under the room's noise: a new word counts as speaking too
        quiet = now - max(self.cap_last_loud, self.cap_words_at - pace.LAG if self.cap_words else 0) > pause
        finished = quiet and self.cap_words and (self.cap_speech or self.cap_by_name)
        mumbled = quiet and self.cap_by_name and not self.cap_words and self.cap_speech and now - self.cap_t0 > 2.0      # no English word in it
        if finished or mumbled or self.cap_words and now - self.cap_t0 > limit:
            if leave.wants_quiet(self.cap_words) and not (self.expect and self.expect[2]):
                self.leave_you_alone(self.cap_words)
                return
            said, self.cap = self.cap, None
            self.cut = (now, said, self.cap_words, self.cap_by_name, self.following, self.turn)
            audio = np.concatenate(said)
            self.stopper.Reset()
            self.over_at, self.over_text, self.over_from = now, "", 0.0
            self.state = "think"
            self.by_hand, self.by_name = self.cap_by_hand, self.cap_by_name
            self.jobs.put(("task", None, audio))
        elif now - self.cap_words_at > self.listen_seconds:
            self.cap = None
            self.keep, self.expect, self.enrolling = False, None, None
            log(f"Nothing said for {self.listen_seconds:.0f} seconds, stopped listening")
            self.rest()

    # ----------------------------------------------------------- work (worker thread)
    def worker(self) -> None:
        while True:
            kind, vk, payload = self.jobs.get()
            if kind not in ("phone", "call") and self.turn == self.phone_turn:      # you are at the laptop now: answers are spoken here
                self.turn += 1
            self.local.turn = self.turn
            try:
                if kind == "click":                      # a button on the notch
                    self.cap, self.following, self.last_audio, self.confidence = None, False, None, 0.0
                    self.voice.stop()
                    self.think()
                    self.task(payload)
                elif kind == "phone":                    # said or typed on your iPhone
                    self.phone_request(payload)
                elif kind == "call":                     # a row on a list, a dropped file, a circled area
                    payload()
                elif kind == "keep":                     # Right Ctrl tapped twice
                    self.keep = True
                    if self.state in ("idle", "sleep"):
                        self.start_capture(by_hand=True)
                elif kind == "start":                    # push-to-talk key down
                    self.state, self.hushed = "hotkey", False
                    self.following = False
                    self.recorder.start()
                    self.sfx.play("listen")
                    dict_mode = vk == self.dictation_vk
                    self.ui.set(mood="listen", bubble="Dictating..." if dict_mode else "Listening...")
                    log("Listening..." + (" (dictation)" if dict_mode else " (command)"))
                elif kind == "stop":                     # push-to-talk key up
                    audio = self.recorder.stop()
                    if not payload:
                        log("Ignored (key tap too short, or used as a shortcut)")
                        self.rest()
                        continue
                    self.think()
                    if vk == self.dictation_vk:
                        self.dictate(audio)
                    else:
                        self.task(self.transcribe(audio, "command"))
                elif kind == "task":                     # spoken after the wake word
                    if self.someone_else(payload):
                        continue
                    self.think()
                    started = time.time()
                    text = self.transcribe(payload, "command")
                    if self.turn != self.local.turn:         # you went on talking, or called him again
                        continue
                    log(f"Listened {len(payload) / 16000:.1f}s, understood in {time.time() - started:.1f}s")
                    self.task(text)
            except Exception as e:
                log(f"Error: {type(e).__name__}: {e}")
                self.reply("Something went wrong there.", mood="sad")

    def think(self) -> None:
        self.state = "think"
        self.sfx.play("think")
        self.ui.set(mood="think", bubble="...")

    def dictate(self, audio: np.ndarray) -> None:
        t = time.time()
        text = self.transcribe(audio, "dictation")
        if not text:
            log("Heard nothing (dictation)")
            self.reply("I didn't hear anything.", mood="sad", then_sleep=True, speak=False)
            return
        text = writing.tidy(text, self.mine["snippets"], self.mine["words"])
        paste_text(text + (" " if self.cfg.get("add_space_after_dictation", True) else ""))
        n = len(text.split())
        log(f"Dictated {n} words ({len(audio) / TARGET_RATE:.1f}s audio, {time.time() - t:.1f}s):", private=text)
        self.sfx.play("typed")
        self.reply(f"Typed {n} word{'s' if n != 1 else ''}.", mood="happy", then_sleep=True, speak=False)

    # ----------------------------------------------------------- timers and reminders
    @staticmethod
    def is_request(text: str) -> bool:
        return re.match(REQUEST, commands.normalize(text)) is not None

    def reminder_request(self, t: str) -> bool:
        pending = self.mem.get("timers", [])
        now = datetime.now()
        if re.search(r"\b(?:cancel|stop|delete|clear|remove|end)\b.*\b(?:timer|reminder|alarm)s?\b", t):
            if re.search(r"\btimer\b", t) and self.timer_now():     # one timer: your reminders stay
                self.timer_stop()
                self.reply("Timer stopped.", follow_up=True)
                return True
            self.remember(timers=[], paused_timer=None)
            self.reply("Cancelled your timers and reminders." if pending else "You have no timers running.",
                       follow_up=True)
            return True
        if re.search(r"\bhow (?:much time|long)\b.*\b(?:left|timer|reminder)\b|\bmy (?:reminders|timers)\b", t):
            held = self.mem.get("paused_timer")
            if held and not pending:
                self.timer_card()
                self.reply(f"Your timer is paused with {reminders.spoken(held['left'])} left.", follow_up=True)
            elif not pending:
                self.reply("You have no timers running.", follow_up=True)
            else:
                left = [f"{x['label'] or 'a timer'} in {reminders.spoken(x['due'] - time.time())}" for x in pending[:3]]
                self.reply("You have " + ", and ".join(left) + ".", follow_up=True)
            return True
        if not reminders.is_request(t):
            return False
        before = list(pending)

        def cancel() -> str:
            self.remember(timers=before)
            return "Cancelled that reminder."
        got = reminders.on_day(t, now) or reminders.parse(t, now)
        if not got:
            self.reply("When? Say: remind me in ten minutes to drink water.", follow_up=True)
            return True
        due, label = got
        self.undos.append(cancel)
        wait = due.timestamp() - time.time()
        if re.search(r"\btimer\b", t) and not re.search(r"\bremind me\b", t) and wait < 24 * 3600:
            self.timer_start(round(wait), label)
            self.reply(f"Timer set for {reminders.spoken(wait)}" + (f": {label}." if label else "."), follow_up=True)
            return True
        self.remember(timers=sorted(pending + [{"due": due.timestamp(), "label": label}], key=lambda x: x["due"]))
        when = f"in {reminders.spoken(wait)}" if wait < 3 * 3600 else f"at {due.strftime('%I:%M %p').lstrip('0')}"
        if wait >= 3 * 3600 and due.date() != now.date():
            when = f"{duedates.said_day(due.date(), now.date())} {when}"
        self.reply(f"Okay, I'll remind you {when}" + (f": {label}." if label else "."), follow_up=True)
        return True

    def timer_loop(self) -> None:
        while True:
            time.sleep(1)
            pending = self.mem.get("timers", [])
            if pending and pending[0]["due"] <= time.time() and self.state in ("idle", "sleep") and self.cap is None:
                first = pending[0]
                self.remember(timers=pending[1:])
                for _ in range(3):
                    self.sfx.play("wake")
                    time.sleep(0.45)
                self.reply(f"Time's up for {first['label']}!" if first["label"] and "total" in first else f"Reminder: {first['label']}." if first["label"] else "Time's up!", then_sleep=True)

    # ----------------------------------------------------------- using the cursor
    def start_task(self, task: str, words: str = "") -> None:
        self.make_agent()
        self.state = "agent"                        # not listening for his name while he works
        self.said = None
        self.sfx.play("think")
        self.ui.set(mood="think", bubble=f'Task: "{task}" (Esc to stop)')

        turn = self.turn

        def work() -> None:
            self.local.turn = turn
            end = self.agent.run(task, words)
            self.reply(end, mood="happy")

        threading.Thread(target=work, daemon=True).start()

    # ----------------------------------------------------------- your face: he comes to the screen you look at
    def face_went(self, there: int, screens: list[dict]) -> bool:
        """You turned to another screen. False: not now."""
        ui = self.ui
        if ui.grab or ui.hover:
            return False
        if self.mem.get("both_screens") or ui.away or there >= len(screens):
            return True
        if screen.index_at(screens, *ui.center()) != there:
            ui.set(goto=screens[there]["work"])
            log(f"You turned to {displays.name(screens, there)}: came over")
        return True

    def face_asked(self, t: str) -> bool:
        what = follow.asked(t)
        if not what:
            return False
        if what == "ask":
            self.reply(self.follow.spoken(screen.monitors()), follow_up=True)
            return True
        self.remember(follow_face=what == "on")
        if what == "on":
            self.follow.choice.at = None
            alone = len(screen.monitors()) < 2
            self.reply("Okay. When you connect a second screen I'll follow your face." if alone else "Okay, I'll come to the screen you look at.", follow_up=True)
        else:
            self.reply("Okay, I've stopped following your face. My camera is off.", follow_up=True)
        return True

    def make_agent(self) -> None:
        if self.agent is None:
            self.agent = agent.Agent(self.cfg, Hands(), lambda at: self.ui.set(pointer=at), self.open_thing,
                                     lambda words: self.ui.set(bubble=f"{words}... (Esc to stop)"), log)

    def prepare(self) -> None:
        """Do the slow lookups once, in the background, so the first request is fast."""
        watcher = proactive.Watcher(self, self.cfg, battery_state)
        threading.Timer(15.0, lambda: threading.Thread(target=watcher.run, daemon=True).start()).start()
        commands.load_apps()
        self.know.start()
        if self.cfg.get("cursor_control", True):
            self.make_agent()
            self.agent.warm()
        log("Ready for fast actions")

    # ----------------------------------------------------------- planner: what was meant -> steps
    def planning(self) -> bool:
        return bool(self.cfg.get("planner", True) and ai._key(self.cfg))

    def plan_and_do(self, text: str, t: str) -> None:
        self.ui.set(mood="think", bubble=f'You: "{text}"')
        turn, audio = self.turn, self.last_audio
        self.state = "think"

        def think_and_act() -> None:
            self.local.turn = turn
            before = [x[:2] for x in self.asked if time.time() - x[2] < 90]
            self.aware.refresh()
            just = "\n".join(f'- they said "{q}"; you did: {d}' for at, q, d in self.did if time.time() - at < 120)
            talk = TALK.search(re.sub(r"^(?:(?:hey |okay )?buddy\W+)", "", text.strip(), flags=re.I))
            steps = [{"do": "ask"}] if talk else planner.plan(text, self.cfg, before, self.know.facts(text) + "\n" + self.aware.facts() + self.tab_facts(t), just)
            if turn != self.turn:
                return
            if steps and steps[0]["do"] == "cannot" and QUESTION.search(t) and not re.search(r"\b(?:delete|erase|buy|pay|order|purchase)\b", t):
                log("Plan: cannot, but it is a question: answering it")
                steps = [{"do": "ask"}]
            if not steps or steps[0]["do"] == "ask":        # offline, or a question: the old way
                self.local.meant = bool(steps)               # a question to him, not voices in the room
                self.rules(text, t)
                return
            log("Plan: " + ", ".join(s["do"] for s in steps))
            self.did.append((time.time(), text, json.dumps(steps, ensure_ascii=False)[:300]))
            self.asked = []
            if steps[0]["do"] == "ask_user" and re.search(r"\b(?:where|which folder|what folder|located?|location|path|exact name|file ?name|name of the (?:file|folder))\b", str(steps[0].get("question")), re.I) \
                    and re.search(r"\b(?:file|folder|screenshot|picture|photo|document|pdf|video|recording|download)s?\b", t):
                self.look_for(text, t)                       # he searches himself instead of asking you
                return
            if steps[0]["do"] == "ask_user":
                question = str(steps[0].get("question") or "")
                if len(before) > 1 or any(difflib.SequenceMatcher(None, question.lower(), q.lower()).ratio() > 0.6 for _, q in before):
                    self.reply("Sorry, I didn't get that. Can you say the whole thing in one go?", mood="sad", follow_up=True)   # never ask the same thing twice
                    return
                self.asked = before_all(before, text, question)
            try:
                self.run_steps(steps, text, audio, turn)
            except actions.Failed as e:
                self.reply(str(e), mood="sad", follow_up=True)
            except Exception as e:
                log(f"Step failed: {type(e).__name__}: {e}")
                self.reply("Something went wrong while doing that.", mood="sad", follow_up=True)

        def work() -> None:
            try:
                think_and_act()
            except Exception as e:                           # never leave you waiting in silence
                log(f"Planning failed: {type(e).__name__}: {e}")
                self.reply("Something went wrong there. Please try again.", mood="sad")

        threading.Thread(target=work, daemon=True).start()

    def look_for(self, text: str, t: str) -> None:
        """Something of yours without a clear place: searched everywhere, never asked back."""
        words = re.sub(r"\b(?:check|open|show|find|see|look|get|me|my|the|a|an|for|at|in|on|to|of|and|then|there|is|it|that|this|file|files|folder|folders|named|called|name|pc|laptop|computer|"
                       r"i|don't|dont|know|exact|but|please|can|could|you|want|need|where|explorer)\b", " ", t)
        words = " ".join(re.sub(r"[^\w ]", " ", words).split())
        place = places.folder(words) if words else None
        if place:
            self.reply(places.show(words) or "I couldn't open it.")
        elif not words or not self.find_file(words, words):
            self.reply("I couldn't find that on this laptop.", mood="sad")

    def run_steps(self, steps: list[dict], text: str, audio, turn: int) -> None:
        said: list[str] = []
        for n, step in enumerate(steps):
            if turn != self.turn:                            # you said "no no" or pressed Esc
                return
            do = step["do"]
            if step.get("same_tab"):
                tabs.want_same = time.time() + 20
            if n:
                time.sleep(1.0)                              # let the last thing appear
            if do in ("open_session", "tell_session") and not agent.wants_claude(text, [str(step.get("session") or ""), *self.aware.names]):
                raise actions.Failed("You didn't mention Claude, so I left it alone. What should I open?")
            if do == "ignore" and self.following and not leave.SMALL_TALK.search(text.lower()):
                if re.match(REQUEST, commands.normalize(text)) or after_name(text) != text or re.search(r"^\W*(?:(?:hey|hi|ok|okay)\W+)*buddy\b", text, re.I):
                    self.reply(f"I heard: {text.strip(' .,!?')}. I'm not sure what you want with that.", mood="sad", follow_up=True)
                    return                           # a real request is never dropped without a word
                self.ignore()                        # other people, a video, or you talking to someone else: no answer
                return
            if do == "ignore":                       # thanks, chit-chat: the built-in replies handle it
                self.local.chat = True
                self.rules(text, commands.normalize(text))
                return
            elif do == "buddy":
                self.local.collect = said if len(steps) > 1 else None
                try:
                    if not self.extra(str(step.get("say", ""))):
                        if len(steps) == 1:
                            self.rules(text, commands.normalize(text))
                            return
                        said.append("I can't do that one.")
                finally:
                    self.local.collect = None
                if len(steps) == 1:
                    return
            elif do == "recall" and self.recall:
                self.remembering(text, str(step.get("about") or ""))
                return
            elif do == "look":
                self.whats_up(text, str(step.get("at") or "everything"))
                return
            elif do == "cannot":
                said.append(humor.human(str(step.get("reason") or "I can't do that one.")))
            elif do == "ask_user":
                said.append(str(step.get("question") or "Can you say that again with a bit more detail?"))
            elif do == "open":
                said.append(actions.open_target(str(step.get("target", "")), self.cfg))
            elif do == "search":
                site, query = str(step.get("site", "google")).lower(), str(step.get("query", ""))
                tabs.open_url(actions.SEARCH.get(site, actions.SEARCH["google"]).format(urllib.parse.quote_plus(query)))
                self.remember(query=query)
                said.append(f"Searching {site} for {query}.")
            elif do == "play_video":
                query = str(step.get("query", ""))
                url = actions.first_video(query)
                tabs.open_url(url or actions.SEARCH["youtube"].format(urllib.parse.quote_plus(query)))
                said.append(f"Playing {query}." if url else f"Here are the videos for {query}.")
            elif do == "open_file":
                said.append(actions.open_file(step))
            elif do in ("create_folder", "create_file"):
                line, path = (actions.create_folder if do == "create_folder" else actions.create_file)(step)
                said.append(line)
                if path:
                    self.remember_created(path)
            elif do == "vscode":
                said.append(actions.vscode(step))
            elif do == "type":
                Hands().type(str(step.get("text", "")))
                said.append("Typed it.")
            elif do == "press":
                keys = str(step.get("keys", "")).lower().replace(" ", "")
                if keys not in actions.KEYS:
                    raise actions.Failed("I don't press that key combination.")
                Hands().press(keys)
                said.append("Done.")
            elif do == "system":
                what = str(step.get("what", ""))
                if what in ("close_window", "lock"):
                    ask = "close this window" if what == "close_window" else "lock the laptop"
                    self.ask_first(f"Do you want me to {ask}?", lambda w=what: self.reply(actions.system(w)))
                    return
                said.append(actions.system(what))
                self.remember_undo(commands.Action("keys", what, ""), False)
            elif do == "settings":
                page = str(step.get("page", "")).lower()
                os.startfile("ms-settings:" + actions.PAGES.get(page, ""))
                said.append(f"Opened {page or 'the'} settings.")
            elif do == "screen_timeout":
                self.screen_timeout(f"turn off the screen after {int(step.get('minutes', 10))} minutes", True)
                return
            elif do == "message":
                self.message(str(step.get("app", "whatsapp")), str(step.get("contact", "")),
                             str(step.get("text", "")), text, audio, turn)
                return
            elif do == "open_session":
                self.open_session(f"open the {step.get('session', '')} session", "Claude")
                return
            elif do == "tell_session":
                self.tell_session(str(step.get("session", "")), str(step.get("message", "")))
                return
            elif do == "computer":
                if re.search(r"\b(?:folders?|files?|screenshots?)\b", text, re.I) and not re.search(r"\b(?:click|type|scroll|select|press)\b", text, re.I):
                    self.look_for(text, commands.normalize(text))         # files are found, never clicked around for
                    return
                self.start_task(str(step.get("task") or text), text)
                return
        line = " ".join(dict.fromkeys(said)) or "Okay."
        self.reply(line, follow_up=True)

    def message(self, app: str, contact: str, body: str, sentence: str, audio, turn: int) -> None:
        if not contact or not body:
            self.reply("Who should I message, and what should it say?", follow_up=True)
            return
        if "whatsapp" not in app.lower():
            self.start_task(f"In {app}, open the chat with {contact} and type this message, but do not send it: {body}")
            return
        if self.contacts and self.contacts.people:             # names and numbers he knows: straight into the right chat
            self.who(contact, lambda name: self.message_person(name, body))
            return
        if audio is not None and self.cfg.get("cloud_speech", False):       # Roman Urdu stays Roman Urdu
            urdu = ai.hear(audio, "", self.cfg, language="ur")
            body = planner.as_spoken(sentence, urdu[0] if urdu else "", body, self.cfg)
        self.make_agent()
        self.state = "agent"
        self.ui.set(mood="think", bubble=f"Writing to {contact}... (Esc to stop)")
        problem, chat = self.agent.write_whatsapp(contact, body)
        if turn != self.turn:
            return
        if problem:
            self.reply(problem, mood="sad", follow_up=True)
            return

        def send() -> None:
            sent = self.agent.send_whatsapp(chat)
            self.reply("Sent." if sent else "That chat isn't in front any more, so I didn't send it.",
                       mood="happy" if sent else "sad")

        self.ask_first(f"I typed to {chat}: {body}. Shall I send it?", send)

    def remember_created(self, path: Path) -> None:
        def undo() -> str:
            try:
                if path.is_dir():
                    path.rmdir()                              # only while it is still empty
                elif path.stat().st_mtime - made < 1:
                    path.unlink()                             # only a file you haven't touched since
                else:
                    return f"{path.name} was changed, so I left it."
            except OSError:
                return f"I couldn't remove {path.name}."
            return f"Removed {path.name}."
        made = path.stat().st_mtime
        if path.is_dir():
            self.remember(folder=str(path))
        self.undos = self.undos[-9:] + [undo]

    def open_session(self, t: str, app: str) -> None:
        self.make_agent()
        name = agent.session_name(t)
        name = name and (watch.closest(name, self.aware.names, [x["title"] for x in self.aware.sessions]) or name)
        if not name:
            win = windows.find(app)
            if win:
                windows.focus(win)
            self.reply(f"{app} is up. Which session?" if win else f"Which session, and is {app} open?", follow_up=True)
            return
        self.state = "agent"
        self.said = None
        self.ui.set(mood="think", bubble=f"Finding {name}... (Esc to stop)")

        turn = self.turn

        def work() -> None:
            self.local.turn = turn
            started = time.time()
            end = self.agent.open_session(app, name)
            log(f"Session shortcut took {time.time() - started:.1f}s: {'done' if end else 'not sure, asking the AI'}")
            if turn != self.turn:
                return
            if end is None:
                self.start_task(f"{t}. {app} is already in front; click the right item in its sidebar.", f"{t} in {app}")
            else:
                self.reply(end, mood="happy")

        threading.Thread(target=work, daemon=True).start()

    def first_heard(self, audio: np.ndarray, hint: str, mode: str) -> tuple:
        """(what Groq heard, None), or (None, what was understood here) when the internet takes longer than that."""
        done: queue.Queue = queue.Queue()
        threading.Thread(target=lambda: done.put(("net", ai.hear(audio, hint, self.cfg))), daemon=True).start()
        try:
            return done.get(timeout=PATIENCE)[1], None         # also None when Groq can't be reached: then it is done here
        except queue.Empty:
            log("The internet is slow: understanding it here as well")
            self.ui.set(waits="wifi")
        said = super().transcribe
        self.confidence = None

        def here() -> None:
            try:
                done.put(("here", said(audio, mode)))
            except Exception as e:
                log(f"Understanding it here failed: {type(e).__name__}: {e}")
                done.put(("here", None))
        threading.Thread(target=here, daemon=True).start()
        for _ in range(2):
            who, got = done.get()
            if got is not None:
                return (got, None) if who == "net" else (None, got)
        return None, ""

    def transcribe(self, audio: np.ndarray, mode: str = "dictation") -> str:
        """Commands can use Groq's Whisper (faster and more accurate) if `cloud_speech` is on."""
        if mode == "command" and self.cfg.get("cloud_speech", False) and len(audio) > 4000 and np.abs(audio).max() > 0.003:
            self.last_audio = audio                      # kept only until the next command, for Roman Urdu messages
            names = ", ".join(self.aware.names[:12])        # so "opinion session" isn't written "opening session"
            heard, here = self.first_heard(audio, self.net_hint + (f"{', '.join(self.mine['words'][:12])}. " if self.mine["words"] else "") + (f"Claude sessions: {names}. " if names else "") + self.prompt, mode)
            if here is not None:
                return here
            if heard is not None:
                text, self.confidence = heard
                if leave.wants_quiet(text) and self.cap_words:      # a real "bye", heard by both
                    return text
                return "" if text.lower() in HALLUCINATIONS else text
        return super().transcribe(audio, mode)

    def do_steps(self, app: str, rest: str, whole: str) -> None:
        """Bring up the app named first, then carry out what was said after it."""
        running = windows.find(app)
        if not (running and windows.focus(running)):
            if not self.open_thing(app):
                self.reply(f"Sorry, I couldn't open {app}.", mood="sad", follow_up=True)
                return
            end = time.time() + 10
            while time.time() < end and not windows.find(app):
                time.sleep(0.3)
            running = windows.find(app)
            if running:
                windows.focus(running)
        time.sleep(0.8)                              # let it be ready for typing or clicking
        log(f"Step 1 done ({app}); next: '{rest}'")
        if re.match(VERBS, rest):
            self.task(rest)
        elif commands.parse(f"open {rest}", self.cfg).kind in ("app", "shortcut", "url"):
            self.task(f"open {rest}")
        else:
            self.start_task(whole)                   # anything else: work it out with the cursor

    def tell_session(self, name: str, message: str) -> None:
        name = watch.closest(name, self.aware.names, [x["title"] for x in self.aware.sessions]) or name
        self.make_agent()
        self.state = "agent"
        self.said = None
        self.ui.set(mood="think", bubble=f"Writing to {name}... (Esc to stop)")
        turn = self.turn

        def send() -> None:
            sent = self.agent.send_to_session(name)
            self.reply("Sent." if sent else "That session isn't in front any more, so I didn't send it.",
                       mood="happy" if sent else "sad")

        def work() -> None:
            self.local.turn = turn
            problem = self.agent.write_to_session(name, message)
            if turn != self.turn:
                return
            if problem:
                self.reply(problem, mood="sad", follow_up=True)
            else:
                self.ask_first(f"I typed it into {name}: {message}. Shall I send it?", send)

        threading.Thread(target=work, daemon=True).start()

    def open_thing(self, name: str) -> bool:
        action = commands.parse(f"open {name}", self.cfg)
        return action.kind != "unknown" and commands.run(action)

    def stop_task(self) -> None:
        if self.agent is not None and self.agent.running:
            self.agent.stop.set()
            log("Cursor task stopped by you")

    def _filter(self, msg, data):
        if 0xAD <= data.vkCode <= 0xAF and self.ui.left.on and self.ui.signals.take(data.vkCode, msg in (0x100, 0x104)):
            self.listener.suppress_event()                     # shown on the left notch, without Windows' own pop-up
        if data.vkCode == 0x1B and not data.flags & 0x10:       # your own Esc, not one he pressed
            self.stop_task()
            self.ui.set(circle=False)
        if data.vkCode == self.command_vk and not data.flags & 0x10 and self.pestering(msg in (0x100, 0x104), time.time()):
            return True
        if data.vkCode == self.command_vk and msg in (0x101, 0x105) and not data.flags & 0x10 and not self.cancelled:
            count, last = self.taps                          # two quick taps: keep listening
            now = time.time()
            short = now - self.held_since < 0.25
            self.taps = (count + 1 if short and now - last < 0.5 else int(short), now)
            if self.taps[0] == 2:
                self.taps = (0, 0.0)
                self.jobs.put(("keep", None, None))
        elif msg in (0x100, 0x104) and data.vkCode != self.command_vk:
            self.taps = (0, 0.0)
            if self.held == self.command_vk and self.presses:       # Right Ctrl + C and the like is honest work
                self.presses.pop()
        return super()._filter(msg, data)

    def pestering(self, down: bool, now: float) -> bool:
        """Somebody plays with Right Ctrl: 5 presses in 6 seconds, or 8 in 25 with nothing said. True: this press doesn't count."""
        if now < self.key_off:
            if down:                                           # still at it: until the key has been left alone
                self.key_off = max(self.key_off, now + 20)
            return True
        if down and self.held is None:
            self.presses = [x for x in self.presses if now - x < 25] + [now]
            if len(self.presses) >= 8 or sum(now - x < 6 for x in self.presses) >= 5:
                last, times = self.scolded
                self.scolded = (now, times + 1 if now - last < 600 else 1)
                self.presses, self.taps, self.key_off = [], (0, 0.0), now + (20 if self.scolded[1] == 1 else 60)
                self.jobs.put(("call", None, self.scold))
                return True
        return False

    def scold(self) -> None:
        """Told once; whoever goes on pressing gets nothing at all."""
        log("Right Ctrl pressed again and again: ignored for a while")
        self.cap, self.keep, self.following, self.expect = None, False, False, None
        self.voice.stop()
        self.said = None
        self.reply("Please stop playing with that key. It's quite annoying. I'm ignoring it for a while." if self.scolded[1] == 1 else
                   "That key again? Really annoying. It's off until you leave it alone for a minute.", mood="sad", then_sleep=True)

    def ignore(self) -> None:
        """Not meant for him: do nothing, but show what was heard."""
        if self.on_phone():                           # on the phone you always mean him
            self.reply("I didn't get that. Can you say it another way?", mood="sad")
            return
        said, self.said = self.said, None
        log(f"Ignored: '{said}'")
        if self.following and self.strays < 2:        # a cough or a voice in the room doesn't end the conversation
            self.strays += 1
            if self.old_sheet:
                self.ui.set(sheet=self.old_sheet)
            self.start_capture(follow=True)
            return
        self.rest()
        if said:
            self.state = "idle"
            self.ui.set(bubble=f'Heard: "{said}" (ignored)')
            threading.Timer(3.0, lambda: self.ui.set(bubble=None) if self.state == "idle" else None).start()

    def remember(self, **kw) -> None:
        self.mem.update(kw)
        try:
            MEMORY.write_text(json.dumps(self.mem, indent=2), encoding="utf-8")
        except OSError as e:
            log(f"Could not save memory: {e}")

    def task(self, heard: str) -> None:
        text = re.sub(r"^\W*(?:(?:hey|hi|ok|okay)\W+)?(?:" + "|".join(map(re.escape, self.wake_words)) + r"|buddie|buddy|bud|" + SOUNDS_LIKE + r")\b\W*",
                      "", heard.strip(), flags=re.I)
        text = re.sub(r"^(?:(?:no|stop|wait)\b\W*){2,}", "", text, flags=re.I)      # "no no no, open Chrome"
        # "get a drop of Buddy, repeat that": what matters comes after the name
        text = after_name(text)
        # misheard words: repaired from the meaning of the sentence, unless it is already a clear command
        text = hearing.fix(text, self.cfg)
        clear = commands.parse(text, self.cfg)
        quick = re.match(r"(?:open|switch to|go to)\b", commands.normalize(text)) is not None and (
            windows.find(re.sub(r"^(?:open|switch to|go to)\b", "", commands.normalize(text))) is not None
            or re.search(r"\b(?:session|chat|conversation)\b", text, re.I) is not None)
        clear = quick or clear.kind in ("keys", "lock", "type")  # nothing to repair, or text you want typed as is
        fixed = text if clear or self.planning() else hearing.fix(text, self.cfg, whole=True)
        if fixed != text:
            log(f"Understood as: '{fixed}'")
        fixed = writing.despell(fixed)                     # "named plan, p-lan" is one name
        again = re.split(r"[\s,.]*\b(?:no[\s,]+wait|wait[\s,]+no|sorry[\s,]+i meant|actually[\s,]+no)\b[\s,.]*", fixed, flags=re.I)
        if len(again) > 1 and re.match(VERBS, commands.normalize(again[-1])):     # "open Spotify, no wait, open Discord"
            fixed = again[-1]
        if not self.pending and not self.expect:
            if not self.options:
                fixed = self.put_right(fixed, lambda rest: re.match(REQUEST, commands.normalize(rest)) is not None)
            fixed = asked_again(fixed)
        heard_words, text = hearing.fix(heard.strip(), self.cfg), fixed
        t = commands.normalize(text)
        self.said = (fixed if fixed != heard_words and fixed.lower() not in heard_words.lower() else heard_words) or None
        log(f"Task heard: '{heard}'")
        if heard.strip():
            self.presses = []                     # the key was for talking
        asked, self.awaiting_folder = self.awaiting_folder, None
        if t and asked and time.time() - asked[0] < 40:
            if re.fullmatch(r"(?:no|nothing|cancel|never ?mind|stop|forget it)", t):
                self.reply("Okay, no folder.", follow_up=True)
                return
            name = re.sub(r"^\W*(?:(?:create|make)(?: a)?(?: new)? )?(?:(?:the )?folder )?(?:(?:named|called|name it|"
                          r"call it|it'?s name is|the name is|it'?s)\b)?\W*", "", text.strip(), flags=re.I)
            text = f"create a folder named {name} in {asked[1]}"
            t = commands.normalize(text)
        if not t:
            self.said = None
            if self.following:                   # just noise after an answer: stay quiet
                self.ignore()
            elif heard:  # only the name: ask what they want and keep listening
                self.reply("Yes?", mood="listen", follow_up=True)
            else:
                self.reply("I didn't catch that.", mood="sad", follow_up=True)
            return

        if self.ring_request(t):                  # the alarm rings: whatever you say stops it
            return
        if self.show_request(text, t):            # "watch me", "done", "do the monthly report"
            return
        self.asked_now = (time.time(), text) if not self.pending and not self.expect else None
        if self.net_request(t):                   # which Wi-Fi to join: needs no internet
            self.pending = self.expect = self.options = None
            return

        # ---- "bye", "leave me alone", "shut up": not a word back
        if leave.wants_quiet(text) and not (self.expect and self.expect[2]):
            self.leave_you_alone(text)
            return
        if not self.pending and not self.expect and leave.ABOUT_HIM.search(t) and not self.on_phone() and (self.following or len(t.split()) > 14 or self.desk.mic_taken()):
            log("You are talking about him, not to him: quiet")
            self.said = None
            self.dismiss()
            return

        self.old_sheet = self.ui.sheet if self.following else None
        self.ui.set(sheet=None)                   # a new request: the list from the last one goes

        # ---- an answer he asked for ("what would you like to know about it?")
        expect, self.expect = self.expect, None
        if expect and time.time() < expect[1]:
            expect[0](heard.strip() if expect[2] else text)
            return

        # ---- "two", "the second one": a tab from the pictures on show
        options, self.options = self.options, None
        if options and time.time() < options["until"] and self.option_answer(options, text):
            return

        flip, self.flip = self.flip, (t, time.time()) if FLIPS.fullmatch(t) else None
        if flip and self.flip and flip[0] == t and time.time() - flip[1] < 10 and not self.on_phone():
            self.flip = flip                                  # until he has answered, you are only repeating yourself
            log("The same again before he had answered: done once")
            if "voice" in t:
                self.voice_pick(self.voice.name)              # the one he is changing to already
            else:
                self.reply(self.last_said[0] if self.last_said and self.last_said[2] > flip[1] else "Done.", follow_up=True)
            return

        self.talked = (time.time(), text) if len(t.split()) > 1 else None

        # ---- answering "shall I?"
        pending, self.pending = self.pending, None
        if pending and time.time() - pending[1] < 60:
            if re.match(r"(?:yes|yeah|yep|yup|sure|do it|go ahead|okay|ok|correct|right|confirm)\b", t):
                pending[0]()
                return
            if re.match(r"(?:no|nope|don'?t|cancel|leave it|never ?mind|wrong|stop)\b", t):
                self.reply("Okay, I'll leave it.", follow_up=True)
                return
        if self.following and re.fullmatch(r"(?:no|nope|no thanks|no thank you|nothing|nothing else|that's all|thats all|"
                                           r"that's it|stop|okay|ok|thanks|thank you)", t):
            self.reply("Okay.", mood="happy", then_sleep=True)
            return

        if re.fullmatch(r"(?:undo|undo (?:that|it|the last (?:one|thing|action))|take (?:that|it) back|put it back)", t):
            self.undo()
            return
        if re.search(r"\b(?:morning briefing|brief me|my briefing|daily briefing|what'?s my day|how does my day look)\b", t) \
                or re.fullmatch(r"good morning(?: buddy)?", t):
            self.ui.set(bubble="Getting your briefing...")
            self.remember(briefed=datetime.now().strftime("%Y-%m-%d"))
            self.reply(brief.compose(battery_state(), self.mem.get("timers", []), more=self.day_ahead(datetime.now())), private=True)
            return
        if REPEAT.search(t):                                  # also an answer you cut off, and private ones
            last = self.last_said or (self.mem.get("reply") or "I haven't said anything yet.", False)
            self.reply(last[0], mood="awake", private=last[1])
            return
        if self.phone_asked(t):                               # "connect my phone"
            return
        fun = humor.asked(t)
        if fun is not None:                                   # "be more serious", "be funny again", "another one"
            if isinstance(fun, int):
                self.cfg["humour"] = fun
                self.remember(humour=fun)
                self.reply({0: "Okay, no more jokes.", 1: "Okay, fewer jokes.", 2: "Finally. I've been holding back."}[fun], follow_up=True)
                return
            if fun == "unfunny" or "joke" in t or self.last_said and self.last_said[0] in humor.LINES["joke"]:
                self.reply(humor.line("joke" if fun == "another" else "unfunny"), mood="laugh", follow_up=True)
                return
        if self.speed_request(t):                             # how fast the internet is
            log("Feature: network speed")
            return
        if self.clock_request(t):                             # the time elsewhere, "when it's 5 PM in London"
            log("Feature: world clock")
            return
        if self.clip_request(text, t):                        # "show my clipboard", "paste the second one"
            log("Feature: clipboard")
            return
        if self.visits_request(t):                            # who unlocked the laptop, "remember my face"
            log("Feature: unlocks")
            return
        if self.face_asked(t):                                # "follow my face", "stop following me"
            return
        if self.tab_request(t):                               # "the YouTube tab I have open", "close tab 2"
            return
        rest = self.same_tab(text, t)                         # "... on the same tab"
        if rest is None:
            return
        if rest != text:
            text, t = rest, commands.normalize(rest)
        if self.contact_request(text, t):                     # "learn my contacts", "what is Ali's number"
            return
        if self.paired_request(t):                            # "what's connected", "how much battery do my earbuds have"
            log("Feature: bluetooth")
            return
        if self.home_request(t):                              # "open the notch", "show my week", "mirror"
            log("Feature: open notch")
            return
        if self.lock_request(t):                              # "lock it in five minutes", "don't lock it"
            log("Feature: lock")
            return
        if self.picked_request(text, t):                      # "what does this mean", about what you marked or copied
            log("Feature: marked text")
            return
        if self.daily_request(text, t):                       # who you are, prayer, alarm, money, packing, what he couldn't do
            return
        if self.voice_request(t):                             # "only listen to me", "learn my voice"
            return
        if self.more_request(text, t):                        # deadlines, timetable, where you left off, what you taught him
            return
        fact = known.answer(t, datetime.now(), battery_text)   # time, date, battery: he reads them himself
        if fact:
            self.reply(fact, follow_up=True)
            return
        if self.find_place(text, t):                          # your folders, newest files and own pages: worked out here, at once
            return
        reading = messages.asked(t)
        if reading is not None:                               # how many messages came in and from whom, and how often he says so
            often = {} if isinstance(reading, bool) else {"message_minutes": reading}
            self.remember(count_messages=bool(reading), **often)
            self.reply("Okay, I won't tell you about your WhatsApp messages." if reading is False else
                       f"Okay. Every {messages.spoken(int(self.mem.get('message_minutes') or self.cfg.get('message_minutes', messages.EVERY)))} I'll tell you how many WhatsApp messages came in and from whom. I never read them out.")
            return
        colours = ambient.asked(t)
        if colours is not None:                               # the video's colours behind the notch
            self.remember(video_colours=colours)
            self.reply("Okay, I'll wear the colours of your videos." if colours else "Okay, I'll stay black.")
            return
        if WHATSAPP.search(t) and not re.match(r"(?:open|message|send|tell|write|text|reply|call|close|ask)\b", t):
            self.whatsapp_news(t)
            return
        if self.recall and LOOK_BACK.search(t):
            turn = self.turn
            def look_back() -> None:
                self.local.turn = turn
                try:
                    self.remembering(text)
                except Exception as e:
                    log(f"Looking back failed: {type(e).__name__}: {e}")
                    self.reply("Something went wrong while I was looking that up.", mood="sad")
            self.state = "think"
            threading.Thread(target=look_back, daemon=True).start()
            return
        if aware.asks_everything(t):
            self.whats_up(text)
            return
        if USAGE.search(t):
            self.reply(self.ui.usage.spoken())
            return
        if watch.asks_status(t) or watch.asks_about(t, self.aware.sessions):
            self.claude_status(t)
            return
        if re.fullmatch(r"(?:be quiet|quiet mode|don'?t disturb(?: me)?|do not disturb(?: me)?|stop talking on your own)", t):
            self.remember(quiet=True)
            self.reply("Okay, I won't speak up until you say I can talk.", follow_up=False, then_sleep=True)
            return
        if re.fullmatch(r"(?:you can (?:talk|speak)(?: again| now)?|quiet mode off|speak up again)", t):
            self.remember(quiet=False)
            self.reply("Thank you. I'll speak up again.", follow_up=True)
            return

        if self.extra(text):                                 # lists, notes, writing, music, his looks...
            return

        # ---- "tell the opinion session to ...": typed into that Claude session, sent only after you say yes
        m = re.match(r"(?:(?:can|could) you )?(?:please )?(?:tell|message|ask) (?:the |my )?(?:claude )?(.+?) (?:session|chat)\b"
                     r"[\s,]*(?:(?:to|that|and say)\b)?\s*(.+)$", text.strip(), flags=re.I)
        if m and self.cfg.get("cursor_control", True):
            self.tell_session(m.group(1).strip(), m.group(2).strip())
            return

        # ---- "open Chrome and ...": first the app, then the rest as its own request
        dangling = r"(?:[\s,.]+(?:and then|and|then|also))+[\s,.]*$"         # "open Chrome, and..." cut short
        t, text = re.sub(dangling, "", t), re.sub(dangling, "", text, flags=re.I)
        steps = None if self.planning() else split_steps(t, self.cfg)
        if steps:
            self.do_steps(*steps, whole=text)
            return

        # ---- things that need the last message
        if re.search(r"\bdid you (?:create|make)\b.*\bfolder\b|\byou remember\b.*\bfolder\b", t):
            made = self.mem.get("folder")
            self.reply(f"The last folder I made is {Path(made).name}." if made else "I haven't made a folder yet.",
                       follow_up=True)
            return
        if re.search(r"\bwhat did i (?:just )?(?:say|ask|tell)\b|\bmy last (?:message|question|command)\b", t):
            last = self.mem.get("heard")
            self.reply(f"You said: {last}" if last else "You haven't asked me anything yet.", follow_up=True)
            return
        if re.fullmatch(r"(?:open|show)(?: me)? (?:it|that|that folder|the folder)", t) and self.mem.get("folder"):
            os.startfile(self.mem["folder"])
            self.reply("Opening it.", follow_up=True)
            return
        if re.fullmatch(r"(?:again|do (?:it|that) again|one more time|once more|repeat (?:the )?(?:last )?command)", t) \
                and self.mem.get("command"):
            text = self.mem["command"]
            t = commands.normalize(text)
        m = re.fullmatch(r"(?:(?:search|play|show|find)(?: me)? )?(?:(?:it|that|the same) )?on (youtube|google)", t)
        if m and self.mem.get("query"):
            text = f"{'youtube' if m.group(1) == 'youtube' else 'search'} {self.mem['query']}"
            t = text.lower()
        self.remember(heard=text)

        # ---- anything to be done on the laptop: worked out from the meaning, not from fixed phrases
        quick = commands.parse(text, self.cfg).kind in ("keys", "lock") and len(t.split()) <= 3
        local = re.search(r"\b(?:camera|webcam|screen\b(?!.*\b(?:time|timeout|off|on for)\b)|monitor|display|remind|timer|alarm)\b"
                          r"|\bwhat(?:'s| is| apps?| am i)\b.*\b(?:open|running|looking|doing|holding)\b|^come back$", t)
        one = commands.parse(text, self.cfg)                 # "open Chrome": sure already, and the free plan is limited
        plain = re.match(r"(?:open|launch)\b", t) and len(t.split()) <= 4 and one.kind in ("app", "shortcut", "url") \
            and not re.search(r"\b(?:and|then|aur|session|chat)\b", t)
        if not quick and not local and not plain and self.planning():
            self.plan_and_do(text, t)
            return
        self.rules(text, t)

    def find_place(self, text: str, t: str) -> bool:
        """"The screenshot folder", "check my latest screenshot", "my profile on GitHub". Never a question, never a guess."""
        name = pages.told(text)
        if name:
            pages.learn(*name)
            self.reply(f"Got it. I'll open {name[1]} on {pages.NAMES.get(name[0], name[0].title())} from now on.")
            return True
        page = pages.asked(t)
        if page:
            tabs.open_url(page[0])
            self.did.append((time.time(), text, page[1]))
            self.reply(page[1])
            return True
        earlier = next((x for q, _, when in reversed(self.asked) if time.time() - when < 90 and (x := places.newest_asked(commands.normalize(q)))), None)
        newest, folder = places.newest_asked(t), places.folder_asked(t)
        if not newest and folder and earlier:                  # "it's in a folder named screenshot", after his question
            newest = (earlier[0], None, earlier[2])
        if newest:
            self.asked = []
            what, place, look = newest
            path = places.newest(what, place)
            if not path:
                self.reply(f"I can't find a {what}{' in ' + place if place else ''} on this laptop.", mood="sad")
                return True
            log(f"Newest {what} found ({'looking at it' if look else 'opening it'})")
            said = actions.open_path(path)
            self.did.append((time.time(), text, said))
            if look and path.suffix.lower() in files.KINDS["picture"]:
                self.background(f"Looking at your latest {what}...", lambda: self._describe(
                    path, f"This is the newest {what} on the user's laptop (a saved picture, not the live screen). They said: {text}. Tell them what it shows."))
            elif look and path.suffix.lower() in files.KINDS["document"]:
                self.background(f"Reading {path.stem[:40]}...", lambda: self._sum_file(path))
            else:
                self.reply(f"Here's your latest {what}." if path.suffix.lower() in files.SAFE else said)
            return True
        if folder:
            said = places.show(folder)
            if not said and not re.search(r"\b(?:folder|directory)\b", t):
                return False
            self.asked = []
            self.did.append((time.time(), text, said or f"no folder called {folder}"))
            self.reply(said or f"I can't find a folder called {folder} on this laptop.", mood="happy" if said else "sad")
            return True
        return False

    def rules(self, text: str, t: str) -> None:
        """The built-in phrases: used for instant commands, and when the planner can't be reached."""
        # ---- how long the screen stays on: set directly, no clicking
        asked_minutes, self.awaiting_screen = time.time() - self.awaiting_screen < 30, 0.0
        if power.about_screen_timeout(t) or asked_minutes and power.minutes_in(t + " minutes") is not None:
            self.screen_timeout(t, asked_minutes)
            return

        # something to open *inside* an app needs the cursor, not just a launch
        if self.cfg.get("cursor_control", True) and re.match(r"(?:open|start|create|go to|show me|show|switch to)\b", t) \
                and re.search(r"\b(?:session|chat|conversation)\b", t):
            if re.match(r"(?:start|create)\b|.*\bnew (?:session|chat|conversation)\b", t):
                self.start_task(t)
            else:
                self.open_session(t, "Claude")
            return

        # ---- what is open right now: asked straight from Windows, no AI
        if re.search(r"\b(?:what|which)(?: apps?| programs?| windows?)?(?: all)? (?:is|are|do i have) (?:currently )?"
                     r"(?:open|opened|running)\b", t) or re.fullmatch(r"(?:what's|whats|what is) open(?: right now)?", t):
            self.reply(windows.summary(), follow_up=True)
            return
        m = re.fullmatch(r"(?:is|are) (.+?) (?:already )?(?:open|opened|running)", t)
        if m:
            self.reply(f"Yes, {m.group(1)} is open." if windows.find(m.group(1)) else f"No, {m.group(1)} is not open.",
                       follow_up=True)
            return
        m = re.fullmatch(r"(?:open|switch to|go to|show me|show|bring up) (?:the |my )?(.+?)(?: app| application| window)?", t)
        running = windows.find(m.group(1)) if m else None
        if running and windows.focus(running):          # already open: switch, don't launch it again
            self.reply(f"{running['app']} is up.", mood="happy", follow_up=True)
            return

        job = re.match(r"(?:(?:can|could) you )?(?:(?:control|use|take control of|take over) (?:my |the |your )?"
                       r"(?:own )?(?:cursor|mouse|computer|laptop|screen)|take control)\b[ ,.]*(?:and |to )?(.*)$", t)
        click = re.match(r"(?:double )?click(?: on)? (.+)$", t)
        if (job or click) and self.cfg.get("cursor_control", True):
            task = (job.group(1) if job else f"click {click.group(1)}").strip()
            if not task:
                self.reply("What should I do with the cursor? Say: use the cursor to, then the task.", follow_up=True)
                return
            self.start_task(task)
            return

        if self.reminder_request(t):
            return

        # ---- the laptop camera: one photo, only when asked
        if self.cfg.get("camera_look", True) and re.search(
                r"\b(?:camera|webcam)\b.*\b(?:see|look|show|there|front)\b|\b(?:see|look|check|use|open)\b.*\b(?:camera|webcam)\b"
                r"|\bwhat am i (?:holding|wearing)\b|\bcan you see me\b|^see me\b|\bhow do i look\b|^look at me\b|\bwhat(?:'s| is) in my hand\b", t):
            log("Looking through the camera")
            self.ui.set(bubble="Looking through your camera...")
            try:
                photo = camera.grab(self.cfg)
            except camera.TooDark:
                log("Camera picture is black")
                self.reply("I only see black. Is the camera cover closed, or is it very dark?", mood="sad", follow_up=True)
                return
            except OSError as e:
                log(f"Camera failed: {e}")
                self.reply("I can't open the camera. Another app may be using it.", mood="sad", follow_up=True)
                return
            ok, say = ai.look(text, photo, self.cfg, camera=True)
            if ok:
                self.remember(chat=(self.mem.get("chat", []) + [[text, say]])[-4:])
            self.reply(say, mood="happy" if ok else "sad", follow_up=True)
            return

        if self.cfg.get("screen_look", True) and re.search(
                r"\bon (?:my |the |this )?screen\b|\b(?:look at|see|read|check|describe) (?:at )?(?:my |the |this )screen\b"
                r"|\bwhat am i (?:looking at|doing|watching|reading)\b", t):
            log("Looking at the screen")
            self.ui.set(bubble="Looking at your screen...")
            ok, say = ai.look(text, screen.grab_active(), self.cfg, me=self.know.facts(text) + "\n" + self.aware.facts())
            if ok:
                self.remember(chat=(self.mem.get("chat", []) + [[text, say]])[-4:])
            self.reply(say, mood="happy" if ok else "sad", follow_up=True)
            return

        now = datetime.now()
        def own(kind: str, plain: str) -> str:
            return humor.line(kind) if humor.level(self.cfg) else plain
        small = [
            (r"^(?:go to sleep|sleep|goodbye|good bye|bye|bye bye|that's all|thats all|never mind|nevermind|cancel|"
             r"nothing|stop)(?: buddy)?$", lambda: (own("sleep", "Okay, going to sleep."), "happy", True)),
            (r"\bwhat time is it\b|^(?:tell me |what(?:'s| is) )?(?:the )?(?:current )?time(?: now| is it)?$",
             lambda: (f"It's {now.strftime('%I:%M %p').lstrip('0')}.", "happy", False)),
            (r"\bwhat day is it\b|^(?:tell me |what(?:'s| is) )?(?:the |today's |todays )?date(?: today)?$|^what(?:'s| is) today$",
             lambda: (f"Today is {now.strftime('%A')}, {now.day} {now.strftime('%B')}.", "happy", False)),
            (r"\b(?:my|laptop) battery\b|\bhow much battery\b|^(?:what(?:'s| is) )?(?:the )?battery(?: level| percentage| status)?$",
             lambda: (battery_text(), "happy", False)),
            (r"\b(?:who are you|what(?:'s| is) your name|your name|introduce yourself)\b",
             lambda: (own("name", "I'm Buddy, your assistant.").replace("Buddy", self.wake_words[0].title()), "happy", False)),
            (r"^(?:what can you do|help me|help)$",
             lambda: ("I can open and search things, send messages, write and fix text, keep your lists, notes and timers, "
                      "look at your screen, do research and run the music. Just ask.", "happy", False)),
            (r"^(?:wow|oh wow|oh my god|no way)(?: buddy)?$", lambda: (own("wow", "Quite something, isn't it?"), "surprised", True)),
            (r"^i love you(?: buddy)?$|^love you(?: buddy)?$", lambda: (own("love", "That's very kind of you."), "love", True)),
            (r"^you(?:'re| are) (?:so )?(?:cute|sweet|adorable)(?: buddy)?$", lambda: (own("cute", "You flatter me."), "shy", True)),
            (r"^you(?:'re| are) (?:so )?(?:stupid|useless|bad|dumb|slow|annoying)(?: buddy)?$", lambda: (humor.line("insult"), "sad", True)),
            (r"^i(?:'m| am) (?:so )?(?:sad|tired|upset|stressed)(?: today)?$", lambda: ("I'm sorry to hear that. Shall I put some music on, or remind you to take a break?", "sad", True)),
            (r"^(?:ha ha|haha|hehe|that's funny|that was funny)(?: buddy)?$", lambda: (own("laughed", "Glad you liked it."), "laugh", True)),
            (r"^(?:thank you|thanks|thank u|good job|well done|nice)(?: buddy)?$",
             lambda: (own("thanks", random.choice(["You're welcome.", "Any time.", "My pleasure."])), "happy", False)),
            (r"\bhow are you\b", lambda: (own("how", "Everything is running smoothly. What can I do for you?"), "happy", True)),
            (r"^(?:tell|give) me (?:a|another|one more) (?:jokes?|job|jug|choke|jock|yoke)$|^(?!.*\b(?:about|on|for|explain|remind|write|type|send|search|play|video)\b).*\b(?:joke|make me laugh|something funny)\b", lambda: (humor.line("joke"), "laugh", False)),
            (r"^(?:hi|hello|hey|yo|hiya|good (?:morning|afternoon|evening))(?: buddy| there)?$",
             lambda: (own("hello", "Hello. What can I do for you?"), "wave", True)),
        ]
        for pat, fn in small:
            if re.search(pat, t):
                say, mood, _ = fn()
                sleeping = pat == small[0][0]
                self.reply(say, mood=mood, follow_up=not sleeping, then_sleep=sleeping)
                self.sleep_requested = sleeping
                return

        if re.search(r"\b(?:can|cannot|can't|why)\b.*\b(?:create|make)\b.*\bfolders?\b", t):
            t = "create a folder"
            text = t
        action = commands.parse(text, self.cfg)
        if action.kind == "unknown" and action.target == "folder":
            where = re.search(r"\b(documents|downloads)\b", text, re.I)
            self.awaiting_folder = (time.time(), where.group(1).lower() if where else "desktop")
        # several steps in one sentence that no single command covers: do them with the cursor
        if action.kind == "unknown" and self.cfg.get("cursor_control", True) \
                and re.match(r"(?:open|go to|launch|start)\b.+\b(?:and|then)\b.+", t) \
                or action.say.startswith("Couldn't find an app") and re.search(r"\b(?:and|then) (?:\w+ )?(?:click|type|write|open|send|select|scroll)\b", t):
            self.start_task(text)
            return
        if action.kind == "unknown" and not action.target.startswith(("folder", "file")) \
                and not action.say.startswith("Couldn't find an app") and self.cfg.get("ai_answers", True):
            meant, self.local.meant = getattr(self.local, "meant", False), False
            if self.following and not meant and len(t.split()) < 3:    # a stray word or two: don't send it anywhere
                self.ignore()
                return
            if self.following and not meant and not re.match(r"(?:who|what|whats|what's|why|how|when|where|which|can|could|would|"
                                               r"is|are|was|were|do|does|did|will|should|tell|explain|give|and)\b", t) and not re.match(REQUEST, t):
                self.ignore()                                # sounds like other people or a video
                return
            if getattr(self.local, "chat", False) and len(t.split()) < 3:       # "now, now": nothing to answer
                self.reply("I didn't catch that. Say it again?", mood="sad")
                return
            history = self.mem.get("chat", [])[-4:]
            found = ""
            if self.recall:                                    # what was said before, so "and the other one?" makes sense
                self.recall.notes(self.mine)
                past = self.recall.recent(6, (time.time() - 1800, time.time())) + self.recall.search(text, ("talk", "note"), 3)
                known = {h[0] for h in history} | {text}
                found = aware.clean("\n".join(dict.fromkeys(f"- {x['title']}: {x['text'][:250]}" for x in past if x["title"] not in known)))
            ok, say = ai.ask(text, history, self.cfg, self.aware.facts(laptop=True) + self.tab_facts(t), before=found, knows=self.know.facts(text))
            log(f"Asked AI ({'answered' if ok else 'failed'})")
            if ok:
                self.remember(chat=(history + [[text, say]])[-4:])
            self.reply(say, mood="happy" if ok else "sad", follow_up=True)
            return
        unsure = self.confidence < float(self.cfg.get("ask_below", -0.75))
        closing = action.kind == "keys" and action.target == "close_window"
        if closing or unsure and (action.kind in ("folder", "lock", "type") or
                                  action.kind == "keys" and action.target == "new_tab"):
            what = {"folder": "make that folder", "lock": "lock the laptop", "type": f"type '{action.target}'"}.get(
                action.kind, "close this window" if closing else "open a new tab")
            self.ask_first(f"Do you want me to {what}?", lambda: self.perform(action, text, t))
            return
        self.perform(action, text, t)

    def perform(self, action: commands.Action, text: str, t: str) -> None:
        new_folder = action.kind == "folder" and not Path(action.target).exists()
        ok = action.kind != "unknown" and commands.run(action)
        if ok:
            self.remember_undo(action, new_folder)
        log(f"Command '{text}' -> {action.say} ({'ok' if ok else 'failed'})")
        if ok:
            self.remember(command=text)
            if "search: " in action.say:
                self.remember(query=action.say.split("search: ", 1)[1])
            if action.kind == "folder":
                self.remember(folder=action.target)
        elif self.following and len(t.split()) < 2:    # a stray word after an answer: ignore it
            self.ignore()
            return
        self.reply(friendly(action, ok), mood="happy" if ok else "sad",
                   follow_up=action.kind != "lock", then_sleep=action.kind == "lock")

    # ----------------------------------------------------------- ask first, and undo
    def ask_first(self, question: str, do) -> None:
        self.pending = (do, time.time())
        self.reply(question, mood="surprised", follow_up=True)

    def screen_timeout(self, t: str, asked: bool) -> None:
        minutes = power.minutes_in(t)
        numbers = re.findall(r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b", t)

        def apply() -> None:
            before = power.current()
            say = power.request(t, asked=asked)
            if say.endswith("?"):
                self.awaiting_screen = time.time()
            elif before and say.startswith("Done"):
                def back() -> str:
                    power.set_minutes(before[0], "ac")
                    power.set_minutes(before[1], "dc")
                    return f"Your screen timeout is back to {power.words(before[0])}."
                self.undos.append(back)
                say += " Say undo to put it back."
            self.reply(say, follow_up=True)

        if minutes is not None and (minutes == 0 or minutes > 60 or len(set(numbers)) > 1 or self.confidence < -0.75):
            length = "never turn off" if minutes == 0 else f"turn off after {minutes} minutes"
            self.ask_first(f"Should your screen {length}?", apply)
        else:
            apply()

    def remember_undo(self, action: commands.Action, new_folder: bool) -> None:
        def keys(target: str, times: int = 1):
            for _ in range(times):
                commands.run(commands.Action("keys", target, ""))

        undo = None
        if new_folder:
            def undo(path=Path(action.target)) -> str:
                try:
                    path.rmdir()                              # only ever removes it while it is still empty
                except OSError:
                    return f"{path.name} has things in it now, so I left it."
                return f"Removed the folder {path.name}."
        elif action.kind == "keys" and action.target in ("volume_up", "volume_down"):
            other = "volume_down" if action.target == "volume_up" else "volume_up"
            def undo() -> str:
                keys(other)
                return "Put the volume back."
        elif action.kind == "keys" and action.target in ("mute", "play_pause"):
            def undo(target=action.target) -> str:
                keys(target)
                return "Undone."
        elif action.kind == "type" or action.kind == "keys" and action.target == "new_tab":
            front = next((w["title"] for w in windows.open_windows() if w["active"]), "")
            combo = "z" if action.kind == "type" else "w"
            def undo(title=front, key=combo) -> str:
                now = next((w["title"] for w in windows.open_windows() if w["active"]), "")
                if key == "z" and now != title:
                    return "You're in a different window now, so I left it."
                Hands().press("ctrl+" + key)
                return "Undone."
        if undo:
            self.undos = self.undos[-9:] + [undo]

    def undo(self) -> None:
        if not self.undos:
            self.reply("There's nothing I can undo.", follow_up=True)
            return
        self.reply(self.undos.pop()(), follow_up=True)

    # ----------------------------------------------------------- talking / sleeping
    def claude_status(self, t: str | None = "", *_) -> None:
        """What every Claude session is doing, read from this PC."""
        self.aware.refresh(now=True)
        t, sessions = t or "", self.aware.sessions
        says = {"asking": "needs your answer", "working": "working now", "quiet": "gone quiet", "done": "finished"}
        rows = []
        for x in (watch.named(t, sessions) or sessions)[:8]:
            when = "" if x["state"] == "working" else ", " + watch.ago(x["quiet"])
            rows.append((f"{x['title']}: {says[x['state']]}{when}",
                         lambda name=x["title"]: self.open_session(f"open the session named {name}", "Claude"), None))
            if x["state"] in ("working", "asking") and x["doing"]:
                rows.append((x["doing"][:64], None, None))
        if rows:
            self.ui.set(sheet={"title": "Claude sessions", "rows": rows, "buttons": []})
        picked = (watch.named(t, sessions) or [x for x in sessions if x["state"] != "done"] or sessions)[:4]
        self.ui.set(mood="think", bubble="Checking your sessions...")
        facts = "\n\n".join(f"Claude session \"{x['title']}\" {watch.WORDS[x['state']]}, last activity {watch.ago(x['quiet'])}.\n"
                            + aware.clean(watch.details(x["path"])) for x in picked)
        say = facts and ai.about_laptop(
            self.mem.get("heard") if not t else t, facts, self.cfg,
            "These are Claude Code sessions: an AI doing work the user asked for. Say what the work is about and how far it is, in "
            + ("one or two short sentences." if len(picked) == 1 else "one short sentence for each session, by its name."))
        if say:
            self.remember(chat=(self.mem.get("chat", []) + [[t, say]])[-4:])
        self.reply(say or watch.summary(t, sessions), private=True)

    def whatsapp_news(self, t: str) -> None:
        """Your recent chats, read from the window on this laptop. Nothing is opened, marked as read or sent anywhere."""
        self.ui.set(mood="think", bubble="Checking WhatsApp...")
        found = whatsapp.recent(self.ui.base)
        if found is None:
            self.reply("I couldn't bring up WhatsApp.", mood="sad")
            return
        if not found:
            self.reply("WhatsApp is up, but I can't read the chats. Is it still loading, or asking you to log in?", mood="sad")
            return
        who = lambda c: c["name"] or "a chat with an Urdu name"
        said = re.sub(r"[^a-z0-9]", "", t)
        one = next((c for c in found if any(len(w) > 3 and w in said for w in re.findall(r"[a-z]+", c["name"].lower()))), None)
        fresh = [c for c in found if c["unread"]]
        self.ui.set(sheet={"title": f"WhatsApp: {len(fresh) or 'no'} unread", "buttons": [], "stay": 40, "rows": [
            (f"{'● ' if c['unread'] else ''}{c['name'] or '(Urdu name)'}, {c['when']}"[:90], None, None) for c in found]})
        names = lambda cs: messages._and([who(c) for c in cs])       # only who and when: what they wrote is for your eyes in WhatsApp
        if one:
            say = f"{'There is something unread' if one['unread'] else 'Nothing new'} from {who(one)}. The last message was at {one['when']}."
            say = say.replace("at yesterday", "yesterday") if not one["when"][:1].isdigit() else say
        elif fresh:
            say = f"You have new messages in {len(fresh)} chat{'s' if len(fresh) > 1 else ''}: {names(fresh[:5])}" + (f", and {len(fresh) - 5} more." if len(fresh) > 5 else ".")
        else:
            say = "Nothing new on WhatsApp."
        self.reply(say, private=True)

    def laptop_now(self) -> str:
        s, power = self.desk.state, battery_state()
        bars, name = s.get("net"), s.get("netname") or ""
        net = "no internet connection" if bars == -1 else f"internet through a cable ({name})" if bars == 9 else \
            f"connected to the Wi-Fi \"{name}\", signal {bars} of 5" if bars is not None else "internet unknown"
        song = self.desk.song()
        return "; ".join(x for x in (
            f"the laptop itself: {datetime.now():%A %H:%M}", net,
            power and f"battery {power[0]} percent, {'plugged in' if power[1] else 'on battery'}",
            s.get("volume") is not None and f"volume {s['volume']}{' (muted)' if s.get('muted') else ''} through {s.get('output') or 'the speakers'}",
            s.get("brightness") is not None and f"brightness {s['brightness']}",
            song and f"{'playing' if song[2] else 'paused'}: {song[0]} {song[1]}".strip()) if x)

    def whats_up(self, question: str, at: str = "everything") -> None:
        """What is going on: all open windows, or the one thing asked about. Looked at now, not remembered."""
        self.ui.set(mood="think", bubble="Having a look...")
        self.aware.refresh(now=True)
        if at.lower() != "everything":
            title = watch.closest(at, [x["title"] for x in self.aware.sessions])
            if title:
                at = title
                self.claude_status(f"{at}: {question}")
                return
        wins = self.aware.windows
        if at.lower() != "everything":
            want = re.sub(r"[^a-z0-9]", "", at.lower())
            wins = [w for w in wins if want and want in re.sub(r"[^a-z0-9]", "", (w["app"] + w["title"]).lower())] or wins
        # chats are never sent as a picture: of WhatsApp only the name goes along
        shown = [w for w in wins if not windows.user32.IsIconic(w["hwnd"]) and "whatsapp" not in (w["app"] + w["title"]).lower()]
        photo, there = screen.grab_windows([w["hwnd"] for w in shown])
        facts = "\n".join(f"Window {n + 1}: {next(w['app'] + ': ' + self.aware.named_title(w) for w in shown if w['hwnd'] == h)}"
                          for n, h in enumerate(there)) + "\nEverything that is open:\n" + self.aware.facts(trail=True, laptop=True) + "\n" + self.know.facts(question)
        ok, say = ai.look(question, photo, self.cfg, facts=facts) if photo else (False, "")
        log(f"Looked at {len(there)} windows ({'answered' if ok else 'from their names'})")
        if not ok:                                           # the free looks are used up, or everything is minimised
            say = ai.about_laptop(question, facts, self.cfg, "One short sentence for each window or session.") or windows.summary()
        self.remember(chat=(self.mem.get("chat", []) + [[question, say]])[-4:])
        self.reply(say, private=True)

    def announce(self, text: str, mood: str, private: bool = False, silent: bool = False, stay: float = 0, ask: bool = False) -> None:
        """Something he says on his own. Private things (mail, calendar) stay out of the log, memory and online voice.
        `stay`: only shown, and gone after that many seconds. `ask`: a question; he listens afterwards."""
        if self.hushed:                                       # you sent him away
            log("Kept to himself: you asked for silence")
            return
        self.turn += 1
        self.local.turn = self.turn
        self.state, self.announcing = "reply", not ask
        self.said, self.saying = None, text.lower()
        log(f"Announced ({mood}): {'(private)' if private else text}")
        self.follow_up, self.sleep_after, self.sleep_requested = ask, not ask, False
        silent = silent or self.desk.mic_taken()             # you are dictating or in a call: only show it
        if not silent:
            self.sfx.play(mood if mood in SOUND_DEFS else "listen")
        self.ui.set(mood=mood, bubble=text, effect="hop")
        if stay:
            turn = self.turn
            threading.Timer(stay + 0.4, lambda: self.rest() if self.turn == turn and self.state == "reply" else None).start()      # 0.4: opening
        elif silent or not self.cfg.get("speak_replies", True) or self.mine["look"].get("silent"):
            threading.Timer(8.0, self._speech_done).start()
        else:
            self.say_timer = threading.Timer(0.5, self.voice.say, args=(text, mood, private))
            self.say_timer.start()

    def reply(self, text: str, mood: str = "happy", follow_up: bool | None = None, then_sleep: bool = False,
              speak: bool | None = None, private: bool = False) -> None:
        if getattr(self.local, "turn", self.turn) != self.turn:      # you cut him off: this answer is stale
            return
        if getattr(self.local, "collect", None) is not None:          # one of several steps: said together at the end
            self.local.collect.append(text)
            return
        if follow_up is None:                                         # after any answer he listens for the next question
            follow_up = not then_sleep
        if self.keep:
            follow_up, then_sleep = True, False
        remote = self.on_phone()
        if remote:                                                    # the answer goes to your phone: nothing aloud here
            follow_up, then_sleep, speak = False, True, False
            self.phone_reply(text, private)
        self.strays, self.announcing = 0, False
        self.note_missed(text, mood, private)
        self.state = "reply"
        if not private and not then_sleep and not self.pending:
            text = humor.aside(text, mood, self.said or (self.talked or (0, ""))[1], self.cfg)
        if mood == "happy":
            mood = feeling(self.said or self.mem.get("heard"), text, mood)
        self.saying = text.lower()
        if not text.startswith("Okay") and len(text) > 12:
            self.last_said = (text, private, time.time())                          # kept in memory only, for "repeat that"
        log(f"Reply ({mood}): {'(private)' if private else text}")
        if self.recall and self.talked:
            threading.Thread(target=self.recall.talk, args=(*self.talked, None if private else text), daemon=True).start()
        self.follow_up = follow_up
        self.sleep_after = then_sleep
        self.sleep_requested = False
        if mood != "wave" and text != "Okay." and not private:
            self.remember(reply=text)
        if not remote:
            self.sfx.play({"wave": "happy"}.get(mood, mood if mood in SOUND_DEFS else "listen"))
        said, self.said = self.said, None
        self.ui.set(mood=mood, bubble=f'You: "{said}"\n\n{text}' if said else text, effect={"happy": "hop", "wave": "hop", "sad": "shake", "surprised": "hop",
                            "laugh": "bounce", "love": "hop"}.get(mood))
        if speak is None:
            speak = bool(self.cfg.get("speak_replies", True)) and not self.mine["look"].get("silent")
        if speak:
            # let the little sound finish first, then talk
            self.say_timer = threading.Timer(0.35, self.voice.say, args=(text, mood, private))
            self.say_timer.start()
        else:
            threading.Timer(1.6 if len(text) < 40 else min(12, 2 + len(text) / 18), self._speech_done).start()

    def _speech_done(self) -> None:
        self.flip = None                                     # he answered: now "change your voice" means change it back
        self.ui.set(talking=False)
        if self.state != "reply":
            return
        if self.follow_up:
            self.follow_up = False
            time.sleep(0.4)
            if self.desk.mic_taken() or self.plays():         # you are dictating or in a call, or he just started a video for you
                self.rest()
                return
            self.start_capture(follow=True)
        elif self.sleep_after:
            done = self.go_sleep if self.sleep_requested else self.rest
            threading.Timer(2.0, lambda: done() if self.state == "reply" else None).start()

    def plays(self) -> bool:
        """You asked for music or a video, and there it is: no more questions now."""
        return bool(re.match(r"(?:\W*(?:buddy|okay|please|can you|could you|now|and))*\W*(?:play|resume|unpause|continue the (?:video|song|music))\b", str(self.mem.get("heard") or ""), re.I)) \
            and bool(self.desk.playing())

    def talking_together(self) -> bool:
        """You two are talking: other programs are turned down, so a video isn't taken for you."""
        if not self.cfg.get("lower_others", True) or self.turn == self.phone_turn or self.mic_elsewhere and not self.cap_by_hand:
            return False
        now = time.time()
        if self.cap is not None or self.state in ("listen", "hotkey") or self.voice.busy():
            self.together = now
            return True
        return self.state in ("think", "reply") and now - self.together < 6          # a long job: the music goes on meanwhile

    def rest(self) -> None:
        """Done with a task: stay awake and lively, still listening for the name."""
        self.state = "idle"
        self.phone_done()
        self.cap = None
        self.ui.set(mood="sleep" if self.mic_elsewhere else "awake", bubble=None)

    def go_sleep(self, quiet: bool = False) -> None:
        self.state = "sleep"
        self.phone_done()
        self.cap = None
        if not quiet:
            self.sfx.play("sleep")
        self.ui.set(mood="sleep", bubble=None)

    def click_say(self, words: str) -> None:
        """A button on the notch: the same as saying the words."""
        self.jobs.put(("click", None, words))

    def dismiss(self) -> None:
        """Clicked an answer away: stop talking and fold the notch back up."""
        self.turn += 1
        if self.say_timer:
            self.say_timer.cancel()
        self.voice.stop()
        self.follow_up = self.keep = False
        self.expect = None
        self.ui.set(talking=False)
        self.rest()

    def poke(self) -> None:
        """Clicked: wake up and listen. While he watches a job: it is finished."""
        if self.teaching:
            self.jobs.put(("call", None, self.teach_done))
        elif self.state == "agent":
            self.stop_task()
        elif self.state in ("sleep", "idle"):
            self.start_capture(by_hand=True)

    def quit(self) -> None:
        log("Buddy closed")
        back = threading.Thread(target=lambda: (ctypes.windll.ole32.CoInitializeEx(None, 0), self.lower.up(slowly=False)), daemon=True)
        back.start()
        back.join(1)
        self.voice.close()
        os._exit(0)


def running_for() -> float:
    """Seconds since this program was started, loading Python included."""
    k, times = ctypes.windll.kernel32, [ctypes.c_ulonglong() for _ in range(4)]
    k.GetProcessTimes.argtypes = [ctypes.c_void_p] + [ctypes.c_void_p] * 4
    k.GetProcessTimes(ctypes.c_void_p(-1), *(ctypes.byref(t) for t in times))
    return time.time() - (times[0].value / 1e7 - 11644473600)


def main() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except OSError:
        pass
    if not single_instance():
        log("Buddy (or the voice assistant) is already running.")
        return
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    # jump the queue when other programs keep the processor busy, so answers don't take a minute
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    k.SetPriorityClass(k.GetCurrentProcess(), 0x8000)  # ABOVE_NORMAL
    b = Buddy(cfg)
    threading.Thread(target=b.boot, daemon=True).start()
    log(f"Notch up {running_for():.1f}s after he was started")
    b.ui.run()


if __name__ == "__main__":
    main()
