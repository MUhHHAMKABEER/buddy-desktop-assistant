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
import re
import time
from datetime import datetime
from functools import lru_cache

from PIL import Image, ImageColor, ImageChops, ImageDraw, ImageFont

import numpy as np

import ambient
import cards
import goo
import home
import loaders
import osd
import paired
import board
import screen
import urdu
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
BLACK, CARD, CHIP, HOVER, PRESSED = "#000000", "#010101", "#1A1A1A", "#262626", "#121212"      # CARD: black too, but a tile (see rounded)
TILE_RIM = "#3A3A3A"                        # the thin line around a tile
WHITE, SECOND, BLUE, BLUE_HOVER, RIM = "#FFFFFF", "#B2B2B2", "#2563EB", "#1D4ED8", "#303030"
EDGE = 2                                                # the lit line round the notch while a video plays
GREEN = "#166950"                       # from the user's desktop picture
GOOD, LOW, CRITICAL = GREEN, "#F2B84B", "#F26B5E"
EYES = {"white": "#FFFFFF", "blue": "#6EB6FF", "green": GREEN, "yellow": "#FFE169", "orange": "#FFA764",
        "pink": "#FF8FB8", "purple": "#C29BFF"}
MIC, MOON = "\ue720", "\ue708"          # Segoe Fluent Icons
CABLE, OFFLINE, TRACK = "\ue839", "\uf384", "#3A3A3A"     # TRACK: the unlit part of the ring and dots
NOTE, SONG_SHOWN = "\ue8d6", 4.0                           # a song or video: its name for this long, then only how far it is
PREV, PLAY, PAUSE, NEXT, TICK = "\ue892", "\ue768", "\ue769", "\ue893", "\ue73e"

# logical sizes (multiplied by the display scale)
EAR, SMALL_R, OPEN_R = 12, 18, 26
REST = (232, 36)
LINE = (460, 36)
LEFT, RIGHT, STRIP = 76, 46, 30                          # room for the time, for the status ring, and above a card for both
OPEN_W = 460
STAND = 64                                               # how wide he is standing on the left or right edge
PROMPTER = (620, 190)
ROWS = 8                                                 # rows shown at once in a list
TILE, TILES = (176, 99), 6                               # a picture in a list, and how many at once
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
    rim = rim or (TILE_RIM if fill == CARD else None)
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
    return [urdu.visual(line) for line in lines]           # Urdu letters joined, right to left


