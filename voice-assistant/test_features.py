"""Check which feature each sentence reaches, without doing anything.  Run: .venv\\Scripts\\python.exe test_features.py"""

import re

import commands
import extras
import hearing
import files
import watch
import writing

CASES = {
    "add milk and eggs to my list": "todo_add", "What's on my list?": "todo_show", "show my to-do list": "todo_show",
    "tick off milk": "todo_done", "mark the report as done": "todo_done", "remove milk from my list": "todo_remove",
    "clear the finished tasks": "todo_clear", "note: call the bank": "note_add", "take a note that the wifi is slow": "note_add",
    "show my notes": "note_show", "delete my last note": "note_remove", "new habit reading": "habit_add",
    "I did reading today": "habit_done", "show my habits": "habit_show", "start a stopwatch": "watch_start",
    "stop the stopwatch": "watch_stop", "focus for 25 minutes": "focus_start", "start a focus session": "focus_start",
    "stop focusing": "focus_stop", "keep the laptop awake": "awake_on", "keep my laptop awake for 2 hours": "awake_on",
    "let the laptop sleep": "awake_off", "remind me to drink water every 45 minutes": "water_on", "remind me to drink water": "water_on",
    "stop the water reminders": "water_off", "remember that my exam is on Friday": "fact_add",
    "what do you know about me?": "fact_show", "forget that my exam is on Friday": "fact_remove",
    "forget everything about me": "fact_clear", "when I say goodnight, turn on dark mode and mute": "routine_add",
    "show my routines": "routine_show", "remove the goodnight routine": "routine_remove",
    "when I dictate my address, write 12 Test Street": "snippet_add", "save what I copied as my address": "snippet_copied",
    "new word Kubernetes": "word_add", "write: a reply saying yes": "compose", "rewrite: make it friendlier": "rewrite",
    "fix the grammar": "fix_grammar", "make this shorter": "make_it", "translate this to Urdu": "translate",
    "summarise this": "sum_selection", "read this aloud": "read_selection", "start the teleprompter": "prompter_on",
    "close the teleprompter": "prompter_off", "scroll faster": "prompter_speed", "circle something": "circle",
    "where is the export button?": "where", "find the settings icon": "where", "guide me: change my wallpaper": "guide",
    "put Chrome on the left and Notepad on the right": "snap", "snap this to the left": "snap",
    "dark mode on": "theme", "turn on dark mode": "theme", "turn off dark mode": "theme", "switch to light mode": "theme",
    "set the volume to 40": "volume", "volume 30 percent": "volume", "brightness 60": "brightness",
    "make the screen brighter": "brightness_step", "what's this song?": "song", "what is playing": "song",
    "show lyrics": "lyrics_on", "hide lyrics": "lyrics_off", "run command: my ip address": "terminal",
    "tidy my downloads": "tidy_downloads", "clean up my downloads folder": "tidy_downloads", "find file budget": "find_file",
    "where is my budget document": "find_file", "show my shelf": "shelf_show", "keep what I copied": "shelf_copied",
    "record this": "record", "take meeting notes": "meeting", "stop recording": "record_stop",
    "research the best budget monitors": "research", "what's the news about the new iPhone": "news",
    "what's my IP address": "ip_now", "tell me my IP address": "ip_now", "my ip address": "ip_now", "what is the IP address of this laptop": "ip_now", "what is my public IP": "ip_now", "what internet am I connected to right now": "net_now", "which wifi am I on": "net_now", "how much disk space is free": "terminal", "how much storage do I have left": "terminal",
    "stop moving away from my mouse": "dodge_off", "get out of my way": "dodge_on", "move away from the cursor": "dodge_on",
    "latest news on Claude": "news", "practise interview for React developer": "interview",
    "silent mode on": "silent_on", "silent mode off": "silent_off", "make your eyes blue": "eyes", "eyes green": "eyes",
    "wear glasses": "wear", "wear a bow tie": "wear", "take it off": "wear_off", "glass look": "glass", "solid look": "glass",
    "hide from recordings": "hide_on", "show in recordings": "hide_off", "hologram mode": "hologram_on",
    "show my day": "board_on", "close the board": "board_off", "back to the top": "dock", "use the George voice": "voice_pick",
    "change the wifi": "wifi_list", "change wi-fi": "wifi_list", "change my Wi-Fi network": "wifi_list", "show me the available networks": "wifi_list",
    "connect to another wifi": "wifi_list", "switch to a different wifi network": "wifi_list", "show wifi list": "wifi_list",
    "I want to change the internet": "wifi_list", "connect me to the home wifi": "wifi_list", "what networks are available": "wifi_list",
    "change your voice": "voice_pick", "change voice": "voice_pick", "change the voice": "voice_pick", "switch voices": "voice_pick",
    "switch your voice": "voice_pick", "can you change your voice": "voice_pick", "use the other voice": "voice_pick",
    "change to another voice": "voice_pick", "switch to the other voice": "voice_pick", "use a different voice": "voice_pick",
    "use the Anna voice": "voice_pick", "switch to Peter": "voice_pick", "change your voice to Anna": "voice_pick",
    "use the female voice": "voice_pick", "switch between voices": "voice_pick", "talk in a different voice": "voice_pick",
    "your name is Oscar": "rename", "listen in Urdu": "language", "wake up when I clap": "clap_on", "keep listening": "keep_on",
    "stop listening": "keep_off", "status of my claude sessions": "claude_status",
    # must not set anything off here
    "open chrome": None, "what time is it": None, "remind me to call Ali at 5 pm": None, "who is the president of France": None,
    "where is the Eiffel Tower": None, "message Ali that I am late": None, "play some music": None, "volume up": None,
    "set a timer for 5 minutes": None, "write hello": None, "type make this shorter": None, "search for dark mode": None,
    "open my downloads": None, "close this window": None, "what is on my screen": None, "tell me a joke": None,
    "create a folder named notes": None, "find a good restaurant": None, "change the screen time to ten minutes": None,
}
STATUS = {"what is happening in cloud right now": True, "what's Claude doing": True, "is Claude done yet": True,
          "tell me the current status of all the sessions": True, "which sessions are working right now": True,
          "is the opinion session finished": True, "what is claude": False, "latest claude news": False,
          "what is happening in the world right now": False, "tell the opinion session to run the tests": False,
          "is my cloud storage working": False, "open the opinion session": False}
