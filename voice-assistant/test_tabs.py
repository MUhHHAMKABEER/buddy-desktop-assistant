"""Your browser tabs and following your face: what sentences mean, which tab fits, which screen a head position belongs to.

.venv/Scripts/python.exe test_tabs.py      (no browser and no camera needed)
"""
import random
import sys

import commands
import follow
import tabs

bad = total = 0


def check(name, got, want):
    global bad, total
    total += 1
    if got != want:
        bad += 1
        print(f"FAIL  {name}\n      got {got}\n      want {want}")


def brief(t):
    w = tabs.parse(commands.normalize(t))
    if not w:
        return None
    return w["do"] + (" this" if w.get("this") else " others" if w.get("others") else "") + (" every" if w.get("every") else "") + \
        (f" {w['what']}" if w.get("what") else "") + (f" #{w['n']}" if w.get("n") else "") + (f" {w['way']:+d}" if "way" in w else "")


for said, want in {
    # the ones you said
    "and then, open, open, open my youtube tabs that I have already opened.": "open youtube", "open the YouTube tab that I have already opened": "open youtube",
    "Remove the last tab of YouTube.": "close youtube #-1", "I want you to remove the previous YouTube tab.": "close youtube",
    # opening
    "open my youtube tab": "open youtube", "go to the github tab": "open github", "switch to the gmail tab please": "open gmail", "show me the whatsapp tab": "open whatsapp",
    "take me back to the youtube tab": "open youtube", "can you open the linkedin tab for me": "open linkedin", "open youtube, I already have it open": "open youtube", "the youtube tab": "open youtube",
    "open the youtube that is already open": "open youtube", "open the already opened youtube tab": "open youtube", "open the tab about cats": "open cats", "open the plan lms tab": "open plan lms",
    "open the mr beast tab on chrome": "open mr beast", "bring up the chat gpt tab": "open chat gpt", "find my amazon tab": "open amazon", "I want to see my youtube tabs": "open youtube",
    "show me the youtube tabs that are open on chrome": "open youtube", "where is my github tab": "open github", "open the claude tab in the browser": "open claude",
    # by number and place
    "switch to tab 3": "open #3", "go to tab number two": "open #2", "open the third tab": "open #3", "tab five": "open #5", "the second tab": "open #2", "open the last tab": "open #-1", "open the second youtube tab": "open youtube #2",
    "next tab": "step +1", "go to the next tab": "step +1", "previous tab": "step -1", "switch to the other tab": "step +1",
    # listing
    "what tabs do I have open": "list", "which tabs are open": "list", "show my tabs": "list", "show me all my open tabs": "list", "list my tabs": "list", "which youtube tabs are open": "list youtube", "switch tabs": "list",
    "how many tabs do I have open": "count", "how many youtube tabs are open": "count youtube", "how many tabs are open on chrome": "count",
    # closing
    "close this tab": "close this", "close the tab": "close this", "close the current tab": "close this", "close the youtube tab": "close youtube", "close all the youtube tabs": "close every youtube", "close all tabs": "close every",
    "close tab 2": "close #2", "close the second youtube tab": "close youtube #2", "close the other tabs": "close others", "close all other tabs": "close others", "close everything except this tab": "close others", "close all tabs but this one": "close others",
    "reopen the closed tab": "reopen", "bring back the tab I closed": "reopen", "open the tab I just closed": "reopen", "restore the last closed tab": "reopen",
    # not about the tabs of the browser
    "open a new tab": None, "open a new tab on chrome": None, "open another tab": None, "open youtube in a new tab": None, "open youtube": None, "open chrome": None, "close chrome": None, "close the window": None,
    "click on the images tab": None, "search for cats on the same tab": None, "summarise this tab": None, "read this tab": None, "what is this tab about": None, "open the downloads folder": None, "open my claude session": None,
    "close it": None, "open the settings": None, "show my list": None, "show my notes": None, "how many screens do I have": None, "press tab": None, "what is going on on chrome": None, "open the table": None, "remind me to close the tabs": None,
    "type close the tab": None, "move chrome to the other screen": None, "open the file I already downloaded": None, "play the next song": None, "next": None, "open a tab": None, "in this tab": None,
}.items():
    check(said, brief(said), want)

