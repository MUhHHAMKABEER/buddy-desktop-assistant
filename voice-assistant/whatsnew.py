"""What he learned. Each thing is told ONCE: after an update he shows only what came with it, never what you have already seen.

A new thing: put it first in GUIDE with the next number in "n". That is all; the words he says are made from it.
Kept in memory.json: told = the newest number you were shown, news_from = where that showing began, told_at = when.
"""

import versions

GUIDE = [
    {"n": 17, "sign": "\ue77f", "name": "What you copied", "lines": ["The last 30 things you copied, one click to have them again. Gone when I restart."], "short": "\u201cPaste the second one\u201d", "say": ["Show my clipboard"]},
    {"n": 16, "sign": "\ue774", "name": "World clock", "lines": ["The time in other cities, and what 5 PM there is for you. Timer is in the same tab."], "short": "What time is it in London?", "say": ["Show my clocks"]},
    {"n": 15, "sign": "\ue774", "name": "Network speed", "lines": ["What goes through your internet right now, how much today, and a real test."], "short": "How fast is my internet?", "say": ["How fast is my internet?"]},
    {"n": 15, "sign": "\ue77b", "name": "I know you", "lines": ["Say: remember my face. Then the unlock photos say who it was."], "short": "\u201cRemember my face\u201d", "say": ["Remember my face"]},
    {"n": 14, "sign": "\ue995", "name": "Blocks", "lines": ["Volume, brightness and switches look new, on my left. Windows' own pop-up stays away."], "short": "Turn the volume up", "say": ["Turn the volume up"]},
    {"n": 13, "sign": "\ue785", "name": "Who was here", "lines": ["A photo each time the laptop is unlocked. They stay here, for 7 days."], "short": "A photo at every unlock", "say": ["Who used my laptop?"]},
    {"n": 13, "sign": "\ue8b7", "name": "Shelf", "lines": ["Drop files on me. Pull them out in any other app."], "short": "Drop files on me", "say": ["Show my shelf"]},
    {"n": 12, "sign": "\ue9e9", "name": "Control panel", "lines": ["Click the circle on my left. Song, week, files, and tabs for everything else."], "short": "The circle on my left", "say": ["Open the notch"]},
    {"n": 12, "sign": "\ue768", "name": "Move in a video", "lines": ["Pull the line in the control panel, or say: skip forward 30 seconds."], "short": "\u201cRewind\u201d, \u201cgo to 2:30\u201d", "say": []},
    {"n": 12, "sign": "\ue72e", "name": "Lock", "lines": ["Say: lock it. Or: lock it in five minutes."], "short": "\u201cLock it\u201d", "say": []},
    {"n": 11, "sign": "\ue91b", "name": "New things peek out", "lines": ["A new screenshot, song or download shows for a moment. Pull it into a chat."], "short": "Pull a screenshot into a chat", "say": []},
    {"n": 11, "sign": "\ue8d2", "name": "Marked text", "lines": ["Mark words with the mouse and ask me: what does this mean?"], "short": "\u201cWhat does this mean?\u201d", "say": []},
    {"n": 11, "sign": "\ue722", "name": "Mirror", "lines": ["A quick look at yourself. Nothing is saved."], "short": "\u201cShow me the mirror\u201d", "say": ["Show me the mirror"]},
    {"n": 10, "sign": "\ue7f6", "name": "Bluetooth", "lines": ["When something connects, I show what it is and its battery for a moment."], "short": "What connects, and its battery", "say": ["What is connected?"]},
    {"n": 10, "sign": "\ue790", "name": "Quiet glow", "lines": ["While a video plays only my edge glows, in two quiet colours of it."], "short": "Only my edge, in soft colours", "say": []},
    {"n": 9, "sign": "\ue7be", "name": "Show me once", "lines": ["Say: watch me. Do a job once, then click me. Next time you only say its name."], "short": "\u201cWatch me\u201d", "say": ["What jobs do you know?"]},
    {"n": 9, "sign": "\ue77b", "name": "Your contacts", "lines": ["Give me your contacts file once, and I find the right person by name."], "short": "\u201cLearn my contacts\u201d", "say": ["Learn my contacts"]},
    {"n": 9, "sign": "\ue92e", "name": "Leave my key alone", "lines": ["Press right Ctrl again and again and I switch it off for a while."], "short": "No playing with right Ctrl", "say": []},
    {"n": 9, "sign": "\ue7f4", "name": "I jump across", "lines": ["To another screen I pull back, leap over and hold on."], "short": "\u201cMove to the other screen\u201d", "say": ["Move to the other screen"]},
    {"n": 8, "sign": "\ue8ec", "name": "Versions", "lines": ["Every update has a name and a number now. And I tell you news only once."], "short": "A name and a number", "say": ["Which version are you?"]},
    {"n": 7, "sign": "\ue7c2", "name": "I hold on anywhere", "lines": ["Drag me to an edge or a corner and let go. After an hour I go back to the top."], "short": "Drag me to an edge", "say": ["Stick to the left side"]},
    {"n": 6, "sign": "\ue823", "name": "Prayer times", "lines": ["I tell you 10 minutes before and when it's time."], "short": "I tell you when it's time", "say": ["Prayer times"]},
    {"n": 6, "sign": "\uea8f", "name": "Alarm", "lines": ["Say: wake me at 5 every day. Keep the charger in and the lid open."], "short": "\u201cWake me at 5\u201d", "say": ["When is my alarm?"]},
    {"n": 6, "sign": "\ue8c7", "name": "Money", "lines": ["Say: I spent 500 on food. In the evening I ask you."], "short": "\u201cI spent 500 on food\u201d", "say": ["Show my spending"]},
    {"n": 6, "sign": "\ue821", "name": "Packing", "lines": ["Say: I'm going to Lahore tomorrow."], "short": "\u201cI'm going to Lahore\u201d", "say": ["Show my packing list"]},
]
AGAIN = 24 * 3600                                            # so long "what's new" still shows the last news; then it is old


