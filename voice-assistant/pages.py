"""Your own pages on websites: "open my profile on GitHub", "my LinkedIn messages", "my Amazon orders", "the buddy repo on GitHub".

Most sites lead you to your own page by themselves when you are signed in. Where they need your user name (GitHub, Instagram,
X), it is read from ~/.buddy/accounts.json, which stays on this laptop.
"""

from __future__ import annotations

import difflib
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ACCOUNTS = Path.home() / ".buddy" / "accounts.json"
PROFILE = r"profile|account|page|channel"

# site: (how it is said or misheard, home page, {words for a page: address}); {u} is your user name there
SITES: dict[str, tuple[str, str, dict[str, str]]] = {
    "github": (r"git ?hub|get ?hub|gate ?hub|git up|gift ?hub|kit ?hub|gate (?:a|up)|git a", "https://github.com", {
        r"repo(?:sitorie|sitory|sitor|)s?|repositories|repository|projects?": "https://github.com/{u}?tab=repositories", r"stars?|starred": "https://github.com/{u}?tab=stars",
        r"notifications?": "https://github.com/notifications", r"pull requests?|prs?": "https://github.com/pulls", r"issues?": "https://github.com/issues",
        r"(?:edit|change) (?:my |the )?profile": "https://github.com/settings/profile", r"settings?": "https://github.com/settings/profile", r"gists?": "https://gist.github.com/{u}", PROFILE: "https://github.com/{u}"}),
    "linkedin": (r"linked ?in|link ?din|linkdin|linked on", "https://www.linkedin.com", {
        r"messages?|inbox|chats?|dms?": "https://www.linkedin.com/messaging/", r"notifications?": "https://www.linkedin.com/notifications/", r"jobs?": "https://www.linkedin.com/jobs/",
        r"network|connections?|requests?": "https://www.linkedin.com/mynetwork/", r"settings?": "https://www.linkedin.com/mypreferences/d/", PROFILE: "https://www.linkedin.com/in/me/"}),
    "youtube": (r"you ?tube", "https://www.youtube.com", {
        r"studio|analytics|dashboard": "https://studio.youtube.com", r"history": "https://www.youtube.com/feed/history", r"subscriptions?": "https://www.youtube.com/feed/subscriptions",
        r"watch ?later": "https://www.youtube.com/playlist?list=WL", r"liked(?: videos?)?|likes": "https://www.youtube.com/playlist?list=LL", r"playlists?": "https://www.youtube.com/feed/playlists",
        r"shorts": "https://www.youtube.com/shorts", r"settings?": "https://www.youtube.com/account", r"channel": "https://studio.youtube.com", PROFILE: "https://www.youtube.com/feed/you"}),
    "instagram": (r"insta ?gram|insta", "https://www.instagram.com", {
        r"messages?|inbox|chats?|dms?": "https://www.instagram.com/direct/inbox/", r"reels?": "https://www.instagram.com/reels/", r"explore": "https://www.instagram.com/explore/",
        r"settings?": "https://www.instagram.com/accounts/edit/", PROFILE: "https://www.instagram.com/{u}/"}),
    "facebook": (r"face ?book|fb", "https://www.facebook.com", {
        r"messages?|inbox|chats?|messenger": "https://www.facebook.com/messages/", r"notifications?": "https://www.facebook.com/notifications", r"marketplace": "https://www.facebook.com/marketplace/",
        r"friends?": "https://www.facebook.com/friends/", r"groups?": "https://www.facebook.com/groups/feed/", r"settings?": "https://www.facebook.com/settings", PROFILE: "https://www.facebook.com/me"}),
    "x": (r"twitter|x dot com|x\.com|on x", "https://x.com", {
        r"messages?|inbox|dms?": "https://x.com/messages", r"notifications?": "https://x.com/notifications", r"bookmarks?": "https://x.com/i/bookmarks", r"settings?": "https://x.com/settings/account",
        PROFILE: "https://x.com/{u}"}),
    "reddit": (r"reddit|read it", "https://www.reddit.com", {r"messages?|inbox|chats?": "https://www.reddit.com/message/inbox/", r"settings?": "https://www.reddit.com/settings/", PROFILE: "https://www.reddit.com/user/me/"}),
    "upwork": (r"up ?work|up ?walk", "https://www.upwork.com", {
        r"messages?|inbox|chats?": "https://www.upwork.com/ab/messages/rooms/", r"proposals?": "https://www.upwork.com/nx/proposals/", r"jobs?|work|feed": "https://www.upwork.com/nx/find-work/"}),
    "gmail": (r"g ?mail|google mail", "https://mail.google.com", {
        r"sent": "https://mail.google.com/mail/u/0/#sent", r"drafts?": "https://mail.google.com/mail/u/0/#drafts", r"spam|junk": "https://mail.google.com/mail/u/0/#spam",
        r"starred": "https://mail.google.com/mail/u/0/#starred", r"trash|bin": "https://mail.google.com/mail/u/0/#trash", r"settings?": "https://mail.google.com/mail/u/0/#settings/general",
        r"inbox|messages?|emails?|mails?": "https://mail.google.com/mail/u/0/#inbox"}),
    "google drive": (r"google drive|my drive|drive", "https://drive.google.com", {
        r"recent": "https://drive.google.com/drive/recent", r"shared(?: with me)?": "https://drive.google.com/drive/shared-with-me", r"trash|bin": "https://drive.google.com/drive/trash",
        r"starred": "https://drive.google.com/drive/starred"}),
    "google": (r"google", "https://www.google.com", {
        r"calendar": "https://calendar.google.com", r"photos?": "https://photos.google.com", r"docs?|documents?": "https://docs.google.com/document/", r"sheets?": "https://docs.google.com/spreadsheets/",
        r"slides?": "https://docs.google.com/presentation/", r"forms?": "https://docs.google.com/forms/", r"contacts?": "https://contacts.google.com", r"maps?": "https://www.google.com/maps",
        r"translate|translator": "https://translate.google.com", r"keep|notes": "https://keep.google.com", r"meet": "https://meet.google.com", r"classroom": "https://classroom.google.com",
        r"news": "https://news.google.com", PROFILE: "https://myaccount.google.com"}),
    "amazon": (r"amazon", "https://www.amazon.com", {r"orders?": "https://www.amazon.com/gp/css/order-history", r"cart|basket": "https://www.amazon.com/gp/cart/view.html", PROFILE: "https://www.amazon.com/gp/css/homepage.html"}),
}
NAMES = {"github": "GitHub", "linkedin": "LinkedIn", "youtube": "YouTube", "x": "X", "google drive": "Google Drive"}
OTHER = re.compile(r"\b(?:search|look up|play|watch|message|send|tell|write|type|post|publish|upload|create|make|delete|remove|push|commit|how|why|who|when|should|download|clone|"
                   r"session|folder|file|and|then|tab|close|check|read|summari[sz]e|edit my readme|call|remind)\b")
