"""Volume, mute, microphone, brightness, airplane mode, camera privacy and the lock keys: read straight from Windows many
times a second, so the left notch answers a key press at once. The volume keys are carried out here too: Windows shows its own
pop-up only for keys it handles itself. When Buddy is not running, the keys are Windows' again."""

from __future__ import annotations

import ctypes
import queue
import time
import winreg
from ctypes import wintypes

P = ctypes.c_void_p
MUTE, DOWN, UP = 0xAD, 0xAE, 0xAF                       # the volume keys


class GUID(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    def __init__(self, text: str) -> None:
        super().__init__()
        ctypes.windll.ole32.CLSIDFromString(ctypes.c_wchar_p("{" + text + "}"), ctypes.byref(self))


def _call(obj, index: int, *args, types: tuple = ()):
    """One method of a COM object, by its place in the table."""
    table = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(P))[0], ctypes.POINTER(P))
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, P, *types)(table[index])(obj, *args)


class Sound:
    """The speakers (0) or the microphone (1) Windows uses now."""

    def __init__(self, flow: int) -> None:
        self.flow, self.end, self.at = flow, None, 0.0

    def _open(self) -> None:
        self.close()
        lister, device, end = P(), P(), P()
        ctypes.windll.ole32.CoCreateInstance(ctypes.byref(GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 23,
                                             ctypes.byref(GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")), ctypes.byref(lister))
        try:
            _call(lister, 4, self.flow, 1, ctypes.byref(device), types=(ctypes.c_int, ctypes.c_int, P))
            _call(device, 3, ctypes.byref(GUID("5CDF2C82-841E-4546-9722-0CF74078229A")), 23, None, ctypes.byref(end),
                  types=(P, wintypes.DWORD, P, P))
        finally:
            for x in (device, lister):
                if x:
                    _call(x, 2)
        self.end, self.at = end, time.time()

    def close(self) -> None:
        if self.end:
            _call(self.end, 2)
        self.end = None

    def read(self) -> tuple[int, bool] | None:
        try:
            if self.end is None or time.time() - self.at > 2:    # headphones may have been plugged in
                self._open()
            level, muted = ctypes.c_float(), wintypes.BOOL()
            _call(self.end, 9, ctypes.byref(level), types=(P,))
            _call(self.end, 15, ctypes.byref(muted), types=(P,))
            return round(level.value * 100), bool(muted.value)
        except OSError:
            self.end = None
            return None


    def key(self, vk: int) -> int | None:
        """What Windows does for a volume key: two steps up or down, or mute. Returns the new volume."""
        now = self.read()
        if now is None:
            return None
        if vk == MUTE:
            _call(self.end, 14, not now[1], None, types=(wintypes.BOOL, P))
            return now[0]
        new = max(0, min(100, now[0] + (2 if vk == UP else -2)))
        _call(self.end, 7, new / 100, None, types=(ctypes.c_float, P))
        if vk == UP and now[1]:
            _call(self.end, 14, False, None, types=(wintypes.BOOL, P))
        return new


class Light:
    """The brightness of the built-in screen."""

    def __init__(self) -> None:
        k = ctypes.WinDLL("kernel32")
        k.CreateFileW.restype, k.CreateFileW.argtypes = P, [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, P, wintypes.DWORD, wintypes.DWORD, P]
        k.DeviceIoControl.argtypes = [P, wintypes.DWORD, P, wintypes.DWORD, P, wintypes.DWORD, P, P]
        self.k, self.handle = k, k.CreateFileW(r"\\.\LCD", 0x80000000, 3, None, 3, 0, None)

    def read(self) -> int | None:
        got, size = (ctypes.c_ubyte * 3)(), wintypes.DWORD()
        if self.handle in (None, P(-1).value) or not self.k.DeviceIoControl(self.handle, 0x230498, None, 0, got, 3, ctypes.byref(size), None):
            return None
        return got[1] if got[0] == 1 else got[2]                 # plugged in, or on battery


def registry(path: str, name: str = ""):
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def airplane() -> bool | None:
    v = registry(r"SYSTEM\CurrentControlSet\Control\RadioManagement\SystemRadioState")
    return None if v is None else v == 1


def camera_off() -> bool | None:
    v = registry(r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\webcam", "Value")
    return None if v is None else v == "Deny"


class Signals:
    """Calls show(kind, value) for every change: ("volume", 62), ("muted", True), ("mic", False), ("airplane", True)..."""

    def __init__(self, show, log=print) -> None:
        self.show, self.log = show, log
        self.keys: queue.Queue = queue.Queue()
        self.alive = 0.0                                        # when the speakers were last read: only then are keys taken over

    def take(self, vk: int, down: bool) -> bool:
        """Called for every volume key, from the keyboard hook. True: dealt with here, Windows must not see it."""
        if time.time() - self.alive > 1.0:
            return False
        if down:
            self.keys.put(vk)
        return True

    def run(self) -> None:
        ctypes.windll.ole32.CoInitializeEx(None, 0)
        key = ctypes.WinDLL("user32")
        speakers, mic, light = Sound(0), Sound(1), Light()
        before, slow, n, vk = {}, {}, 0, None
        while True:
            try:
                pressed = None
                while vk is not None:                           # a held key sends many: all of them, then one picture
                    pressed = speakers.key(vk) if vk != MUTE else speakers.key(vk) and None
                    try:
                        vk = self.keys.get_nowait()
                    except queue.Empty:
                        vk = None
                now = dict(slow)
                if s := speakers.read():
                    self.alive = time.time()
                    now["volume"], now["muted"] = s
                if n % 3 == 0:
                    if m := mic.read():
                        slow["mic"] = m[1]
                    slow["bright"], slow["airplane"], slow["camera"] = light.read(), airplane(), camera_off()
                    now.update(slow)
                now["caps"], now["num"] = bool(key.GetKeyState(0x14) & 1), bool(key.GetKeyState(0x90) & 1)
                for kind, value in now.items():
                    if kind in before and value is not None and before[kind] is not None and value != before[kind]:
                        self.show(kind, value)
                if pressed is not None and now.get("volume") == before.get("volume"):       # already at the end
                    self.show("volume", now["volume"])
                before = now
            except Exception as e:
                self.log(f"Signals: {type(e).__name__}: {e}")
                self.alive, vk = 0.0, None
                time.sleep(5)
            n += 1
            try:
                vk = self.keys.get(timeout=0.05)                # a key is answered at once
            except queue.Empty:
                vk = None
