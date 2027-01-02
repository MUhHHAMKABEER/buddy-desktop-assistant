"""The laptop camera, shared: other apps can open it while Buddy looks, and a face with the way it is turned.

Windows' own shared camera mode is used (Media Foundation), so Zoom, Meet and the Camera app keep working. A picture lives in
memory for a moment, only to find the face in it; nothing is saved or sent. Face finder: YuNet (MIT licence, models/yunet).
"""

from __future__ import annotations

import ctypes
import uuid
from ctypes import wintypes as wt
from pathlib import Path

import numpy as np

MODEL = Path(__file__).resolve().parent / "models" / "yunet" / "face_detection_yunet_2023mar.onnx"
P, REF = ctypes.c_void_p, ctypes.c_void_p
SIDE = 640                                                  # the face finder takes square pictures of this size
VIDEO = 0xFFFFFFFC                                          # "the first video stream"


class _GUID(ctypes.Structure):
    _fields_ = [("b", ctypes.c_ubyte * 16)]


def _g(s: str) -> _GUID:
    return _GUID((ctypes.c_ubyte * 16)(*uuid.UUID(s).bytes_le))


_TYPE, _VIDCAP, _NAME, _LINK, _SHARE = map(_g, (
    "c60ac5fe-252a-478f-a0ef-bc8fa5f7cad3", "8ac3587a-4ae7-42d8-99e0-0a6013eef90f", "60d0e559-52f8-4fa2-bbce-acdb34a8ec01",
    "58f0aad8-22bf-4f8a-bb3d-d2c4978c6e2f", "44d1a9bc-2999-4238-ae43-0730ceb2ab1b"))
_SUBTYPE, _SIZE = _g("f7e34c9a-42e8-4714-b74b-cb29d72c35e5"), _g("1652c33d-d6b2-4012-b834-72030849a37d")
B = ctypes.byref


def _call(obj, slot: int, *args, types=()) -> int:
    table = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(P))[0], ctypes.POINTER(P))
    return ctypes.WINFUNCTYPE(ctypes.c_long, P, *types)(table[slot])(obj, *args)


def _free(obj) -> None:
    if obj:
        _call(obj, 2)


def _ok(result: int, what: str) -> None:
    if result < 0:
        raise OSError(f"camera: {what} {result & 0xffffffff:#x}")