def make_way(frame: Image.Image, ear: int, w: int, h: int, r: float, place: tuple, hole: tuple, s: float) -> Image.Image:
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
    x, y = np.arange(x0, x1, dtype=np.float32)[None, :] + 0.5, np.arange(frame.height, dtype=np.float32)[:, None] + 0.5
    left_pad, top_pad = goo.pads(place, ear)[:2]
    body = goo.distance(x, y, (left_pad, top_pad, left_pad + w, top_pad + h), r, ear, place)
    along = x - np.clip(x, cx - to_left, cx + to_right)
    away = np.hypot(along, y - cy) - size                    # how far outside the opening
    edge = np.maximum(body, -away) + np.maximum(k - np.abs(body + away), 0) ** 2 / (4 * k)
    left = np.clip(0.5 - edge, 0, 1)
    near = np.clip(away / max(fade, 1), 0, 1)
    near = near * near * (3 - 2 * near)                      # words fade to black before the edge reaches them
    part = frame.crop((x0, 0, x1, frame.height))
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
    img = img.resize((img.width // k, size), Image.Resampling.LANCZOS)
    return img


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
        else:                                               # open: soft squares
            tall = h - 2 if h > 4 else h
            d.rounded_rectangle((x - 5 * u, mid - tall / 2 * u, x + 5 * u, mid + tall / 2 * u), min(3, tall / 2) * u, fill=colour)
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
        self.camera = cfg.get("camera", "")
        self.s = self.base = user32.GetDpiForSystem() / 96      # base: of the mouse pointer and of other programs; s: his own, see _measure
        self.fits = bool(cfg.get("fit_screen", True))
        self.eye_colour = EYES.get(str(cfg.get("eyes", "white")).lower(), WHITE)
        animations = wt.BOOL(True)
        user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(animations), 0)
        self.reduced = not animations.value

        with screen.glass():                                   # from one screen to the other he is drawn in real pixels: both at once, whatever their scales
            self.flight = Layer("BuddyFlight", through=True)
        self.behind, self.there, self.big, self.air_k = None, None, 1.0, 1.0       # see _take_off
        self.glow = Layer("BuddyGlow", through=True)          # the light of the video's colours, under the notch
        self.layer = Layer("BuddyNotch", self._message)
        self.twins: list[Layer] = []                          # the same notch on your other screens, if you want that
        self.both, self.places = bool(buddy.mem.get("both_screens")) if hasattr(buddy, "mem") else False, []
        self.ambient = ambient.Ambient(lambda: self.b.desk.playing() if hasattr(self.b, "desk") else [],
                                       lambda: cfg.get("video_colours", True) and self.b.mem.get("video_colours", True), log, self.reduced)
        self.pointer = Layer("BuddyPointer", through=True)
        self.pointer_picture = pointer_picture(self.base)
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
        self.waits = None                                     # the loader of what he is waiting for, instead of the usual one
        self.song_name, self.song_until = None, 0.0
        self.level, self.level_until = None, 0.0
        self.peek, self.peek_id, self.peek_until = None, 0, 0.0  # something new for a moment: a song, a screenshot, a file, a meeting
        self.empty_home, self.mirror = home.Home(self.b), None
        self.tab, self.tab_sheet, self.tab_id = "home", None, 0        # the control panel: which tab, what it shows
        self.opened, self.entered = 0.0, False                 # when a click opened it, and whether the mouse has been on it since
        self.sought = (0.0, 0.0)
        self.pulled = ("", 0.0)                                # what was last pulled off him, and until when that matters
        self.seeking = None                                    # the place on the song's line under the mouse, 0 to 1, while you hold it
        self.link, self.link_until = None, 0.0                 # what just connected by Bluetooth: (kind, battery)
        self.prompter = None                                  # {"img", "at", "speed"} while a script is scrolling
        self.wear, self.glass = None, False
        self.grab = None                                      # where the drag began
        self.goo, self.lift, self.task_at = goo.Goo(self.s), Spring(0), 0.0
        self.box, self.away_since, self.stay_away = (0, 0, 1, 1), None, 60 * float(cfg.get("home_after", 60))
        self.board = board.Boards(self)
        # making way for the mouse: where the opening is, how big, and how far it stretches to each side
        self.arrow_h = pointer_height(self.base)
        self.dodge, self.reach = bool(cfg.get("dodge", True)), float(cfg.get("dodge_size", 1.5)) * self.arrow_h
        import bubble
        import hud
        import phonecard
        import side
        import signals
        import usage
        self.usage = usage.Usage(log)
        self.side = side.SideNotch(self, self.usage, bool(cfg.get("side_notch", True)))
        self.popup, self.popup_look = None, 0.0                # Windows' own volume pop-up, kept away (osd.py)
        self.left = hud.LeftNotch(self, bool(cfg.get("left_notch", True)))
        self.signals = signals.Signals(lambda kind, value: self.set(hud=(kind, value)), log)
        self.app = bubble.AppBubble(self, bool(cfg.get("recent_app", True)))
        self.knob = bubble.PanelBubble(self, bool(cfg.get("open_notch", True)) and bool(cfg.get("recent_app", True)))
        self.phone = phonecard.PhoneCard(self)
        self.recent, self.back_to = windows.Recent(), None    # the window you were in before this one
        self.hole, self.stretch, self.hole_at = Spring(0), (Spring(0), Spring(0)), (0.0, 0.0)
        DragAcceptFiles(self.layer.hwnd, True)

    def px(self, v: float) -> int:
        return round(v * self.s)

    def _size_on(self, full: tuple) -> float:
        return screen.fit(full, self.base) if self.fits else self.base

    def _measure(self, at_once: bool = True) -> float:
        """Takes the size that suits the screen he is on. at_once: he has it now; otherwise he grows into it. Returns how much larger he got."""
        s = self._size_on(self._full_of(self._work()))
        k, self.s = s / self.s, s
        if abs(k - 1) < 0.001:
            return 1.0
        self.content_key = self.painted = self.mirror = None
        if hasattr(self, "goo"):
            self.goo.s = s
        if at_once and hasattr(self, "hsp"):
            for spring in (self.wsp, self.hsp):
                spring.x, spring.to, spring.v = spring.x * k, spring.to * k, spring.v * k
        if getattr(self, "prompter", None):                    # the script again, in letters of the new size, at the same place
            old = self.prompter
            self.prompter = {**self._script(old["text"]), "speed": old["speed"] * k}
            self.prompter["at"] = old["at"] * self.prompter["img"].height / max(1, old["img"].height)
        return k

    # ----------------------------------------------------------- the outside world
    def set(self, **kw) -> None:                              # thread-safe: called from any thread
        if kw.get("sheet"):
            self.b.phone_rows(kw["sheet"])
        self.b.ui_q.put(kw)

    def center(self) -> tuple[int, int]:
        return round((self.box[0] + self.box[2]) / 2), round((self.box[1] + self.box[3]) / 2)

    def stand_at(self, work: tuple) -> None:
        """Top centre of the given screen area."""
        self.anchor, self.place, self.away_since = ((work[0] + work[2]) // 2, work[1]), goo.HOME, None
        if hasattr(self, "goo"):
            self.goo.rest()
        self._measure()
        self.painted = None

    def leap_to(self, work: tuple) -> None:
        """To another screen: he pulls back from it, pushes himself across, and his strands take hold of the edge there."""
        mine, mid = self._work(), ((work[0] + work[2]) // 2, work[1])
        if tuple(work) == tuple(mine) or self.reduced or not self.layer.shown or self.grab:
            self.stand_at(work)
            return
        g = self.goo
        if g.mode == "crouch":                                 # he had not left yet
            g.then = goo.HOME, mid
            return
        if g.mode in ("leap", "fly"):                          # in the air already: on from there
            self._take_off(goo.HOME, mid)
            return
        g.crouch(self.place, self.box, self._area(), mid, (goo.HOME, mid))

    def _take_off(self, place: tuple, mid: tuple) -> None:
        """Across. Windows shows him larger or smaller on a screen with another scale and leaves a gap between the two, so the whole
        flight is worked out on the new screen's measure, and his size goes over from the old one to the new one on the way."""
        g, old = self.goo, self._work()
        (ox, oy), k = screen.real(old)
        full, now = self._full_of(old), self.air_k if g.mode == "leap" else k
        flying = g.mode == "leap"
        x, y = ox + (g.x - full[0]) * k, oy + (g.y - full[1]) * k
        area, held = self._area(), self.place
        g.leap()
        if not flying:
            self.flight.raise_top()
            self.behind = g.strands, held, area, full, self.s
        g.strands = []
        self._settle(place, mid)
        now /= self._measure()                                 # as large as he was, in the new screen's drawing
        new = self._work()
        (nx, ny), nk = screen.real(new)
        full = self._full_of(new)
        g.x, g.y = full[0] + (x - nx) / nk, full[1] + (y - ny) / nk
        g.start, self.there, self.big = (g.x, g.y), ((nx, ny), nk, full), now / nk

    def _paint_air(self, frame: Image.Image, x: int, y: int, now: float, dt: float) -> None:
        """Him between two screens, and what still hangs on the edge he came from."""
        g, ((nx, ny), nk, full) = self.goo, self.there
        t = min(1.0, g.sunk / 0.8)
        self.air_k = k = nk * (self.big + (1 - self.big) * t * t * (3 - 2 * t))
        if abs(k - 1) > 0.004:
            frame = frame.resize((max(1, round(frame.width * k)), max(1, round(frame.height * k))), Image.BILINEAR)
        at = round(nx + (g.x - full[0]) * nk + (x - g.x) * k), round(ny + (g.y - full[1]) * nk + (y - g.y) * k)
        with screen.glass():
            self.flight.paint(frame, *at)
        strands, place, area, whole, s0 = self.behind
        for s in strands:
            s.left = max(0.0, s.left - dt / 0.2)
        left = goo.drops(strands, place, area, whole, now, s0)
        self.layer.paint(*(left or (Image.new("RGBA", (2, 2)), area[0], area[1])))

    def _full_of(self, work: tuple) -> tuple:
        screens = self.seen_screens()
        return screens[screen.index_at(screens, (work[0] + work[2]) // 2, (work[1] + work[3]) // 2) or 0]["full"]

    # ----------------------------------------------------------- where he is: an edge, a corner or in the open
    @property
    def floating(self) -> bool:
        return self.place == goo.AIR

    @property
    def away(self) -> bool:
        """Not at the top middle, where he lives."""
        work = self._work()
        return self.place != goo.HOME or bool(self.grab and self.grab[3]) or abs(self.anchor[0] - (work[0] + work[2]) // 2) > 2

    @property
    def upright(self) -> bool:
        """On the left or right edge he is a standing strip."""
        return bool(self.place[0]) and not self.place[1]

    def _area(self) -> tuple:
        """What he can sit on: the screen, and the taskbar while it is out."""
        x0, y0, x1, y1 = self._work()
        return x0, y0, x1, y1 - round(self.lift.x)

    def _at(self, w: float, h: float) -> tuple[int, int]:
        """The top left corner of a body this big, at the place he is."""
        (x0, y0, x1, y1), (sx, sy), ear = self._area(), self.place, self.px(EAR)
        room = ear if sy else 0
        x = x0 if sx < 0 else x1 - w if sx > 0 else max(x0 + room, min(x1 - w - room, self.anchor[0] - w // 2))
        y = y0 if sy < 0 else y1 - h if sy > 0 else max(y0 + ear, min(y1 - h - ear, self.anchor[1] - h // 2)) if sx else max(y0, min(y1 - h, self.anchor[1]))
        return round(x), round(y)

    def _inset(self, w: int, h: int, size: tuple) -> tuple[int, int]:
        """Where a view lies on a body that is still growing: it stays with the edge."""
        (sx, sy), (cw, ch) = self.place, size
        return 0 if sx < 0 else w - cw if sx > 0 else (w - cw) // 2, h - ch if sy > 0 else (h - ch) // 2 if sx and not sy else 0

    def beside(self, size: float, gap: float, left: bool = False) -> tuple[float, float, int, int]:
        """The middle of a small round thing next to him, and which way it comes out from under him. `left`: the one on his other side."""
        x0, y0, x1, y1 = self.box
        area, free = self._area(), gap + (0 if self.floating else self.px(EAR)) + size / 2
        if self.upright:
            down = y1 + free + size / 2 < area[3]
            if left and (y0 - free - size / 2 > area[1] if down else y1 + free + size / 2 < area[3]):
                down = not down
            elif left:                                         # no room there: further out on the same side
                free += size + gap
            return (x0 + x1) / 2, y1 + free if down else y0 - free, 0, 1 if down else -1
        line = y1 - self.px(REST[1]) / 2 if self.place[1] > 0 else y0 + self.px(REST[1]) / 2
        right = self.place[0] <= 0 and x1 + free + size / 2 < area[2]
        if left and (x0 - free - size / 2 > area[0] and self.place[0] >= 0 if right else self.place[0] <= 0 and x1 + free + size / 2 < area[2]):
            right = not right
        elif left:
            free += size + gap
        return x1 + free if right else x0 - free, line, 1 if right else -1, 0

    def clear(self, right: bool, h: int) -> int:
        """The middle of a tab this high on the left or right edge, out of his way."""
        x0, y0, x1, y1 = self._work()
        mid, space = (y0 + y1) // 2, self.px(EAR + 14)
        top, low = self.box[1] - space, self.box[3] + space
        if self.place[0] != (1 if right else -1) or low <= mid - h / 2 or top >= mid + h / 2:
            return mid
        return round(low + h / 2 if low + h < y1 else top - h / 2)

    def _taskbar(self) -> int:
        """How far a hidden taskbar has come out over the area he sits on."""
        x0, y0, x1, y1 = self._work()
        for name in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            window, box = user32.FindWindowW(name, None), wt.RECT()
            if window and user32.IsWindowVisible(window) and user32.GetWindowRect(window, ctypes.byref(box)):
                if box.left < x1 and box.right > x0 and box.right - box.left > box.bottom - box.top and y1 - self.px(90) < box.top < y1 - self.px(6):
                    return y1 - box.top
        return 0

    def travel(self, place: tuple, work: tuple | None = None) -> None:
        """He goes to another edge by himself: into this one and out of that one."""
        work = work or self._work()
        mid = (work[0] + work[2]) // 2, {-1: work[1], 1: work[3] - 2, 0: (work[1] + work[3]) // 2}[place[1]]
        mid = {-1: work[0] + 1, 1: work[2] - 2, 0: mid[0]}[place[0]], mid[1]
        if self.place == place and abs(self.anchor[0] - mid[0]) < 3 and not self.grab:
            return
        if self.reduced or not self.layer.shown:
            self.goo.rest()
            self._settle(place, mid)
            self._measure()
        elif self.floating:
            self.goo.x, self.goo.y = (self.box[0] + self.box[2]) / 2, (self.box[1] + self.box[3]) / 2
            self._settle(place, mid)
            self._measure(at_once=False)
            self.goo.still = 0.0
            self.goo.let_go()
        else:
            self.goo.mode, self.goo.sunk, self.goo.then = "sink", 0.0, (place, mid)

    def _settle(self, place: tuple, anchor: tuple) -> None:
        self.place, self.anchor, self.painted = place, anchor, None
        self.away_since = time.time() if self.away else None

    def run(self) -> None:
        SetTimer(self.layer.hwnd, 1, 15, None)
        if self.side.on:
            threading.Thread(target=self.usage.run, daemon=True).start()
        self.ambient.start()
        if self.left.on:
            threading.Thread(target=self.signals.run, daemon=True).start()
            self.popup = osd.Watch(self.base, self.log) if not os.environ.get("BUDDY_TEST") else None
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
            if msg == 0x0200 and self.seeking is not None and wp & 1:
                self.seeking = self._on_line(lp)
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
                self.grab = [at.x, at.y, self.box, False]
                self.seeking = self._on_line(lp) if self.pressed == "seek" else None
                SetCapture(self.layer.hwnd)
                return 0
            if msg == 0x0202:                                  # left button up
                ReleaseCapture()
                action, self.pressed = self._hit(lp), None
                grab, self.grab = self.grab, None
                if self.seeking is not None:                   # let go of the song's line: play from there
                    part, self.seeking = self._on_line(lp), None
                    self.sheet_until = time.time() + 20
                    self.sought = time.time() + 1.5, part      # shown there at once, the player follows
                    self.b.jobs.put(("call", None, lambda: self.b.media(part)))
                elif grab and grab[3]:
                    self._drop()
                elif grab:                                     # the button also comes up at the end of pulling a file off him: no click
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
        if not moving and isinstance(self.pressed, tuple) and self.pressed[0] == "file":
            self._hand_over(self.pressed[1])
            return True
        if not moving:
            self.goo.x, self.goo.y = (start[0] + start[2]) / 2, (start[1] + start[3]) / 2
            if not self.reduced:
                self.goo.take(self.place, start, self._area())
            self.place, self.painted = goo.AIR, None
        self.grab[3] = True
        self.hover = self.panel = False
        self.over = self.pressed = None
        self._follow_hand(0.0)
        return True

    def _hand_over(self, path: str) -> None:
        """A screenshot or a file pulled off him: it goes where you let go, and he stays where he is."""
        ReleaseCapture()
        self.grab = self.pressed = None
        self.peek_until = time.time() + 30                     # stays until you have let go
        self.pulled = (os.path.normcase(os.path.normpath(path)), time.time() + 3600)
        took = home.drag_out(self.layer.hwnd, path)            # meanwhile Windows keeps his clock going
        self.pulled = (self.pulled[0], time.time() + 5)        # dropped back on him: "already here" (extras.dropped)
        self.hover, self.hover_t, self.over = False, time.time(), None
        self.peek_until = time.time() + 0.6
        self.log(f"A file was dragged out of the notch: {'taken' if took else 'not dropped'}")

    def _follow_hand(self, dt: float) -> None:
        """Under the mouse, wherever he was taken, and never beyond the screen the mouse is on."""
        at = wt.POINT()
        GetCursorPos(ctypes.byref(at))
        x, y, start, _ = self.grab
        w, h = self.wsp.x, self.hsp.x
        off = max(-w / 2 + self.px(8), min(w / 2 - self.px(8), (start[0] + start[2]) / 2 - x)), max(-h / 2 + self.px(4), min(h / 2 - self.px(4), (start[1] + start[3]) / 2 - y))
        screens = screen.monitors()
        i = screen.index_at(screens, at.x, at.y)
        x0, y0, x1, y1 = screens[i]["work"] if i is not None else self._work()
        cx, cy = max(x0 + w / 2, min(x1 - w / 2, at.x + off[0])), max(y0 + h / 2, min(y1 - h / 2, at.y + off[1]))
        self.goo.moved(cx, cy, dt)
        self.anchor = round(cx), round(cy - h / 2)

    def _work(self) -> tuple:
        screens = screen.monitors()
        i = screen.index_at(screens, self.anchor[0], self.anchor[1] + 1)
        return screens[i or 0]["work"]

    def _drop(self) -> None:
        """Near an edge or a corner he takes hold of it; in the open he stays in the air."""
        area, (x0, y0, x1, y1) = self._area(), self._hand_box()
        place, mid = goo.near((x0, y0, x1, y1), area, self.px(goo.HOLD)), (area[0] + area[2]) // 2
        cx, cy = round((x0 + x1) / 2), round((y0 + y1) / 2)
        if place == goo.HOME and abs(cx - mid) < self.px(goo.MIDDLE):
            cx = mid
        self._settle(place, (cx, round(y0)) if place == goo.AIR else (cx, area[1]) if place[1] < 0 else (max(area[0], min(area[2] - 1, cx)), cy))
        self._measure(at_once=False)
        if self.reduced:
            self.goo.rest()
        else:
            self.goo.let_go()

    def _on_line(self, lp: int) -> float:
        """Where on the song's line that is, 0 to 1."""
        x = ctypes.c_short(lp & 0xFFFF).value
        for (x0, _, x1, _), action in self.hits:
            if action == "seek":
                pad = self.px(home.SEEK_PAD)
                return max(0.0, min(1.0, (x - x0 - pad) / max(1, x1 - x0 - 2 * pad)))
        return self.seeking or 0.0

    def open_panel(self, tab: str = "home") -> None:
        """The control panel, from the circle on the left: a click opens it, another one closes it."""
        now = time.time()
        if self.panel or (self.sheet and self.sheet.get("home")):
            self.panel = self.hover = False
            self.b.ui.set(sheet=None)
        elif self.b.state not in ("idle", "sleep") or self.bubble:
            self.b.ui.set(sheet={"title": "Home", "home": True, "rows": [], "buttons": []})
        else:
            self.sheet, self.panel, self.hover, self.hover_t = None, True, True, now
            self.opened, self.entered = now, False
            self._turn_to(tab)

    def _turn_to(self, tab: str) -> None:
        self.tab, self.tab_sheet, self.tab_id = tab, None, self.tab_id + 1
        if tab != "home":
            self.b.jobs.put(("call", None, lambda: self.b.ui.set(tab=(tab, self.b.tab_sheet(tab)))))

    def _left_him(self, now: float) -> None:
        """Closes the panel when the mouse is gone; Windows doesn't always tell."""
        if not self.panel or self.grab:
            return
        at, pad = wt.POINT(), self.px(8)
        GetCursorPos(ctypes.byref(at))
        x0, y0, x1, y1 = self.box
        if x0 - pad <= at.x < x1 + pad and y0 - pad <= at.y < y1 + pad:
            self.entered = self.hover = True                   # on him, whatever Windows said last
        elif self.hover and (self.entered or now - self.opened > 3):
            self.hover, self.hover_t = False, now

    def _hand_box(self) -> tuple:
        w, h = self.wsp.x / 2, self.hsp.x / 2
        return self.goo.x - w, self.goo.y - h, self.goo.x + w, self.goo.y + h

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
        if time.time() - self.opened < 0.4:                    # the second half of a double click on the circle that opened it
            return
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
        elif isinstance(action, tuple) and action[0] in ("file", "copy", "link", "list"):
            self.sheet_until = self.peek_until = time.time() + 20 if self.sheet else time.time() + 0.3
            do, what = action
            self.b.jobs.put(("call", None, lambda: home.open_file(what) if do == "file" else os.startfile(what) if do == "link" else self._home().list_day(what) if do == "list"
                             else (home.copy_file(what), self.b.ui.set(level=("Copied. Paste it anywhere", None)))))
        elif isinstance(action, tuple) and action[0] in ("hide", "unshelve"):      # the cross on a screenshot or a file
            self._home().take_off(action[1], action[0] == "hide")
        elif isinstance(action, tuple) and action[0] == "day":
            self._home().choose(action[1])
        elif isinstance(action, tuple) and action[1] in ("next song", "previous song", "pause", "back 10 seconds", "forward 10 seconds") and hasattr(self.b, "media"):
            self.b.jobs.put(("call", None, lambda: self.b.media(action[1])))
        elif action == "mirror":
            self.panel = self.hover = False
            self.b.ui.set(sheet={"title": "Mirror", "mirror": True, "rows": [], "buttons": [], "stay": 60})
        elif isinstance(action, tuple) and action[0] == "tab":
            if self.sheet:                                     # asked for by voice: from here on it is the panel
                self.sheet, self.panel, self.hover, self.hover_t, self.entered = None, True, True, time.time(), True
            self._turn_to(action[1])
        elif action == "more" and self.panel and self.tab_sheet:
            self.tab_sheet["page"] = self.tab_sheet.get("page", 0) + 1
            self.tab_id += 1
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
        elif self.panel or self.sheet:                         # beside a button: nothing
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

    def _clock_words(self) -> tuple:
        """The minute, and the timer that runs."""
        t = self.b.timer_now()
        return int(time.time() // 60), t and (max(0, round(t["left"])), t["paused"])

    def _net_words(self) -> tuple:
        now = self.b.net_speed() if hasattr(self.b, "net_speed") else None
        return (now["n"], now["testing"]) if now else (0, "")

    def _view(self) -> tuple:
        """(name, what was said, the words)"""
        now, busy = time.time(), self.mood in ("listen", "think")
        if self.prompter and not busy and not self.bubble:
            return "prompter", None, ""
        answering = self.mood == "listen" and getattr(self.b, "following", False)      # the list stays while he waits for more
        if self.sheet and (not busy or answering) and not self._asking():
            t = self.b.timer_now() if self.sheet.get("timer") else None
            if t or not self.sheet.get("timer"):
                if self.sheet.get("clips"):
                    return "sheet", None, (self.sheet_id, *self.b.clip_key())
                if self.sheet.get("clocks"):
                    return "sheet", None, (self.sheet_id, *self._clock_words())
                if self.sheet.get("net"):                      # its numbers change every second
                    return "sheet", None, (self.sheet_id, *self._net_words())
                if self.sheet.get("home"):
                    return "sheet", None, (self.sheet_id, *self._home_words())
                return "sheet", None, (self.sheet_id, max(0, round(t["left"])), t["paused"], t["total"]) if t else self.sheet_id
            self.sheet = None                                  # stopped or over
        if self.link and now < self.link_until and not self.bubble and not busy:
            return "link", None, self.link
        if self.peek and now < self.peek_until and not self.bubble and not busy and not self.panel:
            return "peek", None, self.peek_id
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
            timer = self.b.timer_now() if self.tab == "timer" and hasattr(self.b, "timer_now") else None
            return "panel", None, ("home", *self._home_words()) if self.tab == "home" else (self.tab, self.tab_id, *(self._net_words() if self.tab == "net" else self.b.clip_key() if self.tab == "copied" else ()), timer and (round(timer["left"]), timer["paused"], timer["total"]))
        lyric = self.b.desk.lyric() if hasattr(self.b, "desk") else None
        if lyric:
            return "line", None, lyric
        live = self.b.live() if hasattr(self.b, "live") else None
        if live and live[0] == NOTE:                           # small: the name only when it is new, then he looks as always
            if live[1] != self.song_name:                      # (the peek says it, when there is one)
                self.song_name, self.song_until = live[1], now + (0 if getattr(self.b, "home", None) else SONG_SHOWN)
            live = ("song", live[1] if now < self.song_until else None, False)
        return "rest", None, live

    @staticmethod
    def _kind(name: str, words):
        """What is shown, without the number that is counting: new words fade in, a new second just appears."""
        if name == "rest" and words and words[0] != "song":
            return words[0].split(":")[0] if words[0].startswith("ring:") else words[0]
        if name == "sheet" and isinstance(words, tuple):       # a timer: only its number changes
            return words[0]
        if name == "panel":
            return words[0]
        return words[0] if name == "level" and words[1] is not None else words

    def _played(self) -> float | None:
        """How much of the song or video is over, 0 to 1. None for a live stream or when it isn't known."""
        desk = getattr(self.b, "desk", None)
        s = desk.state if desk else {}
        length = float(s.get("length") or 0)
        if not s.get("playing") or not 5 < length < 86400:
            return None
        return max(0.0, min(1.0, (float(s.get("position") or 0) + time.time() - getattr(desk, "read_at", time.time())) / length))

    def _home(self):
        return getattr(self.b, "home", None) or self.empty_home

    def _can(self) -> tuple:
        """(jump, previous, next): what the player allows."""
        s = getattr(getattr(self.b, "desk", None), "state", None) or {}
        return bool(s.get("canseek")), s.get("canprevious", True), s.get("cannext", True)

    def _home_words(self) -> tuple:
        """What plays (name, who, playing, lyrics shown), the second it is at and how long it is, and whether anything else changed."""
        desk = getattr(self.b, "desk", None)
        song = desk.song() if desk else None
        s, part = desk.state if song else {}, self._played() if song and song[2] else None
        length = float(s.get("length") or 0) if song else 0.0
        at = part * length if part is not None else min(length, float(s.get("position") or 0)) if song and 5 < length < 86400 else None
        if song and length and (self.seeking is not None or time.time() < self.sought[0]):
            at = length * (self.seeking if self.seeking is not None else self.sought[1])
        return song and (*song, desk.lyrics_on), None if at is None else int(at), round(length), (self._home().seen, self._can())

    def _fits(self, words: str) -> bool:
        return "\n" not in words and font("seguisb.ttf", self.px(13)).getlength(words) <= self.px(LINE[0] - LEFT - RIGHT - 84)

    def _build(self, key: tuple) -> dict:
        """A view with the time and the status ring in its top corners, never higher than the screen."""
        c = self._whole(key)
        area = self._work()
        most = area[3] - area[1] - self.px(12)
        if c["h"] <= most or key[0] == "rest":
            return c
        f = most / c["h"]
        c["w"], c["h"] = round(c["w"] * f), most
        c["img"] = c["img"].resize((c["w"], c["h"]), Image.LANCZOS)
        c["eyes"] = (c["eyes"][0] * f, c["eyes"][1] * f, c["eyes"][2])
        c["hits"] = [(tuple(v * f for v in box), action) for box, action in c["hits"]]
        for name in ("ring", "mark"):
            if name in c:
                c[name] = tuple(v * f for v in c[name])
        if "loader" in c:
            c["loader"] = (c["loader"][0], *(v * f for v in c["loader"][1:3]), max(4, round(c["loader"][3] * f)))
        if "ring" in c:
            c["ring"] = tuple(round(v) for v in c["ring"])
        return c

    def _whole(self, key: tuple) -> dict:
        name, stamp, battery = key[0], key[5], key[6]
        c = self._body(key)
        if name in ("link", "peek"):                           # for a moment nothing else: no time, no ring
            return c
        if name == "rest":
            return c if key[7] else self._with_ring(c, key, c["h"] / 2)
        if name in ("card", "ask", "sheet"):                   # a strip above the card
            up, img = self.px(STRIP), c["img"]
            c["img"] = Image.new("RGB", (c["w"], c["h"] + up), BLACK)
            c["img"].paste(img, (0, up))
            c["h"] += up
            c["eyes"] = (c["eyes"][0], c["eyes"][1] + up, c["eyes"][2])
            c["hits"] = [((x0, y0 + up, x1, y1 + up), action) for (x0, y0, x1, y1), action in c["hits"]]
            if name == "sheet":
                c["mark"] = (c.get("mark_at", c["w"] / 2), self.px(18))
        y = self.px(23 if name == "panel" else 18)
        ImageDraw.Draw(c["img"]).text((self.px(14), y), stamp.strftime("%I:%M %p").lstrip("0"),
                                      font=font("seguisb.ttf", self.px(12)), fill=WHITE, anchor="lm")
        c = self._with_ring(c, key, y)
        if name == "sheet" and not any(a == "close" for _, a in c["hits"]):        # a card without a Close button
            x, r, over, pressed = c["ring"][0] - self.px(18), self.px(11), key[3], key[4]
            box = (x - r, y - r, x + r, y + r)
            rounded(c["img"], box, r, PRESSED if pressed == "close" else HOVER if over == "close" else CHIP)
            ImageDraw.Draw(c["img"]).text((x, y), "\ue711", font=font("SegoeIcons.ttf", self.px(9)), fill=WHITE, anchor="mm")
            c["hits"].insert(0, (box, "close"))
        return c

    def _with_ring(self, c: dict, key: tuple, y: float) -> dict:
        """The status ring, which is also the Wi-Fi button."""
        right, edge = c["w"] - self.px(14), self.px(5)
        wide = self._status(c["img"], right, y, key[6], key[3] == "wifi")
        low, start = int(y + self.px(18)), right - wide - edge
        c["hits"] = [((start, 0, c["w"], low), "wifi"), *c["hits"]]
        c["ring"] = (start, 0, c["w"], low)                    # this corner never makes way for the mouse
        return c

    def _link(self, what: str, level: int | None, stamp, battery) -> dict:
        """Something just connected: what it is on the left, its battery on the right, as wide as at rest so nothing jumps."""
        P, bold = self.px, font("seguisb.ttf", self.px(12))
        side = P(14) + int(bold.getlength(stamp.strftime("%I:%M %p").lstrip("0")))
        w, h = 2 * (max(side, P(14) + self._status(None, 0, 0, battery)) + P(36)), P(REST[1])
        img = Image.new("RGB", (w, h), BLACK)
        d = ImageDraw.Draw(img)
        if what == paired.BUDS:
            sign = paired.buds(P(21))
            img.paste(sign, (P(16), (h - sign.height) // 2), sign)
        else:
            d.text((P(16), h / 2), paired.SIGNS.get(what, paired.SIGNS[paired.OTHER]), font=font("SegoeIcons.ttf", P(18)), fill=WHITE, anchor="lm")
        size = P(25)
        x, y = w - P(15) - size, (h - size) // 2
        if level is None:                                      # it hasn't said its battery: only that it is connected
            d.text((x + size / 2, h / 2), TICK, font=font("SegoeIcons.ttf", P(14)), fill=WHITE, anchor="mm")
        else:
            low = level <= 20
            ring = loaders.ring(size, level / 100, P(2.6), CRITICAL if low else GREEN, TRACK, BLACK)
            img.paste(ring, (x, y))
            d.text((x + size / 2, h / 2), str(level), font=font("segoeuib.ttf", P(9.5 if level < 100 else 8)), fill=WHITE, anchor="mm")
        return {"img": img, "w": w, "h": h, "r": P(SMALL_R), "eyes": (w / 2, h / 2, BLACK), "hits": []}

    def _body(self, key: tuple) -> dict:
        """The still part of a view: words, card and buttons. Eyes and moving marks are added each frame."""
        name, said, words, over, pressed, stamp, battery = key[:7]
        P = self.px
        if name in ("rest", "line", "level", "prompter", "link"):
            w, h = (P(v) for v in {"rest": REST, "link": REST, "prompter": PROMPTER}.get(name, LINE))
        else:
            w = P(OPEN_W)
        hits: list[tuple] = []
        small, body_face = font("segoeui.ttf", P(12)), font("segoeui.ttf", P(14))
        bold = font("seguisb.ttf", P(12))

        if name == "link":
            return self._link(*words, stamp, battery)
        if name == "peek":
            return home.peek(P, self.peek, over, pressed)
        if name == "rest" and key[7]:
            return self._strip(words, stamp, battery, over == "wifi")
        if name == "rest":
            if words and words[0] == "song" and words[1]:      # the name of what just started, in place of the time
                title = urdu.visual(clip(words[1], bold, P(104)))
                eyes = P(32) + int(bold.getlength(title)) + P(28)
                w = eyes + P(26) + self._status(None, 0, 0, battery) + P(14)
                img = Image.new("RGB", (w, h), BLACK)
                d = ImageDraw.Draw(img)
                d.text((P(14), h / 2), NOTE, font=font("SegoeIcons.ttf", P(12)), fill=SECOND, anchor="lm")
                d.text((P(32), h / 2), title, font=bold, fill=WHITE, anchor="lm")
                return {"img": img, "w": w, "h": h, "r": P(SMALL_R), "eyes": (eyes, h / 2, BLACK), "hits": hits}
            words = None if words and words[0] == "song" else words     # a song changes nothing at rest (no line under the eyes)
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
                if icon.startswith("ring:"):                   # a timer: what is left of it
                    img.paste(loaders.ring(P(13), float(icon[5:]), P(2.4), cards.CYAN, cards.DARK, BLACK), (after, (h - P(13)) // 2))
                elif not icon.startswith("loader:"):
                    d.text((after, h / 2), icon, font=font("SegoeIcons.ttf", P(12)), fill=CRITICAL if red else SECOND, anchor="lm")
                d.text((after + P(18), h / 2), live, font=bold, fill=WHITE, anchor="lm")
            c = {"img": img, "w": w, "h": h, "r": P(SMALL_R), "eyes": (w / 2, h / 2, BLACK), "hits": hits}
            if words and icon.startswith("loader:"):
                c["loader"] = (icon[7:], after + P(6), h / 2, P(16))
            return c

        if name == "line":
            img = Image.new("RGB", (w, h), BLACK)
            face = font("seguisb.ttf", P(13))
            ImageDraw.Draw(img).text((P(LEFT + 44), h / 2), urdu.visual(clip(words, face, w - P(LEFT + RIGHT + 84))), font=face, fill=WHITE,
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
            if words[0] == "home":
                _, song, at, long, _ = words
                c = home.draw(P, self._home(), song, at, long, over, pressed, P(4), datetime.now(), self._can())
            elif self.tab_sheet:
                c = self._sheet(over, pressed, self.tab_sheet, home.WIDE)
            else:                                              # a moment, until it is read
                c = {"img": Image.new("RGB", (P(home.WIDE), P(150)), BLACK), "w": P(home.WIDE), "h": P(150), "r": P(OPEN_R), "hits": []}
                ImageDraw.Draw(c["img"]).text((c["w"] / 2, P(66)), "One moment\u2026", font=font("segoeui.ttf", P(11)), fill=SECOND, anchor="mm")
            c = home.with_tabs(P, c, words[0], over, pressed, P(46))
            d = ImageDraw.Draw(c["img"])
            for action, glyph, x in (("listen", MIC, LEFT + 8), ("sleep", MOON, LEFT + 46), ("mirror", home.CAMERA, LEFT + 84), (("tab", "copied"), "\ue77f", LEFT + 122)):
                box = (P(x), P(8), P(x + 30), P(38))
                rounded(c["img"], box, P(15), PRESSED if pressed == action else HOVER if over == action else CHIP)
                d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), glyph, font=font("SegoeIcons.ttf", P(14)), fill=WHITE, anchor="mm")
                c["hits"].append((box, action))
            return {**c, "eyes": (c["w"] / 2, P(23), BLACK)}

        # card and ask
        width = w - P(TEXT_X) - P(24)
        lines = wrap(words.replace("...", "\u2026"), body_face, width)
        starts = set()                                         # lines that begin a sentence, when the answer is long
        if len(lines) > 3 and name == "card":
            whole, lines = words.replace("...", "\u2026"), []
            for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z\d\u201c\"])|\n+", whole):
                starts.add(len(lines))
                lines += wrap(sentence, body_face, width)
        if len(lines) > MAX_LINES:
            lines = lines[:MAX_LINES]
            lines[-1] = clip(lines[-1] + " \u2026 more", body_face, width)
        line_h = P(20)
        text_h = (P(20) if said else 0) + line_h * max(1, len(lines)) + P(7) * sum(0 < i < len(lines) for i in starts)
        block = max(P(40), text_h)
        h = P(8 + 14) + block + (P(42) if name == "ask" else 0) + P(14 + 8)
        img = Image.new("RGB", (w, h), BLACK)
        d = ImageDraw.Draw(img)
        rounded(img, (P(8), P(8), w - P(8), h - P(8)), P(18), CARD)
        y = P(22) + (block - text_h) // 2
        if said:
            d.text((P(TEXT_X), y), clip(said, small, width), font=small, fill=SECOND)
            y += P(20)
        for i, line in enumerate(lines):
            y += P(7) if i and i in starts else 0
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

    def _sheet(self, over, pressed, sheet: dict | None = None, wide: int = OPEN_W) -> dict:
        """A list: a title, rows you can click, and buttons underneath. With a sheet of its own it is a tab of the control panel."""
        flat = sheet is not None
        P, sheet, w = self.px, sheet or self.sheet, self.px(wide)
        if sheet.get("timer"):
            return cards.timer(P, self.b.timer_now() or {"left": 0, "total": 1, "label": "", "paused": False}, sheet["do"], over, pressed)
        if sheet.get("activity"):
            return cards.tiles(P, sheet["activity"], self.battery, sheet.get("health"), wide)
        if sheet.get("money"):
            return cards.money(P, sheet["money"], sheet["do"], over, pressed, wide)
        if sheet.get("prayers"):
            return cards.prayers(P, sheet["prayers"], wide)
        if sheet.get("shelf"):
            return cards.shelf(P, sheet["shelf"], over, pressed, wide)
        if sheet.get("clips"):
            return cards.clips(P, self.b.clip_rows(sheet["clips"]), sheet, over, pressed, wide)
        if sheet.get("clocks"):
            return cards.clocks(P, self.b.clock_rows(), self.b.timer_now(), sheet["clocks"], over, pressed, wide)
        if sheet.get("net"):
            return cards.net(P, self.b.net_speed(), sheet["net"]["test"], over, pressed, wide)
        if sheet.get("visits"):
            return cards.visits(P, sheet["visits"], over, pressed, wide)
        if sheet.get("networks") is not None:
            return cards.networks(P, sheet, over, pressed)
        if sheet.get("home"):
            song, at, long, _ = self._home_words()
            c = home.draw(P, self._home(), song, at, long, over, pressed, P(4), datetime.now(), self._can())
            c = home.with_tabs(P, c, "home", over, pressed, P(2))
            return {**c, "eyes": (c["w"] / 2, -P(12), BLACK), "mark_at": c["w"] / 2 + P(60)}
        if sheet.get("mirror"):
            return home.mirror_card(P, sheet)
        if sheet.get("guide"):
            return cards.guide(P, sheet, over, pressed, wide, flat)
        if sheet.get("tiles"):
            return self._tiles(over, pressed)
        face, bold = font("segoeui.ttf", P(13)), font("seguisb.ttf", P(12))
        if sheet.get("mono"):
            face = font("consola.ttf", P(11))
        lines = []                                             # (words, action, ticked, first line of its row)
        points = not sheet.get("mono") and len(sheet["rows"]) > 1 and all(r[1] is None and r[2] is None for r in sheet["rows"])      # only to read
        for words, action, ticked in sheet["rows"]:
            room = w - P(44) - (P(26) if ticked is not None else 0)
            if action is None and not sheet.get("mono"):       # something to read: show all of it
                lines += [(x, None, ticked, i == 0) for i, x in enumerate(wrap(words, face, room - (P(14) if points else 0)))]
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
        gap = P(9) if points else 0                            # between two points
        h = top + row_h * max(1, len(lines)) + gap * sum(x[3] for x in lines[1:]) + (P(20) if more > 0 else 0) + P(6 + 40 + 8)
        img = Image.new("RGB", (w, h), BLACK)
        d = ImageDraw.Draw(img)
        rounded(img, (P(8), P(8), w - P(8), h - P(8)), P(18), CARD)
        if not flat:
            rounded(img, (P(16), P(16), P(80), P(56)), P(20), BLACK, RIM)
        title_face = font("segoeui.ttf", P(16)) if flat else font("seguisb.ttf", P(14))
        d.text((P(22 if flat else 94), P(36)), clip(sheet["title"], title_face, w - P(118)), font=title_face, fill=WHITE, anchor="lm")
        hits, y = [], top
        for n, (words, action, ticked, first) in enumerate(lines):
            y += gap if first and n else 0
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
            if points:
                head = first and words.endswith(":")
                if first and not head:
                    d.ellipse((x + P(1), y + row_h / 2 - P(2), x + P(5), y + row_h / 2 + P(2)), fill=SECOND)
                d.text((x if head else x + P(14), y + row_h / 2), words, font=font("seguisb.ttf", P(13)) if head else face, fill=WHITE, anchor="lm")
                y += row_h
                continue
            d.text((x, y + row_h / 2), words, font=face, fill=SECOND if ticked or quiet and action is None else WHITE, anchor="lm")
            y += row_h
        if not lines:
            d.text((P(22), y + row_h / 2), "Nothing here", font=face, fill=SECOND, anchor="lm")
            y += row_h
        if more > 0:
            d.text((P(22), y + P(10)), f"Page {page + 1} of {pages}", font=font("segoeui.ttf", P(12)), fill=SECOND, anchor="lm")
        right = w - P(16)
        for label, action in ([] if flat else [("Close", "close")]) + ([("More", "more")] if pages > 1 else []) + list(sheet["buttons"])[::-1]:
            box = (right - int(bold.getlength(label)) - P(28), h - P(46), right, h - P(16))
            rounded(img, box, P(15), PRESSED if pressed == action else HOVER if over == action else CHIP)
            d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), label, font=bold, fill=WHITE, anchor="mm")
            hits.append((box, action))
            right = box[0] - P(6)
        return {"img": img, "w": w, "h": h, "r": P(OPEN_R), "eyes": (P(48), P(36), BLACK), "hits": hits}

    def _strip(self, words, stamp, battery, lit: bool) -> dict:
        """At rest on the left or right edge: everything under each other."""
        P, w = self.px, self.px(STAND)
        bold, small, mid = font("seguisb.ttf", P(13)), font("segoeui.ttf", P(10)), w / 2
        words = None if words and words[0] == "song" else words
        y, rows = P(58), []                                    # the eyes' middle at 28, then one thing after the other
        rows.append(("time", y))
        y += P(15)
        rows.append(("half", y))
        if words:
            rows += [("icon", y + P(24)), ("live", y + P(42))]
            y += P(44)
        ring = y + P(29)
        h = ring + P(25)
        img = Image.new("RGB", (w, h), BLACK)
        d = ImageDraw.Draw(img)
        clock, half = stamp.strftime("%I:%M").lstrip("0"), stamp.strftime("%p")
        c = {"img": img, "w": w, "h": h, "r": P(OPEN_R), "eyes": (mid, P(28), BLACK), "hits": []}
        for what, at in rows:
            if what == "time":
                d.text((mid, at), clock, font=bold, fill=WHITE, anchor="mm")
            elif what == "half":
                d.text((mid, at), half, font=small, fill=SECOND, anchor="mm")
            elif what == "live":
                d.text((mid, at), clip(words[1], font("seguisb.ttf", P(11)), w - P(8)), font=font("seguisb.ttf", P(11)), fill=WHITE, anchor="mm")
            elif words[0].startswith("ring:"):
                img.paste(loaders.ring(P(15), float(words[0][5:]), P(2.4), cards.CYAN, cards.DARK, BLACK), (round(mid - P(15) / 2), at - P(15) // 2))
            elif words[0].startswith("loader:"):
                c["loader"] = (words[0][7:], mid, at, P(16))
            else:
                d.text((mid, at), words[0], font=font("SegoeIcons.ttf", P(13)), fill=CRITICAL if words[2] else SECOND, anchor="mm")
        sign = status_ring(*battery, P(28), "#70737C" if lit else TRACK)
        img.paste(sign, (round(mid - sign.width / 2), round(ring - sign.height / 2)))
        c["ring"] = (0, ring - P(19), w, h)
        c["hits"] = [(c["ring"], "wifi")]
        return c

    def _tiles(self, over, pressed) -> dict:
        """Small pictures with a number on each, to choose from by voice or with a click."""
        P, sheet = self.px, self.sheet
        tiles, rows = sheet["tiles"], sheet["rows"]
        pages = -(-len(tiles) // TILES)
        page = sheet.get("page", 0) % pages
        start = page * TILES
        here = tiles[start:start + TILES]
        across = 2 if len(here) in (1, 2, 4) else 3
        tw, th, gap = P(TILE[0]), P(TILE[1]), P(10)
        name_h, side, top = P(26), P(18), P(66)
        w = 2 * side + across * tw + (across - 1) * gap
        down = -(-len(here) // across)
        h = top + down * (th + name_h) + P(46 + 8)
        img = Image.new("RGB", (w, h), BLACK)
        d = ImageDraw.Draw(img)
        rounded(img, (P(8), P(8), w - P(8), h - P(8)), P(18), CARD)
        rounded(img, (P(16), P(16), P(80), P(56)), P(20), BLACK, RIM)
        title, face, bold = font("seguisb.ttf", P(14)), font("segoeui.ttf", P(12)), font("seguisb.ttf", P(12))
        d.text((P(94), P(36)), clip(sheet["title"], title, w - P(118)), font=title, fill=WHITE, anchor="lm")
        hits = []
        for i, tile in enumerate(here):
            action = rows[start + i][1]
            row = min(across, len(here) - i // across * across)    # a last row that isn't full stands in the middle
            left = (w - row * tw - (row - 1) * gap) // 2
            x, y = left + i % across * (tw + gap), top + i // across * (th + name_h)
            if over == action:
                rounded(img, (x - P(3), y - P(3), x + tw + P(3), y + th + P(3)), P(13), BLUE if pressed == action else WHITE)
            rounded(img, (x, y, x + tw, y + th), P(10), CHIP)
            if tile["picture"] is not None:
                img.paste(tile["picture"].resize((tw, th), Image.LANCZOS), (x, y), _round_mask(tw, th, P(10)))
            else:                                              # no picture: its name, large
                for n, line in enumerate(wrap(tile["name"], bold, tw - P(24))[:3]):
                    d.text((x + P(12), y + P(40) + n * P(18)), urdu.visual(line), font=bold, fill=SECOND)
            badge = str(start + i + 1)
            bw = max(P(24), int(title.getlength(badge)) + P(14))
            rounded(img, (x + P(6), y + P(6), x + P(6) + bw, y + P(30)), P(12), BLUE)
            d.text((x + P(6) + bw / 2, y + P(18)), badge, font=title, fill=WHITE, anchor="mm")
            words = ("Open now: " if tile.get("on") else "") + tile["name"]
            d.text((x + P(2), y + th + name_h / 2 - P(1)), urdu.visual(clip(words, face, tw - P(4))), font=face, fill=WHITE, anchor="lm")
            hits.append(((x, y, x + tw, y + th + name_h), action))
        right = w - P(16)
        for label, action in [("Close", "close")] + ([("More", "more")] if pages > 1 else []):
            box = (right - int(bold.getlength(label)) - P(28), h - P(46), right, h - P(16))
            rounded(img, box, P(15), PRESSED if pressed == action else HOVER if over == action else CHIP)
            d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), label, font=bold, fill=WHITE, anchor="mm")
            hits.append((box, action))
            right = box[0] - P(6)
        d.text((P(22), h - P(31)), "Say a number or click one", font=face, fill=SECOND, anchor="lm")
        return {"img": img, "w": w, "h": h, "r": P(OPEN_R), "eyes": (P(48), P(36), BLACK), "hits": hits}

    def _script(self, text: str) -> dict:
        """The whole teleprompter script as one tall picture, scrolled past a window in the notch."""
        face, line = font("seguisb.ttf", self.px(24)), self.px(36)
        lines = [x for part in text.split("\n") for x in (wrap(part, face, self.px(PROMPTER[0] - 60)) or [""])][:600]
        img = Image.new("RGB", (self.px(PROMPTER[0] - 40), line * len(lines)), BLACK)
        d = ImageDraw.Draw(img)
        for i, words in enumerate(lines):
            d.text((img.width / 2, i * line + line / 2), words, font=face, fill=WHITE, anchor="mm")
        return {"img": img, "at": -self.px(60), "speed": self.px(26), "text": text}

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

    def _busy_with(self) -> str:
        """Which loader: what he says he is doing, or what he waits for."""
        said, body = split_bubble(self.bubble or "")
        return self.waits or loaders.which("" if said and not body else body, self.b.state)

    def _marks(self, img: Image.Image, at: tuple, now: float) -> int:
        """Sound bars that follow the real voice, flat in silence; a loader that fits the work while working. Returns the frame number."""
        x, y = at
        d, P = ImageDraw.Draw(img), self.px
        frame = int((now - self.t0) * 20)
        if self.mood == "listen" or self.talking:
            for i in range(4):                                 # your voice while he listens, his own while he talks
                tall = P(3 + 15 * self.bars[i])
                left = x - P(11) + P(6) * i
                d.rounded_rectangle((left, y - tall / 2, left + P(3), y + tall / 2), P(1.5), fill=self.eye_colour)
        elif self.mood == "think":
            sign = loaders.draw(self._busy_with(), P(20), 12 if self.reduced else frame)
            img.paste(sign, (round(x - sign.width / 2), round(y - sign.height / 2)))
        else:
            return 0
        return frame

    # ----------------------------------------------------------- one frame
    def tick(self) -> None:
        now = time.time()
        dt, self.last = max(0.0, min(1 / 30, now - self.last)), now          # never below zero: Windows may set its clock back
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
            elif not self.grab and not self.goo.on:
                self._measure()                                # its resolution or scale was changed
            self.layer.raise_top()
            self._twins(screens)
        if self.both and self.places and not self.grab and not self.goo.on:
            self._where_the_mouse_is()
        if now > self.task_at:
            self.task_at = now + 0.1
            self.lift.to = self._taskbar() if self.place[1] > 0 else 0
        self.lift.step(dt)

        self.side.tick(now, dt)
        self.left.tick(now, dt)
        if self.popup and now > self.popup_look:                # Explorer may have started anew
            self.popup_look = now + 10
            self.popup.look()
        self.app.tick(now, dt)
        self.knob.tick(now, dt)
        self.phone.tick(now)
        near = self._make_way(now, dt)
        working = near or self.b.state in ("think", "agent")   # his own clicks must not land on the notch
        if working != self.through:
            self.through = working
            self.layer.let_clicks_through(working)

        resting = not self.bubble and not self.sheet and not self.prompter and not (self.grab and self.grab[3]) and self.mood not in ("listen", "think") and self.b.state in ("idle", "sleep")
        name_before = self._view()[0]
        peeking = self.peek is not None and now < self.peek_until
        if peeking and self.hover and not self.grab:           # you are at it: it waits for you
            self.peek_until = max(self.peek_until, now + 1.5)
        elif resting:
            self._left_him(now)
        if not resting:
            self.panel = False
        elif peeking and not self.panel:
            pass
        elif self.hover and now - self.hover_t > 0.3 and (self.panel or not self.on_ring):
            self.panel = True
        elif not self.hover and now - self.hover_t > 0.3:
            self.panel = False
        if not self.panel and self.tab != "home" and name_before != "panel":
            self._turn_to("home")                              # next time it opens on the first tab again
        if self.away_since and now - self.away_since > self.stay_away and resting and not self.hover and not self.goo.on:
            self.away_since = None
            self.log("An hour away from the top: back home")
            self.travel(goo.HOME)

        self._across()
        self._move_pointer()
        name, said, words = self._view()
        if name == "sheet" and self.sheet.get("mirror"):
            if self.mirror is None:
                self.mirror = home.Mirror(self.camera, lambda i=self.sheet_id, s=self.s: self.sheet is not None and self.sheet_id == i and self.s == s, self.log, self.s)
        else:
            self.mirror = None
        if self.full_screen and name in ("rest", "level", "link", "peek") and not self.board.shown:                # stay out of the way of full-screen apps
            self.layer.hide()
            self.flight.hide()
            self.glow.hide()
            for twin in self.twins:
                twin.hide()
            self.ambient.step(dt)
            self.painted = None
            return

        stamp = datetime.now().replace(second=0, microsecond=0)
        battery = (self.battery, self.b.desk.state.get("net") if hasattr(self.b, "desk") else None)
        key = (name, said, words, self.over, self.pressed, stamp, battery, self.upright and name == "rest")
        if key != self.content_key:
            self.content_key, self.content = key, self._build(key)
        fresh = (name, said, self._kind(name, words), key[7])
        if fresh != self.words_key:
            self.words_key, self.fade_t = fresh, now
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
        marks = int((now - self.t0) * 20) if "mark" in c and self.mood == "think" or "loader" in c and not self.reduced else 0
        level = tuple(round(b, 2) for b in self.bars) if voice else 0

        scroll = round(self.prompter["at"]) if self.prompter else 0
        hole = (round(self.hole_at[0], 1), round(self.hole_at[1], 1), round(self.hole.x, 1),
                *(round(x.x, 1) for x in self.stretch)) if self.hole.x > 1 else None
        colours = self.ambient.step(dt)                        # 0: no video, plain black
        alive = self.mirror.n if "mirror" in c and self.mirror else round(now * 20) if "beat" in c and not self.reduced else 0
        signature = (alive, colours, hole, self.wear, self.glass, self.place, self.lift.x, self.goo.on and now, scroll, key, w, h, dx, fade, kind, tall, sideways, up, marks, level, self.anchor, tuple(self.places))
        if signature == self.painted and self.layer.shown:
            return
        self.painted = signature

        inner = c["img"].copy()
        ex, ey, back = c["eyes"]
        draw_eyes(inner, ex, ey + self.px(up), self.s, kind, tall, sideways, self.eye_colour, back, self.wear)
        if "mark" in c:
            self._marks(inner, c["mark"], now)
        if "beat" in c:
            home.beat(self.px, inner, c["beat"], 0.3 if self.reduced else now % 1000)
        if "mirror" in c and self.mirror and fade >= 1:
            seen = self.mirror.picture
            if seen is not None:
                home.put(inner, seen, tuple(v + (self.px(STRIP) if i % 2 else 0) for i, v in enumerate(c["mirror"])), self.px(18))
            elif self.mirror.trouble:
                home.say_over(self.px, inner, c["mirror"], self.px(STRIP), self.mirror.trouble)
        if "loader" in c:
            kind, x, y, size = c["loader"]
            sign = loaders.draw(kind, size, marks or 12)
            inner.paste(sign, (round(x - sign.width / 2), round(y - sign.height / 2)))
        if fade < 1:
            inner = Image.blend(Image.new("RGB", inner.size, BLACK), inner, fade)
        if name == "prompter" and self.prompter:
            top, tall, at = self.px(36), h - self.px(46), round(self.prompter["at"])
            if tall > 0:
                part = self.prompter["img"].crop((0, at, self.prompter["img"].width, at + tall))
                inner.paste(part, ((inner.width - part.width) // 2, top))
        ear, r = 0 if self.floating else self.px(EAR), min(c["r"], h // 2, w // 2)
        in_x, in_y = self._inset(w, h, inner.size)
        bx, by = self._at(w, h)
        if self.goo.on:
            frame, x, y, left, top = self._liquid(now, dt, inner, (w, h), (bx, by), (in_x, in_y), r)
        else:
            self.box = bx, by, bx + w, by + h
            pad = goo.pads(self.place, ear)
            frame = Image.new("RGB", (w + pad[0] + pad[2], h + pad[1] + pad[3]), BLACK)
            left, top = pad[0] + in_x, pad[1] + in_y
            frame.paste(inner, (left, top))
            mask = _round_mask(w, h, r) if self.floating else shape_mask(w, h, ear, c["r"]) if self.place == goo.HOME else goo.mask(w, h, ear, r, self.place)
            frame.putalpha(mask.point(lambda v: v * 82 // 100) if self.glass else mask)
            x, y = bx - pad[0] + dx, by - pad[1]
            if hole:
                whole = frame.copy() if "ring" in c else None
                frame = make_way(frame, ear, w, h, r, self.place, (hole[0] - x, hole[1] - y, *hole[2:]), self.s)
                if whole:                                      # the corner with the buttons stays, as a little pill of its own
                    ring = c["ring"]
                    x0, y0, x1, y1 = max(0, left + ring[0]), max(0, top + ring[1]), min(whole.width, left + ring[2]), min(whole.height, top + ring[3])
                    if self.place[0] <= 0 and not key[7]:
                        x1 = whole.width                       # with the hollow curve beside it
                    if y1 > y0 and x1 > x0:                    # (while he grows it may not be there yet)
                        shape = _round_mask(x1 - x0, y1 - y0, self.px(14)) if key[7] else _pill_left(x1 - x0, y1 - y0, min((y1 - y0) // 2, self.px(14)))
                        corner = whole.crop((x0, y0, x1, y1))
                        corner.putalpha(ImageChops.multiply(corner.getchannel("A"), shape))
                        frame.alpha_composite(corner, (x0, y0))
        self.hits = [((x0 + left, y0 + top, x1 + left, y1 + top), a) for (x0, y0, x1, y1), a in c["hits"]]
        if colours:
            area = self._work()
            held = (x <= area[0], y <= area[1], x + frame.width >= area[2], y + frame.height >= area[3]) if self.goo.mode != "leap" else (False,) * 4
            frame = self.ambient.border(frame, self.px(EDGE), held)
        if self.goo.mode == "leap":
            self._paint_air(frame, x, y, now, dt)
        else:
            self.layer.paint(frame, x, y)
            self.flight.hide()
        for twin, (tx, ty, s) in zip(self.twins, self.places):
            k = s / self.s                                     # in that screen's size
            there = frame if abs(k - 1) < 0.001 else frame.resize((max(1, round(frame.width * k)), max(1, round(frame.height * k))), Image.BICUBIC)
            twin.paint(there, tx + round((x - self.anchor[0]) * k), ty)
        shine = max(0.0, 1 - self.hole.x / max(1, self.reach)) if colours and self.goo.mode != "leap" else 0
        if shine > 0.02:
            reach = self.px(26)
            area = self._work()
            above = reach if y > area[1] else 0
            light = self.ambient.glow(frame, self.px(EDGE), reach, above, shine, held)
            x0, y0 = x - reach, y - above                      # not onto the screen next door
            cut = max(0, area[0] - x0), 0, light.width - max(0, x0 + light.width - area[2]), light.height - max(0, y0 + light.height - area[3])
            if cut != (0, 0, light.width, light.height) and self.place != goo.HOME:
                light, x0 = light.crop(cut), x0 + cut[0]
            self.glow.paint(light, x0, y0)
            SetWindowPos(self.glow.hwnd, self.layer.hwnd, 0, 0, 0, 0, 0x0013)      # always right behind the notch
        else:
            self.glow.hide()

    def _liquid(self, now: float, dt: float, inner: Image.Image, size: tuple, at: tuple, inset: tuple, r: float) -> tuple:
        """He moves, reaches, holds on or snaps off: (picture, its x and y, where the view lies in it)."""
        g, (w, h) = self.goo, size
        if self.grab and self.grab[3]:
            self._follow_hand(dt)
        area = self._area()
        box = g.step(dt, now, size, (at[0] + w / 2, at[1] + h / 2), self.place, area)
        self.box = tuple(round(v) for v in box)
        i = screen.index_at(self.seen_screens(), round(max(area[0], min(area[2] - 1, g.x))), round(max(area[1], min(area[3] - 1, g.y))))
        full = self.seen_screens()[i or 0]["full"]
        if g.mode == "leap":                                   # on no screen or on two
            full = -99999, -99999, 99999, 99999
        mask, light, x, y = g.paint(box, r, self.px(EAR), self.place, area, full, now)
        frame = Image.new("RGB", mask.size, BLACK)
        if g.coil > 0.03 and box[2] - box[0] < w:              # pressed together, what is on him too
            inner = inner.resize((max(1, round(inner.width * (box[2] - box[0]) / w)), inner.height), Image.BILINEAR)
            inset = round((w - inner.width) / 2), inset[1]
        left, top = round(g.x - w / 2) - x + inset[0], round(g.y - h / 2) - y + inset[1]
        frame.paste(inner, (left, top))
        wet = (1 - g.still) * 0.45 + min(0.2, abs(g.splash) * 0.3)
        if wet > 0.02:
            frame.paste("#8C93A3", (0, 0), light.point(lambda v: int(v * wet)))
        frame.putalpha(mask.point(lambda v: v * 82 // 100) if self.glass else mask)
        return frame, x, y, left, top

    def _across(self) -> None:
        """The moment he is gone from where he was: before anything is drawn, because there he may have another size."""
        g = self.goo
        if g.mode == "sink" and g.sunk >= 1 and g.then:        # gone into the edge: out of the other one
            place, mid = g.then
            g.rest()
            self._settle(place, mid)
            self._measure()
            w, h = round(self.wsp.x), round(self.hsp.x)
            at = self._at(w, h)
            g.mode = "fly"
            g.x, g.y = at[0] + w / 2 + (place[0] * w * 1.05 if not place[1] else 0), at[1] + h / 2 + place[1] * h * 1.05
        elif g.mode == "crouch" and g.sunk >= 1:               # now: across to the other screen
            self._take_off(*g.then)

    def seen_screens(self) -> list[dict]:
        if time.time() > getattr(self, "screens_at", 0):
            self.known_screens, self.screens_at = screen.monitors(), time.time() + 1
        return self.known_screens

    def _twins(self, screens: list[dict]) -> None:
        """Where the others stand: the top centre of every screen but his own."""
        self.screens = screens
        mine = screen.index_at(screens, self.anchor[0], self.anchor[1] + 1)
        self.places = [((m["work"][0] + m["work"][2]) // 2, m["work"][1], self._size_on(m["full"])) for i, m in enumerate(screens) if i != mine] if self.both and not self.away and not self.goo.on else []
        while len(self.twins) < len(self.places):
            self.twins.append(Layer("BuddyTwin", through=True))
        for n, twin in enumerate(self.twins):
            if n < len(self.places):
                twin.raise_top()
            else:
                twin.hide()

    def _where_the_mouse_is(self) -> None:
        """On both screens the notch you can click is the one on the mouse's screen. They look the same, so nothing seems to move."""
        at = wt.POINT()
        GetCursorPos(ctypes.byref(at))
        for m in self.screens:
            x0, y0, x1, y1 = m["full"]
            here = (m["work"][0] + m["work"][2]) // 2, m["work"][1], self._size_on(m["full"])
            if x0 <= at.x < x1 and y0 <= at.y < y1 and here in self.places:
                self.stand_at(m["work"])
                self._twins(self.screens)
                break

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
            if kw.get("tab") and kw["tab"][0] == self.tab:
                self.tab_sheet, self.tab_id = kw["tab"][1], self.tab_id + 1
            if kw.get("sheet") and self.panel and self.tab_sheet and kw["sheet"].get("title") == self.tab_sheet.get("title"):
                self.tab_sheet, self.tab_id = kw["sheet"], self.tab_id + 1             # a click on the tab changed what it shows
                continue
            if "sheet" in kw:
                self.sheet, self.sheet_id = kw["sheet"], self.sheet_id + 1
                self.sheet_until = now + ((kw["sheet"] or {}).get("stay", 20))
            if kw.get("phone"):
                self.phone.show(*kw["phone"])
            if kw.get("hud"):
                self.left.show(*kw["hud"])
            if kw.get("level") and not (self.left.on and kw["level"][0] in ("Volume", "Muted", "Brightness")):       # those are on the left
                self.level, self.level_until = kw["level"], now + (1.6 if kw["level"][1] is not None else 3.0)
            if kw.get("link"):
                self.link, self.link_until = kw["link"], now + 2.6
            if kw.get("peek"):
                self.peek, self.peek_id, self.peek_until = kw["peek"], self.peek_id + 1, now + home.STAYS[kw["peek"]["kind"]]
            if "prompter" in kw:
                self.prompter = self._script(kw["prompter"]) if kw["prompter"] else None
            if "prompter_speed" in kw and self.prompter:
                self.prompter["speed"] *= kw["prompter_speed"]
            if "circle" in kw:
                self.board.circle(kw["circle"])
            if "board" in kw:
                self.board.open(kw["board"])
            if "dock" in kw:
                self.travel(goo.HOME)
            if kw.get("stick"):
                self.travel(tuple(kw["stick"]))
            if "look" in kw:
                look = kw["look"]
                self.eye_colour = EYES.get(look.get("eyes") or "", self.eye_colour)
                self.wear, self.glass = look.get("wear"), bool(look.get("glass"))
                self.dodge = look.get("dodge", self.dodge)
                for layer in (self.layer, self.flight, self.pointer, self.glow, *self.twins):
                    layer.hide_from_recordings(bool(look.get("hidden")))
            if "goto" in kw:
                self.leap_to(kw["goto"])
            if "both" in kw:
                self.both, self.painted = bool(kw["both"]), None
                self._twins(screen.monitors())
            if "mood" in kw:
                self.mood, self.mood_t, self.waits = kw["mood"], now, None
            if "waits" in kw:
                self.waits = kw["waits"]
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
        bx0, by0, bx1, by1 = self.box
        dx, dy = max(bx0 - at.x, at.x - bx1, 0), max(by0 - at.y, at.y - by1, 0)
        ring = self.content["ring"] if self.content and "ring" in self.content else (0, 0, 0, 0)      # the Wi-Fi button stays
        in_x, in_y = self._inset(bx1 - bx0, by1 - by0, self.content["img"].size) if self.content else (0, 0)
        x, y = at.x - bx0 - in_x, at.y - by0 - in_y
        self.on_ring = ring[0] <= x < ring[2] and ring[1] <= y < ring[3]
        middle = (at.x + 0.2 * self.arrow_h, at.y + 0.3 * self.arrow_h)     # of the arrow, with its tip still inside the circle
        # a button is never eaten: the opening gets smaller towards it, and on it the notch is whole and takes the click
        to_button = lambda px, py: min((math.hypot(max(x0 - px, 0, px - x1), max(y0 - py, 0, py - y1)) for (x0, y0, x1, y1), a in self.content["hits"] if a != "wifi"),
                                       default=9999) if self.content else 9999
        room = to_button(x + middle[0] - at.x, y + middle[1] - at.y) - self.px(4)
        on_button = min(to_button(x, y), room) < self.px(5)
        near = (self.dodge and not self.on_ring and not on_button and name in ("rest", "line", "level", "link", "peek", "card", "ask", "sheet") and not self.grab and not self.panel and not self.goo.on
                and math.hypot(dx, dy) < self.reach and not GetAsyncKeyState(0xA2) & 0x8000          # Left Ctrl: stay whole
                and not GetAsyncKeyState(1) & 0x8000)          # a file on its way to him must not fall through
        if near:
            if self.hole.x < 1:                                # it opens where the mouse is, not where it was
                self.hole_at = middle
            self.hover = False
            self.over = self.pressed = None
        if near or self.hole.x > 0:
            give = 1 - math.exp(-dt / 0.03) if not self.reduced else 1
            self.hole_at = tuple(a + (b - a) * give for a, b in zip(self.hole_at, middle))
        self.hole.to = min(self.reach, room) if near else 0
        # a narrow piece left over at one side goes too
        for spring, left_over in zip(self.stretch, (self.hole_at[0] - self.reach - bx0, bx1 - self.hole_at[0] - self.reach)):
            small = self.px(18 if spring.to else 12)           # two limits, so it can't flicker between them
            spring.to = max(0, left_over) + self.px(EAR + 10) if near and left_over < small and self.reach > min(self.wsp.x, self.hsp.x) / 2 else 0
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