def newest() -> int:
    return max(p["n"] for p in GUIDE)


def update(mem: dict, now: float) -> tuple[list, dict]:
    """(what you have not been shown yet, what to remember once it is shown)"""
    told = mem.get("told") or 0
    fresh = [p for p in GUIDE if p["n"] > told]
    return fresh, {"told": newest(), "news_from": told, "told_at": now} if fresh else {}


def asked(mem: dict, now: float) -> list:
    """"What's new?": the news of the last day. Older things are not news any more."""
    told = mem.get("told") or 0
    since = mem.get("news_from", told) if now - mem.get("told_at", 0) < AGAIN else told
    return [p for p in GUIDE if p["n"] > since]


def announced(news: list) -> str:
    """After an update: the name first, then the number, then what it brings."""
    return f"This is {versions.spoken()} {spoken(news)}"


def spoken(news: list) -> str:
    """One thing in a sentence, two or three each in one, more only by name: the card has the rest."""
    if not news:
        return "Nothing new since last time."
    if len(news) <= 3:
        head = "" if len(news) == 1 else f"{('Two', 'Three')[len(news) - 2]} new things. "
        return head + " ".join(f"{p['name']}. {p['lines'][0]}" for p in news)
    names = [p["name"] for p in news]
    return f"{len(news)} new things: {', '.join(names[:-1])} and {names[-1]}."


def sheet(stay: float, news: list | None = None, title: str = "What's new") -> dict:
    """The card. `rows` is the same as plain lines, for the phone."""
    news = GUIDE if news is None else news
    return {"title": title, "guide": news, "buttons": [], "stay": stay, "version": versions.now(), "rows": [(f"{p['name']}: {' '.join(p['lines'])}", None, None) for p in news]}
