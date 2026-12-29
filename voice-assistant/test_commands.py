"""Check what each spoken phrase would do, without doing it.  Run: uv run python test_commands.py"""

import json
from pathlib import Path

import commands

cfg = json.loads((Path(__file__).parent / "config.json").read_text(encoding="utf-8"))

CASES = [
    ("Open Chrome.", "app", "chrome"),
    ("Hey, can you open WhatsApp please?", "url", "https://web.whatsapp.com"),
    ("Open YouTube.", "url", "https://www.youtube.com"),
    ("Search YouTube for lofi beats.", "url", "https://www.youtube.com/results?search_query=lofi+beats"),
    ("Play Coke Studio on YouTube.", "url", "https://www.youtube.com/results?search_query=coke+studio"),
    ("Search for computer networks OSI model.", "url", "https://www.google.com/search?q=computer+networks+osi+model"),
    ("Google weather in Rawalpindi", "url", "https://www.google.com/search?q=weather+in+rawalpindi"),
    ("Open github dot com.", "url", "https://github.com"),
    ("Open file explorer.", "app", "explorer"),
    ("Open my downloads", "app", "explorer shell:Downloads"),
    ("Open settings.", "app", "ms-settings:"),
    ("Volume up.", "keys", "volume_up"),
    ("Turn the volume down.", "keys", "volume_down"),
    ("Mute.", "keys", "mute"),
    ("Pause.", "keys", "play_pause"),
    ("Next song.", "keys", "next"),
    ("Take a screenshot.", "keys", "screenshot"),
    ("Show desktop.", "keys", "show_desktop"),
    ("Lock my laptop.", "lock", ""),
    ("Close this window.", "keys", "close_window"),
    ("New tab.", "keys", "new_tab"),
    ("Type Hello Sam, how are you?", "type", "Hello Sam, how are you?"),
    ("Open Gmail.", "url", "https://mail.google.com"),
    ("What is the capital of France?", "unknown", None),
]

fails = 0
for text, kind, target in CASES:
    a = commands.parse(text, cfg)
    ok = a.kind == kind and (target is None or a.target == target)
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {text!r:50} -> {a.kind}: {a.target}   ({a.say})")

# Installed-app lookup through Start menu shortcuts (depends on this PC)
for name in ["open notepad", "open word", "open spotify", "open vlc", "open whatsapp desktop"]:
    a = commands.parse(name, cfg)
    print(f"INFO  {name!r:50} -> {a.kind}: {a.target}")

print(f"\n{len(CASES) - fails}/{len(CASES)} passed")
raise SystemExit(1 if fails else 0)
