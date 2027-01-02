"""The people you can message: names and numbers from a contacts file (.vcf from an iPhone, or .csv from Google), kept in contacts.json on this laptop.

Nothing of it goes online. A name that was heard wrongly is compared by its sound ("my dresser number" is close to "Mudassar Plan"); unless it is
clear he asks, and what you picked once he knows from then on.
"""

from __future__ import annotations

import csv
import difflib
import io
import json
import os
import quopri
import re
from pathlib import Path
from urllib.parse import quote

FILE = Path(__file__).resolve().parent / "contacts.json"      # yours: never in the public copy
SURE, MAYBE = 0.86, 0.5
LEARN = re.compile(r"(?:learn|import|load|read|get|update|save|take|know)(?: all)? (?:my|the)(?: whatsapp| phone| iphone)? (?:contacts?|numbers)(?: list| file)?", re.I)
SHOW = re.compile(r"(?:show|list|open)(?: me)?(?: all)?(?: of)? (?:my|the)(?: whatsapp)? (?:contacts?|numbers)(?: list)?|how many contacts do (?:i|you) have|whose numbers do you have", re.I)
FORGET = re.compile(r"(?:forget|delete|remove) (?:all )?(?:my|the) contacts", re.I)
NUMBER = re.compile(r"(?:what(?:'s| is)|tell me|show me|find|give me|look up|search for|do you have) (?:the )?(?:(?:phone |whatsapp )?number (?:of|for) (?P<a>.+)|(?P<b>.+?)(?:'s|s'| his| her)? (?:phone |whatsapp )?number)", re.I)
FIND = re.compile(r"(?:find|search(?: for)?|look for|look up) (?P<a>.+?) (?:in|on|from) (?:my )?(?:whatsapp|contacts|phone)(?: contacts)?|(?:search|look)(?: on| in)? (?:my )?(?:whatsapp|contacts) for (?P<b>.+)", re.I)


def number(text: str, home: str = "92") -> str:
    """Only digits, with the country in front."""
    digits = re.sub(r"[^\d+]", "", text)
    if digits.startswith("+"):
        return digits[1:].replace("+", "")
    if digits.startswith("00"):
        return digits[2:]
    return home + digits[1:] if digits.startswith("0") else home + digits if len(digits) == 10 and home == "92" and digits[0] == "3" else digits


def read(text: str, home: str = "92") -> dict[str, list[str]]:
    """{name: [numbers]} from a .vcf or a .csv."""
    people: dict[str, list[str]] = {}

    def add(name: str, numbers: list[str]) -> None:
        name = " ".join(name.split())[:80]
        good = [n for n in (number(x, home) for x in numbers) if 7 <= len(n) <= 15]
        if name and good:
            have = people.setdefault(name, [])
            have += [n for n in dict.fromkeys(good) if n not in have]

    if "BEGIN:VCARD" in text[:2000].upper():
        text = re.sub(r"\r?\n[ \t]", "", text)                 # long lines are folded
        for card in re.split(r"(?i)BEGIN:VCARD", text)[1:]:
            name = other = ""
            phones = []
            for line in re.sub(r"=\r?\n", "", card).splitlines():
                head, _, value = line.partition(":")
                key = head.split(";")[0].split(".")[-1].upper()
                if "QUOTED-PRINTABLE" in head.upper():
                    value = quopri.decodestring(value.encode()).decode("utf-8", "replace")
                value = re.sub(r"\\([,;\\])", r"\1", value).strip()
                if key == "FN":
                    name = value
                elif key == "N":
                    last, first, *more = [*value.split(";"), "", ""]
                    other = " ".join([first, *more[:1], last])
                elif key == "ORG":
                    other = other.strip() or value.strip(";")
                elif key == "TEL":
                    phones.append(value.removeprefix("tel:"))
            add(name or other, phones)
        return people
    for row in csv.DictReader(io.StringIO(text)):
        row = {str(k or "").strip().lower(): str(v or "").strip() for k, v in row.items() if not isinstance(v, list)}
        name = row.get("name") or row.get("display name") or " ".join(x for x in (row.get("first name") or row.get("given name"), row.get("middle name"), row.get("last name") or row.get("family name")) if x) or row.get("organization name", "")
        add(name, [x for k, v in row.items() if re.search(r"phone|mobile", k) and not re.search(r"label|type", k) for x in re.split(r"\s*:::\s*|;", v) if x])
    return people


