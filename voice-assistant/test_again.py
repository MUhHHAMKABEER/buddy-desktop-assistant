"""Saying it again, and saying it your own way: "no, I told you to ...", a voice by any description, and the same request heard twice.

.venv/Scripts/python.exe test_again.py      (nothing is opened or played)
"""
import sys
import time
import types

import buddy
import commands
import extras

bad = total = 0


def check(name, got, want):
    global bad, total
    total += 1
    if got != want:
        bad += 1
        print(f"FAIL  {name}\n      got {got!r}\n      want {want!r}")


for said, want in {
    "No, I'm saying you to change your voice.": "change your voice.", "I told you to open Chrome": "open Chrome", "no no, I said open YouTube": "open YouTube", "I am telling you to move to the other screen": "move to the other screen",
    "I asked you to play a song": "play a song", "I want you to close this tab": "close this tab", "Buddy, I said pause the video": "pause the video", "what I said was search for cats": "search for cats", "no, I meant open the downloads folder": "open the downloads folder",
    "but I'm asking you to use the female voice": "use the female voice", "I already told you to mute it": "mute it",
    # left alone
    "I said hello to him": None, "I told you about my exam": None, "no": None, "open Chrome": None, "I want to learn Python": None, "I told Ali to open the door": None, "write I told you to open the door": None, "I need you": None, "tell Ali I said open the door": None,
}.items():
    check(said, buddy.asked_again(said), want or said)

VOICE = {"peter": "male", "pete": "male", "male": "male", "man": "male", "men": "male", "guy": "male", "boy": "male", "masculine": "male", "alan": "alan", "george": "george", None: None}
for said, want in {
    **dict.fromkeys(("we had a female voice", "we had a female voice for you and now it's not working", "use the female voice", "change to the female voice", "change your voice to female", "change your voice to a female voice", "switch to Anna's voice", "talk like a woman", "speak in a female voice",
                     "sound like a girl", "be a woman", "where is the female voice", "where did your female voice go", "bring back the female voice", "I want the female voice", "give me the female voice back", "female voice", "a female voice please", "can you use a lady voice", "do you have a female voice",
                     "turn on the female voice", "put the female voice on", "make your voice female", "make your voice like a woman", "I like the female voice more", "not the male voice, the female one", "use the female voice instead of the male voice", "I don't want the male voice", "stop using the male voice", "go back to the female voice",
                     "why are you not using the female voice", "set the voice to Anna", "your voice should be a woman", "I said the female voice"), "female"),
    **dict.fromkeys(("use the male voice", "change your voice to male", "talk like a man", "go back to the male voice", "Peter's voice", "use the voice of Peter", "I don't want the female voice"), "male"),
    "use Alan's voice": "alan", "speak like George": "george",
    **dict.fromkeys(("change your voice", "what is my voice note", "send a voice message to Anna", "call Anna", "search for female voice", "find a male voice actor", "type female voice", "write a story about a woman's voice", "who is that man", "open my voice recorder", "play the female voice song", "message Peter", "is the woman in the video famous",
                     "what does the man in this video say", "remind me to talk to the man", "generate a female voice", "turn up the volume", "be quiet", "talk to me", "the voice of the woman in the video", "speak louder", "speak in Urdu"), None)}.items():
    got = extras.voice_named(commands.normalize(buddy.asked_again(said)))
    check(said, "female" if got in ("female", "woman", "women", "girl", "lady", "feminine", "anna", "ana", "hannah") else VOICE.get(got, got), want)

# ---- heard twice before he has answered: done once. After he has answered: done again.
for said, once in {"change your voice": True, "switch voices": True, "pause": True, "pause the video": True, "play": True, "mute": True, "unmute it": True, "move to the other screen": True, "go to the other screen": True, "move chrome to the other screen": True,
                   "next tab": False, "volume up": False, "next": False, "scroll down": False, "play MrBeast": False, "use the female voice": False, "open chrome": False, "move to the right screen": False, "search for cats": False}.items():
    check(f"undoes itself: {said}", bool(buddy.FLIPS.fullmatch(commands.normalize(said))), once)


def him():
    b = buddy.Buddy.__new__(buddy.Buddy)
    b.did, b.said_, b.tried = [], [], 0
    b.mine, b.in_routine = {"routines": {}, "look": {}}, False
    b.voice = types.SimpleNamespace(name="peter", engine_name="peter")

    def use(name):
        b.voice.name = b.voice.engine_name = name
        b.did.append(name)
        return True
    b.voice.use = use
    b.background = lambda words, work: work()
    b._look = lambda say, **kw: (b.said_.append(say), b.mine["look"].update(kw))
    b.face_asked = b.tab_request = lambda t: False
    return b


b = him()
b.extra("change your voice")
check("changes to the female voice", (b.did, b.mine["look"]["voice"]), (["anna"], "anna"))
b.voice_pick(b.voice.name)                                    # what happens when he hears it twice
check("heard twice: stays", (b.did, b.mine["look"]["voice"]), (["anna"], "anna"))
b.extra("change your voice")
check("asked later: back", b.did, ["anna", "peter"])
b.extra("we had a female voice")
b.extra("use the female voice")
check("asked for what it already is: stays", b.did, ["anna", "peter", "anna"])
print(f"{total - bad}/{total} passed")
sys.exit(1 if bad else 0)
