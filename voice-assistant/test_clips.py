"""What you copied: the real Windows clipboard, but a private one (a window station of its own), so yours is never touched. Then the sentences and the card."""
import ctypes, io, os, sys, time, types
u, k32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32")
u.CreateWindowStationW.restype = u.CreateDesktopW.restype = u.GetProcessWindowStation.restype = ctypes.c_void_p
u.SetProcessWindowStation.argtypes = u.SetThreadDesktop.argtypes = [ctypes.c_void_p]; before = u.GetProcessWindowStation()
station = u.CreateWindowStationW(None, 0, 0x37F, None); alone = bool(station and u.SetProcessWindowStation(station)); desk = alone and u.CreateDesktopW("t", None, None, 0, 0x1FF, None); alone = bool(alone and desk and u.SetThreadDesktop(desk))
if alone:                                                     # really another one, by its name; what an earlier run left there goes
    b = ctypes.create_unicode_buffer(99); u.GetUserObjectInformationW(ctypes.c_void_p(u.GetProcessWindowStation()), 2, b, 198, None); alone = bool(b.value) and b.value.lower() != "winsta0"
    if alone and u.OpenClipboard(None): u.EmptyClipboard(); u.CloseClipboard()
from PIL import Image
import cards, clips as c, commands, home, paster
ok = bad = 0
def check(what, got, want=True):
    global ok, bad
    if got == want: ok += 1
    else: bad += 1; print("FAIL ", what, "\n      got", got, "\n      want", want)
logs, app = [], ["Chrome"]
L = c.Clips(logs.append, lambda: app[0])
if not alone: print("no private clipboard here: the real reading is left out")
else:
    import pyperclip
    check("it is empty, so not yours", u.CountClipboardFormats(), 0)
    def copy(x, name="Chrome"): app[0] = name; c.write(x) if isinstance(x, dict) else pyperclip.copy(x); L.look(); return [c.title(y) for y in L.list]
    def raw(text, mark, data):
        """Text with a mark next to it, as password managers do."""
        with c._open(c.u.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, None, None, None, None)):
            u.EmptyClipboard()
            for kind, b in ((13, (text + "\0").encode("utf-16-le")), (c._format(mark), data)):
                h = c.k32.GlobalAlloc(2, len(b)); ctypes.memmove(c.k32.GlobalLock(h), b, len(b)); c.k32.GlobalUnlock(h); c.u.SetClipboardData(kind, h)
        L.look(); return len(L.list)
    L.look(); check("nothing copied", L.list, [])
    check("a text", copy("  hello\r\n  there  "), ["hello there"]); check("where it came from", L.list[0]["app"], "Chrome"); check("the text itself is kept as it was", L.list[0]["text"], "  hello\r\n  there  ")
    check("a link", (copy("https://example.com/a?b=1"), L.list[0]["kind"]), (["https://example.com/a?b=1", "hello there"], "link")); check("Urdu and signs", copy("سلام 👋 é", "Word")[0], "سلام 👋 é")
    check("the same again goes up, no second one", (copy("  hello\r\n  there  ", "Notepad"), L.list[0]["app"]), (["hello there", "سلام 👋 é", "https://example.com/a?b=1"], "Chrome"))
    pic = Image.new("RGB", (320, 200), "#204060"); pic.putpixel((5, 5), (255, 0, 0)); b = io.BytesIO(); pic.save(b, "PNG"); check("a picture", copy({"kind": "picture", "png": b.getvalue()}, "Snipping Tool")[0], "Picture, 320 x 200")
    got = Image.open(io.BytesIO(L.list[0]["png"])); check("... every point of it", (got.getpixel((5, 5)), got.getpixel((100, 100)), L.list[0]["small"].size), ((255, 0, 0), (32, 64, 96), (240, 150)))
    files = [os.path.abspath("clips.py"), os.path.abspath("README.md")]; check("files", (copy({"kind": "files", "paths": files}, "File Explorer")[0], L.list[0]["paths"]), ("clips.py and 1 more", files)); n = len(L.list)
    for secret in ("Tr0ub4dor&3xY", "sk-abcdefghijklmnop1234567890", "4111 1111 1111 1111"): pyperclip.copy(secret); L.look(); check(f"looks like a secret: left out ({secret[:3]}...)", len(L.list), n)
    check("marked by a password manager", (raw("plain words", "ExcludeClipboardContentFromMonitorProcessing", b"\1\0\0\0"), raw("plain words", "Clipboard Viewer Ignore", b"\1"), raw("plain words", "CanIncludeInClipboardHistory", bytes(4))), (n, n, n)); check("allowed by the app", raw("plain words", "CanIncludeInClipboardHistory", b"\1\0\0\0"), n + 1); n += 1
    with c.own(): pyperclip.copy("typed by Buddy"); L.look()
    L.look(); check("what he types for you is not yours", len(L.list), n); time.sleep(0.65); pyperclip.copy("after that"); L.look(); check("afterwards he looks again", c.title(L.list[0]), "after that"); n += 1
    keys = []; paster._kb = types.SimpleNamespace(press=keys.append, release=lambda k: None); paster.paste_text("dictated words"); L.look(); check("dictation leaves no trace, and your clipboard is back", (len(L.list), pyperclip.paste(), len(keys)), (n, "after that", 2)); time.sleep(0.65)
    L.on = False; pyperclip.copy("while it is off"); L.look(); check("switched off", len(L.list), n); L.on = True; L.look(); check("... and that one stays out", len(L.list), n)
    copy("   \n "); check("only spaces", len(L.list), n); copy("x" * 200_001); check("a whole book", len(L.list), n); at = time.perf_counter(); [L.look() for _ in range(1000)]; check("looking costs nothing", time.perf_counter() - at < 0.05)
    for i in range(40): L.add({"kind": "text", "text": f"t{i}", "app": ""})
    check("30 at most", (len(L.list), c.title(L.list[0])), (30, "t39"))
    for i in range(12): L.add({"kind": "picture", "png": bytes([i]), "size": (1, i), "small": None, "app": ""})
    check("8 pictures at most", sum(x["kind"] == "picture" for x in L.list), 8); check("nothing of it in the log", logs, [])
    u.SetThreadDesktop.restype = ctypes.c_bool
