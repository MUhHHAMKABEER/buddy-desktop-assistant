"""Control Buddy from your phone, wherever you are.

This small web server listens on this laptop only (127.0.0.1). Tailscale, a private link between your own devices, brings it to
your phone with encryption; nothing is opened to the internet or to the Wi-Fi. On top of that every request is signed with a
code that only your laptop and your phone know, can be used once, and is valid for a minute.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import wave
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
MAX_SOUND = 1_300_000                    # 40 seconds of speech
_PHONE = r"(?: (?:to|with|up|all|my|the|your|this|new|a|i))* (?:cell ?|mobile )?(?:phone|iphone|mobile|i phone)s?"
_END = r"(?: (?:to (?:you|buddy|this laptop|the laptop|my laptop|my pc|the pc)|with (?:you|buddy)|again|please|now))*$"
_START = r"^(?:(?:can|could|will) (?:you|i|we) |please |i want to |i'd like to |let'?s |how (?:do|can) i |help me )*"
CONNECT = re.compile(_START + r"(?:connect|pair|link|set ?up)" + _PHONE + _END + r"|^(?:show )?(?:me )?(?:the |my )?(?:phone|qr) code(?: please)?$")
FORGET = re.compile(_START + r"(?:disconnect|unpair|unlink|forget|remove|block)" + _PHONE + r"(?: from (?:you|buddy|this laptop|the laptop|my laptop))?" + _END)


def load_code(new: bool = False) -> str:
    """The secret shared with your phone. A new one disconnects every phone."""
    path = HERE / ".env"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines() if path.exists() else []
    for line in lines:
        if not new and line.startswith("REMOTE_KEY=") and len(line) >= 27:
            return line.split("=", 1)[1].strip()
    code = "".join(secrets.choice(ALPHABET) for _ in range(16))
    path.write_text("\n".join([x for x in lines if not x.startswith("REMOTE_KEY=")] + [f"REMOTE_KEY={code}"]) + "\n", encoding="utf-8")
    return code


def siri_key(code: str) -> str:
    """The Shortcuts app can't sign, so it gets a key of its own, made from the code. It works for /siri only."""
    return hmac.new(code.encode(), b"siri", hashlib.sha256).hexdigest()[:40]


