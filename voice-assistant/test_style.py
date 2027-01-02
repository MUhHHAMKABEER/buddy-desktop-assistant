"""STYLE.md says what the code does: every colour by its name, and the letters of the open notch."""
import re, sys
from pathlib import Path
import cards, home, notch
ok = bad = 0
def check(what, got, want=True):
    global ok, bad
    if got == want: ok += 1
    else: bad += 1; print("FAIL ", what, "\n      got", got, "\n      want", want)
text = Path(__file__).with_name("STYLE.md").read_text(encoding="utf-8")
named = re.findall(r"^\| `([A-Z_]+)` \| `(#[0-9A-F]{6})`", text, re.M)
check("all colours are there", len(named), 15)
for name, value in named: check(name, getattr(notch, name, None) or getattr(cards, name), value)
known = {v for _, v in named}
check("no colour without a name", [c for c in re.findall(r"#[0-9A-Fa-f]{6}", text) if c not in known], [])
check("the letters", [(Path(f.path).name.lower(), f.size) for f in home.faces(lambda v: round(v))], [("segoeui.ttf", 16), ("segoeui.ttf", 11), ("segoeui.ttf", 10), ("seguisb.ttf", 12)])
check("widths", (notch.OPEN_W, home.WIDE), (460, 560))
print(f"{ok}/{ok + bad} passed"); sys.exit(bool(bad))
