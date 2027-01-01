"""Buddy's notch: a black shape at the top centre of the screen. The rules it follows are in DESIGN.md.

It is a plain Windows layered window painted with Pillow, so the edges are smooth, clicks outside the black
shape go to the app underneath, and it never takes the keyboard away from what you are doing.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import math
import os
import random
import threading
import time
from datetime import datetime
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFont

import numpy as np

import board
import screen
import windows
from proactive import busy_screen

# ------------------------------------------------------------------ Windows
user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR), ("hIconSm", wt.HICON)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD),
                ("biBitCount", wt.WORD), ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
                ("biClrImportant", wt.DWORD)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


class TRACKMOUSEEVENT(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("dwFlags", wt.DWORD), ("hwndTrack", wt.HWND), ("dwHoverTime", wt.DWORD)]


def _api(dll, name, restype, *argtypes):
    fn = getattr(dll, name)
    fn.restype, fn.argtypes = restype, list(argtypes)
    return fn


DefWindowProc = _api(user32, "DefWindowProcW", LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
RegisterClassEx = _api(user32, "RegisterClassExW", wt.ATOM, ctypes.POINTER(WNDCLASSEXW))
CreateWindowEx = _api(user32, "CreateWindowExW", wt.HWND, wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int,
                      ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID)
ShowWindow = _api(user32, "ShowWindow", wt.BOOL, wt.HWND, ctypes.c_int)
SetWindowPos = _api(user32, "SetWindowPos", wt.BOOL, wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                    ctypes.c_int, wt.UINT)
UpdateLayeredWindow = _api(user32, "UpdateLayeredWindow", wt.BOOL, wt.HWND, wt.HDC, ctypes.POINTER(wt.POINT),
                           ctypes.POINTER(wt.SIZE), wt.HDC, ctypes.POINTER(wt.POINT), wt.COLORREF,
                           ctypes.POINTER(BLENDFUNCTION), wt.DWORD)
GetDC = _api(user32, "GetDC", wt.HDC, wt.HWND)
ReleaseDC = _api(user32, "ReleaseDC", ctypes.c_int, wt.HWND, wt.HDC)
CreateCompatibleDC = _api(gdi32, "CreateCompatibleDC", wt.HDC, wt.HDC)
CreateDIBSection = _api(gdi32, "CreateDIBSection", wt.HBITMAP, wt.HDC, ctypes.c_void_p, wt.UINT,
                        ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD)
SelectObject = _api(gdi32, "SelectObject", wt.HGDIOBJ, wt.HDC, wt.HGDIOBJ)
DeleteObject = _api(gdi32, "DeleteObject", wt.BOOL, wt.HGDIOBJ)
DeleteDC = _api(gdi32, "DeleteDC", wt.BOOL, wt.HDC)
GetStyle = _api(user32, "GetWindowLongW", wt.LONG, wt.HWND, ctypes.c_int)
SetStyle = _api(user32, "SetWindowLongW", wt.LONG, wt.HWND, ctypes.c_int, wt.LONG)
SetTimer = _api(user32, "SetTimer", ctypes.c_size_t, wt.HWND, ctypes.c_size_t, wt.UINT, ctypes.c_void_p)
GetMessage = _api(user32, "GetMessageW", wt.BOOL, ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT)
TranslateMessage = _api(user32, "TranslateMessage", wt.BOOL, ctypes.POINTER(wt.MSG))
DispatchMessage = _api(user32, "DispatchMessageW", LRESULT, ctypes.POINTER(wt.MSG))
PostMessage = _api(user32, "PostMessageW", wt.BOOL, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
LoadCursor = _api(user32, "LoadCursorW", wt.HANDLE, wt.HINSTANCE, ctypes.c_void_p)
SetCursor = _api(user32, "SetCursor", wt.HANDLE, wt.HANDLE)
TrackMouse = _api(user32, "TrackMouseEvent", wt.BOOL, ctypes.POINTER(TRACKMOUSEEVENT))
CreatePopupMenu = _api(user32, "CreatePopupMenu", wt.HMENU)
AppendMenu = _api(user32, "AppendMenuW", wt.BOOL, wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR)
TrackPopupMenu = _api(user32, "TrackPopupMenu", ctypes.c_int, wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int,
                      ctypes.c_int, wt.HWND, ctypes.c_void_p)
SetCapture = _api(user32, "SetCapture", wt.HWND, wt.HWND)
ReleaseCapture = _api(user32, "ReleaseCapture", wt.BOOL)
SetAffinity = _api(user32, "SetWindowDisplayAffinity", wt.BOOL, wt.HWND, wt.DWORD)
shell32 = ctypes.WinDLL("shell32")
DragAcceptFiles = _api(shell32, "DragAcceptFiles", None, wt.HWND, wt.BOOL)
DragQueryFile = _api(shell32, "DragQueryFileW", wt.UINT, ctypes.c_void_p, wt.UINT, wt.LPWSTR, wt.UINT)
DragFinish = _api(shell32, "DragFinish", None, ctypes.c_void_p)
DestroyMenu = _api(user32, "DestroyMenu", wt.BOOL, wt.HMENU)
SetForegroundWindow = _api(user32, "SetForegroundWindow", wt.BOOL, wt.HWND)
GetAsyncKeyState = _api(user32, "GetAsyncKeyState", ctypes.c_short, ctypes.c_int)
GetCursorPos = _api(user32, "GetCursorPos", wt.BOOL, ctypes.POINTER(wt.POINT))
GetModuleHandle = _api(kernel32, "GetModuleHandleW", wt.HMODULE, wt.LPCWSTR)


class Layer:
    """One see-through window whose pixels we paint ourselves."""

    def __init__(self, name: str, handler=None, through: bool = False) -> None:
        self.handler = handler
        self._proc = WNDPROC(self._dispatch)                 # must stay referenced while the window lives
        instance = GetModuleHandle(None)
        cls = WNDCLASSEXW(cbSize=ctypes.sizeof(WNDCLASSEXW), lpfnWndProc=self._proc, hInstance=instance,
                          lpszClassName=f"{name}{id(self)}")
        if not RegisterClassEx(ctypes.byref(cls)):
            raise ctypes.WinError(ctypes.get_last_error())
        # layered, always on top, no taskbar button, never focused (and clicks pass through if asked)
        ex = 0x00080000 | 0x00000008 | 0x00000080 | 0x08000000 | (0x00000020 if through else 0)
        self.hwnd = CreateWindowEx(ex, cls.lpszClassName, name, 0x80000000, 0, 0, 1, 1, None, None, instance, None)
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        self.shown = False

    def _dispatch(self, hwnd, msg, wp, lp):
        if self.handler is not None:
            done = self.handler(msg, wp, lp)
            if done is not None:
                return done
        return DefWindowProc(hwnd, msg, wp, lp)

    def paint(self, image: Image.Image, x: int, y: int) -> None:
        w, h = image.size
        data = image.convert("RGBa").tobytes("raw", "BGRa")             # premultiplied, as Windows wants it
        head = BITMAPINFOHEADER(biSize=ctypes.sizeof(BITMAPINFOHEADER), biWidth=w, biHeight=-h, biPlanes=1,
                                biBitCount=32)
        screen_dc = GetDC(None)
        memory = CreateCompatibleDC(screen_dc)
        bits = ctypes.c_void_p()
        bitmap = CreateDIBSection(screen_dc, ctypes.byref(head), 0, ctypes.byref(bits), None, 0)
        ctypes.memmove(bits, data, len(data))
        old = SelectObject(memory, bitmap)
        UpdateLayeredWindow(self.hwnd, screen_dc, ctypes.byref(wt.POINT(x, y)), ctypes.byref(wt.SIZE(w, h)), memory,
                            ctypes.byref(wt.POINT(0, 0)), 0, ctypes.byref(BLENDFUNCTION(0, 0, 255, 1)), 2)
        SelectObject(memory, old)
        DeleteObject(bitmap)
        DeleteDC(memory)
        ReleaseDC(None, screen_dc)
        if not self.shown:
            ShowWindow(self.hwnd, 4)                                     # show, without activating
            self.shown = True

    def hide(self) -> None:
        if self.shown:
            ShowWindow(self.hwnd, 0)
            self.shown = False

    def hide_from_recordings(self, hidden: bool) -> None:
        SetAffinity(self.hwnd, 0x11 if hidden else 0)

    def let_clicks_through(self, through: bool) -> None:
        style = GetStyle(self.hwnd, -20)
        SetStyle(self.hwnd, -20, style | 0x20 if through else style & ~0x20)

    def raise_top(self) -> None:
        SetWindowPos(self.hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0013)


# ------------------------------------------------------------------ drawing
BLACK, CARD, CHIP, HOVER, PRESSED = "#000000", "#141519", "#26272B", "#34363C", "#1F2023"
WHITE, SECOND, BLUE, BLUE_HOVER, RIM = "#FFFFFF", "#A9ABB2", "#2563EB", "#1D4ED8", "#2A2B30"
GOOD, LOW, CRITICAL = "#5BD97A", "#F2B84B", "#F26B5E"
EYES = {"white": "#FFFFFF", "blue": "#6EB6FF", "green": "#6FE39A", "yellow": "#FFE169", "orange": "#FFA764",
        "pink": "#FF8FB8", "purple": "#C29BFF"}
MIC, MOON = "\ue720", "\ue708"          # Segoe Fluent Icons
CABLE, OFFLINE, TRACK = "\ue839", "\uf384", "#3A3C42"     # TRACK: the unlit part of the ring and dots
PREV, PLAY, PAUSE, NEXT, TICK = "\ue892", "\ue768", "\ue769", "\ue893", "\ue73e"

# logical sizes (multiplied by the display scale)
EAR, SMALL_R, OPEN_R = 12, 18, 26
REST = (232, 36)
LINE = (460, 36)
LEFT, RIGHT, STRIP = 76, 46, 30                          # room for the time, for the status ring, and above a card for both
OPEN_W = 460
PROMPTER = (620, 190)
ROWS = 8                                                 # rows shown at once in a list
TEXT_X = 100                                             # where words start in a card
MAX_LINES = 10
CHIPS = [("Brief me", "brief me"), ("My screen", "what's on my screen"),
         ("Sessions", "are my claude sessions done"), ("Open Chrome", "open chrome")]


@lru_cache(maxsize=64)
def font(file: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(rf"C:\Windows\Fonts\{file}", size)
    except OSError:
        return ImageFont.truetype(r"C:\Windows\Fonts\segmdl2.ttf" if "Icons" in file else
                                  r"C:\Windows\Fonts\segoeui.ttf", size)


@lru_cache(maxsize=256)
def _round_mask(w: int, h: int, r: int) -> Image.Image:
    big = Image.new("L", (w * 3, h * 3), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * 3 - 1, h * 3 - 1), r * 3, fill=255)
    return big.resize((w, h), Image.Resampling.BOX)


def rounded(image: Image.Image, box: tuple, r: int, fill: str, rim: str | None = None) -> None:
    x0, y0, x1, y1 = (int(v) for v in box)
    if rim:
        image.paste(rim, (x0, y0, x1, y1), _round_mask(x1 - x0, y1 - y0, r))
        x0, y0, x1, y1, r = x0 + 1, y0 + 1, x1 - 1, y1 - 1, max(0, r - 1)
    image.paste(fill, (x0, y0, x1, y1), _round_mask(x1 - x0, y1 - y0, r))


@lru_cache(maxsize=96)
def shape_mask(w: int, h: int, ear: int, r: int) -> Image.Image:
    """The notch itself: flat against the top edge, flared ears, rounded bottom corners."""
    k = 3
    big = Image.new("L", ((w + 2 * ear) * k, h * k), 0)
    d = ImageDraw.Draw(big)
    e, W = ear * k, w * k
    d.rectangle((0, 0, e, e), fill=255)
    d.ellipse((-e, 0, e, 2 * e), fill=0)
    d.rectangle((W + e, 0, W + 2 * e, e), fill=255)
    d.ellipse((W + e, 0, W + 3 * e, 2 * e), fill=0)
    d.rounded_rectangle((e, -r * k * 2, e + W - 1, h * k - 1), min(r, h) * k, fill=255)
    return big.resize((w + 2 * ear, h), Image.Resampling.BOX)


def clip(text: str, face, width: float) -> str:
    if face.getlength(text) <= width:
        return text
    while text and face.getlength(text + "\u2026") > width:
        text = text[:-1]
    return text.rstrip() + "\u2026"


def wrap(text: str, face, width: float) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            trial = f"{line} {word}".strip()
            if face.getlength(trial) <= width:
                line = trial
                continue
            if line:
                lines.append(line)
            while face.getlength(word) > width:             # a path or web address with no spaces
                cut = len(word)
                while cut > 1 and face.getlength(word[:cut]) > width:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            line = word
        if line:
            lines.append(line)
    return lines


def make_way(frame: Image.Image, ear: int, w: int, h: int, r: float, floating: bool, hole: tuple, s: float) -> Image.Image:
    """Opens the notch around the mouse. hole: (x, y, radius, reach to the left, reach to the right), in frame pixels.

    Shapes are kept as distances (below zero = inside), so the notch minus the circle can be blended smoothly: the new
    edge flows out of the old one instead of looking bitten.
    """
    cx, cy, size, to_left, to_right = hole
    k = min(16 * s, 0.8 * size)                              # a small opening gets a small curve and a short fade
    fade = min(18 * s, 1.2 * size)
    x0 = max(0, int(cx - to_left - size - k - fade))       # only the part near the opening has to be worked out
    x1 = min(frame.width, int(cx + to_right + size + k + fade) + 1)
    if x1 <= x0:
        return frame
    x, y = np.arange(x0, x1, dtype=np.float32)[None, :] + 0.5, np.arange(h, dtype=np.float32)[:, None] + 0.5
    qx = np.abs(x - (ear + w / 2)) - (w / 2 - r)
    qy = np.abs(y - h / 2) - (h / 2 - r) if floating else y - (h - r)
    body = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r
    if ear:
        from_side = np.minimum(x, frame.width - x)
        flare = np.where(from_side <= ear, np.maximum(ear - np.hypot(from_side, np.minimum(y - ear, 0)), y - ear), 1e3)
        body = np.minimum(body, flare)
    along = x - np.clip(x, cx - to_left, cx + to_right)
    away = np.hypot(along, y - cy) - size                    # how far outside the opening
    edge = np.maximum(body, -away) + np.maximum(k - np.abs(body + away), 0) ** 2 / (4 * k)
    left = np.clip(0.5 - edge, 0, 1)
    near = np.clip(away / max(fade, 1), 0, 1)
    near = near * near * (3 - 2 * near)                      # words fade to black before the edge reaches them
    part = frame.crop((x0, 0, x1, h))
    solid = part.getchannel("A")
    dark = Image.fromarray((near * 255).astype(np.uint8))
    words = Image.composite(part.convert("RGB"), Image.new("RGB", part.size), dark)
    words.putalpha(ImageChops.multiply(solid, Image.fromarray((left * 255).astype(np.uint8))))
    frame.paste(words, (x0, 0))
    return frame


@lru_cache(maxsize=16)
def _pill_left(w: int, h: int, r: int) -> Image.Image:
    """A box whose left corners are round."""
    k = 4
    img = Image.new("L", (w * k, h * k), 0)
    ImageDraw.Draw(img).rounded_rectangle((0, 0, (w + r + 2) * k, h * k - 1), r * k, fill=255)
    return img.resize((w, h), Image.LANCZOS)


def split_bubble(text: str) -> tuple[str | None, str]:
    """'You: "open chrome"\\n\\nOpening Chrome.' -> ('open chrome', 'Opening Chrome.')"""
    if not text.startswith('You: "'):
        return None, text
    head, _, body = text.partition("\n\n")
    return head[6:].rstrip('"'), body


@lru_cache(maxsize=32)
def status_ring(battery: tuple | None, net, size: int, track: str = TRACK) -> Image.Image:
    """Battery as a ring with its number in the gap at the top, Wi-Fi in the middle, its strength as four dots below.

    All measures are parts of the ring's radius, taken from the reference picture.
    """
    k = 6
    R = size / 2.34 * k                                        # from the top of the number to the bottom of the dots
    img = Image.new("RGB", (round(R * 2.2), size * k), BLACK)
    d = ImageDraw.Draw(img)
    cx, cy = img.width / 2, 1.22 * R

    def arc(x, y, r, a, b, wide, colour):                      # a line along a circle, with round ends
        o = r + wide / 2
        d.arc((x - o, y - o, x + o, y + o), a, b, fill=colour, width=round(wide))
        for t in (math.radians(a), math.radians(b)):
            ex, ey = x + r * math.cos(t), y + r * math.sin(t)
            d.ellipse((ex - wide / 2, ey - wide / 2, ex + wide / 2, ey + wide / 2), fill=colour)

    if battery:
        pct, charging = battery
        lit = GOOD if charging else CRITICAL if pct <= 20 else WHITE
        for start, share in ((153, pct / 50), (310, pct / 50 - 1)):          # left side first, then the right
            arc(cx, cy, R, start, start + 77, 0.17 * R, track)
            if share > 0:
                arc(cx, cy, R, start, start + 77 * min(1, share), 0.17 * R, lit)
        d.text((cx, cy - 0.92 * R), str(pct), font=font("segoeuib.ttf", round(R * (0.7 if pct < 100 else 0.56))), fill=WHITE, anchor="mm")
    strength = {-1: 0, None: 0, 9: 4}.get(net, max(1, min(4, net or 0)))
    for i, angle in enumerate((126, 102, 78, 54)):
        t = math.radians(angle)
        x, y, r = cx + 0.96 * R * math.cos(t), cy + 0.96 * R * math.sin(t), 0.12 * R
        d.ellipse((x - r, y - r, x + r, y + r), fill=WHITE if i < strength else track)
    if net in (-1, 9):                                         # no connection / a cable
        d.text((cx, cy), OFFLINE if net == -1 else CABLE, font=font("SegoeIcons.ttf", round(R * 0.95)),
               fill=SECOND if net == -1 else WHITE, anchor="mm")
    else:
        colour, foot = WHITE if net is not None else TRACK, cy + 0.37 * R
        arc(cx, foot, 0.68 * R, 227, 313, 0.135 * R, colour)
        arc(cx, foot, 0.40 * R, 229, 311, 0.135 * R, colour)
        r = 0.2 * R
        d.pieslice((cx - r, foot - r, cx + r, foot + r), 222, 318, fill=colour)
    return img.resize((img.width // k, size), Image.Resampling.LANCZOS)


def draw_eyes(image: Image.Image, cx: float, cy: float, s: float, kind: str, h: float, dx: float, colour: str,
              back: str = BLACK, wear: str | None = None) -> None:
    """Two eyes centred on (cx, cy). Drawn four times too large, then shrunk, so they stay smooth."""
    k = 4
    pw, ph = int(44 * s), int(32 * s)
    big = Image.new("RGB", (pw * k, ph * k), back)
    d = ImageDraw.Draw(big)
    u = s * k
    mid = ph * k / 2
    for side in (-1, 1):
        x = pw * k / 2 + (side * 10.5 + dx) * u
        if kind == "arc":                                   # pleased: ^ ^
            d.arc((x - 6 * u, mid - 4 * u, x + 6 * u, mid + 8 * u), 195, 345, fill=colour, width=int(3.2 * u))
        elif kind == "sad":
            tilt = 2.5 * u * (1 if side < 0 else -1)
            a, b = (x - 5 * u, mid + tilt), (x + 5 * u, mid - tilt)
            d.line((a, b), fill=colour, width=int(4 * u))
            for px, py in (a, b):
                d.ellipse((px - 2 * u, py - 2 * u, px + 2 * u, py + 2 * u), fill=colour)
        elif kind == "round":
            d.ellipse((x - 6 * u, mid - 6 * u, x + 6 * u, mid + 6 * u), fill=colour)
        elif kind == "heart":
            pink, r = "#FF7A9C", 3.4 * u
            d.ellipse((x - 2 * r, mid - r * 1.5, x, mid + r * 0.5), fill=pink)
            d.ellipse((x, mid - r * 1.5, x + 2 * r, mid + r * 0.5), fill=pink)
            d.polygon(((x - 1.93 * r, mid), (x + 1.93 * r, mid), (x, mid + r * 2)), fill=pink)
        elif kind == "shut":
            d.rounded_rectangle((x - 5 * u, mid - 1.25 * u, x + 5 * u, mid + 1.25 * u), 1.25 * u, fill="#8A8C93")
        else:                                               # open capsules
            d.rounded_rectangle((x - 3.5 * u, mid - h / 2 * u, x + 3.5 * u, mid + h / 2 * u),
                                min(3.5, h / 2) * u, fill=colour)
    if wear in ("glasses", "monocle"):
        thin, mid_x = max(1, int(1.5 * u)), pw * k / 2
        for side in ((-1, 1) if wear == "glasses" else (1,)):
            x = mid_x + side * 10.5 * u
            d.ellipse((x - 9 * u, mid - 9.5 * u, x + 9 * u, mid + 9.5 * u), outline=SECOND, width=thin)
        if wear == "glasses":
            d.line((mid_x - 1.8 * u, mid, mid_x + 1.8 * u, mid), fill=SECOND, width=thin)
        else:
            d.line((mid_x + 17 * u, mid + 6.5 * u, mid_x + 19 * u, mid + 15 * u), fill=SECOND, width=thin)
    elif wear == "bowtie":
        x, y = pw * k / 2, mid + 12.5 * u
        for side in (-1, 1):
            d.polygon(((x, y), (x + side * 7 * u, y - 3 * u), (x + side * 7 * u, y + 3 * u)), fill=LOW)
        d.ellipse((x - 1.6 * u, y - 1.6 * u, x + 1.6 * u, y + 1.6 * u), fill=WHITE)
    small = big.resize((pw, ph), Image.Resampling.LANCZOS)
    image.paste(small, (int(cx - pw / 2), int(cy - ph / 2)))


def pointer_picture(s: float) -> Image.Image:
    """Buddy's own mouse pointer, shown while he is clicking for you."""
    k, w, h = 3, int(66 * s), int(40 * s)
    big = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    u = s * k
    arrow = [(1, 1), (1, 21), (6, 16), (10, 24), (14, 22), (10, 15), (17, 15)]
    d.polygon([(x * u, y * u) for x, y in arrow], fill="#000000", outline="#FFFFFF", width=max(2, int(1.5 * u)))
    d.rounded_rectangle((15 * u, 22 * u, 64 * u, 39 * u), 8.5 * u, fill="#000000", outline="#FFFFFF",
                        width=max(1, int(u)))
    d.text((39.5 * u, 30.5 * u), "Buddy", font=font("seguisb.ttf", int(10 * u)), fill="#FFFFFF", anchor="mm")
    return big.resize((w, h), Image.Resampling.LANCZOS)


