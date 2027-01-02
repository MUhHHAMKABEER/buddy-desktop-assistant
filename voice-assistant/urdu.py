"""Urdu and Roman Urdu: noticing it, saying it with an Urdu voice, and drawing its letters joined.

The voice is "fasih" for Piper (ur_PK, made for Urdu script). Roman Urdu is turned into the same sounds here. All of it stays on this laptop.
"""

from __future__ import annotations

import re
import threading
import unicodedata
import warnings
from functools import lru_cache
from pathlib import Path

import numpy as np

MODEL = Path(__file__).resolve().parent / "models" / "piper-urdu" / "ur_PK-fasih-medium.onnx"
SCRIPT = re.compile(r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")

# how they are said, in the signs the voice was taught with. Spellings that mean the same stand together.
_WORDS = """
hai he hy=hɛ|hain hen hein hyn=hẽ|ho=hˈoː|hoon hun hu=hũː|hoga=hˈoːɡaː|hogi=hˈoːɡiː|honge hongay=hˈõːɡeː|hota=hˈoːtaː|hoti=hˈoːtiː|hote hotay=hˈoːteː|hua huwa=hˈʊaː|hui=hˈʊiː|hue huay=hˈʊeː|hona=hˈoːnaː
tha=tʰaː|thi=tʰiː|thay thy=tʰeː|kya kia=kjˈaː|kyun kyu kyon kiun kiu q=kjˈũː|kyunke kyunki kyuke=kjˈũːkeː|kaise kese kesay kaisay=kˈɛːseː|kaisa kesa=kˈɛːsaː|kaisi kesi=kˈɛːsiː
kahan kaha kidhar=kʌhˈãː|kab=kˈʌb|kaun kon kaon=kˈɔːn|kitna=kˈɪtnaː|kitne kitnay=kˈɪtneː|kitni=kˈɪtniː|kuch kuchh kch=kˈʊcʰ|koi=kˈoːiː|ka=kaː|ki=kiː|ke kay k=keː|ko=koː|kar kr=kʌr|karo kro=kˈʌroː|karna krna=kˈʌrnaː
karta krta=kˈʌrtaː|karti krti=kˈʌrtiː|karte krte kartay=kˈʌrteː|karen krein karein kren=kˈʌrẽː|karun karoon krun=kˈʌrũː|kiya=kɪjˈaː|kardo krdo kardou=kʌrdˈoː|karke krke=kˈʌrkeː|karwa krwa=kʌrvˈaː|karne krne karnay=kˈʌrneː
nahi nahin nhi nai ni nahe nahii=nʌhˈĩː|na=naː|mat=mˈʌt|haan han hn haa ha=hˈãː|ji jee g=ɟˈiː|acha achha accha achaa=ˈʌcʰaː|achi achhi acchi=ˈʌcʰiː|ache achay=ˈʌcʰeː|theek thik theak theekh thk tk=ʈʰˈiːk|bilkul blkul=bɪlkˈʊl|sahi sahii shi=sʌhˈiː
main mein me mai mn=mẽ|mera=mˈeːraː|meri=mˈeːriː|mere meray=mˈeːreː|mujhe mujhay mjhe mujy=mˈʊɟʰeː|mujh=mˈʊɟʰ|hum ham=hˈʌm|hamara humara=hʌmˈaːraː|hamari humari=hʌmˈaːriː|hamare humare=hʌmˈaːreː|hamen humein hume hamein=hˈʌmẽː
tum=tˈʊm|tu=tˈuː|tera=tˈeːraː|teri=tˈeːriː|tere=tˈeːreː|tumhara=tʊmhˈaːraː|tumhari=tʊmhˈaːriː|tumhare=tʊmhˈaːreː|tumhein tumhe tumhen=tˈʊmhẽː|aap ap app=ˈaːp|apna=ˈʌpnaː|apni=ˈʌpniː|apne apnay=ˈʌpneː|aapka apka=ˈaːpkaː|aapki apki=ˈaːpkiː|aapke apke=ˈaːpkeː|aapko apko=ˈaːpkoː
wo woh vo=woː|ye yeh yh=jeː|us=ˈʊs|is=ˈɪs|uska=ˈʊskaː|uski=ˈʊskiː|uske=ˈʊskeː|usko=ˈʊskoː|iska=ˈɪskaː|iski=ˈɪskiː|iske=ˈɪskeː|isko=ˈɪskoː|usne=ˈʊsneː|unka=ˈʊnkaː|unki=ˈʊnkiː|unko=ˈʊnkoː|inko=ˈɪnkoː|un=ˈʊn|in=ˈɪn
se say=seː|pe pay=peː|par pr=pʌr|aur or=ˈɔːr|ya=jaː|bhi=bʰiː|to tou toh=toː|hi=hiː|tak=tˈʌk|lekin lakin lkn=lˈeːkɪn|magar=mˈʌɡʌr|agar agr=ˈʌɡʌr|phir phr fir=pʰˈɪr|jab=ɟˈʌb|tab=tˈʌb|jo=ɟˈoː|jese jaise jesay=ɟˈɛːseː|ab=ˈʌb|abhi abi=ˈʌbʰiː
kal kl=kˈʌl|aaj aj=ˈaːɟ|subah subha=sˈʊbʌh|sham shaam=ʃˈaːm|raat rat=rˈaːt|din=dˈɪn|parso parson=pʌrsˈõː|waqt wqt=vˈʌqt|der=dˈeːr|jaldi jldi=ɟˈʌldiː|pehle pehlay phle=pˈɛhleː|baad bad=bˈaːd|wapas wapis=vˈaːpʌs
yahan yaha idhar=jʌhˈãː|wahan waha udhar=vʌhˈãː|ghar=ɡʰˈʌr|bahar=bˈaːhʌr|andar=ˈʌndʌr|upar oper=ˈuːpʌr|neeche niche=nˈiːceː|sath saath=sˈaːtʰ|paas pas=pˈaːs|liye lye liay=lˈɪjeː
bhai bhae bhaii=bʰˈaːiː|yaar yar=jˈaːr|behen behn=bˈɛhɛn|ammi=ˈʌmmiː|abbu=ˈʌbbuː|dost=dˈoːst|log=lˈoːɡ|sab sb=sˈʌb|sir=sˈʌr|beta=bˈeːʈaː|janab=ɟʌnˈaːb|sahab sahib=sˈaːhʌb
raha rha=rˈʌhaː|rahi rhi=rˈʌhiː|rahe rhe rahay=rˈʌheː|gaya gya=ɡʌjˈaː|gayi gyi gai=ɡʌˈiː|gaye gye=ɡʌˈeː|jana=ɟˈaːnaː|jao=ɟˈaːoː|ja=ɟaː|jata=ɟˈaːtaː|jati=ɟˈaːtiː|jate jatay=ɟˈaːteː|aana ana=ˈaːnaː|aao ao=ˈaːoː|aa=ˈaː|aya aaya=ˈaːjaː|ayi aayi aai=ˈaːiː|aye aaye=ˈaːeː|ata aata=ˈaːtaː|ati aati=ˈaːtiː|aate=ˈaːteː
lo=loː|le=leː|lena=lˈeːnaː|liya=lɪjˈaː|li=liː|de=deː|do=doː|dena=dˈeːnaː|diya dia=dɪjˈaː|di=diː|dekho dkho=dˈeːkʰoː|dekh=dˈeːkʰ|dekha=dˈeːkʰaː|dekhna=dˈeːkʰnaː|suno=sˈʊnoː|suna=sˈʊnaː|batao btao=bʌtˈaːoː|bata bta=bʌtˈaː|batana=bʌtˈaːnaː|bola=bˈoːlaː|bolo=bˈoːloː|bol=bˈoːl
kaha=kʌhˈaː|keh=kˈɛh|kehna=kˈɛhnaː|kehta=kˈɛhtaː|kehte=kˈɛhteː|chalo chlo=cˈʌloː|chal=cˈʌl|chahiye chahye chaiye chahie=cˈaːhɪjeː|chahta=cˈaːhtaː|milte miltay=mˈɪlteː|milna=mˈɪlnaː|mil=mˈɪl|mila=mˈɪlaː|bhej=bʰˈeːɟ|bhejo=bʰˈeːɟoː|bheja=bʰˈeːɟaː|bhejna=bʰˈeːɟnaː|send=sˈeːnɖ
sakta skta=sˈʌktaː|sakti skti=sˈʌktiː|sakte skte saktay=sˈʌkteː|sako=sˈʌkoː|pata pta=pʌtˈaː|maloom=maːlˈuːm|samajh smjh=sˈʌmʌɟʰ|lag=lˈʌɡ|lagta=lˈʌɡtaː|laga=lˈʌɡaː|rakho=rˈʌkʰoː|band=bˈʌnd|khol=kʰˈoːl|ruko=rˈʊkoː|uth=ˈʊʈʰ|utho=ˈʊʈʰoː|baith=bˈɛːʈʰ|parh=pˈʌɽʰ|parhna=pˈʌɽʰnaː|parhai padhai=pʌɽʰˈaːiː
khana=kʰˈaːnaː|khao=kʰˈaːoː|khaya=kʰˈaːjaː|pani=pˈaːniː|chai chaye=cˈaːeː|kaam kam=kˈaːm|baat bat=bˈaːt|baatein batein=bˈaːtẽː|masla maslaa=mˈʌslaː|paisa paise paisay=pˈɛːseː|cheez=cˈiːz|jagah jaga=ɟˈʌɡʌh|naam nam=nˈaːm|tarah trah=tˈʌrʌh|wala=vˈaːlaː|wali=vˈaːliː|wale walay=vˈaːleː
khush=xˈʊʃ|khuda=xʊdˈaː|khair khayr=xˈɛːr|khatam khtm=xˈʌtʌm|khud=xˈʊd|khabar=xˈʌbʌr|khareed=xʌrˈiːd|ghalat galat=ɣˈʌlʌt|ghussa=ɣˈʊssaː|bohat bohot bahut bht boht=bˈɔhʌt|thora thoda=tʰˈoːɽaː|thori=tʰˈoːɽiː|zyada ziada ziyada=zjˈaːdaː|bara bada=bˈʌɽaː|bari=bˈʌɽiː|chota chhota=cʰˈoːʈaː|choti=cʰˈoːʈiː
ek aik=ˈeːk|dono=dˈoːnõː|teen=tˈiːn|char=cˈaːr|panch=pˈãːc|sirf srf=sˈɪrf|aisa esa=ˈɛːsaː|aise ese=ˈɛːseː|aisi=ˈɛːsiː|zaroor zarur=zʌrˈuːr|shayad=ʃˈaːjʌd|shukriya shukria=ʃʊkrɪjˈaː|mehrbani meharbani=mɛhrbaːnˈiː|maaf maf=mˈaːf|dua=dʊˈaː|duain=dʊˈaːẽː
salam salaam=sʌlˈaːm|assalam asalam aslam=ʌssʌlˈaːmʊ|alaikum alaykum walaikum=ʌlˈɛːkʊm|allah=ʌllˈaːh|hafiz=hˈaːfɪz|inshallah insha=ɪnʃaːʌllˈaːh|mashallah masha=maːʃaːʌllˈaːh|alhamdulillah=ʌlhʌmdʊlɪllˈaːh|mubarak mubark=mʊbˈaːrʌk|eid=ˈiːd|namaz=nʌmˈaːz|jazakallah=ɟʌzaːkʌllˈaːh
"""
# English words people mix in, the way they are said in Pakistan
_MIXED = """
class=klˈaːs|classes=klˈaːsɪz|lab=lˈɛːb|quiz=kˈʊɪz|assignment=asˈaːɪnmɛnʈ|sir=sˈʌr|teacher=ʈˈiːcʌr|paper=pˈeːpʌr|exam=ɪɡzˈɛːm|project=prˈoːɟɛkʈ|meeting=mˈiːʈɪŋ|time=ʈˈaːɪm|phone=fˈoːn|call=kˈaːl|message=mˈɛːsɪɟ|msg=mˈɛːsɪɟ|group=ɡrˈuːp|photo=fˈoːʈoː|video=vˈiːɖɪjoː
ok=oːkˈeː|okay=oːkˈeː|bro=brˈoː|please=plˈiːz|plz=plˈiːz|pls=plˈiːz|sorry=sˈɔːriː|thanks=tʰˈɛːnks|hello=hˈɛloː|online=ˈaːnlaːɪn|university=juːnɪvˈʌrsɪʈiː|uni=jˈuːniː|office=ˈaːfɪs|file=fˈaːɪl|laptop=lˈɛːpʈaːp|mobile=mˈoːbaːɪl|number=nˈʌmbʌr|report=rɪpˈoːrʈ|submit=sʌbmˈɪʈ|link=lˈɪnk|check=cˈɛk|room=rˈuːm|late=lˈeːʈ|free=frˈiː|busy=bˈɪziː|ready=rˈɛɖiː|bus=bˈʌs|car=kˈaːr|book=bˈʊk|test=ʈˈɛsʈ|party=pˈaːrʈiː|match=mˈɛːc|cricket=krˈɪkɪʈ|birthday=bˈʌrtʰɖeː|happy=hˈɛːpiː|good=ɡˈʊɖ|morning=mˈaːrnɪŋ|night=nˈaːɪʈ
"""


def _table(text: str) -> dict[str, str]:
    return {w: sound for item in re.split(r"[|\n]", text.strip()) for words, sound in [item.split("=")] for w in words.split()}


WORDS, MIXED = _table(_WORDS), _table(_MIXED)
# these are also English words (or too short to tell): they don't make a sentence Urdu
_BOTH = set("he hen ho hun hi me main is us in un or to do so say pay par par pr bad bat rat pas app ap ja na ka ki ke k ko q g ni ha han log din mat sir send band sham char kam nam tab lag bol tu li le lo di de dia ya ye jo kl tk sb aa ab ana bari bara beta "
            "us test khair tera aye ati hue aslam eid mil mila mere ham hum tum chal hafiz ji maf dost don pata kal ek der se".split())
SURE = set(WORDS) - _BOTH


def kind(text: str) -> str | None:
    """"script", "roman", or None for English and everything else."""
    letters = sum(c.isalpha() for c in text)
    if letters and len(SCRIPT.findall(text)) > 0.4 * letters:
        return "script"
    words = [_plain(w) for w in re.findall(r"[A-Za-z']+", text)]
    if not words:
        return None
    sure, some = sum(w in SURE for w in words), sum(w in WORDS for w in words)
    if len(words) <= 2:
        return "roman" if sure and some == len(words) or sure and len(words) == 2 else None
    return "roman" if sure >= 2 and some >= 0.35 * len(words) or sure and some >= 0.6 * len(words) else None


def _plain(word: str) -> str:
    """Lower case, without letters stretched for feeling ("yaaaar", "plzzz")."""
    w = word.lower().replace("'", "")
    return w if w in WORDS or w in MIXED else re.sub(r"(.)\1{2,}", r"\1\1", w)


_SOUNDS = [("chh", "cʰ"), ("aai", "ˈaːiː"), ("kh", "kʰ"), ("gh", "ɡʰ"), ("ch", "c"), ("sh", "ʃ"), ("th", "tʰ"), ("dh", "dʰ"), ("bh", "bʰ"), ("ph", "pʰ"), ("jh", "ɟʰ"), ("rh", "ɽʰ"), ("zh", "ʃ"),
           ("ck", "k"), ("aa", "aː"), ("ee", "iː"), ("ii", "iː"), ("oo", "uː"), ("uu", "uː"), ("ai", "ɛː"), ("ay", "eː"), ("ei", "eː"), ("ey", "eː"), ("au", "ɔː"), ("ou", "oː"), ("ow", "oː"), ("ea", "iː"), ("ie", "iː"),
           ("a", "ʌ"), ("e", "ɛ"), ("i", "ɪ"), ("o", "oː"), ("u", "ʊ"), ("j", "ɟ"), ("g", "ɡ"), ("y", "j"), ("w", "v"), ("x", "ks"), ("c", "k")]
_LAST = {"a": "aː", "i": "iː", "e": "eː", "u": "uː", "y": "iː"}


@lru_cache(maxsize=2000)
def sound(word: str) -> str:
    """One Roman Urdu word in the voice's own signs."""
    w = _plain(word)
    for known in (w, re.sub(r"(.)\1+", r"\1", w)):
        if known in WORDS or known in MIXED:
            return WORDS.get(known) or MIXED[known]
    out, i = [], 0
    while i < len(w):
        if i == len(w) - 1 and i and w[i] in _LAST:
            out.append(_LAST[w[i]])
            break
        for letters, sign in _SOUNDS:
            if w.startswith(letters, i):
                out.append(sign)
                i += len(letters)
                break
        else:
            out.append(w[i] if w[i] in "bdfhklmnpqrstvz" else "")
            i += 1
    at = next((n for n, s in enumerate(out) if s[:1] in "aeiouɛɔʌɪʊ" and "ː" in s), next((n for n, s in enumerate(out) if s[:1] in "aeiouɛɔʌɪʊ"), None)) if out else None
    if at is not None:
        out[at] = "ˈ" + out[at]                            # one beat in every word, on a long vowel if there is one
    return "".join(out)


_TENS = {2: "bˈiːs", 3: "tˈiːs", 4: "cˈaːliːs", 5: "pʌcˈaːs", 6: "sˈaːʈʰ", 7: "sˈʌttʌr", 8: "ˈʌssiː", 9: "nˈʌvveː"}
_ONES = ["sˈɪfʌr", "ˈeːk", "dˈoː", "tˈiːn", "cˈaːr", "pˈãːc", "cʰˈɛː", "sˈaːt", "ˈaːʈʰ", "nˈɔː", "dˈʌs", "ɡjˈaːrʌh", "bˈaːrʌh", "tˈeːrʌh", "cˈɔːdʌh", "pˈʌndrʌh", "sˈoːlʌh", "sˈʌtrʌh", "ʌʈʰˈaːrʌh", "ʊnnˈiːs"]


def _number(digits: str) -> str:
    n = int(digits)
    if n < 20:
        return _ONES[n]
    if n < 100 and n % 10 == 0:
        return _TENS[n // 10]
    if n < 1000 and n % 100 == 0:
        return f"{_ONES[n // 100]} sˈɔː"
    if n < 20000 and n % 1000 == 0:
        return f"{_ONES[n // 1000]} hʌzˈaːr"
    return " ".join(_ONES[int(d)] for d in digits)           # said one by one


def parts(text: str) -> list[str]:
    """What Piper gets, one sentence each."""
    roman = kind(text) != "script"
    out = []
    for s in re.split(r"(?<=[.!?\u06d4\u061f])\s+|\n+", text.strip()):
        if not re.search(r"\w", s):
            continue
        if not roman:
            out.append(s)
            continue
        said = []
        for w, n, mark in re.findall(r"([A-Za-z']+)|(\d+)|([,;:.!?\u2026])", s):
            if mark:
                if said and mark in ",;:":
                    said[-1] += ","
            else:
                said.append(_number(n) if n else sound(w))
        if any(said):
            out.append("[[" + " ".join(x for x in said if x) + ("?" if s.rstrip().endswith("?") else ".") + "]]")
    return out


class UrduVoice:
    """Loaded when it is first needed. `there` is False until the voice file is on the laptop."""
    RATE = 22050

    def __init__(self, log=print) -> None:
        self.log, self.engine, self.lock, self.failed = log, None, threading.Lock(), False

    @property
    def there(self) -> bool:
        return not self.failed and MODEL.exists() and MODEL.with_suffix(".onnx.json").exists()

    def load(self) -> bool:
        with self.lock:
            if self.engine is None and self.there:
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        from piper_tts import PiperVoice
                    self.engine = PiperVoice.load(str(MODEL))
                    list(self.engine.synthesize("[[ɟˈiː.]]"))        # the first sentence is always slow
                    self.log("Urdu voice ready")
                except Exception as e:
                    self.failed = True
                    self.log(f"Urdu voice could not load: {type(e).__name__}: {e}")
        return self.engine is not None

    def pieces(self, text: str, rate: int):
        """Sound, sentence by sentence, at the speed the other voice plays."""
        if not self.load():
            return
        for part in parts(text):
            a = np.concatenate([p.audio_float_array for p in self.engine.synthesize(part)] + [np.zeros(int(self.RATE * 0.18), np.float32)]).astype(np.float32)
            a *= 0.8 / max(float(np.abs(a).max()), 1e-3)
            if rate != self.RATE:
                a = np.interp(np.arange(0, len(a), self.RATE / rate), np.arange(len(a)), a).astype(np.float32)
            yield a


# ------------------------------------------------------------------ drawing
@lru_cache(maxsize=1)
def _forms() -> dict:
    """(letter, shape) -> the sign for that shape, from Unicode's own table."""
    found = {}
    for code in (*range(0xFB50, 0xFE00), *range(0xFE70, 0xFEFD)):
        d = unicodedata.decomposition(chr(code)).split()
        if d and d[0] in ("<initial>", "<medial>", "<final>", "<isolated>"):
            found.setdefault(("".join(chr(int(x, 16)) for x in d[1:]), d[0][1:-1]), chr(code))
    return found


def visual(line: str) -> str:
    """Urdu letters joined and put in the order the eye reads them, for a painter that knows neither."""
    if not SCRIPT.search(line):
        return line
    forms = _forms()
    line = "".join(c for c in line if not unicodedata.combining(c))
    line = re.sub("\u0644([\u0622\u0623\u0625\u0627])", lambda m: m.group(0) if (m.group(0), "isolated") in forms else m.group(0), line)
    after = lambda c: (c, "initial") in forms                # joins the next letter
    before = lambda c: (c, "final") in forms                 # joins the one before
    shaped, i = [], 0
    while i < len(line):
        c, step = line[i], 1
        if line[i:i + 2] and (line[i:i + 2], "isolated") in forms and c == "\u0644":      # lam and alif are one sign
            c, step = line[i:i + 2], 2
        joined = i > 0 and after(line[i - 1]) and before(c)
        goes_on = step == 1 and after(c) and i + 1 < len(line) and (before(line[i + 1]) or before(line[i + 1:i + 3]))
        name = ("medial" if goes_on else "final") if joined else ("initial" if goes_on else "isolated")
        shaped.append(forms.get((c, name), c))
        i += step
    runs = re.findall(r"[A-Za-z0-9\u0660-\u0669\u06f0-\u06f9](?:[^\u0600-\u065f\u066a-\u06ef\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]*[A-Za-z0-9\u0660-\u0669\u06f0-\u06f9%])?|.", "".join(shaped))
    swap = str.maketrans("()[]{}<>", ")(][}{><")
    return "".join(r if len(r) > 1 else r.translate(swap) for r in reversed(runs))
