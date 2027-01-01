"""What Buddy remembers, and how he finds it again.

Everything goes into one small database on this laptop (~/.buddy/recall.db, not in OneDrive, never uploaded):
  talk     what you asked him and what he answered (never WhatsApp, mail, calendar or dictated text)
  note     your notes, lists, habits and what you told him about yourself
  session  your Claude sessions: their names and what was last asked of them
  file     documents in Desktop, Documents and Downloads: their names, and the words inside txt, md, docx, pptx and pdf

Searching is hybrid: exact words (SQLite's BM25) and likeness of spelling (small vectors of letter groups, so misheard
or half-remembered words still match) each give a ranking, and the two are fused. Only the few best pieces are sent to
Groq, and only to answer the question you just asked, with keys, passwords and addresses taken out.
"""

from __future__ import annotations

import difflib
import os
import re
import sqlite3
import threading
import time
import zlib
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

HOME = Path.home() / ".buddy"
DIMS = 384
READ = {".txt", ".md", ".docx", ".pptx", ".pdf"}
SKIP_DIRS = {"node_modules", "__pycache__", "venv", "env", "site-packages", "dist", "build", "models", "$recycle.bin"}
CODE = ("package.json", "pyproject.toml", "requirements.txt", ".git", ".venv")
NEVER = re.compile(r"passw|credential|secret|\.env\b|api[-_ ]?key|token|recovery|backup[-_ ]?code|passport|\bcnic\b|bank|statement|otp|wallet|private[-_ ]?key", re.I)
STOP = set("a an the is are was were be been do does did have has had i me my mine you your he she it its we our they them this that these those and or "
           "but if of to in on at for with from by about as what which who whom when where why how can could would should will shall tell say said "
           "ask asked know remember told please buddy hey there any some just so not no yes get got".split())


