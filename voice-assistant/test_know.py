"""What he knows about the computer, and that he knows himself.  Run: .venv\\Scripts\\python.exe -u test_know.py [ask]"""
import sys
import tempfile
from pathlib import Path

import know

bad = total = 0


def check(name, ok, detail=""):
    global bad, total
    total += 1
    if not ok:
        bad += 1
        print(f"WRONG  {name}  {detail}")


k = know.Know()
k._himself()
k.things = [dict(name=n, kind=t, about=a, where=w, me=m) for n, t, a, w, m in (
    ("voice-assistant", "project", "Voice Assistant", "AGENT in Desktop", True), ("buddy-desktop-assistant", "GitHub repository", "A tiny talking desktop robot", "github.com/someone", True),
    ("paperbag", "project", "3 Python files", "AGENT in Desktop", False), ("codecheck-lite", "GitHub repository", "Code review for Python", "github.com/someone", False),
    ("Computer Networks Lab", "folder", "folders: Lab Manuals", "Desktop", False), ("tableapp", "project", "TableApp. Smart Restaurant System", "web Proj in Desktop", False), ("film", "folder", "3 videos", "Desktop", False))]
k.repo = k.repo or "someone/buddy-desktop-assistant"
k.mine |= {"buddydesktopassistant"}
for title in (f"{k.repo}: A tiny talking desktop robot - Google Chrome", "buddy-desktop-assistant/notch.py at main - Google Chrome", "voice-assistant - File Explorer", "buddy.py - voice-assistant - Visual Studio Code"):
    check(f"himself: {title}", "you" in k.about_title(title), k.about_title(title))
for title in ("Buddy Holly - Everyday - YouTube", "talkvalue/Buddi: a notch companion - Google Chrome", "Gmail - Google Chrome", "New Tab - Google Chrome", "film review - Google Chrome"):
    check(f"not himself: {title}", k.about_title(title) == "", k.about_title(title))
check("your own project", "Smart Restaurant" in k.about_title("TableApp - localhost:3000 - Google Chrome"))
for q, want in (("what is the paper bag folder", "paperbag"), ("what is codecheck lite about", "codecheck-lite"), ("tell me about tableapp", "tableapp"), ("what is the table app project", "tableapp"), ("where is my computer networks lab folder", "Computer Networks Lab"),
                ("what is the paper back project", "paperbag"), ("what's buddy desktop assistant", "buddy-desktop-assistant")):
    got = [x["name"] for x in k.find(q)]
    check(q, got[:1] == [want], got)
for q in ("what is the capital of france", "tell me a joke", "what time is it", "how are you", "open chrome"):
    check(f"nothing of his: {q}", not k.find(q), [x["name"] for x in k.find(q)])
check("all projects", all(n in k.facts("what projects do I have on my laptop") for n in ("paperbag", "tableapp")))
check("the machine", "memory" in k.facts("how much ram does this laptop have") and "screen" in k.facts("what laptop is this"))
check("always himself", "You are Buddy" in k.facts("tell me a joke"))
check("short", len(k.facts("tell me a joke")) < 700, len(k.facts("tell me a joke")))
with tempfile.TemporaryDirectory() as d:
    p = Path(d)
    (p / "README.md").write_text("# My App\n![x](y)\n\nA [small](http://a.b) tool that **sorts** photos. More here.\n", encoding="utf-8")
    check("readme", know.describe(p, ["README.md"]) == "My App. A small tool that sorts photos", know.describe(p, ["README.md"]))
    (p / "package.json").write_text('{"description": "a shop"}', encoding="utf-8")
    check("package", know.describe(p, ["package.json"]) == "a shop")
check("contents", know.contents(["a.pdf", "b.pdf", "c.docx"], ["Labs", "node_modules", "passwords"]) == "2 PDFs, 1 Word documents; folders: Labs", know.contents(["a.pdf", "b.pdf", "c.docx"], ["Labs", "node_modules", "passwords"]))
print(f"{total - bad}/{total} passed")

if "ask" in sys.argv:                                            # a few real questions (uses the free online limit)
    import json
    import ai
    import planner
    cfg = json.loads(Path("config.json").read_text(encoding="utf-8"))
    k = know.Know(); k.look()
    windows = f"- window, in front: Chrome: {k.repo}: A tiny talking desktop robot for Windows - Google Chrome ({k.about_title(k.repo)})\n- window, behind: Claude: Claude"
    for q in ("what is this github page open in chrome", "what projects am I working on", "what is the sample project folder", "what laptop do I have"):
        print(q, "->", ai.ask(q, [], cfg, windows, knows=k.facts(q))[1])
    for q in ("hope you get up", "he should be sensitive all the time and I have to call him three times", "bring crime back to the original screen", "appear on both screen", "what is the codecheck folder"):
        print(q, "->", planner.plan(q, cfg, (), k.facts(q) + "\n" + windows))
