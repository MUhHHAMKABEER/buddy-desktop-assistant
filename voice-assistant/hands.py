"""The real mouse and keyboard, as used by agent.py."""

from __future__ import annotations

import ctypes
import time

from pynput.keyboard import Controller as Keyboard
from pynput.keyboard import Key
from pynput.mouse import Button
from pynput.mouse import Controller as Mouse

from paster import paste_text

NAMED = {"enter": Key.enter, "tab": Key.tab, "escape": Key.esc, "up": Key.up, "down": Key.down, "left": Key.left,
         "right": Key.right, "pageup": Key.page_up, "pagedown": Key.page_down, "backspace": Key.backspace,
         "windows": Key.cmd, "ctrl": Key.ctrl}


class Hands:
    def __init__(self) -> None:
        self.mouse, self.keyboard = Mouse(), Keyboard()
        self.left_at = (0, 0)

    def remember_position(self) -> None:
        self.left_at = self.mouse.position

    def user_moved(self) -> bool:
        x, y = self.mouse.position
        return abs(x - self.left_at[0]) + abs(y - self.left_at[1]) > 40

    def click(self, x: int, y: int, how: str = "left") -> None:
        self.mouse.position = (x, y)
        time.sleep(0.1)
        self.mouse.click(Button.right if how == "right" else Button.left, 2 if how == "double" else 1)
        self.left_at = self.mouse.position

    def type(self, text: str) -> None:
        paste_text(text)

    def press(self, key: str) -> None:
        keys = [NAMED.get(part) or getattr(Key, {"escape": "esc"}.get(part, part), part) for part in key.split("+")]
        for k in keys:
            self.keyboard.press(k)
        for k in reversed(keys):
            self.keyboard.release(k)

    def focus_is_password(self) -> bool:
        """True when the box with keyboard focus is a classic password field (web ones are caught by the model rule)."""
        class Info(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_ulong), ("flags", ctypes.c_ulong)] + \
                       [(n, ctypes.c_void_p) for n in ("active", "focus", "capture", "menu", "move", "caret")] + \
                       [("rc", ctypes.c_long * 4)]
        info = Info(cbSize=ctypes.sizeof(Info))
        if not ctypes.windll.user32.GetGUIThreadInfo(0, ctypes.byref(info)) or not info.focus:
            return False
        style = ctypes.windll.user32.GetWindowLongW(ctypes.c_void_p(info.focus), -16)
        cls = ctypes.create_unicode_buffer(64)
        ctypes.windll.user32.GetClassNameW(ctypes.c_void_p(info.focus), cls, 64)
        return "edit" in cls.value.lower() and bool(style & 0x20)
