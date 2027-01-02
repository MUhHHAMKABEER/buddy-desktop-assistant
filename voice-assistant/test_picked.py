"""Questions about marked or copied text. Nothing is copied or sent."""
import sys
import commands, picked as p
ok = bad = 0
def check(what, got, want=True):
    global ok, bad
    if got == want: ok += 1
    else: bad += 1; print("FAIL ", what, "\n      got", got, "\n      want", want)
N = commands.normalize
SAY = {"this": ("what does this mean?", "What does it mean?", "tell me what this means", "explain this", "explain this to me in simple words", "what is this word", "what is this", "who is this", "is this correct", "what does that sentence mean", "can you explain this paragraph", "what's the meaning of this word", "tell me what it is", "tell me what this is", "what does this say", "answer this", "explain it in urdu", "what does this error mean", "tell me about this"),
       "marked": ("what does the selected text mean", "explain the selected text", "what is the text I selected", "tell me about what I selected", "explain what I highlighted", "what did I select is the text I selected polite"[18:], "tell me what I selected means"[:0] or "what does the text that I selected mean", "explain the highlighted part", "how many words are in the selected text"),
       "copied": ("what does the text I copied mean", "explain what I copied", "what does what I copied mean", "explain the copied text", "is the text I copied correct"),
       "tell": ("what did I copy", "what did I just copy?", "tell me what I copied", "read what I copied", "what have I copied", "what's on my clipboard", "what is in my clipboard", "read my clipboard"),
       None: ("what does the word gravity mean", "what does photosynthesis mean", "explain gravity", "copy this", "select all", "what is the time", "open this", "close this", "what is my name", "what does my project document say", "fix the grammar", "translate this to Urdu", "summarise this", "save what I copied as my address",
              "keep what I copied", "show my shelf", "how do I select text in word", "what is this song", "what is this laptop", "who is Alan Turing", "explain the lecture", "what is that on my screen", "read this aloud", "show my clipboard history", "what files did I copy")}
for want, all_ in SAY.items():
    for s in all_: check(s, p.wanted(N(s)), want)
for s in ("Tr0ub4dor&3xyz", "gsk" + "_abcDEF1234567890abcd", "4111 1111 1111 1111", "-----BEGIN RSA PRIVATE KEY-----", "P@ssw0rd2024", "xK9#mQ2$vL"): check("secret: " + s[:5], p.secret(s))
for s in ("photosynthesis", "Hello there, how are you?", "https://example.com/A1b2C3", "someone@example.com", "getElementById", "WebSocket2", "C:\\Users\\Public\\a1B.txt", "Meeting at 5", "0300-1234567"): check("no secret: " + s, p.secret(s), False)
class B(p.Picked):
    cfg = {}
    def __init__(s, marked): s.marked, s.out, s.asked = marked, [], []
    def selection(s): return s.marked
    def reply(s, t, **k): s.out.append(t)
    def background(s, w, do): do()
    def _about(s, q, w): s.asked.append((q, w))
def ask(b, s): return b.picked_request(s, N(s))
b = B("entropy"); check("about what is marked", (ask(b, "What does this mean?"), b.asked), (True, [("What does this mean?", "entropy")]))
b = B(""); check("nothing marked: an ordinary question", (ask(b, "what does it mean"), b.out), (False, []))
check("named, but nothing marked: says so", (ask(b, "explain the selected text"), "Nothing is selected" in b.out[-1]), (True, True))
check("terminal", (ask(B(None), "explain this")), False)
b = B("P@ssw0rd2024"); ask(b, "what is this"); check("password: not read, not sent", (b.asked, "password" in b.out[-1]), ([], True))
p.pyperclip = type("C", (), {"paste": staticmethod(lambda: "Milk and eggs")}); b = B(""); ask(b, "what did I copy"); check("copied", b.out, ["You copied: Milk and eggs"])
p.pyperclip.paste = staticmethod(lambda: "word " * 100); ask(b, "what did I copy"); check("long: what it is about", len(b.asked), 1)
p.pyperclip.paste = staticmethod(lambda: ""); ask(b, "what did I copy"); check("nothing copied", "haven't copied" in b.out[-1])
print(f"{ok}/{ok + bad} passed"); sys.exit(bool(bad))
