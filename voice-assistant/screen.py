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


class glass:
    """Inside this, Windows answers in the screens' real pixels. Everywhere else it pretends that every screen has the main one's scale."""

    def __enter__(self) -> None:
        f = ctypes.windll.user32.SetThreadDpiAwarenessContext
        f.restype, f.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
        self.before = f(ctypes.c_void_p(-4))

    def __exit__(self, *_) -> None:
        if self.before:
            ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(self.before))


def real(work: tuple) -> tuple[tuple, float]:
    """(where the screen with this middle really begins, real pixels for one of ours)"""
    x, y = (work[0] + work[2]) // 2, (work[1] + work[3]) // 2
    f = ctypes.windll.user32.MonitorFromPoint
    f.restype, f.argtypes = wt.HMONITOR, [wt.POINT, wt.DWORD]
    handle = f(wt.POINT(x, y), 2)
    ours = _info(handle)["full"]
    with glass():
        there = _info(handle)["full"]
    return there[:2], (there[2] - there[0]) / max(1, ours[2] - ours[0])


def monitors() -> list[dict]:
    """All attached screens, left to right."""
    found = []
    proc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)
    ctypes.windll.user32.EnumDisplayMonitors(None, None, proc(lambda h, *_: found.append(_info(h)) or True), 0)
    return sorted(found, key=lambda m: (m["full"][0], m["full"][1]))


WIDE, TALL = 1280, 720                                         # the screen every size in DESIGN.md was drawn for


def fit(full: tuple, base: float) -> float:
    """Pixels for one unit of the design on this screen, so that he takes the same share of each. base: the main screen's scale."""
    wanted = min((full[2] - full[0]) / WIDE, (full[3] - full[1]) / TALL)
    return max(0.85 * base, min(2 * base, wanted))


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


def _picture(hwnd: int):
    """A window as it looks right now, even with others on top of it. None if it gives no picture."""
    from PIL import Image

    u, g = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    for f in (u.GetWindowDC, g.CreateCompatibleDC, g.CreateCompatibleBitmap, g.SelectObject):
        f.restype = ctypes.c_void_p
    p, i = ctypes.c_void_p, ctypes.c_int
    u.GetWindowDC.argtypes, u.ReleaseDC.argtypes, u.PrintWindow.argtypes = [p], [p, p], [p, p, ctypes.c_uint]
    u.GetWindowRect.argtypes = [p, p]
    g.CreateCompatibleDC.argtypes, g.CreateCompatibleBitmap.argtypes, g.SelectObject.argtypes = [p], [p, i, i], [p, p]
    g.GetDIBits.argtypes, g.DeleteObject.argtypes, g.DeleteDC.argtypes = [p, p, i, i, p, p, i], [p], [p]
    rect = wt.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    if not (80 < w < 9000 and 60 < h < 9000):
        return None
    dc = u.GetWindowDC(hwnd)
    mem = g.CreateCompatibleDC(dc)
    bmp = g.CreateCompatibleBitmap(dc, w, h)
    old = g.SelectObject(mem, bmp)
    try:
        ok = u.PrintWindow(hwnd, mem, 2)                       # 2: also what the graphics card draws (browsers)
        head = ctypes.create_string_buffer(bytes(wt.DWORD(40)) + bytes(i(w)) + bytes(i(-h)) + bytes(wt.WORD(1)) + bytes(wt.WORD(32)) + bytes(24))
        data = ctypes.create_string_buffer(w * h * 4)
        g.SelectObject(mem, old)
        if not ok or not g.GetDIBits(dc, bmp, 0, h, data, head, 0):
            return None
        image = Image.frombuffer("RGB", (w, h), data, "raw", "BGRX", 0, 1)
        return None if all(a == b for a, b in image.getextrema()) else image
    finally:
        g.DeleteObject(bmp)
        g.DeleteDC(mem)
        u.ReleaseDC(hwnd, dc)


def grab_windows(hwnds: list[int]) -> tuple[bytes | None, list[int]]:
    """One JPEG with a numbered picture of every window, and which windows are in it. Kept in memory, never saved."""
    from PIL import Image, ImageDraw, ImageFont

    shots = [(h, p) for h, p in ((h, _picture(h)) for h in hwnds[:6]) if p]
    if not shots:
        return None, []
    across = 1 if len(shots) == 1 else 2 if len(shots) < 5 else 3
    down = -(-len(shots) // across)
    wide, high = 1500 // across, (940 if down > 1 or across == 1 else 560) // down
    sheet = Image.new("RGB", (wide * across, high * down), "#202020")
    draw, letters = ImageDraw.Draw(sheet), ImageFont.truetype("segoeuib.ttf", 22)
    for n, (_, shot) in enumerate(shots):
        shot.thumbnail((wide - 8, high - 36), Image.LANCZOS)
        x, y = n % across * wide, n // across * high
        draw.text((x + 8, y + 2), f"Window {n + 1}", fill="white", font=letters)
        sheet.paste(shot, (x + 4, y + 32))
    out = io.BytesIO()
    sheet.save(out, "JPEG", quality=80)
    return out.getvalue(), [h for h, _ in shots]


def taskbar_tops() -> list[tuple[int, int, int, int]]:
    """Where each taskbar is right now (left, top, right, bottom). An auto-hidden one sits just below its screen."""
    user32 = ctypes.WinDLL("user32")
    user32.FindWindowExW.restype = ctypes.c_void_p
    user32.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
    user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
    found = []
    for name in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        hwnd = user32.FindWindowExW(None, None, name, None)
        while hwnd:
            rect = (ctypes.c_long * 4)()
            if user32.IsWindowVisible(hwnd) and user32.GetWindowRect(hwnd, rect):
                found.append(tuple(rect))
            hwnd = user32.FindWindowExW(None, hwnd, name, None)
    return found