def files(folders: list[Path]) -> list[Path]:
    """Contacts files lying around, newest first."""
    found = [p for f in folders if f.is_dir() for p in f.iterdir() if p.suffix.lower() == ".vcf" or p.suffix.lower() == ".csv" and "contact" in p.name.lower()]
    return sorted(found, key=lambda p: -p.stat().st_mtime)


SAME = (("ph", "f"), ("sh", "s"), ("ch", "c"), ("kh", "k"), ("gh", "g"), ("th", "t"), ("ck", "k"), ("q", "k"), ("x", "ks"), ("z", "s"), ("j", "c"), ("p", "b"), ("v", "b"), ("w", "b"), ("d", "t"))


def _bones(s: str) -> str:
    """Only the sounds that survive a bad microphone."""
    for a, b in SAME:
        s = s.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouyh]", "", s))


def _plain(s: str) -> str:
    return re.sub(r"[^\w]+", " ", s.lower()).strip()


def score(said: str, name: str) -> float:
    a, b = _plain(said), _plain(name)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    x, y = a.split(), b.split()
    if all(w in y for w in x):                                 # "Ali" of "Ali Raza"
        return 0.95
    alike = lambda p, q: difflib.SequenceMatcher(None, p, q, autojunk=False).ratio()
    a, b = a.replace(" ", ""), b.replace(" ", "")
    whole = 0.5 * alike(a, b) + 0.5 * alike(_bones(a), _bones(b))
    words = sum(max(0.5 * alike(w, v) + 0.5 * alike(_bones(w), _bones(v)) for v in y) for w in x) / len(x) if len(x) < len(y) or len(x) == len(y) else 0.0
    joined = max((0.5 * alike(a, v) + 0.5 * alike(_bones(a), _bones(v)) for v in y), default=0.0) if len(x) > 1 and len(a) > 4 else 0.0      # "shah zaib" is one name
    return max(whole, words * 0.97, joined * 0.95)


class Contacts:
    def __init__(self, path: Path = FILE) -> None:
        self.path = path
        try:
            kept = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            kept = {}
        self.people, self.heard = kept.get("people", {}), kept.get("heard", {})

    def keep(self) -> None:
        part = self.path.with_suffix(".tmp")
        part.write_text(json.dumps({"people": self.people, "heard": self.heard}, ensure_ascii=False, indent=0), encoding="utf-8")
        os.replace(part, self.path)

    def learn(self, text: str, home: str = "92") -> tuple[int, int]:
        """(how many were in the file, how many of them are new)"""
        got = read(text, home)
        new = sum(name not in self.people for name in got)
        self.people.update(got)
        if got:
            self.keep()
        return len(got), new

    def forget(self) -> None:
        self.people, self.heard = {}, {}
        self.path.unlink(missing_ok=True)

    def meant(self, said: str, name: str) -> None:
        """You picked this person for these words."""
        if _plain(said) != _plain(name):
            self.heard[_plain(said)] = name
            self.keep()

    def find(self, said: str) -> tuple[str | None, list[str]]:
        """(the one it clearly is or None, the likely ones, best first)"""
        known = self.heard.get(_plain(said))
        if known in self.people:
            return known, [known]
        ranked = sorted(((score(said, n), n) for n in self.people), key=lambda x: (-x[0], len(x[1])))[:5]
        likely = [n for s, n in ranked if s >= MAYBE]
        if not likely:
            return None, []
        best, second = ranked[0][0], ranked[1][0] if len(ranked) > 1 else 0.0
        clear = best == 1.0 or best >= SURE and best - second > 0.06
        return (likely[0] if clear else None), likely


def link(digits: str, text: str = "") -> str:
    """Opens exactly this chat in the WhatsApp app, the words typed but not sent."""
    return f"whatsapp://send?phone={digits}" + (f"&text={quote(text)}" if text else "")


HOW = "I don't have your contacts yet. On your iPhone open Contacts, tap Lists, hold All Contacts and tap Export. Send that file to yourself, download it here, and say: learn my contacts."