class Camera:
    """Grey pictures from the camera. Use it in one thread, and close it."""

    def __init__(self, name: str) -> None:
        self.source = self.reader = None
        ctypes.windll.ole32.CoInitializeEx(None, 0)
        plat, mf, rw = ctypes.WinDLL("mfplat"), ctypes.WinDLL("mf"), ctypes.WinDLL("mfreadwrite")
        _ok(plat.MFStartup(0x20070, 1), "start")
        want, found, n = P(), ctypes.POINTER(P)(), wt.UINT()
        plat.MFCreateAttributes(B(want), 1)
        _call(want, 24, B(_TYPE), B(_VIDCAP), types=(REF, REF))
        _ok(mf.MFEnumDeviceSources(want, B(found), B(n)), "list")
        _free(want)
        link = None
        for i in range(n.value):
            one = P(found[i])
            said, where, size = ctypes.c_wchar_p(), ctypes.c_wchar_p(), wt.UINT()
            _call(one, 13, B(_NAME), B(said), B(size), types=(REF, REF, REF))
            _call(one, 13, B(_LINK), B(where), B(size), types=(REF, REF, REF))
            if said.value == name or link is None and not name:
                link = where.value
            _free(one)
        if not link:
            raise OSError("camera: not found")
        ask = P()
        plat.MFCreateAttributes(B(ask), 3)
        _call(ask, 24, B(_TYPE), B(_VIDCAP), types=(REF, REF))
        _call(ask, 25, B(_LINK), link, types=(REF, ctypes.c_wchar_p))
        _call(ask, 21, B(_SHARE), 1, types=(REF, wt.UINT))     # shared: never in the way of another app
        try:
            source, reader = P(), P()
            _ok(mf.MFCreateDeviceSource(ask, B(source)), "open")
            self.source = source
            _ok(rw.MFCreateSourceReaderFromMediaSource(source, None, B(reader)), "read")
            self.reader = reader
            self._shape()
        except OSError:
            self.close()
            raise
        finally:
            _free(ask)

    def _shape(self) -> None:
        """The size and kind of picture; another app may change it while it uses the camera."""
        kind, sub, size = P(), _GUID(), ctypes.c_uint64()
        _ok(_call(self.reader, 6, VIDEO, B(kind), types=(wt.DWORD, REF)), "kind")
        _call(kind, 10, B(_SUBTYPE), B(sub), types=(REF, REF))
        _call(kind, 8, B(_SIZE), B(size), types=(REF, REF))
        _free(kind)
        self.kind, self.w, self.h = bytes(sub.b[:4]), size.value >> 32, size.value & 0xffffffff
        if self.kind not in (b"YUY2", b"NV12"):
            raise OSError(f"camera: pictures of kind {self.kind}")

    def read(self, wanted: bool = True, colour: bool = False) -> np.ndarray | None:
        """The next picture (waits for it). wanted=False: let it pass. colour: red, green and blue, at half the size."""
        flags, at, sample, which = wt.DWORD(), ctypes.c_longlong(), P(), wt.DWORD()
        _ok(_call(self.reader, 9, VIDEO, 0, B(which), B(flags), B(at), B(sample), types=(wt.DWORD, wt.DWORD, REF, REF, REF, REF)), "picture")
        if flags.value & 0x3:                                  # failed, or the end
            _free(sample)
            raise OSError("camera: stopped")
        if flags.value & 0x30:                                 # the kind of picture changed
            self._shape()
        if not sample:
            return None
        try:
            if not wanted:
                return None
            buf, data, size = P(), P(), wt.DWORD()
            _ok(_call(sample, 41, B(buf), types=(REF,)), "picture")
            try:
                _ok(_call(buf, 3, B(data), None, B(size), types=(REF, REF, REF)), "picture")
                raw = np.frombuffer(ctypes.string_at(data, size.value), np.uint8)
                _call(buf, 4)
            finally:
                _free(buf)
        finally:
            _free(sample)
        if raw.size < self.w * self.h * 3 // 2:
            return None
        if colour:
            return self._colour(raw)
        if self.kind == b"YUY2":
            if raw.size != self.w * self.h * 2:
                return None
            return raw.reshape(self.h, self.w * 2)[:, ::2]
        return raw[:self.w * self.h].reshape(self.h, self.w)

    def _colour(self, raw: np.ndarray) -> np.ndarray | None:
        w, h = self.w, self.h
        if self.kind == b"YUY2":
            if raw.size != w * h * 2:
                return None
            a = raw.reshape(h, w * 2)[::2]
            y, u, v = a[:, ::4], a[:, 1::4], a[:, 3::4]
        else:
            y, uv = raw[:w * h].reshape(h, w)[::2, ::2], raw[w * h:w * h * 3 // 2].reshape(h // 2, w)
            u, v = uv[:, ::2], uv[:, 1::2]
        y, u, v = (y.astype(np.int32) - 16) * 298, u.astype(np.int32) - 128, v.astype(np.int32) - 128
        out = np.stack((y + 409 * v, y - 100 * u - 208 * v, y + 516 * u), axis=-1) + 128 >> 8
        return out.clip(0, 255).astype(np.uint8)

    def close(self) -> None:
        if self.source:
            _call(self.source, 12)                             # the light goes off
        _free(self.reader)
        _free(self.source)
        self.source = self.reader = None


class Finder:
    """The largest face: (left, top, width, height, sure 0-1, five points: right eye, left eye, nose, mouth right, mouth left)."""

    def __init__(self) -> None:
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads = o.inter_op_num_threads = 1
        o.enable_cpu_mem_arena = False
        self.net = ort.InferenceSession(str(MODEL), o, providers=["CPUExecutionProvider"])

    def find(self, grey: np.ndarray, sure: float = 0.6) -> dict | None:
        h, w = grey.shape
        step = max(1, -(-max(w, h) // SIDE))
        small = grey[:h // step * step:step, :w // step * step:step].astype(np.float32)
        low, high = np.percentile(small[::4, ::4], (1, 99))
        if high - low < 12:                                    # black, or a covered lens
            return None
        if high < 140:                                         # a dim room: brighter, as the finder learned it
            small = np.clip((small - low) * (190 / (high - low)) + 10, 0, 255)
        x = np.zeros((1, 3, SIDE, SIDE), np.float32)
        x[0, :, :small.shape[0], :small.shape[1]] = small[:SIDE, :SIDE]
        names = [f"{k}_{s}" for k in ("cls", "obj", "bbox", "kps") for s in (8, 16, 32)]
        out = dict(zip(names, self.net.run(names, {"input": x})))
        best = None
        for s in (8, 16, 32):
            n = SIDE // s
            score = np.sqrt(np.clip(out[f"cls_{s}"][0, :, 0], 0, 1) * np.clip(out[f"obj_{s}"][0, :, 0], 0, 1))
            for i in np.flatnonzero(score > sure):
                r, c = divmod(int(i), n)
                b, k = out[f"bbox_{s}"][0, i], out[f"kps_{s}"][0, i].reshape(5, 2)
                bw, bh = float(np.exp(b[2]) * s), float(np.exp(b[3]) * s)
                rank = bw * bh * float(score[i]) ** 2          # the nearest person, not somebody behind
                if best is None or rank > best[0]:
                    best = (rank, {"x": ((c + b[0]) * s - bw / 2) * step, "y": ((r + b[1]) * s - bh / 2) * step, "w": bw * step, "h": bh * step,
                                   "sure": float(score[i]), "points": (k + (c, r)) * s * step})
        return best[1] if best else None


def turned(face: dict) -> tuple[float, float]:
    """(across, up-down): 0 across is straight at the camera, + is towards your own right. Up-down grows as you look down."""
    p = face["points"]
    eyes, mouth = (p[0] + p[1]) / 2, (p[3] + p[4]) / 2
    down = mouth - eyes
    tall = float(np.hypot(*down)) or 1.0
    down = down / tall                                         # along the face, so a tilted head counts as straight
    nose = p[2] - eyes
    return float(-(nose[0] * down[1] - nose[1] * down[0]) / tall), float((nose @ down) / tall)
