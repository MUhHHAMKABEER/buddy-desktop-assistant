"""Urdu and Roman Urdu: noticing it, its sounds, and joined letters.  Run: .venv\\Scripts\\python.exe -u test_urdu.py"""
import json
import unicodedata

import numpy as np

import urdu as u

bad = total = 0


def check(name, got, want):
    global bad, total
    total += 1
    if got != want:
        bad += 1
        print(f"WRONG  {name}: got {got!r}, wanted {want!r}")


for t in ("kal milte hain", "kya kar rahe ho bhai", "ok theek hai", "acha", "nahi yaar", "meeting kal hogi", "assignment submit kar di hai yaaaar", "mujhe abhi pata chala", "sir ne kaha hai class nahi hogi", "Kahan ho tum?",
          "bhai notes bhej do please", "shukriya", "aaj ka lecture kis ne liya tha", "zindagi bohat mushkil hai", "main ghar ja raha hun", "assalam o alaikum", "haan theek", "aap kab aa rahe hain"):
    check(f"Roman Urdu: {t}", u.kind(t), "roman")
for t in ("Are you coming to the party tonight", "he is in or out", "Ok", "Thanks bro", "I have to do main class", "send me the file", "who is this", "Sam don", "good morning sir", "see you at 5", "A photo.", "the log is in the app",
          "You have 5 WhatsApp messages.", "While you were away you got 1 WhatsApp message.", "A message in Urdu came in.", "Your battery is at 20 percent. Please plug in the charger.", "Your Claude session opinion is finished.", "Okay, I'll wear the colours of your videos.",
          "to be or not to be", "me and him are in the lab", "do it or die", "Hi Sara, he has done a test", "", "123", "😂", "class is off tomorrow", "It's 1:42 PM.", "please tell him to pay in the app", "the main bus is late", "I ate at the bar", "so is he", "Say hi to him"):
    check(f"not Urdu: {t}", u.kind(t), None)
check("script", u.kind("کل ملتے ہیں"), "script")
check("script with an English word", u.kind("کل meeting ہے، سب آ جائیں"), "script")

check("sentences", u.parts("Kal milte hain. Theek hai?"), ["[[kˈʌl mˈɪlteː hẽ.]]", "[[ʈʰˈiːk hɛ?]]"])
check("number", u.parts("5 baje"), ["[[pˈãːc bʌɟˈeː.]]"])
check("long number, one by one", u._number("0345"), "tˈiːn cˈaːr pˈãːc" if False else " ".join(u._ONES[int(d)] for d in "0345"))
check("stretched word", u.sound("yaaaar"), u.sound("yaar"))
check("unknown word has one beat", u.sound("zindagi").count("ˈ"), 1)
check("script goes as it is", u.parts("کل ملتے ہیں۔ ٹھیک ہے؟"), ["کل ملتے ہیں۔", "ٹھیک ہے؟"])
check("only signs", u.parts("!!! ..."), [])

# joined letters, right to left
names = lambda s: [unicodedata.name(c).replace("ARABIC LETTER ", "").replace("ARABIC LIGATURE ", "") for c in s]
check("bab", names(u.visual("باب")), ["BEH ISOLATED FORM", "ALEF FINAL FORM", "BEH INITIAL FORM"])
check("lam alif", names(u.visual("سلام")), ["MEEM ISOLATED FORM", "LAM WITH ALEF FINAL FORM", "SEEN INITIAL FORM"])
check("Urdu letters", names(u.visual("ہے")), ["YEH BARREE FINAL FORM", "HEH GOAL INITIAL FORM"])
check("number and English keep their order", u.visual("شام 25 gate (2)").startswith("("), True)
check("25 stays 25", "25 gate" in u.visual("شام 25 gate"), True)
check("English untouched", u.visual("Hello (you) 5"), "Hello (you) 5")

v = u.UrduVoice(lambda *_: None)
if v.there:
    ids = json.loads(u.MODEL.with_suffix(".onnx.json").read_text(encoding="utf-8"))["phoneme_id_map"]
    every = (*u.WORDS.values(), *u.MIXED.values(), *u._ONES, *u._TENS.values(), *(s for _, s in u._SOUNDS))
    check("the voice knows every sound", {c for w in every for c in unicodedata.normalize("NFD", w) if c not in ids}, set())
    for t in ("kal milte hain bhai", "کل ملتے ہیں"):
        a = np.concatenate(list(v.pieces(t, 24000)))
        check(f"makes sound: {t}", 0.5 < len(a) / 24000 < 4 and np.abs(a).max() > 0.5, True)
else:
    check("without the voice file nothing breaks", list(v.pieces("kal milte hain", 24000)), [])
    print("(the Urdu voice is not on this laptop yet)")
print(f"{total - bad}/{total} passed")
