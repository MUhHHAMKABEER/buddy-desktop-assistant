"""The screens: where they are, and a picture of the one you are working on."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import io


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


def _info(handle) -> dict:
    mi = _MONITORINFO(cbSize=ctypes.sizeof(_MONITORINFO))
    ctypes.windll.user32.GetMonitorInfoW(wt.HMONITOR(handle), ctypes.byref(mi))
    box = lambda r: (r.left, r.top, r.right, r.bottom)
    return {"full": box(mi.rcMonitor), "work": box(mi.rcWork), "primary": bool(mi.dwFlags & 1)}


def monitors() -> list[dict]:
    """All attached screens, left to right."""
    found = []
    proc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)
    ctypes.windll.user32.EnumDisplayMonitors(None, None, proc(lambda h, *_: found.append(_info(h)) or True), 0)
    return sorted(found, key=lambda m: (m["full"][0], m["full"][1]))


def index_at(screens: list[dict], x: int, y: int) -> int | None:
    for i, m in enumerate(screens):
        left, top, right, bottom = m["full"]
        if left <= x < right and top <= y < bottom:
            return i
    return None


def pick(screens: list[dict], current: int, words: str) -> int:
    """Which screen 'next' / 'previous' / 'main' / 'second' means."""
    main = next((i for i, m in enumerate(screens) if m["primary"]), 0)
    if any(w in words for w in ("main", "first", "laptop", "back")):
        return main
    if "second" in words:
        return next((i for i in range(len(screens)) if i != main), main)
    return (current + (-1 if "previous" in words or "left" in words else 1)) % len(screens)


def grab_active() -> bytes:
    """JPEG of the screen holding the window you are using. Kept in memory, never saved."""
    from PIL import Image, ImageGrab

    user32 = ctypes.windll.user32
    user32.MonitorFromWindow.restype = wt.HMONITOR
    user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
    user32.GetForegroundWindow.restype = wt.HWND
    area = _info(user32.MonitorFromWindow(user32.GetForegroundWindow(), 2))["full"]
    shot = ImageGrab.grab(bbox=area, all_screens=True).convert("RGB")
    shot.thumbnail((1600, 1000), Image.LANCZOS)
    out = io.BytesIO()
    shot.save(out, "JPEG", quality=80)
    return out.getvalue()
