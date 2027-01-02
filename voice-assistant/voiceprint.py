"""Whose voice is it? A small network (WeSpeaker ResNet34, CC BY 4.0) turns speech into 256 numbers; the same person gives nearly the same ones.

Runs on this laptop only. What is kept of your voice are those numbers (voice.json), never a recording."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
MODEL = HERE / "models" / "speaker" / "wespeaker_en_voxceleb_resnet34_LM.onnx"
FILE = HERE / "voice.json"
RATE = 16000
LEN, HOP, FFT, MELS = 400, 160, 512, 80


def _mel() -> np.ndarray:
    """80 filters from 20 Hz to 8 kHz, the way Kaldi makes them (the network was trained on those)."""
    mel = lambda f: 1127.0 * np.log(1.0 + np.asarray(f, dtype=np.float64) / 700.0)
    low, high = mel(20.0), mel(RATE / 2)
    step = (high - low) / (MELS + 1)
    at = mel(np.arange(FFT // 2) * RATE / FFT)
    left = low + np.arange(MELS)[:, None] * step
    up, down = (at - left) / step, (left + 2 * step - at) / step
    return np.pad(np.maximum(0.0, np.minimum(up, down)), ((0, 0), (0, 1))).astype(np.float32)


_BANK, _WINDOW = _mel(), (0.54 - 0.46 * np.cos(2 * np.pi * np.arange(LEN) / (LEN - 1))).astype(np.float32)


def features(a: np.ndarray) -> np.ndarray:
    """Log mel energies, 100 rows a second."""
    a = np.asarray(a, dtype=np.float32) * 32768.0
    if len(a) < LEN:
        return np.zeros((0, MELS), dtype=np.float32)
    rows = np.lib.stride_tricks.sliding_window_view(a, LEN)[::HOP].copy()
    rows -= rows.mean(axis=1, keepdims=True)
    rows = np.concatenate([rows[:, :1] * (1 - 0.97), rows[:, 1:] - 0.97 * rows[:, :-1]], axis=1) * _WINDOW
    power = np.abs(np.fft.rfft(rows, FFT)) ** 2
    return np.log(np.maximum(power.astype(np.float32) @ _BANK.T, 1.1920929e-07))


def speech(a: np.ndarray) -> np.ndarray:
    """Only where someone speaks: silence and the room say nothing about who it is."""
    n = len(a) // HOP
    if n < 10:
        return a[:0]
    loud = np.sqrt(np.mean(a[:n * HOP].reshape(n, HOP) ** 2, axis=1))
    floor, top = np.percentile(loud, 10), np.percentile(loud, 95)
    on = loud > max(floor * 1.8 if top > 4 * floor else 0.0, top * 0.12)
    on = np.convolve(on, np.ones(15), "same") > 0           # keep the soft ends of words
    return a[:n * HOP].reshape(n, HOP)[on].ravel()


class Print:
    """The network, loaded when first needed."""

    def __init__(self, path: Path = MODEL) -> None:
        self.path, self.net, self.lock = path, None, threading.Lock()

    def ready(self) -> bool:
        return self.path.is_file()

    def of(self, a: np.ndarray) -> tuple[np.ndarray | None, float]:
        """(256 numbers of length 1, seconds of speech they were made from)"""
        a = speech(np.asarray(a, dtype=np.float32).ravel())
        long = len(a) / RATE
        f = features(a[:RATE * 12])
        if len(f) < 30:
            return None, long
        with self.lock:
            if self.net is None:
                import onnxruntime as ort
                how = ort.SessionOptions()
                how.intra_op_num_threads, how.inter_op_num_threads = 2, 1
                self.net = ort.InferenceSession(str(self.path), how, providers=["CPUExecutionProvider"])
            e = self.net.run(None, {"feats": (f - f.mean(axis=0))[None].astype(np.float32)})[0][0]
        return e / (np.linalg.norm(e) + 1e-9), long
