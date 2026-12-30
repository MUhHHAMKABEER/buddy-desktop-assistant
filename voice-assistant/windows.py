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
        if want in (_squash(w["app"]), _squash(w["exe"]), "google" + _squash(w["app"])):
            return w
    for w in wins:                               # "calculator", "settings": named by the window title
        if _squash(w["title"]) == want:
            return w
    return None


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
