"""Screens: what he understands, and which screen is meant.  Run: .venv\\Scripts\\python.exe -u test_displays.py"""
import commands
import displays as d

bad = total = 0


def check(name, got, want):
    global bad, total
    total += 1
    if got != want:
        bad += 1
        print(f"WRONG  {name}: got {got!r}, wanted {want!r}")


def means(s):
    p = d.parse(commands.normalize(s))
    return None if p is None else p["what"] if p["do"] == "move" else p["mode"] if p["do"] == "mode" else f"both {p['on']}" if p["do"] == "both" else "tell"


for want, said in {
    "you": ["move to the second screen", "Hey buddy, move to the other screen.", "go to the next screen", "come back", "come here", "come to this screen", "jump to the left screen", "move to the screen on the right", "bring yourself to the main screen", "move buddy to that screen",
            "switch to the other monitor", "move yourself to the upper screen", "go back to the original screen", "come to the screen I'm using", "move to the top screen", "can you move to the other display please", "move the notch to the laptop screen", "move over to the other screen"],
    "chrome": ["bring chrome back to the original screen", "move chrome to the other screen", "put chrome on the second screen", "bring chrome to this screen", "send chrome to the left monitor", "open chrome on the second screen", "drag the chrome window to my other screen", "bring chrome here", "bring chrome back to my original screen",
               "can you move chrome over to the big screen", "bring Chrome to the screen which I'm using right now", "move chrome to the screen on the left", "show chrome on the other screen", "move chrome to my screen"],
    "vs code": ["move vs code to the main screen", "put vs code on the screen above"],
    "file explorer": ["move the file explorer to the right screen", "bring file explorer to the other monitor"],
    "this": ["move this to the other screen", "put this window on the second screen", "move it to the left screen", "send this tab to the other display"],
    "all": ["move all windows to the other screen", "bring everything back to the main screen", "move all my windows to this screen", "bring all the apps to the laptop screen"],
    "last": ["to my original screen like which I'm using right now", "to the other screen", "back to the main screen"],
    "both True": ["appear on both screen.", "appear on both screens", "show yourself on both screens", "stay on all screens", "be on both monitors", "I want you on both screens", "I want you to appear on both of my screens", "show up on all my displays", "appear on every screen", "appear in both the screens"],
    "both False": ["appear on one screen", "stay on one screen only", "stop appearing on both screens", "only show on this screen", "don't appear on both screens"],
    "clone": ["duplicate the display", "duplicate the display,", "mirror my screen", "duplicate my screens", "duplicate this screen on the other screen", "show the same thing on both screens", "mirror the laptop screen to the second screen", "duplicate mode"],
    "extend": ["extend the display", "extend my screen", "stop duplicating the display", "undo mirroring", "extend these displays" if False else "extend the screens", "extend mode"],
    "internal": ["use only the laptop screen", "only the main screen", "turn off the second screen", "laptop screen only"],
    "external": ["use only the second screen", "second screen only", "turn off the laptop screen"],
    "tell": ["how many screens do I have", "which screen are you on", "which screen am i using"],
}.items():
    for s in said:
        check(s, means(s), want)
for s in ("what is on my screen", "take a screenshot of this screen", "take a picture of my screen", "turn the screen brightness up", "open chrome", "put chrome on the left and notepad on the right", "move chrome to the left", "turn off the screen after 10 minutes", "turn off the screen", "show my screen",
          "read my screen", "go to sleep", "open the display settings", "switch to chrome", "go back", "put milk on my list", "move the file to my documents", "create a folder on the desktop", "open the folder on my desktop", "show me what is on the other screen", "what is happening on the second screen",
          "send a message to ali", "open the downloads folder", "play a movie on youtube", "put the screen to sleep", "lock the screen", "make the screen brighter", "move the mouse out of the way", "bring me the news", "duplicate this file", "copy this", "set the screen timeout to 10 minutes", "switch to my other project",
          "open youtube and play music on the second screen"):
    check(f"not about moving: {s}", means(s), None)

box = lambda x, y, primary=False, w=1920, h=1080: {"full": (x, y, x + w, y + h), "work": (x, y, x + w, y + h - 40), "primary": primary}
side = [box(0, 0, True), box(1920, 0)]                       # as it stands now: the other one on the right
over = [box(0, 0, True), box(200, -1080)]
left3 = [box(-1920, 100), box(0, 0, True), box(1920, -50)]
for name, screens, here, where, using, origin, want in (
        ("other", side, 0, "the other screen", 0, None, 1), ("other, back", side, 1, "the other screen", 0, None, 0), ("second from the first", side, 0, "the second screen", 0, None, 1), ("main", side, 1, "the main screen", 1, None, 0),
        ("right", side, 0, "the right screen", 0, None, 1), ("already right", side, 1, "the right screen", 0, None, 1), ("left from the right one", side, 1, "the left screen", 0, None, 0), ("top, when there is none", side, 0, "the top screen", 0, None, "There is no screen above."),
        ("above", over, 0, "the screen above", 0, None, 1), ("below", over, 1, "the lower screen", 0, None, 0), ("right, when it stands above", over, 0, "the right screen", 0, None, "There is no screen on the right."),
        ("this", side, 1, "this screen", 0, None, 0), ("the one I use", side, 1, "my original screen which i'm using right now", 0, None, 0), ("where it came from", side, 1, "the original screen", 1, 0, 0), ("original, nothing known", side, 1, "the original screen", 0, None, 0),
        ("three: left", left3, 1, "the left screen", 1, None, 0), ("three: right", left3, 1, "the screen on the right", 1, None, 2), ("three: third", left3, 0, "the third screen", 0, None, 2), ("no third", side, 0, "the third screen", 0, None, "You don't have a third screen connected.")):
    check(name, d.resolve(screens, here, where, using, origin), want)
check("names", [d.name(side, 1), d.name(over, 1), d.name(left3, 0), d.name(side, 0)], ["the screen on the right", "the screen above", "the screen on the left", "the main screen"])
print(f"{total - bad}/{total} passed")
