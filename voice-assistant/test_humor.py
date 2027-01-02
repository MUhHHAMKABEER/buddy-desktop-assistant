"""His humour: never where it doesn't belong, never the same line twice in a row, and the switches by voice.

.venv/Scripts/python.exe test_humor.py      (nothing online)
"""
import random
import sys

import commands
import humor

bad = total = 0


def check(name, got, want):
    global bad, total
    total += 1
    if got != want:
        bad += 1
        print(f"FAIL  {name}\n      got {got!r}\n      want {want!r}")


for said, want in {**dict.fromkeys(("be more serious", "stop joking", "no more jokes", "stop making jokes", "stop being funny", "don't be funny", "turn off your humour", "enough jokes", "be serious", "can you be more professional", "stop with the jokes", "turn off the jokes"), 0),
                   **dict.fromkeys(("fewer jokes", "less jokes", "be a little less funny", "less humor"), 1), **dict.fromkeys(("be funny", "be funnier", "be more funny", "be funny again", "more jokes", "you can joke again", "use more humour", "turn on your humor", "have a sense of humour"), 2),
                   **dict.fromkeys(("another one", "tell me another joke", "one more", "one more joke", "next joke"), "another"), **dict.fromkeys(("that wasn't funny", "that's not funny", "you're not funny", "bad joke", "that was terrible", "worst joke ever"), "unfunny"),
                   **dict.fromkeys(("that was funny", "tell me a joke", "stop", "search for funny videos", "open funny cats", "stop the music", "no", "turn off the lights", "play something funny", "be quiet", "type a joke", "next", "be serious about my homework and open the lms", "are you serious"), None)}.items():
    check(said, humor.asked(commands.normalize(said)), want)

on, off, little = {"humour": 2}, {"humour": 0}, {"humour": 1}
humor.CHANCE, real = 1.0, humor.CHANCE
last = lambda: setattr(humor, "_last_aside", 0.0)
for say, heard, mood, funny in (("Opened youtube.com.", "open youtube", "happy", True), ("Timer set for 10 minutes.", "set a timer", "happy", True), ("Coming over.", "come here", "happy", True), ("You have 14 tabs open.", "how many tabs", "happy", True), ("Searching google for cats.", "search for cats", "happy", True),
                                ("Opened youtube.com.", "open youtube it's urgent", "happy", False), ("Opened youtube.com.", "I'm sad, open youtube", "happy", False), ("I couldn't open youtube.com.", "open youtube", "sad", False), ("Searching google for cancer symptoms.", "search for cancer symptoms", "happy", False),
                                ("Opened youtube.com. Which video?", "open youtube", "happy", False), ("Done.", "scroll down", "happy", False), ("You have three YouTube tabs open. Which number should I open?", "my tabs", "happy", False), ("Battery is at 80 percent.", "battery", "happy", False),
                                ("Battery is at 12 percent.", "battery", "happy", True), ("Battery is at 12 percent, and charging.", "battery", "happy", False), ("You have five tabs open.", "tabs", "happy", False), ("It's 02:03 PM right now.", "time", "happy", False), ("It's 02:03 AM right now.", "time", "happy", False),
                                ("It's 2:03 AM right now.", "time", "happy", True)):
    last()
    got = humor.aside(say, mood, heard, on)
    check(f"aside after: {say} ({heard})", (got.startswith(say), got != say), (True, funny))
    for cfg in (off, little):
        last()
        check(f"level {cfg}: {say}", humor.aside(say, mood, heard, cfg), say)
last()
check("not twice within minutes", [humor.aside("Coming over.", "happy", "", on) != "Coming over." for _ in range(5)], [True, False, False, False, False])
humor.CHANCE = real
random.seed(3)
for kind, lines in humor.LINES.items():
    got = [humor.line(kind) for _ in range(len(lines) * 6)]
    check(f"{kind}: all used before one comes back", [set(got[i:i + len(lines)]) == set(lines) for i in range(0, len(got), len(lines))], [True] * 6)
    check(f"{kind}: never twice in a row", any(a == b for a, b in zip(got, got[1:])), False)
every = [x for v in humor.LINES.values() for x in v] + [x for _, v in humor.ASIDES for x in v]
check("no titles, marks or odd letters", [x for x in every if not x.isascii() or "!" in x or " sir" in x.lower()], [])
check("nothing serious in his jokes", [x for x in humor.LINES["hello"] + humor.LINES["how"] if humor.serious(x)], [])
check("persona off", "No jokes" in humor.persona(off), True)
import buddy  # noqa: E402
for said, want in {**dict.fromkeys(("can you dance", "can you even sing", "would you rather be a phone", "do you ever sleep", "do you get bored", "can you drive a car", "do you have feelings", "can you beat me at chess", "could you be my friend", "are you smarter than chatgpt", "are you a robot", "what do you think of me", "how old are you"), True),
                   **dict.fromkeys(("can you run chrome", "can you run the tests", "can you open youtube", "can you close this tab", "could you send it", "can you run my program", "would you mute the laptop", "can you type hello", "dance", "are you connected to my phone", "are you following my face", "what do you think of this file", "are you listening"), False)}.items():
    check(f"talk, not a job: {said}", bool(buddy.TALK.search(said)), want)
for reason, want in {"I cannot understand the request to perform any action.": "Sorry, I didn't get that. What was it?", "The request is unclear.": "Sorry, I didn't get that. What was it?", "I cannot print files.": "I can't print files.", "I don't delete or buy things.": "I don't delete or buy things."}.items():
    check(reason, humor.human(reason), want)
print(f"{total - bad}/{total} passed")
sys.exit(1 if bad else 0)
