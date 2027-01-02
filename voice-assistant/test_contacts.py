"""Contacts from a file, names that were heard wrongly, and PLAN-like names. Made-up people only; WhatsApp is not opened."""
import sys, tempfile, types
from pathlib import Path
import buddy, commands, contacts as C, hearing
ok = bad = 0
def check(what, got, want):
    global ok, bad
    if got == want: ok += 1
    else: bad += 1; print("FAIL ", what, "\n      got", got, "\n      want", want)
VCF = ("BEGIN:VCARD\r\nVERSION:3.0\r\nN:Plan;Mudassar;;;\r\nFN:Mudassar Plan\r\nTEL;type=CELL:0300 123-4567\r\nitem1.TEL:+44 7700 900123\r\nEND:VCARD\r\n"
       "BEGIN:VCARD\r\nVERSION:3.0\r\nN:Raza;Ali;;;\r\nTEL;type=CELL:+92 (321) 1111111\r\nPHOTO;ENCODING=b:AAAA\r\n BBBB\r\nEND:VCARD\r\n"
       "BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Ali Khan\r\nTEL:00923331111111\r\nEND:VCARD\r\nBEGIN:VCARD\r\nFN:No Number\r\nEND:VCARD\r\n"
       "BEGIN:VCARD\r\nVERSION:2.1\r\nFN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:Zo=C3=AB Sahi\r\nTEL;CELL:3451234567\r\nEND:VCARD\r\nBEGIN:VCARD\r\nFN:Shahzaib Plan\r\nTEL:03001\r\nTEL:03001112233\r\nEND:VCARD\r\n")
got = C.read(VCF)
check("vcf", got, {"Mudassar Plan": ["923001234567", "447700900123"], "Ali Raza": ["923211111111"], "Ali Khan": ["923331111111"], "Zo\u00eb Sahi": ["923451234567"], "Shahzaib Plan": ["923001112233"]})
check("google csv", C.read("First Name,Last Name,Phone 1 - Label,Phone 1 - Value,E-mail 1 - Value\nSara,Noor,Mobile,0301 2223344 ::: 0302 2223344,a@b.c\n,,,,\n"), {"Sara Noor": ["923012223344", "923022223344"]})
check("nonsense", (C.read("hello"), C.read("")), ({}, {}))
tmp = Path(tempfile.mkdtemp()); c = C.Contacts(tmp / "c.json"); check("learned", c.learn(VCF), (5, 5)); check("again", c.learn(VCF), (5, 0))
check("kept", C.Contacts(tmp / "c.json").people, got)
(tmp / "contacts.csv").write_text("x"); (tmp / "money.csv").write_text("x"); (tmp / "All.vcf").write_text("x"); check("files", {p.name for p in C.files([tmp])}, {"contacts.csv", "All.vcf"})
for said, want in {"Mudassar Plan": "Mudassar Plan", "mudasser": "Mudassar Plan", "ali raza": "Ali Raza", "ali": None, "shah zaib": "Shahzaib Plan", "my dresser plan": None, "the electrician": None}.items(): check("find " + said, c.find(said)[0], want)
check("close enough to ask", "Mudassar Plan" in c.find("my dresser planner")[1], True)
check("link", C.link("923001234567", "I'm late & sorry?"), "whatsapp://send?phone=923001234567&text=I%27m%20late%20%26%20sorry%3F")
N = commands.normalize
for rx, yes, no in ((C.LEARN, ("learn my contacts", "import my whatsapp contacts", "read my phone contacts"), ("learn my voice",)), (C.SHOW, ("show my contacts", "how many contacts do I have", "list all my whatsapp numbers"), ("show my notes",)),
                    (C.NUMBER, ("what is Ali's number", "find the number of Sara", "tell me Mudassar's phone number"), ("what is the time",)), (C.FIND, ("find Ali in my contacts", "search on whatsapp for Mudassar"), ("find my notes",)), (C.FORGET, ("forget my contacts",), ("forget my voice",))):
    for s in yes: check("says: " + s, bool(rx.fullmatch(N(s))), True)
    for s in no: check("not: " + s, bool(rx.fullmatch(N(s))), False)

# ---- who is meant, all the way
class B(C.People):
    def __init__(s): s.contacts, s.out, s.expect, s.pending, s.cfg = c, [], None, None, {}
    def reply(s, t, **k): s.out.append(t)
    def sheet(s, title, rows, say, *a, **k): s.rows = rows; s.out.append(say)
    def expect_next(s, do, seconds=45, long=False): s.expect = do
    def ask_first(s, q, do): s.out.append(q)
def ask(said, *answers):
    b, done = B(), []
    b.who(said, done.append)
    for a in answers:
        do, b.expect = b.expect, None
        do(a)
    return done
check("clear: at once", ask("mudasser"), ["Mudassar Plan"]); check("two Alis: asks", ask("ali"), [])
check("the second one", len(ask("ali", "the second one")), 1); check("and then he knows", len(ask("ali")), 1); c.heard.clear(); check("by name", ask("ali", "Ali Khan"), ["Ali Khan"])
check("remembered", ask("ali"), ["Ali Khan"]); c.heard.clear()
check("nobody", ask("ali", "no"), []); check("unknown: nobody", ask("the electrician"), [])
b = B(); b.who("ali", lambda n: b.out.append("do " + n)); b.rows[0][1](); check("by a click", b.out[-1] in ("do Ali Raza", "do Ali Khan"), True); c.heard.clear()
empty = B(); empty.contacts = C.Contacts(tmp / "none.json"); empty.contact_request("x", "what is ali's number"); check("no list yet: says how", empty.out, [C.HOW])
m = types.SimpleNamespace(contacts=c, turn=1, who=lambda who, do: do("Ali Raza"), message_person=lambda n, body: seen.append((n, body))); seen = []
buddy.Buddy.message(m, "whatsapp", "Ali", "I am late", "", None, 1); check("message: to the right one", seen, [("Ali Raza", "I am late")])

# ---- a name that is always heard wrongly
S = {"PLAN": {"always": ["planal", "p l a n"], "with": ["normal", "number"], "next": ["lms", "folder"]}}
for s, want in {"open planal": "open PLAN", "open the normal LMS": "open the PLAN LMS", "a normal day": "a normal day", "what is his number": "what is his number", "open plan, p-l-a-n": "open PLAN", "normal folder": "PLAN folder", "explanal": "explanal"}.items(): check("sounds: " + s, hearing.names(s, S), want)
check("no list: untouched", hearing.fix("normal LMS", {}), "normal LMS")
c.forget(); check("forgotten", (c.people, c.path.exists()), ({}, False))
print(f"{ok}/{ok + bad} passed"); sys.exit(bool(bad))