# ------------------------------------------------------------------ the private link
def _exe() -> str:
    return shutil.which("tailscale") or str(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tailscale/tailscale.exe")


def _sign_in_page() -> str:
    """The address where you sign in to Tailscale yourself. Empty if it gives none."""
    try:
        subprocess.Popen([_exe(), "login", "--timeout=600s"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError:
        return ""
    end = time.time() + 12
    while time.time() < end:
        time.sleep(0.7)
        found = re.search(r'"AuthURL": "(https://login\.tailscale\.com/[^"\s]+)"', _tailscale("status", "--json")[1])
        if found:
            return found.group(1)
    return ""


def _tailscale(*args: str, wait: float = 15) -> tuple[int, str]:
    exe = _exe()
    if not Path(exe).exists():
        return -1, ""
    try:
        r = subprocess.run([exe, *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=wait,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        return r.returncode, r.stdout + r.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(getattr(e, "stdout", "") or "")


def link(port: int) -> tuple[str, str]:
    """("ok", address) or ("missing" | "signin" | "off" | "allow" | "failed", a page to open or what Tailscale said)."""
    code, out = _tailscale("status", "--json")
    if code == -1:
        return "missing", ""
    try:
        now = json.loads(out[out.index("{"):])
    except ValueError:
        return "failed", out[:300]
    if now.get("BackendState") in ("NoState", "Starting"):                      # its service waits for its app, which isn't open
        try:
            subprocess.Popen(["explorer.exe", str(Path(_exe()).with_name("tailscale-ipn.exe"))])
        except OSError:
            pass
        end = time.time() + 20
        while time.time() < end and now.get("BackendState") in ("NoState", "Starting"):
            time.sleep(1)
            out = _tailscale("status", "--json")[1]
            now = json.loads(out[out.index("{"):]) if "{" in out else now
    if now.get("BackendState") != "Running":
        return ("signin", _sign_in_page()) if now.get("BackendState") == "NeedsLogin" else ("off", "")
    name = str((now.get("Self") or {}).get("DNSName") or "").rstrip(".")
    code, out = _tailscale("serve", "--bg", str(port), wait=20)                 # only for your own devices, never public
    if code != 0:
        ask = re.search(r"https://login\.tailscale\.com/\S+", out)
        return ("allow", ask.group(0)) if ask else ("failed", out[:300])
    return ("ok", f"https://{name}") if name else ("failed", "no name")


# ------------------------------------------------------------------ the server
def read_sound(body: bytes) -> np.ndarray:
    """A 16 kHz, one channel, 16 bit wav, as the page sends it."""
    with wave.open(io.BytesIO(body), "rb") as w:
        if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, 16000):
            raise ValueError("wrong kind of sound")
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768


def write_sound(a: np.ndarray, rate: int) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(rate))
        top = max(float(np.abs(a).max()) if len(a) else 0.0, 1e-4)
        w.writeframes((a * min(1.0, 0.95 / top) * 32767).astype("<i2").tobytes())
    return out.getvalue()


def icon() -> bytes:
    """Two eyes on black, for the iPhone's home screen."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (720, 720), "#000000")
    d = ImageDraw.Draw(im)
    for x in (246, 404):
        d.rounded_rectangle((x, 255, x + 70, 465), 35, fill="#FFFFFF")
    out = io.BytesIO()
    im.resize((180, 180), Image.LANCZOS).save(out, "PNG")
    return out.getvalue()


class Remote:
    def __init__(self, code: str, on_say, on_stop, status, speech, port: int = 8765, log=print) -> None:
        self.code, self.on_say, self.on_stop, self.status, self.speech, self.port, self.log = code, on_say, on_stop, status, speech, port, log
        self.items: deque = deque(maxlen=60)
        self.count, self.start_id = 0, secrets.token_hex(4)          # start_id: the page sees that Buddy was restarted
        self.nonces: dict[str, float] = {}
        self.wrong: list[float] = []
        self.news = threading.Condition()
        self.sounds: dict[int, bytes] = {}

    def new_code(self, code: str) -> None:
        with self.news:
            self.code, self.sounds = code, {}
            self.items.clear()
            self.news.notify_all()

    def note(self, text: str, me: bool = False, speak: bool = False, rows: list[str] | None = None, private: bool = False) -> int:
        with self.news:
            self.count += 1
            self.items.append({"id": self.count, "text": text, "me": me, "speak": speak, "rows": rows or [], "private": private, "at": time.time()})
            self.news.notify_all()
            return self.count

    def stir(self) -> None:
        """His state changed: tell the phone now."""
        with self.news:
            self.news.notify_all()

    def locked(self) -> bool:
        self.wrong = [t for t in self.wrong if time.time() - t < 300]
        return len(self.wrong) >= 10

    def check(self, path: str, headers, body: bytes) -> tuple[int, dict]:
        """(200, {}) when the request is signed with the code, is fresh and has not been seen before."""
        now = time.time()
        with self.news:
            if self.locked():
                return 429, {"error": "Too many wrong codes. Wait five minutes."}
            ts, nonce, sign = headers.get("X-Time", ""), headers.get("X-Nonce", ""), headers.get("X-Sign", "")
            want = hmac.new(self.code.encode(), "\n".join([path, ts, nonce]).encode() + b"\n" + body, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(want.encode(), sign.encode("utf-8", "replace")):
                self.wrong.append(now)
                return 401, {"error": "Wrong code."}
            if not ts.isdigit() or abs(now - int(ts)) > 60:            # the phone's clock differs: tell it ours
                return 401, {"error": "Try again.", "stale": True, "now": now}
            self.nonces = {n: t for n, t in self.nonces.items() if now - t < 130}
            if nonce in self.nonces or len(nonce) < 8:
                return 401, {"error": "Already used.", "stale": True}
            self.nonces[nonce] = now
        return 200, {}

    def poll(self, data: dict) -> dict:
        """Waits up to 20 seconds for something new, so answers arrive at once without asking all the time."""
        after, seen = int(data.get("after", 0)), data.get("state")
        if data.get("start") != self.start_id:
            after, seen = 0, None
        end, code = time.time() + 20, self.code
        with self.news:
            while self.count <= after and self.status() == seen and time.time() < end and code == self.code:
                self.news.wait(0.5)
            if code != self.code:
                raise PermissionError
            self.forget_private()
            return {"items": [{k: i[k] for k in ("id", "text", "me", "speak", "rows")} for i in self.items if i["id"] > after], "last": self.count, "start": self.start_id, "state": self.status()}

    def forget_private(self) -> None:
        """Mail, chats and the like are kept for three minutes, long enough to reach your phone."""
        old = {i["id"] for i in self.items if i["private"] and time.time() - i["at"] > 180}
        if old:
            self.items = deque((i for i in self.items if i["id"] not in old), maxlen=60)
            self.sounds = {n: s for n, s in self.sounds.items() if n not in old}

    def say(self, what) -> None:
        self.on_say(what)
        self.stir()

    def ask_and_wait(self, text: str, wait: float = 25) -> str:
        """For Siri: one question in, his answer out."""
        with self.news:
            before = self.count
        self.say(text)
        end = time.time() + wait
        with self.news:
            while time.time() < end:
                for i in self.items:
                    if i["id"] > before and i["speak"]:          # Siri's answers can show on a locked phone
                        return "That's private. Open my page on your phone to read it." if i["private"] else i["text"]
                self.news.wait(0.5)
        return "I'm still working on it. I'll show the answer on your laptop."

    def handle(self, path: str, body: bytes) -> tuple[bytes, str]:
        as_json = lambda x: (json.dumps(x).encode(), "application/json")
        if path == "/voice":
            self.say(read_sound(body))
            return as_json({})
        data = json.loads(body or b"{}")
        if path == "/say":
            text = str(data.get("text", "")).strip()[:500]
            if text:
                self.say(text)
            return as_json({})
        if path == "/stop":
            self.on_stop()
            self.stir()
            return as_json({})
        if path == "/speech":
            n = int(data.get("id", 0))
            if n not in self.sounds:
                text = next((i["text"] for i in self.items if i["id"] == n and i["speak"]), "")
                sound = self.speech(text[:600]) if text else None
                if sound is None:
                    return as_json({"none": True})
                self.sounds = {**dict(list(self.sounds.items())[-3:]), n: write_sound(*sound)}
            return self.sounds[n], "audio/wav"
        return as_json(self.poll(data))

    def start(self) -> None:
        remote, page, picture = self, HERE / "remote" / "page.html", icon()

        class Handler(BaseHTTPRequestHandler):
            timeout = 30
            protocol_version = "HTTP/1.1"
            server_version, sys_version = "Buddy", ""

            def log_message(self, *args) -> None:          # what you say never goes into a log from here
                pass

            def send(self, code: int, body: bytes, kind: str = "application/json") -> None:
                self.send_response(code)
                for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                             "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
                             "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; "
                                                        "media-src blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}.items():
                    self.send_header(k, v)
                if code >= 400:
                    self.send_header("Connection", "close")
                    self.close_connection = True
                self.end_headers()
                self.wfile.write(body)

            def ours(self) -> bool:
                """Only this laptop or your private link may ask, never a web page that points its name here."""
                host = (self.headers.get("Host") or "").split(":")[0].lower()
                return self.client_address[0] == "127.0.0.1" and (host in ("127.0.0.1", "localhost") or host.endswith(".ts.net"))

            def do_GET(self) -> None:
                path = self.path.split("?")[0]
                if not self.ours() or path not in ("/", "/icon.png"):
                    self.send(404, b"{}")
                elif path == "/":
                    self.send(200, page.read_bytes(), "text/html; charset=utf-8")
                else:
                    self.send(200, picture, "image/png")

            def do_POST(self) -> None:
                size = self.headers.get("Content-Length", "")
                if not self.ours() or self.path not in ("/say", "/poll", "/stop", "/voice", "/speech", "/siri") or not size.isdigit() \
                        or int(size) > (MAX_SOUND if self.path == "/voice" else 4000):
                    self.send(404, b"{}")
                    return
                body = self.rfile.read(int(size))
                try:
                    if self.path == "/siri":
                        with remote.news:
                            if remote.locked():
                                self.send(429, b'{"answer":"Too many wrong keys. Wait five minutes."}')
                                return
                            if not hmac.compare_digest(siri_key(remote.code).encode(), self.headers.get("X-Key", "").strip().encode("utf-8", "replace")):
                                remote.wrong.append(time.time())
                                self.send(401, b'{"answer":"The key in the shortcut is wrong."}')
                                return
                        text = str(json.loads(body or b"{}").get("text", "")).strip()[:500]
                        self.send(200, json.dumps({"answer": remote.ask_and_wait(text) if text else "I didn't hear anything."}).encode())
                        return
                    status, out = remote.check(self.path, self.headers, body)
                    if status != 200:
                        self.send(status, json.dumps(out).encode())
                        return
                    self.send(200, *remote.handle(self.path, body))
                except (ConnectionError, TimeoutError):           # the phone went away
                    self.close_connection = True
                except PermissionError:
                    self.send(401, b'{"error":"Wrong code."}')
                except (ValueError, TypeError, AttributeError, wave.Error, EOFError):
                    self.send(400, b'{"error":"Bad request."}')
                except Exception as e:
                    remote.log(f"Phone link error: {type(e).__name__}: {e}")
                    self.send(500, b'{"error":"Something went wrong on the laptop."}')

        server = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
