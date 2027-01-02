"""When you want to be rid of him: "bye", "leave me alone", "shut up". He goes silent at once and says nothing back."""

import re

_BEFORE = (r"(?:(?:ok|okay|alright|all right|right|no|hey|hi|buddy|body|just|please|now|and|so|then|well|thanks|thank you|i said|oh|man|bro|you|can you|will you|"
           r"could you|why don't you|why can't you|yeah|yes|fine|cool|great)\s+)*")
_AFTER = (r"(?:\s+(?:buddy|body|now|please|man|bro|dude|then|for now|for a while|for today|today|okay|ok|anymore|any more|again|thanks|thank you|already|"
          r"right now|with you|to you|idiot|stupid|bye|forever|me|man))*")
_PLAIN = (r"(?:(?:bye|by|buy|bai)(?: (?:bye|by|buy|bai))*|good ?bye|see (?:you|ya)(?: (?:later|soon|tomorrow|around))?|talk to you (?:later|soon|tomorrow)|"
          r"catch you later|be quiet|quiet|silence|hush|zip it|enough|that's enough|thats enough|stop it|stop talking|stop speaking|stop listening|"
          r"don't talk|don't speak|don't say (?:anything|a word)|say nothing|not a word|no more talking|that's all|thats all|that is all|that will be all|that's it|thats it|"
          r"that is it|nothing|nothing else|no thanks|no thank you|never ?mind|forget (?:it|about it)|not now|go to sleep|sleep|dismissed|you can go(?: now)?|you may go|"
          r"(?:i'm|im|i am|we're|we are) done(?: (?:with you|talking|here))?|(?:khuda|allah) hafi[zs]|chup|chup (?:karo|kar|ho jao|raho)|bas|bas (?:karo|kar))")
_STRONG = (r"(?:leave me (?:alone|be|the (?:hell|fuck) alone)|shut (?:the (?:fuck|hell) )?up|shut (?:your|ur) (?:mouth|face)|get lost|go away|get out(?: of here)?|"
           r"(?:fuck|piss|bugger|buzz) off|get away(?: from me)?|stop (?:talking|speaking) to me|don't (?:talk|speak) to me|stop (?:bothering|annoying|disturbing) me|"
           r"don't (?:bother|disturb|annoy) me|i (?:don't|do not|dont|never) (?:want|need|wanna|like)(?: to)? (?:(?:work|talk|speak|deal|chat|be) (?:with |to )?)?you|"
           r"i (?:don't|do not|dont) (?:want|need) (?:your help|anything|nothing)(?: from you)?|i hate you|i'm (?:sick|tired) of you|i am (?:sick|tired) of you)")
_WHOLE = re.compile(rf"^{_BEFORE}(?:{_PLAIN}|{_STRONG})(?:\s+(?:and |just )?(?:{_PLAIN}|{_STRONG}))*{_AFTER}$")
_ANYWHERE = re.compile(rf"\b{_STRONG}\b")
_NOT = re.compile(r"^(?:\w+ )?(?:type|write|say|search|google|play|tell|message|send|ask|note|remember|remind|translate|research|find|open|what|who|why|how|when i say)\b|"
                  r"\b(?:song|video|lyrics|movie|you'll|don't leave|never leave)\b")


def wants_quiet(text: str) -> bool:
    """True only when the whole sentence is about getting rid of him, never for a request that happens to hold such a word."""
    t = re.sub(r"\s+", " ", re.sub(r"[^\w' ]", " ", text.lower().replace("’", "'"))).strip()
    if not t or len(t.split()) > 16:
        return False
    return bool(_WHOLE.match(t)) or bool(_ANYWHERE.search(t)) and not _NOT.search(t)


# you are speaking about him to someone else (dictating to Claude, a call), not to him
ABOUT_HIM = re.compile(r"\bi (?:just )?(?:told|asked|said to) (?:him|buddy)\b|\bhe (?:was|is|did|does|could|can|would|will|should)(?:n't| not)\b|\bhe (?:searched|opened|said|keeps?|kept|just|tried|"
                       r"started|replied|answered|heard|went)\b|\bfix (?:that|this|it|them) as well\b|\bwe should be able to\b|^(?:and )?(?:it's|its|this is|that's) (?:so |really |very )?annoying\b|\b(?:tell|ask) him to (?:fix|stop)\b|\bhe should (?:be|have|know|not|also|always|just|only|never|respond|answer|listen|understand|move|stop|say)\b|\bhave to call him\b|\bcall(?:ed)? him \w+ times\b|\b(?:when|if) i (?:say|call|tell) buddy\b|\b(?:buddy|he|it) (?:was not|wasn't|is not|isn't) able to\b|\bi (?:want|need) him to\b|\badd (?:a|this|another|one more) features?\b|\bmove buddy to (?:that|the other) screen,? (?:ok|okay|and)\b")
SMALL_TALK = re.compile(r"\b(?:thanks?|thank you|hello|hi|hey|good (?:morning|afternoon|evening|night|job|boy|work)|how are you|nice|well done|awesome|great|love you|sorry|haha|joke|"
                        r"you're|you are|are you|do you|your)\b")