# ---- questions, any wording
for said, want in {
    **dict.fromkeys(("Which YouTube tabs do I have open right now?", "what youtube tabs do i have open", "which youtube tabs are open right now", "do I have any YouTube tabs open", "are there any youtube tabs", "is there a youtube tab open", "show me the youtube tabs that are open right now",
                     "which tabs are from youtube", "which of my tabs are youtube", "what tabs do I have for YouTube", "list the youtube tabs", "tell me which youtube tabs I have open", "can you tell me what youtube tabs are open at the moment", "which tabs are for YouTube right now", "what are my youtube tabs",
                     "do I currently have youtube tabs open", "what are the youtube tabs that I have open right now", "which ones of my tabs are from YouTube", "do I have a youtube tab open", "what youtube tabs are still open", "give me the youtube tabs that are open"), "list youtube"),
    **dict.fromkeys(("how many youtube tabs do I have right now", "how many youtube tabs do I have open right now", "how many tabs of youtube are open at the moment", "tell me how many youtube tabs are open", "how many tabs from YouTube do I have open"), "count youtube"),
    **dict.fromkeys(("what tabs do I have open right now", "which tabs are open right now", "what are my open tabs", "tell me all my tabs", "do I have any tabs open"), "list"),
    "how many tabs do I have open right now": "count", "which github tabs are open": "list github", "are there any pdf tabs open": "list pdf", "do I have whatsapp tabs open": "list whatsapp",
    "which tab is playing music": None, "what does this tab say": None, "which tab is using memory": None, "what is the tab key": None, "what is this tab about": None, "what is happening on my tabs": None, "what is a tab": None, "how do I open a new tab": None, "what did I close": None,
}.items():
    got = brief(said)
    check(said, got if got is None or not got.startswith("open") or want is None else "list" + got[4:], want)
LIST = [{"name": n, "host": ""} for n in ("Spiderman lofi - YouTube", "Channel content - YouTube Studio", "Channel content - YouTube Studio", "WhatsApp", "scd-outline.pdf", "aoa-outline.pdf", "lms2.plan.edu.pk/login/index.php")]
for said, want in {**dict.fromkeys(("Which one of these are for YouTube?", "which of these are YouTube", "which ones are from youtube", "only the youtube ones", "just the YouTube tabs", "no, I said the YouTube tabs", "show me only the youtube ones", "are any of these YouTube", "the youtube ones", "how many of them are youtube",
                                    "what about the youtube ones"), [0, 1, 2]), "which of these are PDFs": [4, 5], "which one is WhatsApp": [3], "which of these is github": [], "the whatsapp one": None, "two": None, "what time is it": None, "which is better": None, "is it raining": None, "search for cats on youtube": None, "open chrome": None,
                   "play the youtube video": None}.items():
    got = tabs.TabWork.narrow(LIST, said.lower().strip("?."))
    check(f"narrow: {said}", got if got is None else [next(i for i, y in enumerate(LIST) if y is x) for x in got], want)

# ---- the same tab, not a new one
import types  # noqa: E402
tabs.log = lambda *a, **k: None                             # nothing of this belongs in his own log
him = types.SimpleNamespace(tabs=tabs.Tabs(None), background=lambda *a: None, _redo_same=None)
FRONT = [{"hwnd": 1, "exe": "chrome", "title": "domstile - Google Search - Google Chrome"}]
tabs.windows_open = lambda: FRONT
same = lambda t: (tabs.TabWork.same_tab(him, t, commands.normalize(t)), tabs.want_same > 0)
for said, want in {
    "Budi, Budi, search for Avengers Doomsday on the same tab.": "Budi search for Avengers Doomsday", "search for cats in this tab": "search for cats", "search for cats in the current tab": "search for cats", "search cats on the same chrome tab": "search cats",
    "search for cats, don't open a new tab": "search for cats", "search for cats without opening a new tab": "search for cats", "search for cats on the tab that I have open right now": "search for cats",
    "search for cats on the same tab that I have open right now": "search for cats", "search something on the tab I already have open": "search something", "open github on this tab": "open github", "open github in the same tab": "open github", "go to amazon in this tab": "go to amazon",
    "play MrBeast on the same tab": "play MrBeast", "search for cats here": "search for cats", "on the same tab search for cats": "search for cats", "in this tab open youtube": "open youtube", "search on youtube for cats in the same tab": "search on youtube for cats",
    "search for cats and don't make another tab": "search for cats", "look up the weather, not in a new tab": "look up the weather",
}.items():
    check(said, same(said), (want, True))
