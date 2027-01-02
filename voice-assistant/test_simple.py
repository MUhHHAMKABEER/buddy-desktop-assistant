"""The simple things, said the way people say them. Nothing is opened, sent or clicked.  Run: .venv\\Scripts\\python.exe test_simple.py"""

import commands
import agent
import leave
import pages
import places

pages.user = lambda site: "sam" if site == "github" else ""
pages.repos = lambda: ["buddy-desktop-assistant", "portfolio"]
bad = total = 0


def check(name, got, want):
    global bad, total
    total += 1
    if got != want:
        bad += 1
        print(f"WRONG  {name}: got {got!r}, wanted {want!r}")


n = commands.normalize
for s in ("bye", "Bye.", "Okay bye bye bye bye bye bye", "leave me alone", "I don't want to work with you", "shut up", "shut the fuck up man", "okay stop talking", "that's all", "go away",
          "just leave me alone please", "I don't want to talk to you anymore", "nothing", "goodbye buddy", "be quiet", "no thanks", "i'm done with you", "get lost", "why don't you shut up",
          "buddy please shut up now", "see you later", "never mind", "stop bothering me", "i said leave me alone", "okay thank you bye", "i don't need you right now", "can you just shut up"):
    check(f"silence: {s}", leave.wants_quiet(s), True)
for s in ("stop", "no no no", "wait", "play shut up and dance", "tell ali bye", "buy milk", "add bye bye to my list", "what does goodbye mean", "open chrome", "stop the music", "type leave me alone",
          "search for shut up song", "turn it down", "close this window", "stop listening to music", "i don't want to open claude", "thanks", "is that all"):
    check(f"not silence: {s}", leave.wants_quiet(s), False)
for s, w in (("I told him to open my profile on github, and he wasn't able to do that, okay, fix that as well,", True), ("and he searched on chrome", True), ("and we should be able to do these kind of stuff, it's annoying.", True), ("open my profile", False),
             ("tell ali he should come", False), ("who is he", False), ("what did he say in the meeting", False)):
    check(f"about him: {s}", bool(leave.ABOUT_HIM.search(n(s))), w)

for s, w in (("open the screenshot folder", "screenshot"), ("In the screen shot folder.", "screen shot"), ("open the screenshot folder on file explorer", "screenshot"),
             ("no i said open the screenshots folder, not on claude", "screenshots"), ("open screenshots", "screenshots"), ("go to my plan folder", "plan"), ("open c drive", "c drive"),
             ("open the recycle bin", "recycle bin"), ("open downloads folder", "downloads"), ("open the folder named camera roll", "camera roll"), ("show me the pictures folder", "pictures"),
             ("open the videos folder please", "videos"), ("open the screenshot folder don't open it on claude", "screenshot"), ("check, check the file, my pc, then, I don't know the exact folder name but, there is a folder in my pc named screenshot.", "screenshot"), ("open chrome", None), ("create a folder named test", None),
             ("open the opinion session", None), ("open the folder", None), ("list all the folders in my desktop", None), ("open that folder", None), ("how many files are in the plan folder", None)):
    check(f"folder: {s}", places.folder_asked(n(s)), w)
for s, w in (("can you check my latest screenshot?", ("screenshot", None, True)), ("show me my last screenshot", ("screenshot", None, False)), ("open my latest download", ("download", None, False)),
             ("what's in my last screenshot", ("screenshot", None, True)), ("check my recent screen shot", ("screenshot", None, True)), ("open the last pdf in downloads", ("pdf", "downloads", False)),
             ("open my latest screen recording", ("screen recording", None, False)), ("show me the picture i just took", ("picture", None, False)), ("read my latest document", ("document", None, True)),
             ("what is the latest news", None), ("play the latest video", None), ("play latest mrbeast video", None), ("send my latest screenshot to ali", None), ("delete my last screenshot", None),
             ("take a new screenshot", None), ("what was my last message", None)):
    check(f"newest: {s}", places.newest_asked(n(s)), w)
for s, w in (("take a screenshot", "keys"), ("screenshot", "keys"), ("take a screenshot of this", "keys"), ("screenshot this", "keys"), ("In the screen shot folder.", "unknown"),
             ("where are my screenshots", "unknown"), ("what does this screenshot say", "unknown"), ("don't mute it", "unknown"), ("mute", "keys"), ("volume up", "keys")):
    check(f"takes a picture only when asked: {s}", commands.parse(s, {}).kind, w)

