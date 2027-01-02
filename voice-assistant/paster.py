"""Put text into whatever window has focus, via the clipboard (fast, handles any characters).

The user's previous clipboard text is put back afterwards.
"""

import time

import pyperclip

import clips
from pynput.keyboard import Controller, Key

_kb = Controller()


def paste_text(text: str) -> None:
    with clips.own():                                          # not something you copied
        _paste(text)


def _paste(text: str) -> None:
    try:
        old = pyperclip.paste()
    except Exception:
        old = None
    pyperclip.copy(text)
    time.sleep(0.05)
    _kb.press(Key.ctrl)
    _kb.press("v")
    _kb.release("v")
    _kb.release(Key.ctrl)
    time.sleep(0.25)  # let the target app read the clipboard before restoring it
    if old is not None:
        try:
            pyperclip.copy(old)
        except Exception:
            pass
