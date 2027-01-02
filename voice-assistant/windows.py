"""Which apps are open right now, and bringing one to the front. Read straight from Windows, so it takes milliseconds."""

from __future__ import annotations

import ctypes
import re
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
for f in (user32.IsWindowVisible, user32.IsIconic, user32.SetForegroundWindow, user32.BringWindowToTop):
    f.argtypes = [wintypes.HWND]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

FRIENDLY = {"chrome": "Chrome", "msedge": "Edge", "code": "VS Code", "explorer": "File Explorer", "claude": "Claude",
            "windowsterminal": "Terminal", "winword": "Word", "excel": "Excel", "powerpnt": "PowerPoint",
            "whatsapp": "WhatsApp", "notepad": "Notepad", "spotify": "Spotify"}
SKIP = {"textinputhost", "shellexperiencehost", "searchhost", "startmenuexperiencehost", "pythonw", "python",
        "nvidia overlay"}


def _exe(hwnd) -> str:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = kernel32.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return ""
    buf, size = ctypes.create_unicode_buffer(520), wintypes.DWORD(520)
    ok = kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
    kernel32.CloseHandle(handle)
    return buf.value.rsplit("\\", 1)[-1].rsplit(".", 1)[0].lower() if ok else ""


def open_windows() -> list[dict]:
    """Every app window on the taskbar, front one first: {hwnd, app, title, active}."""
    found: list[dict] = []
    front = user32.GetForegroundWindow()

    def each(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindowLongW(hwnd, -20) & 0x80:    # tool windows
            return True
        cloaked = wintypes.DWORD()
        dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(cloaked), 4)
        length = user32.GetWindowTextLengthW(hwnd)
        if cloaked.value or not length:
            return True
        title = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, title, length + 1)
        exe = _exe(hwnd)
        if exe in SKIP or title.value == "Program Manager":
            return True
        app = FRIENDLY.get(exe) or (title.value if exe == "applicationframehost" else exe.title())
        found.append({"hwnd": hwnd, "app": app, "exe": exe, "title": title.value, "active": hwnd == front})
        return True

    user32.EnumWindows(ENUM(each), 0)
    return found


def _squash(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def find(name: str) -> dict | None:
    """The open window of the app called `name` ("claude", "chrome", "vs code", "file explorer")."""
    want = _squash(re.sub(r"\b(?:the|my|app|application|window)\b", " ", name.lower()))
    if not want:
        return None
    wins = open_windows()
    for w in wins:
        if want in (_squash(w["app"]), _squash(w["exe"]), "google" + _squash(w["app"])) \
                or len(want) >= 5 and _squash(w["exe"]).startswith(want):      # "whatsapp.root"
            return w
    for w in wins:                               # "calculator", "settings": named by the window title
        if _squash(w["title"]) == want:
            return w
    return None


def front() -> dict | None:
    """The window in front right now."""
    hwnd = user32.GetForegroundWindow()
    return next((w for w in open_windows() if w["hwnd"] == hwnd), None)


def focus(win: dict) -> bool:
    """Bring a window to the front (restoring it if minimised)."""
    hwnd = win["hwnd"]
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    for _ in range(3):
        user32.keybd_event(0x12, 0, 0, 0)        # a tap of Alt lets a background program change the front window
        user32.SetForegroundWindow(hwnd)
        user32.keybd_event(0x12, 0, 2, 0)
        user32.BringWindowToTop(hwnd)
        time.sleep(0.15)
        if user32.GetForegroundWindow() == hwnd:
            return True
    return False


def summary() -> str:
    """"Claude in front, plus Chrome and File Explorer" """
    wins = open_windows()
    if not wins:
        return "Nothing is open right now."
    apps = list(dict.fromkeys(w["app"] for w in wins))
    front = next((w["app"] for w in wins if w["active"]), apps[0])
    rest = [a for a in apps if a != front]
    if not rest:
        return f"Only {front} is open."
    listed = rest[0] if len(rest) == 1 else ", ".join(rest[:-1]) + " and " + rest[-1]
    return f"{front} is in front. Also open: {listed}."


def snap(win: dict, side: str) -> None:
    """Put a window on the left or right half of the screen it is on."""
    import screen
    hwnd = win["hwnd"]
    focus(win)
    user32.ShowWindow(hwnd, 9)                                # a maximised window can't be resized
    user32.MonitorFromWindow.restype, user32.MonitorFromWindow.argtypes = wintypes.HMONITOR, [wintypes.HWND, wintypes.DWORD]
    left, top, right, bottom = screen._info(user32.MonitorFromWindow(hwnd, 2))["work"]
    outer, seen = wintypes.RECT(), wintypes.RECT()            # Windows counts an invisible border as part of the window
    user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(outer))
    dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), 9, ctypes.byref(seen), ctypes.sizeof(seen))
    half = (right - left) // 2
    x = left if side == "left" else left + half
    user32.SetWindowPos(wintypes.HWND(hwnd), None, x - (seen.left - outer.left), top - (seen.top - outer.top),
                        half + (seen.left - outer.left) + (outer.right - seen.right),
                        bottom - top + (seen.top - outer.top) + (outer.bottom - seen.bottom), 0x0014)