TIDY = {"Um, I'll send it on Monday, actually make that Tuesday.": "I'll send it on Tuesday.",
        "Shopping bullet point milk bullet point eggs": "Shopping:\n- Milk\n- Eggs",
        "I had had enough": "I had had enough", "This is bad. Scratch that. It is fine.": "It is fine."}
SPELLED = {"open the folder named, plan, p-lan": "open the folder named, plan", "open the x-ray file": "open the x-ray file",
           "create a folder named Plan, P-L-A-N": "create a folder named Plan"}
COMMANDS = {"Get-NetIPAddress | Select-Object IPAddress": True, "ipconfig": True, "Remove-Item C:\\x": False,
            "Get-Process | Stop-Process": False, "Get-Content .env": False, "Get-Date; del x": False, "Get-Item x > y": False,
            "ipconfig /release": False, "git branch -D main": False, "Get-ChildItem | ForEach-Object Delete": False, "dir & calc": False}


LISTS = {  # what he should list, and where; None when it is not a request for a list
    "list all the folders with my desktop": ("folders", "desktop"), "list all the folders in my desktop": ("folders", "desktop"),
    "I will list all of them so I can see which folder exists on my texture": ("folders", "desktop"),
    "I told Buddy to like, open, uh, list all the folders in my desktop, and it never did it. It was like, list which folder, "
    "list which folder, I'm the one to see all of them folders, which are on my desktop, like, what the fuck": ("folders", "desktop"),
    "open list all the folders in my desktop": ("folders", "desktop"), "show me all the folders on my desktop": ("folders", "desktop"),
    "what folders do I have on my desktop": ("folders", "desktop"), "which folders are on the desktop": ("folders", "desktop"),
    "how many folders are on my desktop": ("folders", "desktop"), "tell me the names of the folders on my desktop": ("folders", "desktop"),
    "I want to see all the folders which are on my desktop": ("folders", "desktop"), "what's on my desktop": ("all", "desktop"),
    "what is in my downloads": ("all", "downloads"), "what's in my downloads folder": ("all", "downloads"),
    "list the files in my documents folder": ("files", "documents"), "list all pdfs in downloads": (".pdf", "downloads"),
    "show me the videos in my downloads": ("video", "downloads"), "how many files are in my downloads folder": ("files", "downloads"),
    "what's in the PLAN folder": ("all", "plan"), "list everything in my website folder": ("all", "website"),
    "show me the files in the lab reports folder": ("files", "lab reports"), "list my folders": ("folders", None),
    "what folders do I have": ("folders", None), "show all my folders": ("folders", None), "list my downloads": ("all", "downloads"),
    "make a list of the folders on my desktop": ("folders", "desktop"), "list the documents on my desktop": ("document", "desktop"),
    "show me the pictures in my pictures folder": ("picture", "pictures"), "list down all the folders on desk top": ("folders", "desktop"),
    "show me my desktop": None, "show desktop": None, "open my downloads folder": None, "create a folder on my desktop": None,
    "create a new folder in desktop named plan": None, "delete all the folders on my desktop": None, "show my list": None,
    "add folders to my list": None, "tidy my downloads": None, "find file report in documents": None, "open the PLAN folder": None,
    "show me the report file on my desktop": None, "open the latest video in downloads": None, "what is a folder": None,
    "how do I list all files in a folder in python": None, "play the latest video from downloads": None, "show me videos of cats": None,
    "move all files from desktop to documents": None, "what is on my screen": None, "what is happening in Claude right now": None,
    "what's in my documents folder": ("all", "documents"), "how many folders are in my documents folder": ("folders", "documents"),
    "list the planets": None, "give me a list of movies to watch": None, "which folder is my report in": None,
    "type list all the folders on my desktop": None, "what's the weather": None, "show me the latest file in downloads": None,
    "open the holiday part 1 video from downloads": None, "rename the folder on my desktop": None, "what files can you open": None}