for said in ("search for cats", "open a new tab and search for cats", "type search on the same tab", "message Ali that it is on the same tab", "close this tab", "open the youtube tab", "what is on this tab", "click on images in this tab", "search for new tab extensions",
             "search for how to fix the same problem", "open chrome", "open the folder that is here in downloads"):
    check(said, same(said), (said, False))
FRONT[0]["title"] = "cats - YouTube - Google Chrome"
check("searching on YouTube stays on YouTube", same("search for dogs on the same tab"), ("search for dogs on youtube", True))
check("a named site wins", same("search google for dogs on the same tab"), ("search google for dogs", True))
tabs._last.update(at=tabs.time.time(), hwnd=1, url="x", title="y")
for said in ("on the same tab", "no, in the same tab", "I said on the same tab", "no, open it in the same tab", "same tab", "search it in this tab"):
    check(said, same(said)[0], None)

# ---- the answer to "which number?"
for said, want in {"two": 2, "Two.": 2, "number two": 2, "the second one": 2, "2": 2, "open number 3": 3, "the third one please": 3, "to": 2, "too": 2, "tree": 3, "for": None, "one": 1, "the first one": 1, "first": 1, "last one": 3, "the last one": 3,
                   "tab two": 2, "option 1": 1, "uh, two": 2, "two two": 2, "doosra": 2, "pehla wala": 1, "teesra": 3, "no": "none", "cancel": "none", "never mind": "none", "none of them": "none", "all of them": "all", "more": "more", "seven": None,
                   "buddy, three": 3, "open the second tab": 2, "okay one": 1, "I want number 2": 2, "what is the time": None, "search for cats": None, "set a timer for two minutes": None, "the cats one": None, "open chrome": None, "yes": None, "play the one about dogs": None}.items():
    check(f"choice: {said}", tabs.choice(said, 3), want)

# ---- names as Chrome tells them, and which tab fits
for name, want in {"Clip 1 - YouTube - High memory usage - 809 MB": "Clip 1 - YouTube", "Studio \u2013 Part of group \u2705Website": "Studio", "(3) Clip - YouTube - Audio playing": "Clip - YouTube", "cats - Google Search - Google Chrome": "cats - Google Search",
                   "Plan LMS - Memory usage - 1.2 GB": "Plan LMS", "A - B - Playing audio - Memory usage - 90 MB": "A - B"}.items():
    check(name, tabs.clean(name), want)
OPEN = [{"name": n, "host": h} for n, h in (("Funny cats compilation - YouTube", "www.youtube.com"), ("sam/buddy: assistant", "github.com"), ("MrBeast - $1 vs $1000 house - YouTube", ""), ("Inbox (4) - Gmail", "mail.google.com"), ("Plan LMS", "lms.plan.edu.pk"),
                                            ("Planning a trip", "chatgpt.com"), ("YouTube", "www.youtube.com"), ("domstile - Google Search", "www.google.com"))]
for what, want in {"youtube": [0, 2, 6], "youtube cats": [0], "github": [1], "mr beast": [2], "gmail": [3], "plan lms": [4], "lms": [4], "chat gpt": [5], "chatgpt": [5], "trip": [5], "images": [], "google": [7], "cat": [0], "banana": [], "": list(range(8))}.items():
    check(f"fits: {what}", [OPEN.index(x) for x in tabs.fits(OPEN, what)], want)