def pointer_height(s: float) -> float:
    """The arrow you see is about 19 of the 32 pixels Windows gives it, and bigger if you chose a bigger pointer."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Cursors") as k:
            base = int(winreg.QueryValueEx(k, "CursorBaseSize")[0])
    except (OSError, ValueError):
        base = 32
    return 19 * s * max(1.0, min(4.0, base / 32))


class Spring:
    def __init__(self, value: float) -> None:
        self.x = self.to = float(value)
        self.v = 0.0

    def step(self, dt: float) -> None:
        for _ in range(3):
            self.v += (420.0 * (self.to - self.x) - 35.0 * self.v) * dt / 3
            self.x += self.v * dt / 3
        if abs(self.to - self.x) < 0.4 and abs(self.v) < 4:
            self.x, self.v = self.to, 0.0


# ------------------------------------------------------------------ the notch
class NotchWindow:
    """Same outside shape as any Buddy window: set(), center(), run()."""

    def __init__(self, buddy, cfg: dict, battery, log=print) -> None:
        self.b, self.battery_state, self.log = buddy, battery, log
        self.s = user32.GetDpiForSystem() / 96
        self.eye_colour = EYES.get(str(cfg.get("eyes", "white")).lower(), WHITE)
        animations = wt.BOOL(True)
        user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(animations), 0)
        self.reduced = not animations.value

        self.layer = Layer("BuddyNotch", self._message)
        self.pointer = Layer("BuddyPointer", through=True)
        self.pointer_picture = pointer_picture(self.s)
        self.pointer_at, self.pointer_to = (0.0, 0.0), None
        self.hand = LoadCursor(None, ctypes.c_void_p(32649))
        self.arrow = LoadCursor(None, ctypes.c_void_p(32512))

        screens = screen.monitors()
        self.anchor = (0, 0)
        self.stand_at(next((m for m in screens if m["primary"]), screens[0])["work"])
        self.wsp, self.hsp = Spring(self.px(REST[0])), Spring(self.px(REST[1]))

        self.mood, self.talking, self.bubble = "sleep", False, None
        self.mood_t = self.t0 = self.last = time.time()
        self.effect, self.effect_t = None, 0.0
        self.bars = [0.0] * 4
        self.hover, self.hover_t, self.panel, self.on_ring = False, 0.0, False, False
        self.over = self.pressed = None                       # button under the mouse / held down
        self.hits: list[tuple] = []                           # (box in window pixels, what it does)
        self.content_key, self.content = None, None
        self.words_key, self.fade_t = None, 0.0
        self.painted = None
        self.blink_at, self.blink_end = time.time() + 3, 0.0
        self.slow_at, self.top_at = 0.0, 0.0
        self.through = False
        self.battery, self.battery_at, self.full_screen = None, 0.0, False

        self.sheet, self.sheet_id, self.sheet_until = None, 0, 0.0
        self.level, self.level_until = None, 0.0
        self.prompter = None                                  # {"img", "at", "speed"} while a script is scrolling
        self.wear, self.glass = None, False
        self.floating, self.grab = False, None                # dragged off the top edge / where the drag began
        self.board = board.Boards(self)
        # making way for the mouse: where the opening is, how big, and how far it stretches to each side
        self.arrow_h = pointer_height(self.s)
        self.dodge, self.reach = bool(cfg.get("dodge", True)), float(cfg.get("dodge_size", 1.5)) * self.arrow_h
        import bubble
        import hud
        import side
        import signals
        import usage
        self.usage = usage.Usage(log)
        self.side = side.SideNotch(self, self.usage, bool(cfg.get("side_notch", True)))
        self.left = hud.LeftNotch(self, bool(cfg.get("left_notch", True)))
        self.signals = signals.Signals(lambda kind, value: self.set(hud=(kind, value)), log)
        self.app = bubble.AppBubble(self, bool(cfg.get("recent_app", True)))
        self.recent, self.back_to = windows.Recent(), None    # the window you were in before this one
        self.hole, self.stretch, self.hole_at = Spring(0), (Spring(0), Spring(0)), (0.0, 0.0)
        DragAcceptFiles(self.layer.hwnd, True)

    def px(self, v: float) -> int:
        return round(v * self.s)

    # ----------------------------------------------------------- the outside world
    def set(self, **kw) -> None:                              # thread-safe: called from any thread
        self.b.ui_q.put(kw)

    def center(self) -> tuple[int, int]:
        return self.anchor[0], self.anchor[1] + round(self.hsp.x) // 2

    def stand_at(self, work: tuple) -> None:
        """Top centre of the given screen area."""
        self.anchor, self.floating = ((work[0] + work[2]) // 2, work[1]), False
        self.painted = None

    def run(self) -> None:
        SetTimer(self.layer.hwnd, 1, 15, None)
        if self.side.on:
            threading.Thread(target=self.usage.run, daemon=True).start()
        if self.left.on:
            threading.Thread(target=self.signals.run, daemon=True).start()
        msg = wt.MSG()
        while GetMessage(ctypes.byref(msg), None, 0, 0) > 0:
            TranslateMessage(ctypes.byref(msg))
            DispatchMessage(ctypes.byref(msg))

    # ----------------------------------------------------------- mouse
    def _hit(self, lp):
        x, y = ctypes.c_short(lp & 0xFFFF).value, ctypes.c_short((lp >> 16) & 0xFFFF).value
        for (x0, y0, x1, y1), action in self.hits:
            if x0 <= x < x1 and y0 <= y < y1:
                return action
        return None

    def _message(self, msg: int, wp: int, lp: int):
        try:
            if msg == 0x0113:                                  # WM_TIMER
                self.tick()
                return 0
            if msg == 0x0021:                                  # WM_MOUSEACTIVATE: never take focus
                return 3
            if msg == 0x0233:                                  # files dropped on him
                self._dropped(wp)
                return 0
            if msg == 0x0200 and self.grab and wp & 1 and self._drag():
                return 0
            if msg == 0x0200:                                  # WM_MOUSEMOVE
                if not self.hover:
                    self.hover, self.hover_t = True, time.time()
                    TrackMouse(ctypes.byref(TRACKMOUSEEVENT(ctypes.sizeof(TRACKMOUSEEVENT), 2, self.layer.hwnd, 0)))
                self.over = self._hit(lp)
                return 0
            if msg == 0x02A3:                                  # WM_MOUSELEAVE
                self.hover, self.hover_t = False, time.time()
                self.over = self.pressed = None
                return 0
            if msg == 0x0020:                                  # WM_SETCURSOR
                SetCursor(self.hand if self.over or not self.panel else self.arrow)
                return 1
            if msg == 0x0201:                                  # left button down
                self.pressed = self._hit(lp)
                at = wt.POINT()
                GetCursorPos(ctypes.byref(at))
                self.grab = [at.x, at.y, self.anchor, False]
                SetCapture(self.layer.hwnd)
                return 0
            if msg == 0x0202:                                  # left button up
                ReleaseCapture()
                action, self.pressed = self._hit(lp), None
                grab, self.grab = self.grab, None
                if grab and grab[3]:
                    self._drop()
                else:
                    self._click(action)
                return 0
            if msg == 0x0205:                                  # right button up
                self._menu()
                return 0
        except Exception as e:                                 # a drawing bug must not kill the message loop
            self.log(f"Notch error: {type(e).__name__}: {e}")
        return None

    def _drag(self) -> bool:
        """Pulled away from the edge, he floats wherever you leave him."""
        at = wt.POINT()
        GetCursorPos(ctypes.byref(at))
        x, y, start, moving = self.grab
        if not moving and abs(at.x - x) + abs(at.y - y) < self.px(10):
            return False
        self.grab[3] = True
        self.hover = self.panel = False
        self.over = self.pressed = None
        self.anchor = (start[0] + at.x - x, max(self._work()[1], start[1] + at.y - y))
        self.floating = self.anchor[1] > self._work()[1] + self.px(10)
        return True

    def _work(self) -> tuple:
        screens = screen.monitors()
        i = screen.index_at(screens, self.anchor[0], self.anchor[1] + 1)
        return screens[i or 0]["work"]

    def _drop(self) -> None:
        work = self._work()
        if self.anchor[1] < work[1] + self.px(24):             # back at the top edge: dock in the middle
            self.stand_at(work)

    def _dropped(self, handle: int) -> None:
        paths = []
        for i in range(min(20, DragQueryFile(handle, 0xFFFFFFFF, None, 0))):
            size = DragQueryFile(handle, i, None, 0) + 1
            name = ctypes.create_unicode_buffer(size)
            DragQueryFile(handle, i, name, size)
            paths.append(name.value)
        DragFinish(handle)
        if paths:
            self.b.jobs.put(("call", None, lambda: self.b.dropped(paths)))

    def _click(self, action) -> None:
        if action == "listen":
            self.panel = False
            self.b.poke()
        elif action == "sleep":
            self.panel = self.hover = False
            self.b.go_sleep()
        elif action == "wifi":                                 # the networks, as on the taskbar; passwords are typed there
            self.b.jobs.put(("call", None, lambda: os.startfile("ms-availablenetworks:")))
        elif action == "close":
            self.sheet = None
            if self.b.state == "reply":
                self.b.dismiss()
        elif action == "more" and self.sheet:
            self.sheet["page"] = self.sheet.get("page", 0) + 1
            self.sheet_id += 1
            self.sheet_until = time.time() + self.sheet.get("stay", 20)
        elif callable(action):                                 # a row in a list
            self.sheet_until = time.time() + 20
            self.b.jobs.put(("call", None, action))
        elif self.prompter and not action:
            self.prompter = None
        elif action:                                           # ("say", words)
            self.panel = False
            self.b.click_say(action[1])
        elif self.panel:
            return
        elif self.b.state == "reply":
            if not self._asking():
                self.b.dismiss()
        else:
            self.b.poke()

    def _menu(self) -> None:
        menu = CreatePopupMenu()
        AppendMenu(menu, 0, 1, "Listen")
        AppendMenu(menu, 0, 2, "Sleep")
        AppendMenu(menu, 0x0800, 0, None)
        AppendMenu(menu, 0, 3, "Quit Buddy")
        at = wt.POINT()
        GetCursorPos(ctypes.byref(at))
        SetForegroundWindow(self.layer.hwnd)                   # so a click elsewhere closes the menu
        chosen = TrackPopupMenu(menu, 0x0100 | 0x0080 | 0x0002, at.x, at.y, 0, self.layer.hwnd, None)
        PostMessage(self.layer.hwnd, 0, 0, 0)
        DestroyMenu(menu)
        if chosen == 1:
            self.b.poke()
        elif chosen == 2:
            self.b.go_sleep()
        elif chosen == 3:
            self.b.quit()

    # ----------------------------------------------------------- what to show
    def _asking(self) -> bool:
        pending = getattr(self.b, "pending", None)
        return bool(pending and time.time() - pending[1] < 60)

    def _view(self) -> tuple:
        """(name, what was said, the words)"""
        now, busy = time.time(), self.mood in ("listen", "think")
        if self.prompter and not busy and not self.bubble:
            return "prompter", None, ""
        answering = self.mood == "listen" and getattr(self.b, "following", False)      # the list stays while he waits for more
        if self.sheet and (not busy or answering) and not self._asking():
            return "sheet", None, self.sheet_id
        if self.level and now < self.level_until and not self.bubble and not busy:
            return "level", None, self.level
        if self.bubble:
            said, body = split_bubble(self.bubble)
            if self.mood == "listen":
                return "line", None, body.replace("...", "\u2026") or "Listening\u2026"
            if self.mood == "think":
                words = body or said or ""
                words = "Working on it" if words in ("", "...") else words.replace("...", "\u2026")
                return ("line" if self._fits(words) or not body else "card"), None, words
            if self._asking():
                return "ask", said, body
            if self._fits(body):
                return "line", None, body
            return "card", said, body
        if self.mood == "listen":
            return "line", None, "Listening\u2026"
        if self.mood == "think":
            return "line", None, "Working on it"
        if self.panel:
            return "panel", None, self._song()
        lyric = self.b.desk.lyric() if hasattr(self.b, "desk") else None
        if lyric:
            return "line", None, lyric
        return "rest", None, self.b.live() if hasattr(self.b, "live") else None

    def _song(self):
        song = self.b.desk.song() if hasattr(self.b, "desk") else None
        return song and (song[0], song[2], self.b.desk.lyrics_on)

    def _fits(self, words: str) -> bool:
        return "\n" not in words and font("seguisb.ttf", self.px(13)).getlength(words) <= self.px(LINE[0] - LEFT - RIGHT - 84)

    def _build(self, key: tuple) -> dict:
        """A view with the time and the status ring in its top corners."""
        name, stamp, battery = key[0], key[5], key[6]
        c = self._body(key)
        if name == "rest":
            return self._with_ring(c, key, c["h"] / 2)
        if name in ("card", "ask", "sheet"):                   # a strip above the card
            up, img = self.px(STRIP), c["img"]
            c["img"] = Image.new("RGB", (c["w"], c["h"] + up), BLACK)
            c["img"].paste(img, (0, up))
            c["h"] += up
            c["eyes"] = (c["eyes"][0], c["eyes"][1] + up, c["eyes"][2])
            c["hits"] = [((x0, y0 + up, x1, y1 + up), action) for (x0, y0, x1, y1), action in c["hits"]]
            if name == "sheet":
                c["mark"] = (c["w"] / 2, self.px(18))
        y = self.px(23 if name == "panel" else 18)
        ImageDraw.Draw(c["img"]).text((self.px(14), y), stamp.strftime("%I:%M %p").lstrip("0"),
                                      font=font("seguisb.ttf", self.px(12)), fill=WHITE, anchor="lm")
        return self._with_ring(c, key, y)

    def _with_ring(self, c: dict, key: tuple, y: float) -> dict:
        """The status ring, which is also the Wi-Fi button."""
        right, edge = c["w"] - self.px(14), self.px(5)
        wide = self._status(c["img"], right, y, key[6], key[3] == "wifi")
        low, start = int(y + self.px(18)), right - wide - edge
        c["hits"] = [((start, 0, c["w"], low), "wifi"), *c["hits"]]
        c["ring"] = (start, 0, c["w"], low)                    # this corner never makes way for the mouse
        return c

    def _body(self, key: tuple) -> dict:
        """The still part of a view: words, card and buttons. Eyes and moving marks are added each frame."""
        name, said, words, over, pressed, stamp, battery = key[:7]
        P = self.px
        if name in ("rest", "line", "level", "prompter"):
            w, h = (P(v) for v in {"rest": REST, "prompter": PROMPTER}.get(name, LINE))
        else:
            w = P(OPEN_W)
        hits: list[tuple] = []
        small, body_face = font("segoeui.ttf", P(12)), font("segoeui.ttf", P(14))
        bold = font("seguisb.ttf", P(12))

        if name == "rest":
            clock = stamp.strftime("%I:%M %p").lstrip("0")
            after = P(14) + int(bold.getlength(clock)) + P(10)
            side = after - P(10)
            if words:                                          # a countdown, a recording or a song
                icon, live, red = words
                live = clip(live, bold, P(110))
                side = after + P(18) + int(bold.getlength(live))
            # the same room on both sides keeps the eyes centred
            w = 2 * (max(side, P(14) + self._status(None, 0, 0, battery)) + P(36))
            img = Image.new("RGB", (w, h), BLACK)
            d = ImageDraw.Draw(img)
            d.text((P(14), h / 2), clock, font=bold, fill=WHITE, anchor="lm")
            if words:
                d.text((after, h / 2), icon, font=font("SegoeIcons.ttf", P(12)), fill=CRITICAL if red else SECOND, anchor="lm")
                d.text((after + P(18), h / 2), live, font=bold, fill=WHITE, anchor="lm")
            return {"img": img, "w": w, "h": h, "r": P(SMALL_R), "eyes": (w / 2, h / 2, BLACK), "hits": hits}

        if name == "line":
            img = Image.new("RGB", (w, h), BLACK)
            face = font("seguisb.ttf", P(13))
            ImageDraw.Draw(img).text((P(LEFT + 44), h / 2), clip(words, face, w - P(LEFT + RIGHT + 84)), font=face, fill=WHITE,
                                     anchor="lm")
            return {"img": img, "w": w, "h": h, "r": P(SMALL_R), "eyes": (P(LEFT + 18), h / 2, BLACK), "hits": hits,
                    "mark": (w - P(RIGHT + 18), h / 2)}

        if name == "level":
            label, pct = words
            img = Image.new("RGB", (w, h), BLACK)
            d = ImageDraw.Draw(img)
            d.text((P(LEFT + 44), h / 2), clip(label, bold, w - P(LEFT + RIGHT + 54) - (P(160) if pct is not None else 0)), font=bold, fill=WHITE, anchor="lm")
            if pct is not None:
                bar = (w - P(RIGHT + 146), h // 2 - P(3), w - P(RIGHT + 46), h // 2 + P(3))
                rounded(img, bar, P(3), HOVER)
                if pct >= 3:
                    rounded(img, (bar[0], bar[1], bar[0] + max(P(6), round(P(100) * min(100, pct) / 100)), bar[3]), P(3), WHITE)
                d.text((w - P(RIGHT + 12), h / 2), str(pct), font=bold, fill=SECOND, anchor="rm")
            return {"img": img, "w": w, "h": h, "r": P(SMALL_R), "eyes": (P(LEFT + 18), h / 2, BLACK), "hits": hits}

        if name == "prompter":
            return {"img": Image.new("RGB", (w, h), BLACK), "w": w, "h": h, "r": P(OPEN_R),
                    "eyes": (w / 2, P(18), BLACK), "hits": hits}

        if name == "sheet":
            return self._sheet(over, pressed)

        if name == "panel":
            h = P(194 if words else 150)
            img = Image.new("RGB", (w, h), BLACK)
            d = ImageDraw.Draw(img)
            icons = font("SegoeIcons.ttf", P(14))
            for action, glyph, x in (("listen", MIC, LEFT + 8), ("sleep", MOON, LEFT + 46)):
                box = (P(x), P(8), P(x + 30), P(38))
                rounded(img, box, P(15), PRESSED if pressed == action else HOVER if over == action else CHIP)
                d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), glyph, font=icons, fill=WHITE, anchor="mm")
                hits.append((box, action))
            rounded(img, (P(8), P(46), w - P(8), P(142)), P(18), CARD)
            if words:
                title, playing, lyrics = words
                right = w - P(16)
                chip = "Hide lyrics" if lyrics else "Lyrics"
                row = [(("say", "hide lyrics" if lyrics else "show lyrics"), chip, int(bold.getlength(chip)) + P(20)),
                       (("say", "next song"), NEXT, P(30)), (("say", "pause"), PAUSE if playing else PLAY, P(30)),
                       (("say", "previous song"), PREV, P(30))]
                for action, glyph, wide in row:
                    box = (right - wide, P(152), right, P(182))
                    rounded(img, box, P(15), PRESSED if pressed == action else HOVER if over == action else CHIP)
                    d.text(((box[0] + box[2]) / 2, P(167)), glyph, font=bold if glyph == chip else font("SegoeIcons.ttf", P(12)),
                           fill=WHITE, anchor="mm")
                    hits.append((box, action))
                    right = box[0] - P(6)
                d.text((P(24), P(167)), clip(title, body_face, right - P(32)), font=body_face, fill=WHITE, anchor="lm")
            d.text((P(TEXT_X), P(70)), "Ready. Say \u201cBuddy\u201d.", font=font("seguisb.ttf", P(14)), fill=WHITE,
                   anchor="lm")
            x = P(TEXT_X)
            for label, say in CHIPS:
                action = ("say", say)
                box = (x, P(92), x + int(bold.getlength(label)) + P(20), P(122))
                rounded(img, box, P(15), PRESSED if pressed == action else HOVER if over == action else CHIP)
                d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), label, font=bold, fill=WHITE, anchor="mm")
                hits.append((box, action))
                x = box[2] + P(6)
            pill = (P(22), P(74), P(86), P(114))
            rounded(img, pill, P(20), BLACK, RIM)
            return {"img": img, "w": w, "h": h, "r": P(OPEN_R), "eyes": (P(54), P(94), BLACK), "hits": hits}

        # card and ask
        width = w - P(TEXT_X) - P(24)
        lines = wrap(words.replace("...", "\u2026"), body_face, width)
        if len(lines) > MAX_LINES:
            lines = lines[:MAX_LINES]
            lines[-1] = clip(lines[-1] + " \u2026 more", body_face, width)
        line_h = P(20)
        text_h = (P(20) if said else 0) + line_h * max(1, len(lines))
        block = max(P(40), text_h)
        h = P(8 + 14) + block + (P(42) if name == "ask" else 0) + P(14 + 8)
        img = Image.new("RGB", (w, h), BLACK)
        d = ImageDraw.Draw(img)
        rounded(img, (P(8), P(8), w - P(8), h - P(8)), P(18), CARD)
        y = P(22) + (block - text_h) // 2
        if said:
            d.text((P(TEXT_X), y), clip(said, small, width), font=small, fill=SECOND)
            y += P(20)
        for line in lines:
            d.text((P(TEXT_X), y), line, font=body_face, fill=WHITE)
            y += line_h
        rounded(img, (P(22), P(22), P(86), P(62)), P(20), BLACK, RIM)
        if name == "ask":
            right = w - P(22)
            for label, say, colour, lit in (("Yes", "yes", BLUE, BLUE_HOVER), ("Not now", "no", CHIP, HOVER)):
                action = ("say", say)
                box = (right - int(bold.getlength(label)) - P(36), h - P(52), right, h - P(20))
                rounded(img, box, P(16), PRESSED if pressed == action else lit if over == action else colour)
                d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), label, font=bold, fill=WHITE, anchor="mm")
                hits.append((box, action))
                right = box[0] - P(8)
        return {"img": img, "w": w, "h": h, "r": P(OPEN_R), "eyes": (P(54), P(42), BLACK), "hits": hits}

    def _sheet(self, over, pressed) -> dict:
        """A list: a title, rows you can click, and buttons underneath."""
        P, sheet, w = self.px, self.sheet, self.px(OPEN_W)
        face, bold = font("segoeui.ttf", P(13)), font("seguisb.ttf", P(12))
        if sheet.get("mono"):
            face = font("consola.ttf", P(11))
        lines = []                                             # (words, action, ticked, first line of its row)
        for words, action, ticked in sheet["rows"]:
            room = w - P(44) - (P(26) if ticked is not None else 0)
            if action is None and not sheet.get("mono"):       # something to read: show all of it
                lines += [(x, None, ticked, i == 0) for i, x in enumerate(wrap(words, face, room))]
            else:
                lines.append((clip(words, face, room), action, ticked, True))
        reading = all(x[1] is None for x in lines)
        quiet = not reading                                    # a second line under a row you can click
        row_h, most = P(20 if reading else 30), 14 if reading else sheet.get("most", ROWS)
        pages = max(1, -(-len(lines) // most))
        page = sheet.get("page", 0) % pages                    # the More button turns the page, and comes round again
        more = len(lines) - most if pages > 1 else 0
        lines = lines[page * most:(page + 1) * most]
        top = P(66)
        h = top + row_h * max(1, len(lines)) + (P(20) if more > 0 else 0) + P(6 + 40 + 8)
        img = Image.new("RGB", (w, h), BLACK)
        d = ImageDraw.Draw(img)
        rounded(img, (P(8), P(8), w - P(8), h - P(8)), P(18), CARD)
        rounded(img, (P(16), P(16), P(80), P(56)), P(20), BLACK, RIM)
        title_face = font("seguisb.ttf", P(14))
        d.text((P(94), P(36)), clip(sheet["title"], title_face, w - P(118)), font=title_face, fill=WHITE, anchor="lm")
        hits, y = [], top
        for words, action, ticked, first in lines:
            if action is not None:
                box = (P(14), y, w - P(14), y + row_h)
                if over == action:
                    rounded(img, box, P(10), PRESSED if pressed == action else CHIP)
                hits.append((box, action))
            x = P(22)
            if ticked is not None:
                box = (x, y + row_h // 2 - P(8), x + P(16), y + row_h // 2 + P(8))
                rounded(img, box, P(5), BLUE if ticked else CARD, None if ticked else SECOND)
                if ticked:
                    d.text((x + P(8), y + row_h / 2), TICK, font=font("SegoeIcons.ttf", P(10)), fill=WHITE, anchor="mm")
                x += P(26)
            d.text((x, y + row_h / 2), words, font=face, fill=SECOND if ticked or quiet and action is None else WHITE, anchor="lm")
            y += row_h
        if not lines:
            d.text((P(22), y + row_h / 2), "Nothing here", font=face, fill=SECOND, anchor="lm")
            y += row_h
        if more > 0:
            d.text((P(22), y + P(10)), f"Page {page + 1} of {pages}", font=font("segoeui.ttf", P(12)), fill=SECOND, anchor="lm")
        right = w - P(16)
        for label, action in [("Close", "close")] + ([("More", "more")] if pages > 1 else []) + list(sheet["buttons"])[::-1]:
            box = (right - int(bold.getlength(label)) - P(28), h - P(46), right, h - P(16))
            rounded(img, box, P(15), PRESSED if pressed == action else HOVER if over == action else CHIP)
            d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), label, font=bold, fill=WHITE, anchor="mm")
            hits.append((box, action))
            right = box[0] - P(6)
        return {"img": img, "w": w, "h": h, "r": P(OPEN_R), "eyes": (P(48), P(36), BLACK), "hits": hits}

    def _script(self, text: str) -> dict:
        """The whole teleprompter script as one tall picture, scrolled past a window in the notch."""
        face, line = font("seguisb.ttf", self.px(24)), self.px(36)
        lines = [x for part in text.split("\n") for x in (wrap(part, face, self.px(PROMPTER[0] - 60)) or [""])][:600]
        img = Image.new("RGB", (self.px(PROMPTER[0] - 40), line * len(lines)), BLACK)
        d = ImageDraw.Draw(img)
        for i, words in enumerate(lines):
            d.text((img.width / 2, i * line + line / 2), words, font=face, fill=WHITE, anchor="mm")
        return {"img": img, "at": -self.px(60), "speed": self.px(26)}

    def _status(self, img, right: float, y: float, now: tuple, lit: bool = False) -> int:
        """The battery ring with the connection inside it, ending at `right`; returns how wide it is."""
        ring = status_ring(*now, self.px(28), "#70737C" if lit else TRACK)
        if img is not None:
            img.paste(ring, (int(right - ring.width), int(y - ring.height / 2)))
        return ring.width

    def _eyes(self, now: float) -> tuple[str, float, float, float]:
        """(shape, height, sideways, up-down)"""
        t, since, mood = now - self.t0, now - self.mood_t, self.mood
        if now > self.blink_at:
            self.blink_at, self.blink_end = now + random.uniform(3.0, 6.0), now + 0.12
        blinking = now < self.blink_end
        if mood == "sleep":
            return "shut", 2, 0, 0
        if mood == "listen":
            return "open", 2 if blinking else 15, 0, 0
        if mood == "think":
            return "open", 12, round(3 * math.sin(t * 2.6), 1), 0
        if mood == "love" and since < 3:
            return "heart", 0, 0, 0
        if mood == "surprised" and since < 2:
            return "round", 0, 0, 0
        if mood == "sad" and since < 3:
            return "sad", 0, 0, 0
        if mood == "laugh" and since < 2.5:
            return "arc", 0, 0, round(-2 * abs(math.sin(t * 12)), 1)
        if mood in ("happy", "wave", "shy") and since < 1.6:
            return "arc", 0, 0, 0
        if self.talking:
            return "open", 2 if blinking else round(9 + 3 * abs(math.sin(t * 9))), 0, 0
        return "open", 2 if blinking else 12, 0, 0

    def _marks(self, img: Image.Image, at: tuple, now: float) -> int:
        """Sound bars that follow the real voice, flat in silence; three dots while working. Returns the frame number."""
        x, y = at
        d, P = ImageDraw.Draw(img), self.px
        frame = int((now - self.t0) * 20)
        if self.mood == "listen" or self.talking:
            for i in range(4):                                 # your voice while he listens, his own while he talks
                tall = P(3 + 15 * self.bars[i])
                left = x - P(11) + P(6) * i
                d.rounded_rectangle((left, y - tall / 2, left + P(3), y + tall / 2), P(1.5), fill=self.eye_colour)
        elif self.mood == "think":
            for i in range(3):
                bright = (frame // 5) % 3 == i
                cx, r = x - P(8) + P(8) * i, P(2.5)
                d.ellipse((cx - r, y - r, cx + r, y + r), fill=WHITE if bright else "#5E6067")
        else:
            return 0
        return frame

    # ----------------------------------------------------------- one frame
    def tick(self) -> None:
        now = time.time()
        dt, self.last = min(1 / 30, now - self.last), now
        self._read(now)
        self.board.tick(now)
        if self.sheet:
            if self.hover or self.b.state == "reply":
                self.sheet_until = max(self.sheet_until, now + 12)
            elif now > self.sheet_until:
                self.sheet = None
        if self.prompter and not self.hover and not self.bubble:
            self.prompter["at"] += self.prompter["speed"] * dt
            if self.prompter["at"] > self.prompter["img"].height:
                self.prompter = None

        if now > self.battery_at:
            before, self.battery_at, self.battery = self.battery, now + 5, self.battery_state()
            if before and self.battery and before[1] != self.battery[1]:
                self.level, self.level_until = ("Charging" if self.battery[1] else "On battery", self.battery[0]), now + 2.5
        if now > self.slow_at:
            self.slow_at, self.full_screen = now + 0.3, busy_screen()
            self.back_to = self.recent.look()
        if now > self.top_at:
            self.top_at = now + 2
            screens = screen.monitors()                        # a screen was unplugged: come back
            if screens and screen.index_at(screens, self.anchor[0], self.anchor[1] + 1) is None:
                self.stand_at(next((m for m in screens if m["primary"]), screens[0])["work"])
            self.layer.raise_top()

        self.side.tick(now, dt)
        self.left.tick(now, dt)
        self.app.tick(now, dt)
        near = self._make_way(now, dt)
        working = near or self.b.state in ("think", "agent")   # his own clicks must not land on the notch
        if working != self.through:
            self.through = working
            self.layer.let_clicks_through(working)

        resting = not self.bubble and not self.sheet and not self.prompter and not self.grab and self.mood not in ("listen", "think") and self.b.state in ("idle", "sleep")
        if not resting:
            self.panel = False
        elif self.hover and now - self.hover_t > 0.3 and (self.panel or not self.on_ring):
            self.panel = True
        elif not self.hover and now - self.hover_t > 0.3:
            self.panel = False

        self._move_pointer()
        name, said, words = self._view()
        if self.full_screen and name in ("rest", "level") and not self.board.shown:                # stay out of the way of full-screen apps
            self.layer.hide()
            self.painted = None
            return

        stamp = datetime.now().replace(second=0, microsecond=0)
        battery = (self.battery, self.b.desk.state.get("net") if hasattr(self.b, "desk") else None)
        key = (name, said, words, self.over, self.pressed, stamp, battery)
        if key != self.content_key:
            self.content_key, self.content = key, self._build(key)
        if (name, said, words) != self.words_key:
            self.words_key, self.fade_t = (name, said, words), now
        c = self.content

        self.wsp.to, self.hsp.to = c["w"], c["h"]
        if self.reduced:
            self.wsp.x, self.hsp.x = c["w"], c["h"]
        else:
            self.wsp.step(dt)
            self.hsp.step(dt)
        w, h = max(self.px(40), round(self.wsp.x)), max(self.px(20), round(self.hsp.x))
        dx = 0
        if self.effect == "shake" and now - self.effect_t < 0.45 and not self.reduced:
            dx = round(self.px(4) * math.sin((now - self.effect_t) * 55) * (1 - (now - self.effect_t) / 0.45))
        fade = round(min(1.0, (now - self.fade_t) / 0.14), 2)
        kind, tall, sideways, up = self._eyes(now)
        voice = "mark" in c and (self.mood == "listen" or self.talking)
        heard = (getattr(self.b, "bars", None) if self.mood == "listen" else getattr(getattr(self.b, "voice", None), "bars", None)) if voice else None
        heard = heard if isinstance(heard, tuple) else (0.0,) * 4
        # up at once, down a little slower, so it looks like a voice and not like flicker
        self.bars = [b + (h - b) * (1 - math.exp(-dt / (0.025 if h > b else 0.09))) for b, h in zip(self.bars, heard)]
        marks = int((now - self.t0) * 20) if "mark" in c and self.mood == "think" else 0
        level = tuple(round(b, 2) for b in self.bars) if voice else 0

        scroll = round(self.prompter["at"]) if self.prompter else 0
        hole = (round(self.hole_at[0], 1), round(self.hole_at[1], 1), round(self.hole.x, 1),
                *(round(x.x, 1) for x in self.stretch)) if self.hole.x > 1 else None
        signature = (hole, self.wear, self.glass, self.floating, scroll, key, w, h, dx, fade, kind, tall, sideways, up, marks, level, self.anchor)
        if signature == self.painted and self.layer.shown:
            return
        self.painted = signature

        inner = c["img"].copy()
        ex, ey, back = c["eyes"]
        draw_eyes(inner, ex, ey + self.px(up), self.s, kind, tall, sideways, self.eye_colour, back, self.wear)
        if "mark" in c:
            self._marks(inner, c["mark"], now)
        if fade < 1:
            inner = Image.blend(Image.new("RGB", inner.size, BLACK), inner, fade)
        if name == "prompter" and self.prompter:
            top, tall, at = self.px(36), h - self.px(46), round(self.prompter["at"])
            if tall > 0:
                part = self.prompter["img"].crop((0, at, self.prompter["img"].width, at + tall))
                inner.paste(part, ((inner.width - part.width) // 2, top))
        ear = 0 if self.floating else self.px(EAR)
        frame = Image.new("RGB", (w + 2 * ear, h), BLACK)
        left = ear + (w - inner.width) // 2
        frame.paste(inner, (left, 0))
        mask = _round_mask(w, h, min(c["r"], h // 2)) if self.floating else shape_mask(w, h, ear, c["r"])
        frame.putalpha(mask.point(lambda v: v * 82 // 100) if self.glass else mask)
        x, y = self.anchor[0] - frame.width // 2 + dx, self.anchor[1]
        if self.floating and not self.grab:                    # stay whole near the screen's edges
            area = self._work()
            x = max(area[0], min(area[2] - frame.width, x))
            y = max(area[1], min(area[3] - h, y))
        if hole:
            whole = frame.copy() if "ring" in c else None
            frame = make_way(frame, ear, w, h, min(c["r"], h / 2), self.floating, (hole[0] - x, hole[1] - y, *hole[2:]), self.s)
            if whole:                                          # the corner with the buttons stays, as a little pill of its own
                x0, y1 = max(0, left + c["ring"][0]), min(h, c["ring"][3])
                corner = whole.crop((x0, 0, whole.width, y1))
                corner.putalpha(ImageChops.multiply(corner.getchannel("A"), _pill_left(corner.width, y1, min(y1 // 2, self.px(14)))))
                frame.alpha_composite(corner, (x0, 0))
        self.hits = [((x0 + left, y0, x1 + left, y1), a) for (x0, y0, x1, y1), a in c["hits"]]
        self.layer.paint(frame, x, y)

    def _read(self, now: float) -> None:
        while not self.b.ui_q.empty():
            kw = self.b.ui_q.get()
            if "pointer" in kw:
                if kw["pointer"] is None:
                    self.pointer_to = None
                    self.pointer.hide()
                else:
                    if self.pointer_to is None:                # it sets off from the notch
                        self.pointer_at = tuple(map(float, self.center()))
                    self.pointer_to = kw["pointer"]
            if "sheet" in kw:
                self.sheet, self.sheet_id = kw["sheet"], self.sheet_id + 1
                self.sheet_until = now + ((kw["sheet"] or {}).get("stay", 20))
            if kw.get("hud"):
                self.left.show(*kw["hud"])
            if kw.get("level") and not (self.left.on and kw["level"][0] in ("Volume", "Muted", "Brightness")):       # those are on the left
                self.level, self.level_until = kw["level"], now + (1.6 if kw["level"][1] is not None else 3.0)
            if "prompter" in kw:
                self.prompter = self._script(kw["prompter"]) if kw["prompter"] else None
            if "prompter_speed" in kw and self.prompter:
                self.prompter["speed"] *= kw["prompter_speed"]
            if "circle" in kw:
                self.board.circle(kw["circle"])
            if "board" in kw:
                self.board.open(kw["board"])
            if "dock" in kw:
                self.stand_at(self._work())
            if "look" in kw:
                look = kw["look"]
                self.eye_colour = EYES.get(look.get("eyes") or "", self.eye_colour)
                self.wear, self.glass = look.get("wear"), bool(look.get("glass"))
                self.dodge = look.get("dodge", self.dodge)
                for layer in (self.layer, self.pointer):
                    layer.hide_from_recordings(bool(look.get("hidden")))
            if "goto" in kw:
                self.stand_at(kw["goto"])
            if "mood" in kw:
                self.mood, self.mood_t = kw["mood"], now
            if "talking" in kw:
                self.talking = kw["talking"]
            if "bubble" in kw:
                self.bubble = kw["bubble"] or None
            if kw.get("effect"):
                self.effect, self.effect_t = kw["effect"], now
                if self.effect == "hop" and not self.reduced:  # a small dip as he starts speaking
                    self.hsp.v += self.px(130)

    def _make_way(self, now: float, dt: float) -> bool:
        """Opens the notch around the mouse. True while the mouse is close, so clicks reach what is underneath."""
        at = wt.POINT()
        GetCursorPos(ctypes.byref(at))
        name = self._view()[0]
        half = self.wsp.x / 2
        dx, dy = max(abs(at.x - self.anchor[0]) - half, 0), max(self.anchor[1] - at.y, at.y - self.anchor[1] - self.hsp.x, 0)
        ring = self.content["ring"] if self.content and "ring" in self.content else (0, 0, 0, 0)      # the Wi-Fi button stays
        x, y = at.x - self.anchor[0] + self.content["w"] / 2 if self.content else 0, at.y - self.anchor[1]
        self.on_ring = ring[0] <= x < ring[2] and ring[1] <= y < ring[3]
        near = (self.dodge and not self.on_ring and name in ("rest", "line", "level", "card") and not self.grab and not self.panel
                and math.hypot(dx, dy) < self.reach and not GetAsyncKeyState(0xA2) & 0x8000)          # Left Ctrl: stay whole
        middle = (at.x + 0.2 * self.arrow_h, at.y + 0.3 * self.arrow_h)     # of the arrow, with its tip still inside the circle
        if near:
            if self.hole.x < 1:                                # it opens where the mouse is, not where it was
                self.hole_at = middle
            self.hover = False
            self.over = self.pressed = None
        if near or self.hole.x > 0:
            give = 1 - math.exp(-dt / 0.03) if not self.reduced else 1
            self.hole_at = tuple(a + (b - a) * give for a, b in zip(self.hole_at, middle))
        self.hole.to = self.reach if near else 0
        # a narrow piece left over at one side goes too
        for spring, left_over in zip(self.stretch, (self.hole_at[0] - self.reach - (self.anchor[0] - half),
                                                    self.anchor[0] + half - self.hole_at[0] - self.reach)):
            small = self.px(18 if spring.to else 12)           # two limits, so it can't flicker between them
            spring.to = max(0, left_over) + self.px(EAR + 10) if near and left_over < small and self.reach > self.hsp.x / 2 else 0
        for spring in (self.hole, *self.stretch):
            if self.reduced:
                spring.x = spring.to
            else:
                spring.step(dt)
        self.hole.x = max(0.0, self.hole.x)
        return near

    def _move_pointer(self) -> None:
        if self.pointer_to is None:
            return
        (x, y), (tx, ty) = self.pointer_at, self.pointer_to
        self.pointer_at = (x + (tx - x) * 0.16, y + (ty - y) * 0.16)
        self.pointer.paint(self.pointer_picture, round(self.pointer_at[0]), round(self.pointer_at[1]))
        self.pointer.raise_top()