def words_of(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+|[^\W\d_a-z]+", text.lower())


def embed(text: str) -> np.ndarray:
    """Words and groups of 3 and 4 letters, hashed into a fixed number of places."""
    v = np.zeros(DIMS, dtype=np.float32)
    said = words_of(text)[:400]
    pairs = [a + b for a, b in zip(said, said[1:]) if 2 < len(a) < 9 and 1 < len(b) < 9] if len(said) < 60 else []     # "clean up" = "cleanup"
    for w in said + pairs:
        if w in STOP:
            continue
        padded = f"<{w}>"
        bits = [(padded, 1.6)] + [(padded[i:i + n], 0.6) for n in (3, 4) for i in range(len(padded) - n + 1)]
        for b, weight in bits:
            h = zlib.crc32(b.encode())
            v[h % DIMS] += weight if h & 0x80000000 else -weight
    v = np.sign(v) * np.sqrt(np.abs(v))
    size = float(np.linalg.norm(v))
    return v / size if size else v


def pieces(text: str, size: int = 900) -> list[str]:
    """A document in parts of about 150 words that end where a sentence or line ends."""
    out, part = [], ""
    for bit in re.split(r"(?<=[.!?])\s+|\n+", text):
        bit = " ".join(bit.split())
        while len(bit) > size:
            out.append(bit[:size])
            bit = bit[size:]
        if len(part) + len(bit) > size:
            out.append(part)
            part = ""
        part = f"{part} {bit}".strip()
    return [p for p in out + [part] if len(p) > 2]


def when(question: str, now: datetime | None = None) -> tuple[float, float] | None:
    """The time a question is about: "yesterday", "this morning", "on Monday", "last week"."""
    now, q = now or datetime.now(), question.lower()
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    span = lambda a, b: (a.timestamp(), b.timestamp())
    if "day before yesterday" in q:
        return span(day - timedelta(2), day - timedelta(1))
    if "yesterday" in q or "last night" in q:
        return span(day - timedelta(1) + timedelta(hours=18 if "night" in q else 0), day + timedelta(hours=4 if "night" in q else 0))
    if "this morning" in q:
        return span(day, day + timedelta(hours=12))
    if re.search(r"\btoday\b", q):
        return span(day, now)
    if m := re.search(r"\blast (?:(\d+) )?(hour|minute)s?\b", q):
        return span(now - timedelta(**{m.group(2) + "s": int(m.group(1) or 1)}), now)
    if re.search(r"\b(?:last|this|past) week\b", q):
        return span(day - timedelta(7), now)
    if m := re.search(r"\b(?:on |last )(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", q):
        back = (now.weekday() - ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"].index(m.group(1))) % 7 or 7
        return span(day - timedelta(back), day - timedelta(back - 1))
    return None


class Recall:
    def __init__(self, path: Path | None = None, log=print) -> None:
        self.log, self.lock = log, threading.RLock()
        path = path or HOME / "recall.db"
        path.parent.mkdir(exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript("""
            PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;
            CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, kind TEXT, key TEXT, title TEXT, text TEXT, at REAL, vec BLOB);
            CREATE INDEX IF NOT EXISTS by_key ON items(key);
            CREATE INDEX IF NOT EXISTS by_time ON items(kind, at);
            CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(title, text, tokenize='porter unicode61');
            CREATE VIRTUAL TABLE IF NOT EXISTS vocab USING fts5vocab(words, 'row');
            CREATE TABLE IF NOT EXISTS seen(key TEXT PRIMARY KEY, mark REAL);""")
        self.ids, self.kinds, self.matrix, self.stale = np.zeros(0, int), [], np.zeros((0, DIMS), np.float32), True

    # ------------------------------------------------------------- writing
    def put(self, kind: str, key: str, title: str, parts: list[str], at: float) -> None:
        """Replaces whatever was kept under this key."""
        made = [(t, embed(f"{title} {t}").astype(np.float16).tobytes()) for t in parts]
        with self.lock, self.db:
            self._drop(key)
            for text, vec in made:
                n = self.db.execute("INSERT INTO items(kind,key,title,text,at,vec) VALUES(?,?,?,?,?,?)", (kind, key, title, text, at, vec)).lastrowid
                self.db.execute("INSERT INTO words(rowid,title,text) VALUES(?,?,?)", (n, title, text))
            self.stale = True

    def _drop(self, key: str) -> None:
        for (n,) in self.db.execute("SELECT id FROM items WHERE key=?", (key,)).fetchall():
            self.db.execute("DELETE FROM words WHERE rowid=?", (n,))
            self.db.execute("DELETE FROM items WHERE id=?", (n,))
            self.stale = True

    def forget(self, key: str) -> None:
        with self.lock, self.db:
            self._drop(key)
            self.db.execute("DELETE FROM seen WHERE key=?", (key,))

    def fresh(self, key: str, mark: float) -> bool:
        """True when this was already read in this version."""
        with self.lock:
            row = self.db.execute("SELECT mark FROM seen WHERE key=?", (key,)).fetchone()
        return bool(row) and abs(row[0] - mark) < 0.01

    def done(self, key: str, mark: float) -> None:
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO seen VALUES(?,?)", (key, mark))

    def talk(self, at: float, asked: str, answer: str | None) -> None:
        self.put("talk", f"talk:{at:.2f}", asked[:400], [(answer or "")[:900]], at)

    def notes(self, mine: dict) -> None:
        """Your notes and lists as they are now."""
        rows = [("about you", x) for x in mine.get("facts", [])] + \
               [("to-do" + (" (done)" if x.get("done") else ""), x["text"]) for x in mine.get("todos", [])] + \
               [("note" + (f" from {x['at']}" if x.get("at") else ""), x["text"]) for x in mine.get("notes", [])] + \
               [("habit", x) for x in mine.get("habits", {})]
        mark = float(zlib.crc32(repr(rows).encode()))
        if self.fresh("notes", mark):
            return
        with self.lock, self.db:
            for (key,) in self.db.execute("SELECT DISTINCT key FROM items WHERE kind='note'").fetchall():
                self._drop(key)
        for n, (title, text) in enumerate(rows):
            self.put("note", f"note:{n}", title, [str(text)], time.time())
        self.done("notes", mark)

    def old_log(self, path: Path) -> None:
        """What you asked before this memory existed, from his own log. Private answers are not in there."""
        if self.fresh("old log", 2):
            return
        with self.lock, self.db:                                # everything said so far is in the log
            for (key,) in self.db.execute("SELECT DISTINCT key FROM items WHERE kind='talk'").fetchall():
                self._drop(key)
        asked, at, n = None, 0.0, 0
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines() if path.exists() else []:
            m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (?:Task heard: (['\"])(.*)\2$|Reply \(\w+\): (.*))", line)
            if not m:
                continue
            if m.group(3) is not None:
                if asked and len(asked.split()) > 1:             # a task that ended without an answer
                    self.talk(at, asked, None)
                    n += 1
                asked, at = m.group(3), datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").timestamp() + n % 100 / 100
            elif asked and len(asked.split()) > 1:
                self.talk(at, asked, None if m.group(4) == "(private)" else m.group(4))
                asked, n = None, n + 1
        self.done("old log", 2)
        self.log(f"Memory: {n} earlier questions taken from the log")

    # ------------------------------------------------------------- finding
    def recent(self, n: int = 10, span: tuple[float, float] | None = None) -> list[dict]:
        """Your last questions and his answers, the newest last."""
        a, b = span or (0, time.time() + 9)
        with self.lock:
            rows = self.db.execute("SELECT title,text,at FROM items WHERE kind='talk' AND at>=? AND at<=? ORDER BY at DESC LIMIT ?", (a, b, n)).fetchall()
        return [{"kind": "talk", "title": t, "text": x, "at": at} for t, x, at in reversed(rows)]

    def search(self, question: str, kinds: tuple = (), n: int = 6, span: tuple[float, float] | None = None) -> list[dict]:
        """Exact words and likeness, each ranked, fused by rank (reciprocal rank fusion)."""
        want = [w for w in words_of(question) if w not in STOP and len(w) > 1]
        if not want:
            return []
        want = self._spelled(want)
        only = lambda kind, at: (not kinds or kind in kinds) and (not span or span[0] <= at <= span[1])
        with self.lock:
            if self.stale:
                rows = self.db.execute("SELECT id,kind,at,vec FROM items").fetchall()
                self.ids, self.kinds = np.array([r[0] for r in rows], int), [(r[1], r[2]) for r in rows]
                self.matrix = np.frombuffer(b"".join(r[3] for r in rows), np.float16).reshape(-1, DIMS).astype(np.float32)
                self.stale = False
            ids, allowed, matrix = self.ids, np.array([only(*k) for k in self.kinds], bool), self.matrix
            exact = [r[0] for r in self.db.execute(
                "SELECT words.rowid FROM words JOIN items ON items.id=words.rowid WHERE words MATCH ? " +
                (f"AND items.kind IN ({','.join('?' * len(kinds))}) " if kinds else "") + ("AND items.at BETWEEN ? AND ? " if span else "") +
                "ORDER BY bm25(words, 2.5, 1.0) LIMIT 40", (" OR ".join(f'"{w}"' for w in want), *kinds, *(span or ()))).fetchall()]
            alike, near = [], {}
            if len(ids):
                likeness = np.where(allowed, matrix @ embed(" ".join(want)), -1)
                best = np.argsort(-likeness)[:40]
                near = {int(ids[i]): float(likeness[i]) for i in best if likeness[i] > 0.16}
                alike = list(near)
            score: dict[int, float] = {}
            for ranking in (exact, alike):
                for rank, i in enumerate(ranking):
                    score[i] = score.get(i, 0) + 1 / (60 + rank)
            maybe = []
            for i in sorted(score, key=score.get, reverse=True)[:40]:
                kind, key, title, text, at = self.db.execute("SELECT kind,key,title,text,at FROM items WHERE id=?", (i,)).fetchone()
                whole = set(words_of(f"{title} {text}"))
                whole |= {a + b for a, b in zip(words_of(title), words_of(title)[1:])}
                hit = sum(any(w == x or len(w) > 4 and x.startswith(w[:-1]) for x in whole) for w in want) / len(want)
                if hit < 0.34 and near.get(i, 0) < 0.3:           # one common word in a long question is not a match
                    continue
                maybe.append({"kind": kind, "key": key, "title": title, "text": text, "at": at, "hit": hit, "score": score[i] + 0.03 * hit})
        found, per_key = [], {}
        for x in sorted(maybe, key=lambda x: -x["score"]):        # having more of your words counts on top of both rankings
            per_key[x["key"]] = per_key.get(x["key"], 0) + 1
            if per_key[x["key"]] <= 3:                             # not everything from one document
                found.append(x)
        return found[:n]

    def _spelled(self, want: list[str]) -> list[str]:
        """A word that is nowhere in the memory becomes the nearest one that is ("battry", "asignment")."""
        out = []
        for w in want:
            if len(w) > 3 and not w.isdigit() and not self.db.execute("SELECT 1 FROM words WHERE words MATCH ? LIMIT 1", (f'"{w}"',)).fetchone():
                known = [r[0] for r in self.db.execute("SELECT term FROM vocab WHERE term>=? AND term<? AND cnt>1", (w[0], chr(ord(w[0]) + 1)))]
                close = difflib.get_close_matches(w, known, 1, 0.78 if len(w) < 6 else 0.72)
                w = close[0] if close else w
            out.append(w)
        return out

    def count(self) -> dict:
        with self.lock:
            return dict(self.db.execute("SELECT kind, COUNT(DISTINCT key) FROM items GROUP BY kind").fetchall())

    # ------------------------------------------------------------- reading the laptop
    def read_files(self, roots: list[Path], read, pause: float = 0.02) -> None:
        """New and changed documents only. Names of every file; the words of the ones he can read."""
        there, new = set(), 0
        for root in dict.fromkeys(roots):
            for folder, dirs, names in os.walk(root):
                deep = len(Path(folder).relative_to(root).parts)
                code = deep and any(c in dirs or c in names for c in CODE)          # a program's source: only the project's name
                dirs[:] = [] if code or deep > 5 else [d for d in dirs if d.lower() not in SKIP_DIRS and not d.startswith(".")]
                pictures = sum(n.lower().endswith((".jpg", ".jpeg", ".png", ".wav", ".log")) for n in names)
                if pictures > 80:                                  # a picture collection: the other files and its name are enough
                    names = [n for n in names if not n.lower().endswith((".jpg", ".jpeg", ".png", ".wav", ".log"))]
                for name in [] if code else names:
                    p = Path(folder) / name
                    if NEVER.search(name) or name.startswith((".", "~$")) or p.suffix.lower() in (".lnk", ".ini", ".tmp", ".part"):
                        continue
                    try:
                        s = p.stat()
                    except OSError:
                        continue
                    key = f"file:{p}"
                    there.add(key)
                    if self.fresh(key, s.st_mtime) or len(there) > 8000:
                        continue
                    here = not s.st_file_attributes & 0x441000             # not "online only": reading would download it
                    text = read(p) if p.suffix.lower() in READ and here and s.st_size < 25_000_000 else ""
                    title = f"{p.name} (in {' / '.join(p.parent.parts[-2:])})"
                    self.put("file", key, title, pieces(text[:60_000])[:60] or [""], s.st_mtime)
                    self.done(key, s.st_mtime)
                    new += 1
                    time.sleep(pause)
        with self.lock:
            known = [k for (k,) in self.db.execute("SELECT DISTINCT key FROM items WHERE kind='file'").fetchall()]
        for key in known:
            if key not in there:
                self.forget(key)
        if new:
            self.log(f"Memory: read {new} new or changed files")

    def read_sessions(self, paths: list[Path], title_of, details, clean) -> None:
        for p in paths:
            try:
                changed = p.stat().st_mtime
                if time.time() - changed < 120 or self.fresh(f"session:{p.stem}", changed):
                    continue
                self.put("session", f"session:{p.stem}", f"Claude session {title_of(p)}", [clean(details(p))[:1800]], changed)
                self.done(f"session:{p.stem}", changed)
            except (OSError, ValueError):
                continue