# ---- following your face
for said, want in {"follow my face": "on", "follow me": "on", "follow my eyes": "on", "track my head": "on", "start following my face": "on", "turn on face tracking": "on", "follow me between screens": "on", "go to the screen I'm looking at": "on", "come to the screen where I look": "on",
                   "stop following me": "off", "stop following my face": "off", "don't follow me": "off", "stop watching me": "off", "stop looking at me": "off", "turn off the camera": "off", "turn the camera off": "off", "turn off face tracking": "off", "stay on this screen": "off", "don't use my camera": "off",
                   "which screen am I looking at": "ask", "are you following my face": "ask", "why don't you follow me": "ask", "can you see where I'm looking": "ask",
                   "can you see me": None, "look at me": None, "what am I holding": None, "open the camera": None, "what do you see on my camera": None, "follow up with Ali": None, "what am I looking at": None, "turn off the screen": None, "stop": None, "move to the other screen": None,
                   "follow MrBeast on YouTube": None, "come here": None}.items():
    check(f"face: {said}", follow.asked(commands.normalize(said)), want)

box = lambda x, y, w=1920, h=1080, p=False: {"full": (x, y, x + w, y + h), "work": (x, y, x + w, y + h), "primary": p}
RIGHT, LEFT, ABOVE, BELOW, THREE, GAP = [box(0, 0, p=True), box(1920, 0)], [box(-1920, 0), box(0, 0, p=True)], [box(0, 0, p=True), box(0, -1080)], [box(0, 0, p=True), box(0, 1080)], [box(-1920, 0), box(0, 0, p=True), box(1920, 0)], [box(0, 0, p=True), box(2880, 0, 2880, 1620)]
rnd = random.Random(5)


def turn(c, screens, cam, head, n=8, shake=0.03):
    went = [c.look(screens, cam, (head[0] + rnd.gauss(0, shake), head[1] + rnd.gauss(0, shake / 2))) for _ in range(n)]
    return c.at, sum(w is not None for w in went)


for name, screens, cam, heads in (("right", RIGHT, 0, ((0, .48), (.35, .48))), ("right, as measured at your desk", GAP, 0, ((.02, .48), (.31, .49))), ("left", LEFT, 1, ((-.35, .48), (0, .48))), ("above", ABOVE, 0, ((0, .48), (0, .34))), ("below", BELOW, 0, ((0, .48), (0, .62))),
                                  ("three", THREE, 1, ((-.36, .48), (0, .48), (.37, .48)))):
    c = follow.Choice()
    for step in range(12):
        i = step % len(screens)
        at, moves = turn(c, screens, cam, heads[i])
        check(f"{name}: looking at screen {i}", (at, moves <= 1), (i, True))
c = follow.Choice()
turn(c, RIGHT, 0, (0, .48))
check("a short glance changes nothing", turn(c, RIGHT, 0, (.36, .48), n=2, shake=0), (0, 0))
turn(c, RIGHT, 0, (0, .48))
check("between two screens he stays", [turn(c, RIGHT, 0, (.19, .48), n=20, shake=0.0)[1]], [0])
# a desk where you sit turned: laptop at +0.15, other screen at +0.45
c = follow.Choice()
for _ in range(40):
    c.learn(RIGHT, 0, (.15 + rnd.gauss(0, .03), .5)), c.learn(RIGHT, 1, (.45 + rnd.gauss(0, .03), .5))
check("he learns your desk", [turn(c, RIGHT, 0, h)[0] for h in ((.15, .5), (.45, .5), (.22, .5), (.40, .5))], [0, 1, 0, 1])
c = follow.Choice()
for _ in range(40):
    c.learn(RIGHT, 1, (.30, .5))
check("only one screen learned yet", [turn(c, RIGHT, 0, h, shake=.01)[0] for h in ((.30, .5), (-.03, .5), (.30, .5))], [1, 0, 1])
c = follow.Choice()
for _ in range(60):
    c.learn(RIGHT, 0, (.01, .5)), c.learn(RIGHT, 1, (.03, .5))
check("mouse there, eyes here: the settings decide", [turn(c, RIGHT, 0, h, shake=.01)[0] for h in ((0, .48), (.35, .48))], [0, 1])
again = follow.Choice({d: {k: [list(x) for x in v] for k, v in per.items()} for d, per in c.seen.items()})
check("remembered after a restart", again.centres(RIGHT, 0), c.centres(RIGHT, 0))
print(f"{total - bad}/{total} passed")
sys.exit(1 if bad else 0)