P = "https://github.com/sam"
for s, w in (("Open my profile on GitHub", P), ("open my gate a profile.", P), ("open my GitHub profile", P), ("github, github, slash, my github, profile,", P), ("to open my profile on github", P),
             ("open my github account", P), ("open my repositories on github", P + "?tab=repositories"), ("open the buddy repo on github", P + "/buddy-desktop-assistant"),
             ("open my portfolio repository on github", P + "/portfolio"), ("show me my linkedin messages", "https://www.linkedin.com/messaging/"), ("open my linkedin profile", "https://www.linkedin.com/in/me/"),
             ("open my youtube history", "https://www.youtube.com/feed/history"), ("go to my facebook profile", "https://www.facebook.com/me"), ("open google calendar", "https://calendar.google.com"),
             ("open my amazon orders", "https://www.amazon.com/gp/css/order-history"), ("open my upwork messages", "https://www.upwork.com/ab/messages/rooms/"), ("open github", None),
             ("search github for python", None), ("play on youtube movie recap", None), ("open the drive folder", None), ("create a repo on github", None), ("what is github", None), ("open my drive", None)):
    got = pages.asked(n(s))
    check(f"page: {s}", got and got[0], w)
check("username", pages.told("my Instagram username is sam underscore 92"), ("instagram", "sam_92"))

CLAUDE = {"app": "Claude", "exe": "claude", "title": "Claude", "hwnd": 1}
CHROME = {"app": "Chrome", "exe": "chrome", "title": "Inbox (3) - Gmail - Google Chrome", "hwnd": 2}
for s, win, his, w in (("check the file my pc there is a folder in my pc named screenshot", CLAUDE, False, False), ("don't open it on cloud, open it on file explorer", CLAUDE, True, False),
                       ("open my settings", CLAUDE, False, False), ("make a poll", CLAUDE, True, False), ("in claude turn on dark mode", CLAUDE, False, True), ("click on settings", CLAUDE, False, True),
                       ("scroll down", CHROME, False, True), ("sort my inbox by date", CHROME, False, True), ("make a poll in google forms", CHROME, True, True), ("book a table", CHROME, False, False),
                       ("in chrome open the second tab", CHROME, False, True), ("close the popup on this page", CHROME, False, True)):
    check(f"may click in {win['app']}: {s}", agent.may_use(win, s, his), w)
for s, w in (("open the opinion session", True), ("what is opinion working on", True), ("don't open it on cloud", False), ("open the screenshot folder", False), ("tell photo sorter to stop", True)):
    check(f"wants Claude: {s}", agent.wants_claude(s, ["opinion", "Photo sorter"]), w)

from datetime import datetime
import facts
noon = datetime(2027, 1, 1, 13, 5)
for w, group in (("It's 1:05 PM.", ("what time is it", "What's the time?", "what is the time right now", "time please", "tell me the time", "can you tell me what time it is", "time", "do you know what time it is", "what time is it now buddy", "what's the current time")),
                 ("Today is Friday, 1 January.", ("what day is it", "what's today's date", "what date is it today", "what is the day today", "what's the date", "tell me the date", "which day is it today", "what day is today", "date", "what is today")),
                 ("It's January.", ("what month is it", "which month is it")), ("It's 2027.", ("what year is it", "what's the year")), ("It's 1:05 PM, Friday, 1 January.", ("what's the time and date", "what is the date and time")),
                 ("Tomorrow is Saturday, 2 January.", ("what day is tomorrow", "what is the date tomorrow")), ("Yesterday was Thursday, 31 December.", ("what day was yesterday",)),
                 ("Yes, it is Friday.", ("is it friday today",)), ("No, today is Friday.", ("is today monday",)),
                 ("B", ("how much battery do i have", "what's my battery", "battery", "how much battery is left", "what is the battery percentage", "is my laptop charging", "is it plugged in", "how much charge is left", "what's the battery level",
                        "how much battery does my laptop have", "tell me the battery percentage", "what percentage is my battery", "how's the battery", "check my battery")),
                 (None, ("what time is it in london", "what time will it be in two hours", "how many days until friday", "what time does the match start", "remind me at 5", "set a timer for ten minutes", "what time did i ask you about chrome", "is battery saver on",
                         "turn on battery saver", "time to go", "what did i do yesterday", "what time is my meeting", "how much time is left on my timer", "open the date folder", "what's the day like", "buy a new battery", "what day is christmas", "play day and night", "what is today's news",
                         "how do i save battery", "what should i do today", "who won yesterday", "screen time", "what is charging my card", "how long does the battery last"))):
    for q in group:
        check(f"fact: {q}", facts.answer(n(q), noon, lambda: "B"), w)

print(f"{total - bad}/{total} passed")