def screen_of(win: dict) -> int:
    """The number of the screen a window is on."""
    import screen
    user32.MonitorFromWindow.restype, user32.MonitorFromWindow.argtypes = wintypes.HMONITOR, [wintypes.HWND, wintypes.DWORD]
    full = screen._info(user32.MonitorFromWindow(win["hwnd"], 2))["full"]
    return next((i for i, m in enumerate(screen.monitors()) if m["full"] == full), 0)


def to_screen(win: dict, there: dict, front: bool = True) -> bool:
    """Move a window to another screen: same place and size there, and full size again if it was."""
    import screen
    hwnd = wintypes.HWND(win["hwnd"])
    here = screen.monitors()[screen_of(win)]["work"]
    area = there["work"]
    small, big = bool(user32.IsIconic(hwnd)), bool(user32.IsZoomed(hwnd))
    if small or big:
        user32.ShowWindow(hwnd, 9)
        big = big or bool(user32.IsZoomed(hwnd))                 # it was full size before it was put away
        if user32.IsZoomed(hwnd):
            user32.ShowWindow(hwnd, 9)
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = min(r.right - r.left, area[2] - area[0] + 16), min(r.bottom - r.top, area[3] - area[1] + 8)
    fx = (r.left - here[0]) / max(1, here[2] - here[0])
    fy = (r.top - here[1]) / max(1, here[3] - here[1])
    x = max(area[0] - 8, min(area[2] - w + 8, round(area[0] + fx * (area[2] - area[0]))))
    y = max(area[1], min(area[3] - h + 8, round(area[1] + fy * (area[3] - area[1]))))
    for _ in range(2):                                           # the second time at the other screen's own scale
        user32.SetWindowPos(hwnd, None, x, y, w, h, 0x0014)
    if big:
        user32.ShowWindow(hwnd, 3)
    if front:
        focus(win)
    time.sleep(0.05)
    return screen.monitors()[screen_of(win)]["full"] == there["full"]


class Recent:
    """The window you used just before this one, so one click takes you back to it."""

    def __init__(self) -> None:
        self.order: list[dict] = []                            # newest first
        self.front, self.shown, self.checked = None, None, 0.0

    def look(self) -> dict | None:
        front = user32.GetForegroundWindow()
        if front == self.front and time.time() - self.checked < 3:
            return self.shown
        self.front, self.checked = front, time.time()
        now = {w["hwnd"]: w for w in open_windows()}
        before = [w["hwnd"] for w in self.order if w["hwnd"] in now]
        order = ([front] if front in now else []) + [h for h in before if h != front] + [h for h in now if h not in before and h != front]
        self.order = [now[h] for h in order]
        # on the desktop or in a menu no window is in front: the newest one is the one to go back to
        self.shown = next((w for w in self.order if w["hwnd"] != front), None)
        return self.shown


