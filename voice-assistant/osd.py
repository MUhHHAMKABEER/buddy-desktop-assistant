"""Windows' own pop-up for volume, brightness, microphone and camera stays away while the left notch shows the same.

Nothing in Windows is changed: its little window is hidden the moment it appears, so without Buddy it is there as always.
Call watch() in a thread that handles window messages, and keep what it returns."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt

CLASS, BAND = "XamlExplorerHostIslandWindow", 18                # Explorer uses the same class for Alt+Tab (full size, another band)
user32 = ctypes.WinDLL("user32")
SHOWN = ctypes.WINFUNCTYPE(None, wt.HANDLE, wt.DWORD, wt.HWND, ctypes.c_long, ctypes.c_long, wt.DWORD, wt.DWORD)
for _name, _args, _back in (("GetClassNameW", [wt.HWND, wt.LPWSTR, ctypes.c_int], ctypes.c_int), ("GetWindowRect", [wt.HWND, ctypes.c_void_p], wt.BOOL),
                            ("GetWindowBand", [wt.HWND, ctypes.c_void_p], wt.BOOL), ("ShowWindowAsync", [wt.HWND, ctypes.c_int], wt.BOOL), ("GetShellWindow", [], wt.HWND),
                            ("GetWindowThreadProcessId", [wt.HWND, ctypes.c_void_p], wt.DWORD), ("UnhookWinEvent", [wt.HANDLE], wt.BOOL),
                            ("SetWinEventHook", [wt.DWORD, wt.DWORD, wt.HMODULE, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.DWORD], wt.HANDLE)):
    try:
        _f = getattr(user32, _name)
        _f.argtypes, _f.restype = _args, _back
    except AttributeError:                                      # GetWindowBand isn't promised by Windows
        pass


def is_popup(name: str, band: int, width: int, height: int, scale: float = 1.5) -> bool:
    return name == CLASS and band == BAND and 0 < width < 420 * scale and 0 < height < 130 * scale


class Watch:
    def __init__(self, scale: float = 1.5, log=print) -> None:
        self.scale, self.log, self.hook, self.pid, self.hidden = scale, log, None, 0, 0
        self.call = SHOWN(self._shown)                          # Windows calls it: it must not be thrown away
        self.look()

    def look(self) -> None:
        """Explorer may have started anew: listen to the one that is there."""
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(user32.GetShellWindow(), ctypes.byref(pid))
        if pid.value and pid.value != self.pid:
            self.stop()
            self.pid, self.hook = pid.value, user32.SetWinEventHook(0x8002, 0x8002, None, self.call, pid.value, 0, 0)

    def stop(self) -> None:
        if self.hook:
            user32.UnhookWinEvent(self.hook)
        self.hook, self.pid = None, 0

    def _shown(self, _hook, _event, window, what, _child, _thread, _ms) -> None:
        try:
            if what or not window:
                return
            name = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(window, name, 64)
            if name.value != CLASS:
                return
            box, band = wt.RECT(), wt.DWORD()
            user32.GetWindowRect(window, ctypes.byref(box))
            user32.GetWindowBand(window, ctypes.byref(band))
            if is_popup(name.value, band.value, box.right - box.left, box.bottom - box.top, self.scale):
                user32.ShowWindowAsync(window, 0)
                self.hidden += 1
                if self.hidden == 1:
                    self.log("Windows' own pop-up is hidden: the left notch shows it")
        except Exception as e:                                  # never let an error out into Windows
            self.log(f"Pop-up: {type(e).__name__}")