# ---- what you can say
class B(c.Copied):
    def __init__(s, *have): s.clips = c.Clips(logs.append); s.mem, s.shown, s.out, s.undos, s.pasted, s.expect, s.pending = {}, [], [], [], [], None, None; s.ui = types.SimpleNamespace(set=lambda **q: s.shown.append(q)); [s.clips.add({"app": "Chrome", **x}) for x in have]
    def remember(s, **q): s.mem.update(q)
    def reply(s, t, **q): s.out.append(t)
    def _paste(s, x): s.pasted.append(x and c.title(x))
T = lambda x, **k: {"kind": "link" if x.startswith("http") else "text", "text": x, **k}
HAVE = [T("oldest"), T("https://old.example"), {"kind": "picture", "png": b"1", "size": (9, 9), "small": None}, T("about the budget", app="Word"), T("https://new.example"), T("newest")]
written = []; c.write = lambda x: written.append(c.title(x))
def say(t): b = B(*HAVE); written.clear(); took = b.clip_request(t, commands.normalize(t)); return b, took
for t, want in {"Paste the second one": "https://new.example", "paste number 3": "about the budget", "paste the 4th one": "Picture, 9 x 9", "paste the last link I copied": "https://new.example", "paste the second link": "https://old.example", "please paste the previous one": "https://new.example", "paste what I copied before": "https://new.example", "paste the last picture": "Picture, 9 x 9",
                "paste the one before": "https://new.example", "paste the picture I copied": "Picture, 9 x 9", "insert the last thing I copied here": "newest", "paste the third thing": "about the budget", "paste it": None, "paste": None, "paste what I copied": None}.items(): b, took = say(t); check(t, (took, b.pasted, b.out), (True, [want], []))