_icons: dict = {}
# Windows' own line icons, for its own programs and common kinds of apps
LINE_ICONS = {"explorer": "\ue8b7", "systemsettings": "\ue713", "settings": "\ue713", "notepad": "\ue70b", "calculator": "\ue8ef", "calculatorapp": "\ue8ef",
              "windowsterminal": "\ue756", "cmd": "\ue756", "powershell": "\ue756", "pwsh": "\ue756", "taskmgr": "\ue9d9", "photos": "\ue91b",
              "olk": "\ue715", "outlook": "\ue715", "mail": "\ue715", "calendar": "\ue787", "winstore.app": "\ue719", "microsoft store": "\ue719",
              "windowscamera": "\ue722", "camera": "\ue722", "microsoft.media.player": "\ue768", "media player": "\ue768", "vlc": "\ue768",
              "clock": "\ue823", "mspaint": "\ue790", "snippingtool": "\ue8c6", "code": "\ue943", "acrobat": "\uea90", "acrord32": "\uea90"}


def icon(win: dict, size: int):
    """The app as a white line icon on black, like the other icons on the notch. None when it has none."""
    from PIL import Image, ImageDraw, ImageFont
    name = win["exe"] if win["exe"] != "applicationframehost" else win["title"].lower().split(" - ")[-1].strip()
    if (name, size) in _icons:
        return _icons[name, size]
    image, glyph = None, LINE_ICONS.get(name.lower())
    if glyph:
        big = Image.new("L", (size * 4, size * 4), 0)
        ImageDraw.Draw(big).text((size * 2, size * 2), glyph, font=ImageFont.truetype("SegoeIcons.ttf", size * 4), fill=255, anchor="mm")
        image = big.resize((size, size), Image.LANCZOS)
    else:
        # a browser window's own icon carries the picture of its profile: the program's is cleaner
        handle = (_of_program(win["hwnd"]) if name in ("chrome", "msedge", "brave", "firefox", "opera") else None) or _handle(win["hwnd"])
        picture = _draw(handle) if handle else None
        image = line_art(picture, size) if picture is not None else None
    _icons[name, size] = image
    return image


def _of_program(hwnd: int):
    pid, path, size, got = wintypes.DWORD(), ctypes.create_unicode_buffer(600), wintypes.DWORD(600), ctypes.c_void_p()
    user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = ctypes.c_void_p
    process = k.OpenProcess(0x1000, False, pid.value)
    if not process:
        return None
    ok = k.QueryFullProcessImageNameW(ctypes.c_void_p(process), 0, path, ctypes.byref(size))
    k.CloseHandle(ctypes.c_void_p(process))
    if ok:
        ctypes.WinDLL("shell32").ExtractIconExW(path, 0, ctypes.byref(got), None, 1)
    return got.value


def _handle(hwnd: int):
    p = ctypes.c_void_p
    user32.SendMessageTimeoutW.argtypes = [p, wintypes.UINT, p, p, wintypes.UINT, wintypes.UINT, ctypes.POINTER(p)]
    user32.GetClassLongPtrW.restype, user32.GetClassLongPtrW.argtypes = p, [p, ctypes.c_int]
    for kind in (1, 2, 0):                                     # the big one first
        got = p()
        if user32.SendMessageTimeoutW(hwnd, 0x7F, kind, 0, 2, 120, ctypes.byref(got)) and got.value:
            return got.value
    return user32.GetClassLongPtrW(hwnd, -14) or user32.GetClassLongPtrW(hwnd, -34)


