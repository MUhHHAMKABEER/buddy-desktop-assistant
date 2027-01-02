"""Tidies dictated words, entirely on this PC: fillers, corrections, bullet points and your own shortcuts."""

from __future__ import annotations

import difflib
import re

_DAYS = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day|today|tomorrow|tonight"
_MONTHS = r"january|february|march|april|may|june|july|august|september|october|november|december"
_NUMBER = (r"\d+(?::\d+)?(?:\s*(?:am|pm|a\.m\.|p\.m\.))?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
           r"fifteen|twenty|thirty|forty|fifty")
_KINDS = [rf"\b(?:{_DAYS})\b", rf"\b(?:{_MONTHS})\b", rf"\b(?:{_NUMBER})\b"]
_CORRECTION = re.compile(r"[\s,.\u2014-]*\b(?:no[\s,]+)?(?:wait[\s,]+)?(?:actually[\s,]+)?(?:make (?:that|it)|i mean|i meant)\b[\s,]+"
                         r"(?P<new>[^.!?\n,]{1,40})", re.I)


def _correct(text: str) -> str:
    """'on Monday, actually make that Tuesday' -> 'on Tuesday'"""
    while True:
        m = _CORRECTION.search(text)
        if not m:
            return text
        before, new, after = text[:m.start()], m.group("new").strip(), text[m.end():]
        explicit = re.search(r"actually|wait|make that|\bno\b|i mean", m.group(0), re.I)
        swapped = None
        for kind in _KINDS:
            fresh = re.search(kind, new, re.I)
            old = list(re.finditer(kind, before, re.I))
            if fresh and old:
                swapped = before[:old[-1].start()] + fresh.group(0) + before[old[-1].end():] + new[fresh.end():]
                break
        if swapped is None:
            words = before.split(" ")
            if not explicit or len(new.split()) > 3 or len(words) <= len(new.split()):
                return text                                   # not clearly a correction: leave the words alone
            swapped = " ".join(words[:-len(new.split())] + [new])
        text = swapped + after


def tidy(text: str, snippets: dict | None = None, words: list | None = None) -> str:
    whole = re.sub(r"[^\w\s]", "", text).strip().lower()
    for name, full in (snippets or {}).items():
        if whole == name.lower():
            return full
    text = re.sub(r"(?:,\s*)?\b(?:u+m+|u+h+|e+r+m*|hmm+)\b(?:\s*,)?\s*", " ", text, flags=re.I)
    text = re.sub(r"\b(\w+)(?:[\s,]+\1\b)+", lambda m: m.group(0) if m.group(1).lower() in
                  ("that", "had", "very", "really", "no", "bye", "ha") or m.group(1).isdigit() else m.group(1), text, flags=re.I)
    scratched = re.split(r"[\s,.]*\bscratch that\b[\s,.]*", text, flags=re.I)
    if len(scratched) > 1:                                    # drops the sentence just before it
        kept = ""
        for part in scratched[:-1]:
            kept = re.sub(r"[^.!?]*$", "", (kept + " " + part).strip().rstrip(".!? "))
        text = (kept + " " + scratched[-1]).strip()
    text = _correct(text)
    if re.search(r"\b(?:bullet point|next bullet|new bullet)\b", text, re.I):
        head, *items = re.split(r"[\s,.:]*\b(?:bullet point|next bullet|new bullet)\b[\s,.:]*", text, flags=re.I)
        items = [i.strip(" ,.") for i in items if i.strip(" ,.")]
        text = (head.strip() + ":\n" if head.strip() else "") + "\n".join("- " + i[:1].upper() + i[1:] for i in items)
    text = re.sub(r"[\s,.]*\bnew paragraph\b[\s,.]*", "\n\n", text, flags=re.I)
    text = re.sub(r"[\s,.]*\bnew line\b[\s,.]*", "\n", text, flags=re.I)
    for right in words or []:                                 # names you taught him
        if " " not in right and len(right) > 3:
            text = re.sub(r"\b[A-Za-z]{4,}\b", lambda m: right if m.group(0)[0].lower() == right[0].lower() and
                          difflib.SequenceMatcher(None, m.group(0).lower(), right.lower()).ratio() > 0.86 else m.group(0), text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r" +([,.!?])", r"\1", text).strip()
    return text[:1].upper() + text[1:] if text else text


def despell(text: str) -> str:
    """A name said and then spelled is one name: 'named plan, p-lan' -> 'named plan'. The spelling wins."""
    squash = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())

    def fix(m: re.Match) -> str:
        word, spelled = m.group("word"), squash(m.group("spell"))
        if len(spelled) < 3:
            return m.group(0)
        if squash(word) == spelled:
            return word
        if difflib.SequenceMatcher(None, squash(word), spelled).ratio() >= 0.5:
            return spelled.upper() if m.group("spell").isupper() else spelled
        return m.group(0)

    spell = r"(?P<spell>(?:[A-Za-z][-. ]){2,}[A-Za-z]\b|[A-Za-z](?:-[A-Za-z]{1,4})+\b)"
    return re.sub(r"\b(?P<word>[A-Za-z0-9]{3,})\b[\s,.]+(?:(?:spelled|spelt|that'?s|that is|as in)[\s,:]+)?" + spell, fix, text)
