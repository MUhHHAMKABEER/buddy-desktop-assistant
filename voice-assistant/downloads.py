"""Is something being downloaded? Seen from the unfinished files browsers leave in your folders while they save. Only names and sizes on this laptop."""

from __future__ import annotations

import os
import time
from pathlib import Path

ENDS = (".crdownload", ".part", ".partial", ".opdownload", ".download", ".aria2", ".!ut", ".fdmdownload")
QUIET = 12                                                  # seconds without a new byte: paused or given up


def size(n: float) -> str:
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB" if n >= 1e6 else f"{max(1, n / 1e3):.0f} KB"


class Downloads:
    def __init__(self, folders: list, log=print) -> None:
        self.folders, self.log = [Path(f) for f in folders], log
        self.files: dict[str, dict] = {}                    # path -> {"size", "first", "at", "grew"}
        self.now: dict | None = None                        # {"size", "count"} while something is arriving
        self.done: list[tuple[float, str]] = []             # (when, name) of what just arrived
        self.names: dict[str, set] = {}

    def look(self, now: float | None = None) -> None:
        now, seen = now or time.time(), {}
        for folder in self.folders:
            try:
                names = set(os.listdir(folder))
            except OSError:
                continue
            for name in names:
                if name.lower().endswith(ENDS):
                    try:
                        seen[str(folder / name)] = os.stat(folder / name).st_size      # asked of the file itself: the folder's own list is late
                    except OSError:
                        pass
            new = names - self.names.get(str(folder), names)
            gone = [p for p in self.files if os.path.dirname(p) == str(folder) and p not in seen]
            for p in gone:                                  # finished (a new file, or the one that was waiting) or cancelled
                old = self.files.pop(p)
                plain = os.path.splitext(os.path.basename(p))[0]
                ready = [n for n in new if not n.lower().endswith(ENDS + (".tmp",))] + ([plain] if plain in names else [])
                if ready and old["grew"]:
                    self.done.append((now, ready[0]))
                    new.discard(ready[0])
            self.names[str(folder)] = names
        for p, n in seen.items():
            old = self.files.get(p)
            if old is None:
                self.files[p] = {"size": n, "at": now, "first": now, "grew": False}
            elif n != old["size"]:
                old.update(size=n, at=now, grew=True)
        live = [f for f in self.files.values() if f["grew"] and now - f["at"] < QUIET]
        self.now = {"size": sum(f["size"] for f in live), "count": len(live)} if live else None

    def run(self, finished) -> None:
        """finished(name) for everything that arrives."""
        while True:
            try:
                self.look()
                while self.done:
                    finished(self.done.pop(0)[1])
            except Exception as e:                          # one bad look must not stop the others
                self.log(f"Downloads: {type(e).__name__}: {e}")
                time.sleep(10)
            time.sleep(0.5 if self.files else 1.5)