class People:
    """Part of Buddy (see extras.py)."""
    contacts: Contacts | None = None

    def contact_request(self, text: str, t: str) -> bool:
        if self.contacts is None or getattr(self, "pending", None) or getattr(self, "expect", None):
            return False
        c = self.contacts
        if LEARN.fullmatch(t):
            self.contacts_learn()
        elif FORGET.fullmatch(t):
            self.ask_first(f"Forget all {len(c.people)} contacts?", lambda: (c.forget(), self.reply("Okay, I've forgotten your contacts.", follow_up=True)))
        elif SHOW.fullmatch(t):
            if not c.people:
                self.reply(HOW, follow_up=True)
            else:
                self.sheet("Your contacts", [(n, lambda n=n: self.contact_card(n), None) for n in sorted(c.people, key=str.lower)], f"I have {len(c.people)} contacts.", private=True)
        elif m := NUMBER.fullmatch(t) or FIND.fullmatch(t):
            said = m["a"] or m["b"]
            if re.search(r"\b(?:my|this|version|room|ip|tab|order|flight)\b", said):
                return False
            if not c.people:
                self.reply(HOW, follow_up=True)
            else:
                self.who(said, self.contact_card)
        else:
            return False
        return True

    def contacts_learn(self) -> None:
        import commands
        from assistant import log
        found = files([commands.user_folder(x) for x in ("downloads", "desktop", "documents")])
        if not found:
            self.reply(HOW, follow_up=True)
            return
        try:
            raw = found[0].read_bytes()
            text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig", "replace")
            n, new = self.contacts.learn(text, str(self.cfg.get("dial_code", "92")))
        except OSError:
            n = new = 0
        log(f"Contacts: {n} in the file, {new} new")           # how many, never who
        self.reply(f"Done. I know {len(self.contacts.people)} contacts now. Just say who to message." if n else "I found no names with numbers in that file.", mood="happy" if n else "sad", follow_up=True)

    def contact_card(self, name: str) -> None:
        numbers = self.contacts.people.get(name, [])
        self.sheet(name, [(f"+{n}", lambda n=n: self._copy("+" + n), None) for n in numbers], f"Here is {name}. Click a number to copy it.", private=True)

    def who(self, said: str, do) -> None:
        """Calls do(name) once it is clear who is meant."""
        sure, likely = self.contacts.find(said)
        if sure:
            do(sure)
            return
        if not likely:
            self.reply(f"I can't find {said} in your contacts.", mood="sad", follow_up=True)
            return

        def picked(name: str) -> None:
            self.expect = None
            self.contacts.meant(said, name)
            do(name)

        def answer(text: str) -> None:
            import commands
            t = commands.normalize(text)
            if re.match(r"(?:no|none|nobody|neither|cancel|never ?mind|stop)\b", t):
                self.reply("Okay, nobody.", follow_up=True)
                return
            if re.match(r"(?:yes|yeah|yep|right|correct|sure|okay|ok)\b", t):
                picked(likely[0])
                return
            places = {"first": 0, "one": 0, "1": 0, "second": 1, "two": 1, "2": 1, "third": 2, "three": 2, "3": 2, "fourth": 3, "four": 3, "4": 3, "fifth": 4, "five": 4, "5": 4}
            n = next((places[w] for w in t.split() if w in places), None)
            name = likely[n] if n is not None and n < len(likely) else max(likely, key=lambda x: score(text, x))
            if n is None and score(text, name) < 0.6:
                name = self.contacts.find(text)[0]
            picked(name) if name else self.reply("I still don't know who. Click the name next time.", mood="sad", follow_up=True)
        self.expect_next(answer, 60)
        self.sheet("Who do you mean?", [(f"{i}. {n}", lambda n=n: picked(n), None) for i, n in enumerate(likely, 1)],
                   f"Do you mean {likely[0]}?" if len(likely) == 1 else f"Do you mean {', '.join(likely[:-1][:2])} or {likely[-1] if len(likely) < 4 else 'somebody else on the list'}?", private=True)

    def message_person(self, name: str, body: str) -> None:
        """The chat in the WhatsApp app with your words in it. He sends it only on your yes, and only when nobody touched anything meanwhile."""
        import time
        import windows
        from proactive import idle_seconds
        os.startfile(link(self.contacts.people[name][0], body))
        app, end = None, time.time() + 15
        while time.time() < end:
            time.sleep(0.5)
            app = windows.front()
            if app and "whatsapp" in app["exe"]:
                break
            app = None
        if not app:
            self.reply("WhatsApp didn't open.", mood="sad", follow_up=True)
            return
        time.sleep(1.5)
        opened = time.time()

        def send() -> None:
            front = windows.front()
            if not front or "whatsapp" not in front["exe"] or idle_seconds() < time.time() - opened - 0.5:
                self.reply("You clicked something since, so I'm not sure it's still the right chat. Press Enter yourself.", mood="sad")
                return
            self.make_agent()
            self.agent.hands.press("enter")
            self.reply("Sent.")
        self.ask_first(f"It's in {name}'s chat: {body}. Shall I send it?", send)