def line_art(picture, size: int):
    """A colour logo as white lines. A sign on a coloured tile: only the sign. Anything else: the outlines of its parts."""
    import numpy as np
    from PIL import Image, ImageFilter
    box = picture.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
    if not box:
        return None
    picture = picture.crop(box)
    side, room = max(picture.size), 6
    square = Image.new("RGBA", (side, side), 0)
    square.paste(picture, ((side - picture.width) // 2, (side - picture.height) // 2))
    square = square.resize((96, 96), Image.LANCZOS)
    a = np.asarray(square, dtype=np.float32)
    solid, colour = a[..., 3] > 128, a[..., :3]
    # the colour there is most of, if it fills a tile behind the sign
    steps = (colour[solid] // 32).astype(int)
    kinds, counts = np.unique(steps, axis=0, return_counts=True)
    main = np.median(colour[solid][(steps == kinds[counts.argmax()]).all(axis=1)], axis=0)
    apart = np.sqrt(((colour - main) ** 2).sum(axis=2))
    rim = solid & ~np.asarray(Image.fromarray((solid * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(9))).astype(bool)
    sign = solid & (apart > 60) & ~rim
    if solid.mean() > 0.72 and (apart[rim] < 60).mean() > 0.8 and 0.04 < sign.mean() < 0.55:
        strong = np.clip(apart / max(1.0, np.percentile(apart[sign], 80)), 0, 1) * (solid & ~rim) * 255
        mask = Image.fromarray(strong.astype(np.uint8))
        mask = mask.crop(mask.point(lambda v: 255 if v > 90 else 0).getbbox())
    else:
        flat = Image.new("RGBA", (96 + 2 * room, 96 + 2 * room), 0)
        flat.paste(square, (room, room))
        flat = np.asarray(flat.filter(ImageFilter.GaussianBlur(1.6)), dtype=np.float32)
        flat[..., :3] *= flat[..., 3:] / 255
        across, down = np.gradient(flat, axis=1), np.gradient(flat, axis=0)
        edge = np.sqrt((across ** 2 + down ** 2).sum(axis=2))
        line = Image.fromarray(((edge > max(9.0, 0.3 * np.percentile(edge, 98))) * 255).astype(np.uint8))
        mask = line.filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.GaussianBlur(0.8))
    whole = Image.new("L", (max(mask.size),) * 2, 0)
    whole.paste(mask, ((whole.width - mask.width) // 2, (whole.height - mask.height) // 2))
    return whole.resize((size, size), Image.LANCZOS)


def _draw(handle):
    """An icon as a picture with transparency: drawn on black and on white, and compared."""
    from PIL import Image, ImageChops
    g, p, n = ctypes.WinDLL("gdi32"), ctypes.c_void_p, 64
    user32.DrawIconEx.argtypes = [p, ctypes.c_int, ctypes.c_int, p, ctypes.c_int, ctypes.c_int, wintypes.UINT, p, wintypes.UINT]
    for f in (g.CreateCompatibleDC, g.CreateDIBSection, g.SelectObject):
        f.restype = p
    g.CreateCompatibleDC.argtypes, g.SelectObject.argtypes, g.DeleteObject.argtypes, g.DeleteDC.argtypes = [p], [p, p], [p], [p]
    g.CreateDIBSection.argtypes = [p, p, wintypes.UINT, ctypes.POINTER(p), p, wintypes.DWORD]
    head = ctypes.create_string_buffer(bytes(wintypes.DWORD(40)) + bytes(ctypes.c_int(n)) + bytes(ctypes.c_int(-n))
                                       + bytes(wintypes.WORD(1)) + bytes(wintypes.WORD(32)) + bytes(24))
    dc, bits = g.CreateCompatibleDC(None), p()
    bmp = g.CreateDIBSection(dc, head, 0, ctypes.byref(bits), None, 0)
    old = g.SelectObject(dc, bmp)
    try:
        sides = []
        for back in (0, 255):
            ctypes.memset(bits, back, n * n * 4)
            if not user32.DrawIconEx(dc, 0, 0, handle, n, n, 0, None, 3):
                return None
            g.GdiFlush()
            sides.append(Image.frombuffer("RGB", (n, n), ctypes.string_at(bits, n * n * 4), "raw", "BGRX", 0, 1))
        on_black, on_white = sides
        alpha = ImageChops.invert(ImageChops.subtract(on_white, on_black).convert("L"))
        out = on_black.convert("RGBA")
        out.putalpha(alpha)
        return out
    finally:
        g.SelectObject(dc, old)
        g.DeleteObject(bmp)
        g.DeleteDC(dc)
