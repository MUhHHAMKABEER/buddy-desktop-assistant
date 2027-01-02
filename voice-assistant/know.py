"""What he knows about this computer: your folders and projects and what each one is, your GitHub repositories, the apps,
the laptop itself, and which of all these things are Buddy himself.

Collected in the background on this laptop and kept in memory only. With a question only the few lines that fit it go along.
"""

from __future__ import annotations

import json
import os
import platform
import re
import threading
import time
from collections import Counter
from pathlib import Path

import aware
import commands
import pages
import places
import recall

HERE = Path(__file__).resolve().parent
EVERY = 1800
PROJECT = ("package.json", "pyproject.toml", "requirements.txt", ".git", "index.html", "main.py", "app.py", "pom.xml", "build.gradle", "Cargo.toml", "docker-compose.yml")
KINDS = {"Word documents": (".docx", ".doc"), "PDFs": (".pdf",), "slides": (".pptx", ".ppt"), "spreadsheets": (".xlsx", ".xls", ".csv"), "pictures": (".png", ".jpg", ".jpeg", ".webp", ".gif", ".heic"),
         "videos": (".mp4", ".mkv", ".mov", ".avi", ".webm"), "sound files": (".mp3", ".wav", ".m4a", ".ogg"), "text files": (".txt", ".md"), "Python files": (".py",), "web files": (".html", ".css", ".js", ".ts", ".tsx", ".jsx"),
         "Java files": (".java",), "C and C++ files": (".c", ".cpp", ".h"), "zip files": (".zip", ".rar", ".7z"), "installers": (".exe", ".msi"), "notebooks": (".ipynb",), "JSON files": (".json",)}
_COMMON = set("the a an my your his her this that these those is are was it its in on at of for to from with and or not about what which who how where when why do does did has have had can could tell show me "
              "open close folder folders file files project projects app apps repo repository code github desktop documents downloads laptop computer pc screen window tab google chrome file explorer new main test "
              "page home work data app web site website page search make good want know thing things something anything inside there here you him he them name called buddy claude microsoft windows".split())
ALL = re.compile(r"\b(?:what|which|list|tell|how many|show|all|every|do you know|name)\b.*\b(?:projects?|repos?(?:itor(?:y|ies))?|folders?|work(?:ing)? on|on (?:my|this) (?:computer|laptop|pc|desktop)|know about my (?:computer|laptop|pc|files))\b", re.I)
MACHINE = re.compile(r"\b(?:laptop|computer|pc|machine|processor|cpu|ram|memory|graphics?|gpu|disk|drive|storage|windows version|model|specs?|specifications?|hardware|screens?|monitors?)\b", re.I)
APPS = re.compile(r"\b(?:apps?|applications?|programs?|software|installed|have i got|do i have)\b", re.I)
HIMSELF = re.compile(r"\b(?:buddy|you|your|yourself|yours|assistant|notch|island|his|him|he)\b", re.I)


def _here(p: Path) -> bool:
    """False for a file that is only online (OneDrive): reading it would download it."""
    try:
        return not os.stat(p).st_file_attributes & 0x441000
    except (OSError, AttributeError):
        return False


def _read(p: Path, limit: int = 6000) -> str:
    try:
        if not _here(p):
            return ""
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except OSError:
        return ""


def first_words(readme: str) -> str:
    """The title and the first real sentence of a README."""
    title, body = "", ""
    fenced = False
    for line in readme.splitlines():
        line = line.strip()
        if line.startswith("```"):
            fenced = not fenced
        if fenced or not line or re.match(r"[!\[<|>`=-]|\*{3}|\d+\.|https?:", line):
            continue
        plain = re.sub(r"\s+", " ", re.sub(r"!?\[([^\]]*)\]\([^)]*\)|[*_`#]", lambda m: m[1] or "", line)).strip()
        if line.startswith("#"):
            title = title or plain
            if body:
                break
        else:
            body = f"{body} {plain}".strip()
            if len(body) > 160 or re.search(r"[.!?]$", body):
                break
    body = re.split(r"(?<=[.!?]) ", body)[0]
    return ". ".join(x.rstrip(".") for x in (title, body) if x)[:220]


def describe(p: Path, names: list[str]) -> str:
    """What a folder is, from what is in it."""
    low = {n.lower(): n for n in names}
    for n in ("readme.md", "readme.txt", "readme", "design.md", "claude.md"):
        if n in low:
            words = first_words(_read(p / low[n]))
            if len(words) > 12:
                return words
    if "package.json" in low:
        try:
            j = json.loads(_read(p / low["package.json"], 20000))
            if j.get("description"):
                return str(j["description"])[:200]
        except (ValueError, AttributeError):
            pass
    if "pyproject.toml" in low:
        m = re.search(r'^description\s*=\s*"([^"]{8,200})"', _read(p / low["pyproject.toml"]), re.M)
        if m and "add your description" not in m[1].lower():
            return m[1]
    return ""