for t, want in {"copy the last link again": "https://new.example", "copy number 2 again": "https://new.example", "give me back the second one": "https://new.example", "get the picture I copied": "Picture, 9 x 9"}.items(): b, took = say(t); check(t, (written, b.out), ([want], ["Copied."]))
for t in ("Show my clipboard", "show me my clipboard history", "clipboard history", "what did I copy today", "show everything I copied", "what have I copied so far", "open the clipboard", "show me what I copied earlier"): b, took = say(t); check(t, took and b.shown[-1]["sheet"]["title"], "Copied")
for t, n in {"find the link I copied from Chrome": 2, "find what I copied about the budget": 1, "what did I copy from Word": 1, "find the picture I copied from Chrome": 1, "find what I copied about cats": 0}.items(): b, took = say(t); check(t, len(b.shown[-1]["sheet"]["clips"]["found"]) if b.shown else 0, n)
b, _ = say("paste number 9"); check("there aren't that many", (b.pasted, b.out), ([], ["I only have 6 of those."])); b, _ = say("paste the last file I copied"); check("none of that kind", b.pasted, [])
b, _ = say("Clear my clipboard history"); check("cleared", b.clips.list, []); b.undos[-1](); check("undo", len(b.clips.list), 6); b, _ = say("forget what I just copied"); check("forget the newest", c.title(b.clips.list[0]), "https://new.example")
b, _ = say("stop keeping what I copy"); check("off: list empty, remembered", (b.clips.on, b.clips.list, b.mem), (False, [], {"clips_off": True})); b.clip_request("", "remember what i copy"); check("on again", (b.clips.on, b.mem), (True, {"clips_off": False})); b = B(); b.clip_request("", "show my clipboard"); check("nothing yet", "Nothing yet" in b.out[0])
for t in ("what did I copy", "what does the text I copied mean", "save what I copied as my address", "keep what I copied", "read my clipboard", "copy this", "copy the file to my desktop", "paste the text into word", "open the second one", "show my shelf", "find my files about the budget", "show the last screenshot", "forget it", "the second one", "stop", "clear my shelf", "delete the last one from my list", "give me the news", "insert a table", "number 3", "what is copying"):
    b, took = say(t); check(f"not for the list: {t}", (took, b.pasted, b.shown), (False, [], []))
b = B(*HAVE); b.pending = 1; check("a question of his is open", b.clip_request("", "paste it"), False)
# ---- the card
for s in (1.0, 1.5, 2.25):
    P = lambda v: round(v * s)
    for n in (0, 1, 7, 20):
        b = B(*[T(f"{i} " + "a very long text without an end " * 9, app="Chrome") if i % 3 else {"kind": "picture", "png": bytes([i]), "size": (1920, 1080), "small": Image.new("RGB", (240, 135))} for i in range(n)]); sheet = b.clip_data(); rows = b.clip_rows(sheet["clips"])
        for page in range(3 if n == 20 else 1):
            sheet["page"] = page; p = cards.clips(P, rows, sheet, rows[0]["do"] if rows else None, None, home.WIDE); W, H = p["img"].size; shown = min(c.PAGE, len(rows) - page * c.PAGE)
            check(f"card {n} at {s}, page {page}", (len(p["hits"]), all(0 <= x0 < x1 <= W and 0 <= y0 < y1 <= H for (x0, y0, x1, y1), _ in p["hits"])), (2 * shown + bool(n) + (n > c.PAGE), True))
held = len(b.clips.list); r = b.clip_rows(sheet["clips"])[1]; r["off"](); check("the cross", len(b.clips.list), held - 1); check("... takes that one", all(x["do"] is not r["do"] for x in b.clip_rows(sheet["clips"]))); check("a row stays the same for the mouse", b.clip_rows(sheet["clips"])[0]["do"] is b.clip_rows(sheet["clips"])[0]["do"])
print(f"{ok}/{ok + bad} passed{'' if alone else ' (without the real clipboard)'}", flush=True); os._exit(bool(bad))