def feature(text: str) -> str | None:
    plain = re.sub(r"^(?:(?:hey|ok|okay|please|can you|could you)[\s,]+)+", "", text.strip().strip(" .!?,"), flags=re.I)
    return next((m for p, m in extras._COMPILED if p.fullmatch(plain)), None)


checks = [(t, feature(t), w) for t, w in CASES.items()]
checks += [(t, watch.asks_status(commands.normalize(t)), w) for t, w in STATUS.items()]
checks += [(t, writing.tidy(t), w) for t, w in TIDY.items()] + [(t, writing.despell(t), w) for t, w in SPELLED.items()]
checks += [(t, extras.look_only(t), w) for t, w in COMMANDS.items()]
checks += [(t, files.listing(re.sub(r"^(?:(?:hey|ok|okay|please|can you|could you)[\s,]+)+", "", t, flags=re.I)), w) for t, w in LISTS.items()]
checks += [(m, hasattr(extras.Extras, m) or m == "claude_status", True) for _, m in extras.PHRASES]
NAMES = {"open, claw.": "open, Claude.", "Open cloud.": "Open Claude.", "open the cloud app": "open the Claude app", "close cloud": "close Claude",
         "can you open claw please": "can you open Claude please", "switch to clawed": "switch to Claude", "open claude": "open claude",
         "open clock": "open clock", "open iCloud": "open iCloud", "open cloud storage": "open cloud storage", "open Chrome": "open Chrome",
         "upload it to the cloud": "upload it to the cloud"}
checks += [(t, hearing.fix(t, {"fix_hearing": False}), w) for t, w in NAMES.items()]
bad = [c for c in checks if c[1] != c[2]]
for text, got, want in bad:
    print(f"FAIL  {text!r}: got {got!r}, wanted {want!r}")
print(f"{len(checks) - len(bad)}/{len(checks)} passed")
raise SystemExit(1 if bad else 0)