def contents(names: list[str], folders: list[str]) -> str:
    ends = Counter(os.path.splitext(n)[1].lower() for n in names)
    kinds = [(sum(ends[e] for e in exts), kind) for kind, exts in KINDS.items()]
    parts = [f"{n} {kind}" for n, kind in sorted(kinds, reverse=True) if n][:3]
    inside = [f for f in folders if not f.startswith(".") and f.lower() not in recall.SKIP_DIRS and not recall.NEVER.search(f)][:6]
    return "; ".join(x for x in (", ".join(parts), "folders: " + ", ".join(inside) if inside else "") if x)


def remote(p: Path) -> str:
    """owner/name of the GitHub repository a folder belongs to."""
    m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?\s*$", _read(p / ".git" / "config"), re.M)
    return m[1] if m else ""


def squash(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def tokens(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", s).lower()) if len(w) > 2 and w not in _COMMON}


class Know:
    about = None                                            # asked for a line about you when the question is about you

    def __init__(self, log=print) -> None:
        self.log = log
        self.things: list[dict] = []                            # {name, kind, about, where, me}
        self.mine = {squash(HERE.name)}                         # names that stand for Buddy himself
        self.repo = ""

    def run(self) -> None:
        while True:
            try:
                self.look()
            except Exception as e:                              # one odd folder must not end it
                self.log(f"Could not learn the folders: {type(e).__name__}: {e}")
            time.sleep(EVERY)

    def start(self) -> None:
        threading.Thread(target=self.run, daemon=True).start()

    # ------------------------------------------------------------- collecting
    def look(self) -> None:
        begun, found = time.time(), []
        self._himself()
        for root in places.roots():
            self._folder(root, root, 0, found)
        for r in pages.repo_list():
            me = squash(r["name"]) in self.mine
            found.append({"name": r["name"], "kind": "GitHub repository", "me": me, "where": f"github.com/{pages.user('github')}",
                          "about": r["about"] + (f" ({r['language']})" if r["language"] else "")})
        self.things = found
        self.log(f"Computer: knows {len(found)} folders, projects and repositories ({time.time() - begun:.1f}s)")

    def _himself(self) -> None:
        """His own code: this folder, and the copy of it that is on GitHub."""
        for p in [HERE, *HERE.parent.iterdir()]:
            if p == HERE or p.is_dir() and (p / HERE.name / "buddy.py").exists():
                self.mine.add(squash(p.name))
                r = remote(p)
                if r:
                    self.repo = r
                    self.mine.add(squash(r.split("/")[1]))

    def _folder(self, p: Path, root: Path, deep: int, found: list) -> None:
        names, folders = [], []
        try:
            with os.scandir(p) as it:
                for n, e in enumerate(it):
                    if n > 400:
                        break
                    (folders if e.is_dir(follow_symlinks=False) else names).append(e.name)
        except OSError:
            return
        project = [m for m in PROJECT if m in names or m in folders]
        if deep:
            me = p == HERE or squash(p.name) in self.mine and p.parent == HERE.parent
            about = describe(p, names) if project or any(n.lower().startswith("readme") for n in names) else ""
            project = project or ["readme"] * bool(about and deep > 1)
            on = remote(p) if ".git" in folders else ""
            place = " in ".join([*reversed([x.name for x in list(p.relative_to(root.parent).parents)[:-1]])][::-1]) or root.name
            found.append({"name": p.name, "kind": "project" if project else "folder", "me": me, "where": place, "path": str(p),
                          "about": " ".join(x for x in (about, f"On GitHub as {on}." if on else "", "" if about else contents(names, folders)) if x)})
        if project and deep or deep >= 3:                        # a project's own folders are its parts
            return
        for f in sorted(folders):
            if f.startswith((".", "$", "~")) or f.lower() in recall.SKIP_DIRS or recall.NEVER.search(f) or aware.PRIVATE.search(f):
                continue
            self._folder(p / f, root, deep + 1, found)

    # ------------------------------------------------------------- using it
    def himself(self) -> str:
        """Always sent along, so he never takes himself for somebody else."""
        return (f"You are Buddy: the black notch at the top of the screen with two eyes. The user built you. Your own code is the folder \"{HERE.name}\""
                + (f", and its public copy is the GitHub repository {self.repo}" if self.repo else "") + ". If one of those, or a page about them, is open or asked about, it is YOU: "
                "say \"my own code\", \"me\", never \"some assistant called Buddy\". When they say Buddy, the notch, the assistant or the voice assistant they mean you.")

    def about_title(self, title: str) -> str:
        """What the thing in a window's title is: "your own code", or what your project of that name is about. '' when unknown."""
        flat = squash(title)
        repo = self.repo or "-/-"
        if repo.lower() in title.lower() or squash(repo.split("/")[1]) in flat or re.search(rf"(?:^|[\\/ ]){re.escape(HERE.name)}(?:$|[\\/ ])", title, re.I):
            return "this is YOU, Buddy: your own code. Say: that's me, my own code"
        for x in sorted(self.things, key=lambda x: (-len(x["name"]), x["kind"] != "project")):
            n = squash(x["name"])
            if len(n) >= 5 and x["kind"] != "folder" and n in flat and n not in _COMMON:
                return f"the user's own {x['kind']}" + (": " + x["about"][:90] if x["about"] else "")
        return ""

    def _line(self, x: dict, long: bool = True) -> str:
        what = f"- {x['kind']} \"{x['name']}\"" + (f" (in {x['where']})" if long and x["kind"] != "GitHub repository" else "")
        return what + (" = YOU, your own code (say: that's me, my own code)" if x["me"] else "") + (f": {x['about'][:230 if long else 80]}" if x["about"] else "")

    def find(self, question: str, most: int = 6) -> list[dict]:
        """The things a question names, the best first."""
        flat, said = squash(question), tokens(question)
        hits = []
        for x in self.things:
            n, parts = squash(x["name"]), tokens(x["name"])
            score = 3 if len(n) > 3 and n in flat and n not in _COMMON else 2 * len(parts & said) / len(parts) if parts else 0
            if not score and said:                              # misheard by a letter: "paper back"
                score = 1.2 if len(n) > 5 and any(_near(n, squash(w)) for w in _groups(question)) else 0
            if score >= 0.9:
                hits.append((score + (x["kind"] != "folder") * 0.5, -len(hits), x))
        return [x for *_, x in sorted(hits, key=lambda h: h[:2], reverse=True)[:most]]

    def facts(self, question: str) -> str:
        """Himself, and the lines about this computer that fit the question."""
        out = [self.himself()]
        if self.about and (you := self.about(question)):
            out.append(you)
        hits = self.find(question)
        if ALL.search(question):
            want = question.lower()
            pool = [x for x in self.things if (x["kind"] == "GitHub repository" if re.search(r"\brepo|github\b", want) else x["kind"] == "project" if "project" in want or "working on" in want or "work on" in want else True)]
            if "desktop" in want:
                pool = [x for x in pool if x["where"] == "Desktop"] or pool
            out += [self._line(x, long=False) for x in pool[:28]] + ([f"- and {len(pool) - 28} more"] if len(pool) > 28 else [])
        out += [self._line(x) for x in hits if not ALL.search(question)]
        if HIMSELF.search(question) and re.search(r"\b(?:made|built|written|work|code|run|folder|files|language|model|voice|hear)\b", question, re.I):
            out.append("- how you work: written in Python on this laptop; you hear your name with Vosk, understand speech with Whisper on Groq (or on the laptop without internet), plan with an AI model on Groq, and speak with a voice that runs on the laptop")
        if MACHINE.search(question):
            import displays
            out.append(f"- this laptop: {laptop()}; {displays.where_are_they()}")
        if APPS.search(question):
            names = sorted({n for n in commands._apps if len(n) < 32 and not re.search(r"uninstall|readme|help|license|manual|website", n, re.I)}) if isinstance(commands._apps, dict) else []
            named = [n for n in names if tokens(n) & tokens(question)]
            out.append("- installed apps" + (f" that fit: {', '.join(named[:8])}" if named else f" ({len(names)}): {', '.join(names[:60])}"))
        return aware.clean("\n".join(out))


def _groups(q: str) -> list[str]:
    w = re.findall(r"[a-z0-9]+", q.lower())
    return [" ".join(w[i:i + n]) for n in (1, 2, 3) for i in range(len(w) - n + 1)]


def _near(a: str, b: str) -> bool:
    import difflib
    return abs(len(a) - len(b)) <= 2 and a[0] == b[0] and difflib.SequenceMatcher(None, a, b).ratio() > 0.8


def laptop() -> str:
    """Model, processor, memory, graphics, disks and Windows, as Windows knows them."""
    import ctypes
    import shutil
    import winreg

    def reg(path: str, name: str) -> str:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
                return str(winreg.QueryValueEx(k, name)[0]).strip()
        except OSError:
            return ""

    class Memory(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("total", "free", "a", "b", "c", "d", "e")]

    m = Memory(size=ctypes.sizeof(Memory))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    graphics = [reg(rf"SYSTEM\CurrentControlSet\Control\Class\{{4d36e968-e325-11ce-bfc1-08002be10318}}\{i:04d}", "DriverDesc") for i in range(4)]
    disks = []
    for d in "CDEFGH":
        try:
            total, _, free = shutil.disk_usage(f"{d}:\\")
            disks.append(f"{d}: {total / 1e9:.0f} GB, {free / 1e9:.0f} GB free")
        except OSError:
            continue
    build = platform.version().split(".")[-1]
    edition = reg(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "EditionID").replace("Professional", "Pro")
    return "; ".join(x for x in (
        reg(r"HARDWARE\DESCRIPTION\System\BIOS", "SystemProductName"), re.sub(r"\((?:R|TM)\)|CPU ", "", reg(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")),
        f"{os.cpu_count()} threads", f"{m.total / 2 ** 30:.0f} GB memory", "graphics: " + ", ".join(dict.fromkeys(g for g in graphics if g)),
        "disks: " + ", ".join(disks), f"Windows {'11' if int(build or 0) >= 22000 else '10'} {edition}") if x)