VERB = r"(?:open(?: up)?|show(?: me)?|go to|take me to|visit|bring up|pull up|view|see|get(?: me)?(?: to)?|launch|i want|let me see)"
_repos: tuple[float, list[str]] = (0.0, [])


def user(site: str) -> str:
    try:
        return str(json.loads(ACCOUNTS.read_text(encoding="utf-8")).get(site) or "")
    except (OSError, ValueError):
        return ""


def learn(site: str, name: str) -> None:
    ACCOUNTS.parent.mkdir(exist_ok=True)
    try:
        now = json.loads(ACCOUNTS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        now = {}
    ACCOUNTS.write_text(json.dumps({**now, site: name}, indent=1), encoding="utf-8")


def told(text: str) -> tuple[str, str] | None:
    """"my instagram username is sam_92" -> ("instagram", "sam_92")"""
    m = re.search(r"\bmy (.+?) (?:user ?name|handle|user id) is (.+?)[.!?\s]*$", text, re.I)
    if not m:
        return None
    for site, (said, _, _) in SITES.items():
        if re.fullmatch(said, m.group(1).strip().lower()):
            name = re.sub(r"\s+(?:underscore|under score)\s+", "_", m.group(2), flags=re.I)
            name = re.sub(r"\s+dot\s+", ".", name, flags=re.I).replace(" ", "").lstrip("@")
            return (site, name) if re.fullmatch(r"[\w.-]{2,40}", name) else None
    return None


def repos() -> list[str]:
    """The names of your public repositories, as GitHub lists them for anyone."""
    global _repos
    if time.time() - _repos[0] < 600 or not user("github"):
        return _repos[1]
    try:
        req = urllib.request.Request(f"https://api.github.com/users/{urllib.parse.quote(user('github'))}/repos?per_page=100", headers={"User-Agent": "desktop-assistant"})
        with urllib.request.urlopen(req, timeout=6) as r:
            found = json.load(r)
            _repos = (time.time(), [x["name"] for x in found])
            _about[:] = [{"name": x["name"], "about": str(x.get("description") or "")[:200], "language": x.get("language") or ""} for x in found]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return _repos[1]


_about: list[dict] = []


def repo_list() -> list[dict]:
    """Your public repositories with what each is about."""
    repos()
    return list(_about)


def asked(t: str) -> tuple[str, str] | None:
    """(address, what to say) for "open my profile on github"; None when it is not about a page of a site he knows."""
    t = re.sub(r"\s+", " ", re.sub(r"[^\w'. ]", " ", t.lower())).strip(" .")
    t = re.sub(r"^(?:(?:no|okay|ok|now|so|hey|buddy|please|just|can you|could you|i said|i meant|to)\s+)+", "", t)
    t = re.sub(r"\s+(?:please|for me|now|again|slash)$", "", t)
    for site, (said, home, pages) in SITES.items():
        found = re.search(rf"\b(?:{said})\b", t)
        if not found:
            continue
        rest = (t[:found.start()] + " " + t[found.end():]).strip()
        rest = re.sub(rf"^{VERB}\b", " ", rest).strip()
        if OTHER.search(rest):
            return None
        rest = " ".join(re.sub(r"\b(?:my|the|own|on|in|of|at|to|from|chrome|browser|website|site|dot com|slash|s|a|page of|for|up|please|section|tab)\b", " ", rest).split())
        rest = " ".join(dict.fromkeys(re.sub(rf"\b(?:{said})\b", " ", rest).split()))
        name = NAMES.get(site, site.title())
        if not rest:
            return None                                          # only the site itself: that is an ordinary "open"
        for words, url in pages.items():
            if re.fullmatch(rf"(?:{words})(?: (?:{PROFILE}))?", rest):
                what = rest.split()[0] if words != PROFILE else "profile"
                if "{u}" in url and not user(site):
                    return home, f"I opened {name}, but I don't know your user name there. Say: my {name} username is, and the name."
                return url.replace("{u}", urllib.parse.quote(user(site))), f"Opened your {name} {what}."
        if site == "github":                                     # "my buddy repo on github"
            want = re.sub(r"[^a-z0-9]", "", re.sub(r"\b(?:repo|repository|project|code|named|called)\b", "", rest))
            best = max(((max(difflib.SequenceMatcher(None, want, s).ratio(), 0.9 if len(want) > 3 and want in s else 0), r)
                        for r in repos() for s in [re.sub(r"[^a-z0-9]", "", r.lower())]), default=(0, ""))
            if want and best[0] >= 0.7:
                return f"https://github.com/{user('github')}/{best[1]}", f"Opened your {best[1].replace('-', ' ')} repository."
        return None
    return None
