"""Every version he has had, with its name. First number: a new body. Second: he can do something new. Third: something got better or was repaired.

A new version goes at the end; only a new first or second number gets a new name, repairs keep it. The days and the order come from the
git history, his log and the notes kept while he was built; the numbers were given on 2 January 2027, looking back.
"""

HISTORY = [
    ("1.0.0", "Robot", "29 Dec 2026", "A small talking robot on the desktop"),
    ("1.1.0", "Pointer", "30 Dec 2026", "Sees the screen, uses the mouse for you"),
    ("1.2.0", "Lantern", "30 Dec 2026", "The lantern keeper, feelings, files, camera"),
    ("1.3.0", "Morning", "30 Dec 2026", "Speaks up himself, morning briefing, undo"),
    ("1.4.0", "Planner", "30 Dec 2026", "Plans requests with several steps"),
    ("2.0.0", "Notch", "1 Jan 2027", "The black notch at the top"),
    ("2.1.0", "Peter and Anna", "1 Jan 2027", "Two human voices"),
    ("2.2.0", "Memory", "1 Jan 2027", "Remembers, side notches, silent on request"),
    ("2.3.0", "Remote", "1 Jan 2027", "Control from the iPhone (not set up yet)"),
    ("2.4.0", "Messenger", "1 Jan 2027", "WhatsApp messages"),
    ("2.5.0", "Ambient", "1 Jan 2027", "Wears the colours of your video"),
    ("2.6.0", "Urdu", "1 Jan 2027", "Speaks Urdu"),
    ("2.7.0", "Anytime", "2 Jan 2027", "His name alone wakes him, knows your laptop and screens"),
    ("2.8.0", "Follow", "2 Jan 2027", "Comes to the screen you face, browser tabs"),
    ("2.9.0", "Humour", "2 Jan 2027", "Makes jokes"),
    ("2.10.0", "Hush", "2 Jan 2027", "Turns music down, timer, activity, downloads"),
    ("2.10.1", "Hush", "2 Jan 2027", "Cards you can read"),
    ("2.11.0", "Signal", "2 Jan 2027", "Tells you when the internet is gone"),
    ("2.12.0", "Bookmark", "2 Jan 2027", "Continue where you left off, deadlines"),
    ("2.13.0", "Your Voice", "2 Jan 2027", "Listens only to you"),
    ("2.13.1", "Your Voice", "2 Jan 2027", "News about a topic works again"),
    ("2.14.0", "Daily Life", "2 Jan 2027", "Prayer times, alarm, money, packing"),
    ("3.0.0", "Liquid", "2 Jan 2027", "Holds on to every edge and corner"),
    ("3.0.1", "Liquid", "2 Jan 2027", "Cards never leave the screen"),
    ("3.1.0", "Milestone", "2 Jan 2027", "Names and numbers for versions, news only once"),
    ("3.2.0", "Apprentice", "2 Jan 2027", "Learns a job by watching, jumps between screens"),
    ("3.2.1", "Apprentice", "2 Jan 2027", "Jumps smoothly between screens of different sizes"),
    ("3.2.2", "Apprentice", "2 Jan 2027", "Green eyes"),
    ("3.2.3", "Apprentice", "2 Jan 2027", "Charcoal and green with a fine grain"),
    ("3.2.4", "Apprentice", "2 Jan 2027", "A glowing edge in two quiet colours of your video"),
    ("3.3.0", "Earshot", "2 Jan 2027", "Shows what connects by Bluetooth, and its battery"),
    ("3.4.0", "Showcase", "2 Jan 2027", "Opens up: song with cover, your week, shelf and screenshots to pull out; new things peek out; mirror; answers about marked text"),
    ("3.5.0", "Cockpit", "2 Jan 2027", "A circle on his left opens the control panel with tabs; videos can be moved, by hand or by voice; lock it, now or later"),
    ("3.5.1", "Cockpit", "2 Jan 2027", "He trails off when you start talking, instead of breaking off"),
    ("3.6.0", "Doorman", "2 Jan 2027", "A photo of the person at every unlock, kept 7 days on the laptop, and once a day how often; the shelf as a card; only black, soft-square eyes"),
    ("3.6.1", "Doorman", "2 Jan 2027", "No line under the eyes; a file dropped back on him is not opened, he says it is already here; Ishraq, Chasht and Awwabin"),
    ("3.7.0", "Blocks", "2 Jan 2027", "Volume, brightness and the switches as blocks on the left, with motion; Windows' own pop-up stays away"),
    ("3.8.0", "Speedometer", "2 Jan 2027", "Network speed live, data used today and a real speed test; he tells who unlocked the laptop once he has learned the face"),
    ("3.9.0", "Meridian", "2 Jan 2027", "World clock: the time in other cities, time differences, and what 5 PM there is here; the Timer tab is now Clock"),
    ("3.9.1", "Meridian", "2 Jan 2027", "He follows the size of the screen: the same share of a large screen as of the laptop's"),
    ("3.10.0", "Pocket", "2 Jan 2027", "Clipboard history: the last 30 things you copied, to copy or paste again; in memory only, passwords left out. He keeps one line to the loudspeaker instead of a new one for every sound"),
]


def now() -> tuple[str, str]:
    """(name, number)"""
    return HISTORY[-1][1], HISTORY[-1][0]


def spoken() -> str:
    name, number = now()
    return f"{name}, version {number}."


def rows() -> list[tuple]:
    """The list, newest first."""
    return [(f"{name} {number}: {what}", None, None) for number, name, _, what in reversed(HISTORY)]
