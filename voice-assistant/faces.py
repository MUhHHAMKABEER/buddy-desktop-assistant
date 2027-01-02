"""Whose face is it: compares a photo with the faces you taught him. Everything stays on this laptop; only 128 numbers for each look are kept.

Model: SFace (OpenCV, Apache 2.0). It is a good guess, not a lock: a photo of you can fool it."""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path

import numpy as np

MODEL = Path(__file__).resolve().parent / "models" / "sface" / "face_recognition_sface_2021dec.onnx"
SAME = 0.363                                                    # the makers' own line for "the same person" (cosine)
MOST = 24                                                       # looks kept for each person
PLACES = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]])      # where the five points belong

_NAME = r"(?P<who>(?!(?:me|him|her|it|you|them|not|an?|the|who|what|why|how|when|where|someone|somebody|nobody|all|so|very|really|too|just|my|your|our|his|their|it's|no|yes|okay|ok|enough|right|wrong|true|false|it|good|great|nice|fine|cool|awesome|amazing|perfect|better|best|bad|worse|funny|weird|strange|correct|interesting|beautiful|ugly|crazy|done|everything|nothing|something|stupid|annoying|scary|blurry|dark|old|new|last|first|yesterday|today|unknown|on|in|at|from|for|about|to|because)\b)[a-z][a-z'-]+(?: [a-z][a-z'-]+)?)"
LEARN = re.compile(r"(?:remember|learn|save|scan|register|recogni[sz]e|memori[sz]e|store|know) (?:my face|what i look like|how i look)(?: now| again| please)?|(?:this is|that's|that is) my face|(?:can you )?recogni[sz]e me")
THAT = re.compile(rf"(?:(?:no )?(?:that|this|it)(?: one)?(?:'s| is| was)|(?:the )?(?:last|unknown) (?:one|person|face|photo)(?: who (?:unlocked|used) (?:it|my laptop|the laptop))? (?:is|was)) (?:(?P<me>me|myself)|(?:my (?:friend|brother|sister|cousin|father|mother|uncle|roommate) )?{_NAME})")
FORGET = re.compile(r"(?:forget|delete|remove|erase) (?:(?P<all>all (?:the )?|every )faces?|(?P<my>my) face|(?P<who>[a-z][a-z' -]+?)(?:'s|s)? face)")


def straight(rgb: np.ndarray, points: np.ndarray) -> np.ndarray:
    """The face turned and sized to 112 x 112, eyes, nose and mouth where the model expects them."""
    from PIL import Image
    src, dst = np.asarray(points, float), PLACES
    a, b = src - src.mean(0), dst - dst.mean(0)
    u, s, v = np.linalg.svd(b.T @ a / 5)
    flip = np.diag([1.0, np.sign(np.linalg.det(u) * np.linalg.det(v))])
    turn = u @ flip @ v
    size = np.trace(np.diag(s) @ flip) / a.var(0).sum()
    back = np.linalg.inv(np.vstack([np.column_stack([size * turn, dst.mean(0) - size * turn @ src.mean(0)]), [0, 0, 1]]))
    return np.asarray(Image.fromarray(rgb, "RGB").transform((112, 112), Image.AFFINE, back[:2].ravel(), Image.BILINEAR))


class Faces:
    def __init__(self, book: Path, log=print, net=None, finder=None) -> None:
        self.book, self.log, self.net, self.finder, self.lock = book, log, net, finder, threading.Lock()
        try:
            self.people: dict[str, list] = json.loads(book.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.people = {}

    def save(self) -> None:
        self.book.parent.mkdir(parents=True, exist_ok=True)
        new = self.book.with_suffix(".new")
        new.write_text(json.dumps(self.people), encoding="utf-8")
        new.replace(self.book)

    def look(self, rgb: np.ndarray) -> np.ndarray | None:
        """128 numbers for the largest face in the picture."""
        import eye
        with self.lock:
            if self.net is None:
                import onnxruntime as ort
                o = ort.SessionOptions()
                o.intra_op_num_threads = o.inter_op_num_threads = 1
                o.enable_cpu_mem_arena, o.log_severity_level = False, 3
                self.net = ort.InferenceSession(str(MODEL), o, providers=["CPUExecutionProvider"])
            self.finder = self.finder or eye.Finder()
            face = self.finder.find(rgb.mean(axis=2).astype(np.uint8))
            if not face or face["sure"] < 0.7 or face["w"] < 40:
                return None
            x = straight(rgb, face["points"]).astype(np.float32).transpose(2, 0, 1)[None]
            v = self.net.run(None, {self.net.get_inputs()[0].name: x})[0][0]
        return v / (np.linalg.norm(v) or 1)

    def rest(self) -> None:
        """Both models out of memory: they are needed a few times a day."""
        with self.lock:
            self.net = self.finder = None

    def who(self, v: np.ndarray | None) -> tuple[str, float]:
        """("me" | a name | "", how alike)"""
        best = ("", -1.0)
        for name, marks in self.people.items():
            m = np.mean(marks, axis=0)
            alike = float(v @ m / (np.linalg.norm(m) or 1)) if v is not None else -1.0
            if alike > best[1]:
                best = name, alike
        return best if best[1] >= SAME else ("", best[1])

    def learn(self, name: str, marks: list) -> None:
        self.people[name] = (self.people.get(name, []) + [[round(float(x), 5) for x in v] for v in marks])[-MOST:]
        self.save()

    def forget(self, name: str | None) -> int:
        gone = list(self.people) if name is None else [n for n in self.people if n.lower() == name.lower()]
        for n in gone:
            del self.people[n]
        if gone:
            self.save()
        return len(gone)
