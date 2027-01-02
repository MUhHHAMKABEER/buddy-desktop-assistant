"""Turns other programs down while you talk with him, and back up afterwards, so a video is not taken for you.

Each program's own volume (the one in the Windows mixer) is changed, never the laptop's. What it was is kept in a small file as well: if he is
stopped in the middle, the next start puts it back. A program that is using the microphone (a call) is left alone."""

from __future__ import annotations

import ctypes
import json
import os
import time
from ctypes import wintypes
from pathlib import Path

from signals import GUID, P, _call

LOW, BACK = 0.05, 0.35                                      # how much is left of it; seconds to come back up
KEPT = Path(__file__).resolve().parent / "lowered.json"


def _sessions():
    """(volume object, name of the session, pid, playing now) for every program on the speakers. The objects must be released."""
    lister, device, manager, every = P(), P(), P(), P()
    hr = ctypes.windll.ole32.CoCreateInstance(ctypes.byref(GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 23,
                                              ctypes.byref(GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")), ctypes.byref(lister))
    if hr:
        raise OSError("no sound system")
    out = []
    try:
        _call(lister, 4, 0, 1, ctypes.byref(device), types=(ctypes.c_int, ctypes.c_int, P))
        _call(device, 3, ctypes.byref(GUID("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F")), 23, None, ctypes.byref(manager), types=(P, wintypes.DWORD, P, P))
        _call(manager, 5, ctypes.byref(every), types=(P,))
        n = ctypes.c_int()
        _call(every, 3, ctypes.byref(n), types=(P,))
        for i in range(n.value):
            one, more, volume, name, pid, state = P(), P(), P(), P(), wintypes.DWORD(), ctypes.c_int()
            _call(every, 4, i, ctypes.byref(one), types=(ctypes.c_int, P))
            try:
                _call(one, 0, ctypes.byref(GUID("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D")), ctypes.byref(more), types=(P, P))
                _call(one, 0, ctypes.byref(GUID("87CE5498-68D6-44E5-9215-6DA47EF883D8")), ctypes.byref(volume), types=(P, P))
                _call(more, 3, ctypes.byref(state), types=(P,))
                _call(more, 13, ctypes.byref(name), types=(P,))
                _call(more, 14, ctypes.byref(pid), types=(P,))
                out.append((volume, ctypes.wstring_at(name), pid.value, state.value == 1))
                ctypes.windll.ole32.CoTaskMemFree(name)
            except OSError:
                if volume:
                    _call(volume, 2)
            finally:
                for x in (more, one):
                    if x:
                        _call(x, 2)
    finally:
        for x in (every, manager, device, lister):
            if x:
                _call(x, 2)
    return out


def base(name: str) -> str:
    return name.rsplit("|", 1)[0]


def _get(volume) -> float:
    v = ctypes.c_float()
    _call(volume, 4, ctypes.byref(v), types=(P,))
    return v.value


def _set(volume, to: float) -> None:
    _call(volume, 3, max(0.0, min(1.0, to)), None, types=(ctypes.c_float, P))


class Lower:
    def __init__(self, log=print, sessions=_sessions, kept: Path = KEPT) -> None:
        self.log, self.sessions, self.kept = log, sessions, kept
        self.was: dict[str, float] = {}                     # session -> its volume before

    def _save(self) -> None:
        try:
            if self.was:
                self.kept.write_text(json.dumps(self.was), encoding="utf-8")
            else:
                self.kept.unlink(missing_ok=True)
        except OSError:
            pass

    def recover(self) -> None:
        """After a stop in the middle: what is still low goes back up."""
        try:
            self.was = {str(k): float(v) for k, v in json.loads(self.kept.read_text(encoding="utf-8")).items()}
        except (OSError, ValueError, AttributeError):
            return
        self.up(slowly=False)

    def down(self, leave: set[int] = frozenset()) -> int:
        """Everything that plays, except him and the programs in `leave`. Can be called again for what started meanwhile."""
        found, todo = self.sessions(), []
        for volume, name, pid, playing in found:
            if playing and pid not in leave and pid != os.getpid() and name not in self.was and (now := _get(volume)) > 0.01:
                self.was[name] = now
                todo.append((volume, now))
        if todo:
            self._save()                                    # first the note, then the change
            for volume, now in todo:
                _set(volume, now * LOW)
        for volume, *_ in found:
            _call(volume, 2)
        return len(todo)

    def up(self, slowly: bool = True) -> None:
        if not self.was:
            return
        found = self.sessions()
        # a program that closed meanwhile comes back under a new number, and Windows gives it the low volume again: the name without the number decides
        was = {**{base(k): v for k, v in self.was.items()}, **self.was}
        mine = []
        for v, name, _, _ in found:
            before = was.get(name, was.get(base(name)))
            if before is not None and _get(v) <= before * LOW * 1.5 + 0.005:       # you moved it yourself meanwhile: yours counts
                mine.append((v, before))
        for part in ((0.15, 0.35, 0.6, 1.0) if slowly else (1.0,)):
            for volume, before in mine:
                _set(volume, before * part)
            if part < 1:
                time.sleep(BACK / 4)
        for volume, *_ in found:
            _call(volume, 2)
        here = {base(name) for _, name, _, _ in found}
        self.was = {k: v for k, v in self.was.items() if base(k) not in here}       # closed: waits until it is back
        self._save()

    def run(self, wanted, leave) -> None:
        """wanted() says whether you two are talking; leave() names the programs in a call."""
        ctypes.windll.ole32.CoInitializeEx(None, 0)
        low, again = False, 0.0
        try:
            self.recover()
        except OSError as e:
            self.log(f"Other sound: {e}")
        while True:
            try:
                if wanted():
                    if not low or time.time() > again:
                        if self.down(leave()) and not low:
                            self.log("Other sound turned down while we talk")
                        low, again = True, time.time() + 0.3
                elif low:
                    self.up()
                    low, again = False, time.time() + 3
                elif self.was and time.time() > again:
                    self.up(slowly=False)
                    again = time.time() + 3
            except Exception as e:
                self.log(f"Other sound: {type(e).__name__}: {e}")
                low = False
                time.sleep(2)
            time.sleep(0.03)
