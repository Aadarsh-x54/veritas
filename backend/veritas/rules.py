"""Explainable rule engine for job / internship offer scams common in India.

Every rule returns zero or more ``Flag`` objects. A flag always carries the exact
line of the offer that triggered it (``quote``) plus character offsets into the
original text so the UI can highlight the evidence inline.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Callable, Iterable

# --------------------------------------------------------------------------- #
# Data structures
# --------------------------------------------------------------------------- #


@dataclass
class Flag:
    rule: str            # machine id, e.g. "fee_request"
    title: str           # short human title
    severity: str        # "high" | "medium" | "low"
    quote: str           # the full line that triggered the rule
    start: int           # offset of the line in the original text
    end: int
    match: str           # the specific phrase inside the line
    detail: str = ""     # one-sentence reason, grounded in the text

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Segment:
    text: str
    start: int
    end: int


RULE_INFO: dict[str, dict[str, str]] = {
    "fee_request": {"title": "Asks you to pay a fee", "severity": "high"},
    "pay_for_equipment": {"title": "Asks you to pay for a laptop, ID card or kit", "severity": "high"},
    "payment_channel": {"title": "Payment link or UPI ID in the offer", "severity": "high"},
    "free_email_company": {"title": "Free email address posing as a company", "severity": "high"},
    "domain_mismatch": {"title": "Company name does not match the email or website domain", "severity": "high"},
    "messaging_only": {"title": "Recruiter only reachable on Telegram or WhatsApp", "severity": "medium"},
    "no_interview": {"title": "Selection without any interview", "severity": "medium"},
    "urgency": {"title": "Pressure to act immediately", "severity": "medium"},
    "unrealistic_pay": {"title": "Pay far above market for the role", "severity": "medium"},
    "task_scam": {"title": "Paid 'tasks' such as liking videos or rating products", "severity": "high"},
    "sensitive_documents": {"title": "Asks for bank, Aadhaar or PAN details up front", "severity": "medium"},
    "short_link": {"title": "Shortened or disguised link", "severity": "low"},
}

FREE_EMAIL_DOMAINS = {
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.in", "yahoo.co.in", "outlook.com",
    "hotmail.com", "live.com", "rediffmail.com", "rediff.com", "protonmail.com", "proton.me",
    "aol.com", "icloud.com", "zoho.com", "yandex.com", "mail.com", "gmx.com", "msn.com",
}

# Well-known employers frequently impersonated in India -> official domains.
BRANDS: dict[str, tuple[str, ...]] = {
    "tcs": ("tcs.com",), "tata consultancy": ("tcs.com",), "infosys": ("infosys.com",),
    "wipro": ("wipro.com",), "hcl": ("hcltech.com", "hcl.com"), "tech mahindra": ("techmahindra.com",),
    "cognizant": ("cognizant.com",), "accenture": ("accenture.com",), "deloitte": ("deloitte.com",),
    "amazon": ("amazon.com", "amazon.in", "amazon.jobs"), "flipkart": ("flipkart.com",),
    "google": ("google.com",), "microsoft": ("microsoft.com",), "ibm": ("ibm.com",),
    "capgemini": ("capgemini.com",), "reliance": ("ril.com", "jio.com", "relianceretail.com"),
    "jio": ("jio.com", "ril.com"), "paytm": ("paytm.com",), "zomato": ("zomato.com",),
    "swiggy": ("swiggy.in", "swiggy.com"), "byju": ("byjus.com",), "airtel": ("airtel.com", "airtel.in"),
    "hdfc": ("hdfcbank.com", "hdfc.com"), "icici": ("icicibank.com",), "genpact": ("genpact.com",),
    "kpmg": ("kpmg.com",), "pwc": ("pwc.com", "pwc.in"), "meesho": ("meesho.com",),
    "myntra": ("myntra.com",), "indigo": ("goindigo.in",), "air india": ("airindia.com", "airindia.in"),
    "ltimindtree": ("ltimindtree.com",), "larsen": ("larsentoubro.com", "lntecc.com"),
    "deloitte india": ("deloitte.com",), "ey ": ("ey.com",), "zoho": ("zohocorp.com", "zoho.com"),
}

SUSPICIOUS_TLDS = (".xyz", ".top", ".online", ".site", ".live", ".click", ".buzz", ".shop",
                   ".icu", ".work", ".rest", ".monster", ".cyou", ".info", ".tk", ".ml", ".ga")

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)\b")
URL_RE = re.compile(r"\b(?:https?://)?(?:www\.)?((?:[a-z0-9-]+\.)+[a-z]{2,})(?:/[^\s]*)?", re.I)
UPI_RE = re.compile(
    r"\b[\w.\-]{2,}@(?:ok(?:axis|sbi|hdfcbank|icici)|ybl|ibl|axl|apl|paytm|upi|okbizaxis|"
    r"axisbank|sbi|icici|hdfcbank|kotak|yesbank|freecharge|jupiteraxis|fbl|waaxis|wahdfcbank|"
    r"wasbi|waicici|pthdfc|ptsbi|ptyes|ptaxis)\b",
    re.I,
)
AMOUNT_RE = re.compile(
    r"(?:₹|rs\.?|inr|rupees)\s*([\d,]+(?:\.\d+)?)\s*(k|lakhs?|lacs?|l\b|lpa)?"
    r"|([\d,]+(?:\.\d+)?)\s*(k|lakhs?|lacs?|lpa)\b"
    r"|([\d,]+(?:\.\d+)?)\s*(?:rs\.?|rupees|inr)\b",
    re.I,
)
NEGATION_RE = re.compile(
    r"\b(no|not|never|zero|nil|without|don't|do not|does not|doesn't|will not|won't|free of"
    r"|beware|fraud|scam|fake)\b|कभी\s+नहीं|नहीं|कोई\s+शुल्क\s+नहीं",
    re.I,
)

# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


_INVISIBLE = {"\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u00ad"}
_SPACES = {"\u00a0", "\u2007", "\u202f", "\u3000", "\t"}


def normalize(text: str) -> str:
    """Normalise text without changing its length, so offsets stay valid.

    * stylised letters (WhatsApp "bold" maths letters, full-width digits) -> plain, via NFKC,
      but only where NFKC maps one character to one character
    * zero-width and soft-hyphen characters (used to break keyword filters) -> space
    * non-breaking and other odd spaces -> space;  \r -> \n
    """
    import unicodedata

    out = []
    for ch in text or "":
        if ch in _INVISIBLE or ch in _SPACES:
            out.append(" ")
        elif ch == "\r":
            out.append("\n")
        elif ord(ch) > 127:
            n = unicodedata.normalize("NFKC", ch)
            out.append(n if len(n) == 1 else ch)
        else:
            out.append(ch)
    return "".join(out)


def segments(text: str) -> list[Segment]:
    """Split text into lines, then long lines into sentences, keeping offsets."""
    out: list[Segment] = []
    for m in re.finditer(r"[^\n]+", text):
        line, base = m.group(0), m.start()
        if len(line) <= 220:
            parts = [(line, 0)]
        else:
            parts = [(p.group(0), p.start()) for p in re.finditer(r"[^.!?]+[.!?]*", line)]
        for part, off in parts:
            stripped = part.strip()
            if not stripped:
                continue
            lead = len(part) - len(part.lstrip())
            s = base + off + lead
            out.append(Segment(stripped, s, s + len(stripped)))
    return out


_HI_NEG_AHEAD_RE = re.compile(r"^[^.\n!?]{0,40}?(?:नहीं|नही|\bnahi\b|\bnahin\b|\bnai\b)", re.I)
_CLAUSE_BREAK = re.compile(r"[.;!?]|\bbut\b|\bhowever\b|\bthough\b|\bwhereas\b", re.I)
_NOT_A_DENIAL = re.compile(r"\b(?:no|non|not)[\s-]*refund|\bno\s+(?:extra|other|hidden)\b|\bnot\s+(?:only|just)\b", re.I)


def _negated(seg: str, match_start: int) -> bool:
    """True when the phrase at match_start is denied ("we never charge a fee").

    Only looks back to the start of the current clause, and ignores phrases that sound negative
    but support a scam ("no refund of the fee", "non-refundable deposit", "not only ... but").
    """
    # Hindi / Hinglish put the negation after the phrase: "fees nahi lagegi", "फीस नहीं ली जाती"
    if _HI_NEG_AHEAD_RE.search(seg[match_start:match_start + 45]):
        return True
    window = seg[max(0, match_start - 60):match_start]
    breaks = list(_CLAUSE_BREAK.finditer(window))
    if breaks:
        window = window[breaks[-1].end():]
    if _NOT_A_DENIAL.search(window + seg[match_start:match_start + 25]):
        cleaned = _NOT_A_DENIAL.sub(" ", window)
        return bool(NEGATION_RE.search(cleaned))
    return bool(NEGATION_RE.search(window))


def _first(pattern: re.Pattern, segs: Iterable[Segment], allow_negated: bool = True):
    for seg in segs:
        for m in pattern.finditer(seg.text):
            if not allow_negated and _negated(seg.text, m.start()):
                continue
            return seg, m
    return None


def _flag(rule: str, seg: Segment, match: str, detail: str) -> Flag:
    info = RULE_INFO[rule]
    return Flag(rule, info["title"], info["severity"], seg.text, seg.start, seg.end, match, detail)


def parse_amount(num: str, unit: str | None) -> float:
    try:
        value = float(num.replace(",", ""))
    except ValueError:
        return 0.0
    unit = (unit or "").lower()
    if unit == "k":
        value *= 1_000
    elif unit.startswith(("lakh", "lac")) or unit in ("l", "lpa"):
        value *= 100_000
    return value


def _domains(text: str) -> tuple[list[str], list[str]]:
    emails = [d.lower() for d in EMAIL_RE.findall(text)]
    email_spans = [m.span() for m in EMAIL_RE.finditer(text)]
    urls = []
    for m in URL_RE.finditer(text):
        if any(s <= m.start() < e for s, e in email_spans):
            continue
        d = m.group(1).lower()
        if "." in d and not d.replace(".", "").isdigit():
            urls.append(d)
    return emails, urls


def _brands_in(text: str) -> list[str]:
    low = " " + text.lower() + " "
    found = []
    for brand in BRANDS:
        pattern = r"(?<![a-z])" + re.escape(brand.strip()) + r"(?![a-z])"
        if re.search(pattern, low):
            found.append(brand)
    return found


COMMON_TLDS = {"com", "in", "net", "org", "co", "io", "ai", "info", "biz", "xyz", "top", "online", "site", "live",
               "click", "buzz", "shop", "icu", "work", "rest", "monster", "cyou", "tk", "ml", "ga", "app", "dev",
               "jobs", "careers", "tech", "store", "link", "me", "us", "uk", "pro", "club", "space", "today"}


def _looks_like_domain(domain: str) -> bool:
    tld = domain.rsplit(".", 1)[-1]
    return tld in COMMON_TLDS or (len(tld) == 2 and tld.isalpha())


def _registered(domain: str) -> str:
    parts = domain.split(".")
    if len(parts) >= 3 and parts[-2] in ("co", "org", "net", "gov", "ac") and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


# --------------------------------------------------------------------------- #
# Rules
# --------------------------------------------------------------------------- #

FEE_RE = re.compile(
    r"\b(registration|training|joining|processing|security|onboarding|certification|certificate|"
    r"verification|document(?:ation)?|enrol?ment|kit|application|interview|visa|insurance|"
    r"refundable|caution|admin(?:istrative)?|lms|portal|activation|slot|seat|id)"
    r"(?:\s+(?:access|activation|booking|confirmation|verification))?\s*"
    r"(?:fee|fees|charge|charges|deposit|amount)\b"
    r"|\b(?:pay|deposit|transfer|send)\s+(?:a\s+|the\s+|an?\s+)?(?:small\s+|nominal\s+|one[- ]time\s+|"
    r"refundable\s+)?(?:amount|fee|fees|deposit|charges?)\b"
    r"|\b(?:pay|deposit|transfer|send)\s+(?:only\s+)?(?:₹|rs\.?|inr)\s*[\d,]+"
    r"|\brefundable\s+(?:amount|deposit)\b"
    r"|\b(?:fee|fees|charges?|deposit)\s+of\s+(?:₹|rs\.?|inr|rupees)\s*[\d,]+"
    r"|\b(?:fee|fees|charges?|deposit|amount)\b[^.\n]{0,40}\b(?:to\s+be\s+paid|must\s+be\s+paid|has\s+to\s+be\s+paid|"
    r"needs\s+to\s+be\s+paid|should\s+be\s+paid|is\s+payable|are\s+payable|is\s+mandatory|are\s+mandatory)\b"
    r"|\b(?:fees?|charges?|paise|paisa|amount|deposit)\s+(?:jama|bharn[aie]|den[aie]|bhej(?:o|na|ni|ein|en))\b"
    r"|\b(?:jama|bhej(?:o|na|ein|en)?|transfer)\s+(?:karo|karna|karein|karen|kare)\b[^.\n]{0,30}(?:₹|rs\.?|inr)\s*[\d,]+"
    r"|(?:₹|rs\.?|inr)\s*[\d,]+\s*(?:/-)?\s*(?:jama|bhej(?:o|na|ein|en)?|pay)\s+(?:karo|karna|karein|karen|kare|now)\b",
    re.I,
)

EQUIP_RE = re.compile(
    r"\b(?:pay|charges?|cost|fee|deposit|amount)\b[^.\n]{0,60}\b(laptop|id\s*card|identity\s*card|"
    r"uniform|kit|welcome\s*kit|starter\s*kit|device|sim\s*card|training\s*material|study\s*material)\b"
    r"|\b(laptop|id\s*card|identity\s*card|uniform|welcome\s*kit|starter\s*kit|training\s*material)"
    r"\b[^.\n]{0,60}\b(?:₹|rs\.?|inr|charges?|fee|pay|cost|deposit)",
    re.I,
)

PAYLINK_RE = re.compile(
    r"\b(?:razorpay\.me|rzp\.io|paytm\.me|p\.paytm\.me|phon\.pe|gpay\.app|pay\.google\.com|"
    r"instamojo\.com|imjo\.in|payu\.in|cashfree\.com/[\w/]+)\S*"
    r"|\b(?:upi\s*id|upi|g\s?pay|google\s*pay|phone\s?pe|paytm)\b[^.\n]{0,40}"
    r"(?:pay|send|transfer|scan|qr|@|number|to)\b"
    r"|\bscan\s+(?:the\s+)?qr\b",
    re.I,
)

MSG_RE = re.compile(
    r"\bt\.me/\S+|\bwa\.me/\S+|\bchat\.whatsapp\.com/\S+"
    r"|\b(?:contact|message|ping|reach|text|dm|connect|join|chat|baat)\b[^.\n]{0,40}\b(?:on|via|through|in|pe|par)\s+"
    r"(?:our\s+|my\s+|the\s+)?(?:telegram|whatsapp)\b"
    r"|\b(?:telegram|whatsapp)\s+(?:only|group|channel|id|handle|me)\b"
    r"|\bonly\s+(?:on\s+|via\s+)?(?:telegram|whatsapp)\b"
    r"|\b(?:telegram|whatsapp)\s+(?:pe|par)\s+(?:contact|message|msg|baat)\b"
    r"|\b(?:discussions?|communications?|conversations?|talks?|correspondence|process)\b[^.\n]{0,30}\b(?:through|via|on|over)\s+(?:telegram|whatsapp)\b"
    r"|\b(?:telegram|whatsapp)\s+(?:karo|karein|karen|kare)\b",
    re.I,
)

NO_INTERVIEW_RE = re.compile(
    r"\bno\s+(?:interview|interviews|test|written\s+test|technical\s+round|selection\s+process)\b"
    r"|\bwithout\s+(?:needing\s+to\s+(?:go\s+through|attend)\s+|having\s+to\s+(?:go\s+through|attend)\s+)?(?:any\s+)?(?:an\s+)?(?:further\s+|more\s+|formal\s+)?(?:interviews?|tests?)\b"
    r"|\bdirect\s+hire\s+without\b|\b(?:skip|skipping|waive|waived)\s+(?:the\s+)?(?:interview|selection)\s*(?:process|round)?\b"
    r"|\bdirect\s+(?:joining|selection|offer|appointment)\b"
    r"|\b(?:selected|shortlisted)\s+(?:directly|without)\b"
    r"|\binterview\s+(?:is\s+)?not\s+(?:required|needed)\b"
    r"|\bspot\s+offer\b",
    re.I,
)

# "Immediately", "urgent" and "ASAP" are everyday words in genuine postings ("start immediately",
# "urgent requirement"), so on their own they only count when tied to an action the candidate is
# pushed to take (pay, confirm, reply, register...). Deadlines in hours and scarcity always count.
_ACT = (r"(?:pay|paid|payment|deposit|transfer|send|share|confirm|register|registration|reply|"
        r"contact(?!\s+(?:you|candidates|applicants|the\s+candidate))|call(?!\s+(?:you|candidates|applicants))|"
        r"whatsapp|accept|complete|submit|book|block|secure|claim|join\s+(?:the\s+)?group)")
URGENCY_RE = re.compile(
    r"\b" + _ACT + r"\b[^.\n]{0,30}\b(?:immediately|urgently|asap|right\s+now|right\s+away|at\s+the\s+earliest)\b"
    r"|\b(?:immediately|urgently|asap)\b[^.\n]{0,12}\b" + _ACT + r"\b"
    r"|\burgent(?:ly)?\b[^.\n]{0,20}\b(?:payment|deposit|confirmation|reply|response)\b"
    r"|\btreat\s+(?:this|it)\s+as\s+(?:very\s+)?urgent\b"
    r"|\bwithin\s+(?:the\s+next\s+)?\d+\s*(?:hours?|hrs?|minutes?|mins?)\b"
    r"|\btoday\s+only\b|\blimited\s+(?:seats|slots|time\s+offer|period\s+offer)\b|\bonly\s+\d+\s+(?:seats|slots|positions)\s+(?:left|remaining)\b"
    r"|\blast\s+(?:date|chance|day)\s+(?:is\s+|to\s+\w+\s+is\s+)?today\b|\bhurry\b|\bact\s+(?:fast|now)\b|\bbefore\s+(?:it'?s\s+)?too\s+late\b"
    r"|\boffer\s+(?:will\s+)?(?:expire|lapse|be\s+cancell?ed|stands\s+cancell?ed)\b|\b(?:by|before|till|until)\s+(?:tonight|end\s+of\s+(?:the\s+)?day|eod|midnight)\b"
    r"|\bvalid\s+(?:only\s+)?(?:till|until|for)\s+(?:today|tonight|\d+\s*(?:hours?|hrs?))\b"
    r"|\bwithin\s+(?:today|tomorrow)\b|\b(?:otherwise|or\s+else|failing\s+which)\b[^.\n]{0,40}\b(?:cancell?ed|forfeit(?:ed)?|lapse|withdrawn|given\s+to\s+(?:another|other))\b"
    r"|\b(?:jaldi|turant|abhi)\s+(?:karo|kare|karein|bhejo|pay|confirm)\b",
    re.I,
)

TASK_RE = re.compile(
    r"\b(?:like|liking|subscribe|subscribing|follow|following|rate|rating|review|reviewing)\b[^.\n]{0,30}\b(?:videos?|youtube|channels?|"
    r"products?|hotels?|restaurants?|posts?|pages?|google\s+maps?|apps?)\b[^.\n]{0,60}"
    r"\b(?:earn|paid|pay|₹|rs|per|income|commission)\b"
    r"|\b(?:prepaid|paid|merchant|vip)\s+tasks?\b|\btask[- ]based\s+(?:job|work|income)\b"
    r"|\bper\s+(?:task|like|review|video)\b|\bcommission\s+(?:per|on)\s+(?:each\s+)?(?:task|order)\b",
    re.I,
)

DOCS_RE = re.compile(
    r"\b(?:send|share|submit|provide|upload|whatsapp)\b[^.\n]{0,50}\b(?:aadhaa?r|pan\s*card|pan|bank\s+(?:details|account|passbook)"
    r"|account\s+number|ifsc|atm\s+card|debit\s+card|card\s+details|otp|cvv|net\s*banking)\b"
    r"|\b(?:aadhaa?r|pan\s*card|bank\s+(?:details|account)|ifsc|otp)\b[^.\n]{0,40}\b(?:immediately|today|asap|via\s+whatsapp|on\s+whatsapp|to\s+confirm)\b",
    re.I,
)

SHORT_RE = re.compile(
    r"\b(?:bit\.ly|tinyurl\.com|t\.ly|cutt\.ly|rb\.gy|shorturl\.at|is\.gd|goo\.gl|tiny\.cc|ow\.ly|"
    r"rebrand\.ly|shorte\.st|forms\.gle|bitly\.com)/\S+",
    re.I,
)

ENTRY_LEVEL_RE = re.compile(
    r"\b(?:fresher|freshers|intern|internship|interns|student|students|no\s+experience|0\s*-?\s*1\s*years?"
    r"|part[- ]time|work\s+from\s+home|wfh|housewi(?:fe|ves)|12th\s+pass|10th\s+pass|any\s+graduate|"
    r"anyone\s+can\s+apply|trainee|graduate\s+trainee)\b",
    re.I,
)
PERIOD_RE = re.compile(
    r"(per\s+day|/\s*day|a\s+day|daily|per\s+hour|/\s*hr|/\s*hour|an\s+hour|per\s+week|weekly|"
    r"per\s+task|per\s+month|/\s*month|monthly|a\s+month|p\.?m\.?\b|stipend|per\s+annum|p\.?a\.?\b|lpa|ctc|annual)",
    re.I,
)



# --------------------------------------------------------------------------- Hindi / Hinglish
# Devanagari and romanised Hindi phrasings of the same patterns. Hindi puts the negation after the
# noun ("hum koi fees nahi lete", "हम कोई फीस नहीं लेते"), so _negated also looks a little ahead
# for नहीं / nahi.
_HI = lambda p: re.compile(p, re.I)  # noqa: E731
HI_FEE_RE = _HI(
    r"(?:रजिस्ट्रेशन|पंजीकरण|ट्रेनिंग|प्रशिक्षण|सिक्योरिटी|जॉइनिंग|ज्वाइनिंग|आवेदन|प्रोसेसिंग|वेरिफिकेशन)\s*(?:फीस|शुल्क|चार्ज|राशि)"
    r"|(?:फीस|शुल्क|पैसे|राशि|रुपये|रुपए)\s*(?:जमा|भेज|भुगतान|देने|देना|देनी)"
    r"|(?:₹|रु\.?|rs\.?)\s*[\d,]+\s*(?:/-)?\s*(?:जमा|भेजें|भेजो|का\s+भुगतान)"
    r"|\b(?:registration|joining|training|security|processing)\s+(?:fees?|charges?|amount)\s+(?:lagega|lagegi|lagenge|dena|deni|dene|bharna|bharni)\b"
    r"|\b(?:fees?|charges?|paise|paisa|amount)\s+(?:lagega|lagegi|lagenge|lagta|lagti)\b"
    r"|\b(?:pay|payment|bhugtan)\s+(?:karna|karni|karo|karein|karen)\s+(?:hoga|hogi|padega|padegi)\b"
)
HI_EQUIP_RE = _HI(
    r"(?:लैपटॉप|आईडी\s*कार्ड|किट|यूनिफॉर्म)\s*(?:के\s+लिए\s+)?(?:(?:₹|रु\.?|rs\.?)\s*[\d,]+\s*(?:/-)?\s*)?(?:का\s+)?(?:चार्ज|शुल्क|पैसे|फीस|भुगतान)"
    r"|\b(?:laptop|id\s*card|kit|uniform)\s+(?:ke\s+liye|ka|ki)\s+(?:charge|fees?|paise|payment)\b"
)
HI_NO_INTERVIEW_RE = _HI(
    r"(?:बिना|बगैर)\s*(?:किसी\s+)?(?:इंटरव्यू|साक्षात्कार|टेस्ट)|(?:इंटरव्यू|साक्षात्कार)\s*(?:की\s+)?(?:ज़रूरत|जरूरत|आवश्यकता)\s*नहीं"
    r"|(?:कोई|no)\s+(?:इंटरव्यू|साक्षात्कार)\s*नहीं|सीधी?\s+(?:जॉइनिंग|ज्वाइनिंग|भर्ती)"
    r"|\bbina\s+(?:kisi\s+)?interview\b|\binterview\s+(?:ki\s+)?(?:zarurat|jarurat|zaroorat|jaroorat)\s+nahi\b|\binterview\s+nahi\b"
    r"|\bdirect\s+joining\b"
)
HI_URGENCY_RE = _HI(
    r"(?:तुरंत|फौरन|जल्दी|आज\s+ही)\s*(?:जमा|भुगतान|पेमेंट|कन्फर्म|भेजें|भेजो|करें|करो)"
    r"|\d+\s*घंटे\s*(?:के\s+)?(?:अंदर|भीतर|में)|सीटें\s+सीमित|सीमित\s+सीटें"
    r"|\b(?:jaldi|turant|abhi|aaj\s+hi)\s+(?:pay|payment|confirm|jama|bhejo|bhejein|karo|karein|karen|kare)\b"
    r"|\b\d+\s*ghante\s+(?:ke\s+)?(?:andar|me|mein)\b|\bseats?\s+(?:limited|kam)\s+(?:hai|hain)\b"
)
HI_MSG_RE = _HI(
    r"(?:व्हाट्सएप|व्हाट्सऐप|टेलीग्राम)\s*(?:पर|पे)\s*(?:ही\s+)?(?:संपर्क|मैसेज|बात|जुड़ें|जुड़िए)"
    r"|(?:सिर्फ|केवल)\s+(?:व्हाट्सएप|टेलीग्राम)"
    r"|\b(?:sirf|keval|only)\s+(?:whatsapp|telegram)\s+(?:pe|par)\b"
)
HI_DOCS_RE = _HI(
    r"(?:आधार|पैन\s*कार्ड|पैन|बैंक\s*(?:डिटेल|विवरण|खाता|अकाउंट)|ओटीपी|OTP)\s*(?:नंबर\s+|कार्ड\s+)?(?:की\s+फोटो\s+)?(?:भेजें|भेजो|भेजिए|शेयर|बताएं|बताओ|दें|दीजिए)"
    r"|\b(?:aadhaa?r|pan\s*card|pan|bank\s+(?:details|account)|otp)\s+(?:bhejo|bhejein|bhejiye|share\s+karo|batao|bataiye|do|dijiye)\b"
)
HI_TASK_RE = _HI(
    r"(?:लाइक|सब्सक्राइब|रिव्यू|रेटिंग)\s*[^.\n]{0,40}(?:कमाएं|कमाइए|कमाओ|कमाई|पैसे\s+कमा)"
    r"|\b(?:like|subscribe|review|rating)\s+(?:karo|karke|kijiye|karein)\b[^.\n]{0,40}\b(?:kamao|kamaiye|kamaye|kamai|paise)\b"
    r"|\bghar\s+baithe\s+(?:kamao|kamaiye|kamaye|kamai|paise)\b|घर\s+बैठे\s+(?:कमाएं|कमाइए|कमाई|पैसे)"
)


def _first_any(patterns, segs, allow_negated=True):
    for p in patterns:
        hit = _first(p, segs, allow_negated=allow_negated)
        if hit:
            return hit
    return None


def rule_fee(segs: list[Segment], text: str) -> list[Flag]:
    hit = _first_any((FEE_RE, HI_FEE_RE), segs, allow_negated=False)
    if not hit:
        return []
    seg, m = hit
    return [_flag("fee_request", seg, m.group(0),
                  "Genuine employers do not charge candidates to apply, train, verify or join.")]


def rule_equipment(segs, text):
    hit = _first_any((EQUIP_RE, HI_EQUIP_RE), segs, allow_negated=False)
    if not hit:
        return []
    seg, m = hit
    return [_flag("pay_for_equipment", seg, m.group(0),
                  "Employers provide laptops, ID cards and kits; they do not bill new hires for them.")]


def rule_payment(segs, text):
    for seg in segs:
        m = UPI_RE.search(seg.text)
        if m and not _negated(seg.text, m.start()):
            return [_flag("payment_channel", seg, m.group(0),
                          "The offer contains a UPI ID, which is used to receive money, not to pay salaries.")]
    hit = _first(PAYLINK_RE, segs, allow_negated=False)
    if hit:
        seg, m = hit
        return [_flag("payment_channel", seg, m.group(0),
                      "The offer points to a payment link or payment app.")]
    return []


def rule_free_email(segs, text):
    claims_company = bool(_brands_in(text)) or bool(re.search(
        r"\b(?:pvt\.?|private|ltd\.?|limited|llp|inc\.?|technologies|solutions|corporation|"
        r"hr\s+(?:team|department|manager|executive)|human\s+resources|talent\s+acquisition|recruitment\s+team)\b",
        text, re.I))
    if not claims_company:
        return []
    for seg in segs:
        for m in EMAIL_RE.finditer(seg.text):
            dom = m.group(1).lower()
            if dom in FREE_EMAIL_DOMAINS:
                return [_flag("free_email_company", seg, m.group(0),
                              f"A company is claimed, but the contact address uses the free {dom} service.")]
    return []


def rule_domain_mismatch(segs, text):
    brands = _brands_in(text)
    for seg in segs:
        candidates = [(m.group(0), m.group(1).lower()) for m in EMAIL_RE.finditer(seg.text)]
        email_spans = [m.span() for m in EMAIL_RE.finditer(seg.text)]
        for m in URL_RE.finditer(seg.text):
            if any(s <= m.start() < e for s, e in email_spans):
                continue
            candidates.append((m.group(0), m.group(1).lower()))
        for raw, dom in candidates:
            if dom in FREE_EMAIL_DOMAINS or SHORT_RE.search(raw) or "." not in dom or not _looks_like_domain(dom):
                continue
            reg = _registered(dom)
            for brand in brands:
                official = BRANDS[brand]
                if any(reg == o or dom.endswith("." + o) for o in official):
                    continue
                token = brand.strip().replace(" ", "")
                if token in dom.replace("-", "").replace(".", "") or dom.endswith(SUSPICIOUS_TLDS):
                    return [_flag("domain_mismatch", seg, raw,
                                  f"The offer names {brand.strip().title()}, whose official domain is "
                                  f"{official[0]}, but uses {dom}.")]
            if not brands and dom.endswith(SUSPICIOUS_TLDS) and ("@" in raw or "career" in dom or "job" in dom):
                return [_flag("domain_mismatch", seg, raw,
                              f"The domain {dom} uses an unusual extension that legitimate employers rarely use.")]
    return []


def rule_messaging(segs, text):
    hit = _first_any((MSG_RE, HI_MSG_RE), segs, allow_negated=False)
    if not hit:
        return []
    seg, m = hit
    return [_flag("messaging_only", seg, m.group(0),
                  "Real recruiters use company email and scheduled interviews, not chat apps alone.")]


def rule_no_interview(segs, text):
    hit = _first_any((NO_INTERVIEW_RE, HI_NO_INTERVIEW_RE), segs)
    if not hit:
        return []
    seg, m = hit
    return [_flag("no_interview", seg, m.group(0),
                  "Being hired with no interview or assessment is a common sign of a scam.")]


_EMPLOYER_PROMISE = re.compile(r"\b(?:we|we'll|we\s+will|will|shall|our\s+team|recruiter|hr)\b[^.\n]{0,40}"
                               r"\b(?:contact|call|reach|respond\s+to|get\s+back\s+to|revert\s+to)\s+you\b", re.I)


def rule_urgency(segs, text):
    segs = [s for s in segs if not (_EMPLOYER_PROMISE.search(s.text) and not FEE_RE.search(s.text))]
    hit = _first_any((URGENCY_RE, HI_URGENCY_RE), segs, allow_negated=False)
    if not hit:
        return []
    seg, m = hit
    return [_flag("urgency", seg, m.group(0),
                  "Deadlines measured in hours are used to stop you from checking the offer.")]


def rule_task(segs, text):
    hit = _first_any((TASK_RE, HI_TASK_RE), segs, allow_negated=False)
    if not hit:
        return []
    seg, m = hit
    return [_flag("task_scam", seg, m.group(0),
                  "Paying people to like videos or rate products is the opening of the 'task' scam.")]


def rule_docs(segs, text):
    hit = _first_any((DOCS_RE, HI_DOCS_RE), segs, allow_negated=False)
    if not hit:
        return []
    seg, m = hit
    return [_flag("sensitive_documents", seg, m.group(0),
                  "Bank, Aadhaar, PAN or OTP details are requested before any formal hiring step.")]


def rule_short_link(segs, text):
    hit = _first(SHORT_RE, segs)
    if not hit:
        return []
    seg, m = hit
    return [_flag("short_link", seg, m.group(0), "Shortened links hide where they really go.")]


def rule_unrealistic_pay(segs, text):
    if not ENTRY_LEVEL_RE.search(text):
        return []
    for seg in segs:
        for m in AMOUNT_RE.finditer(seg.text):
            num = m.group(1) or m.group(3) or m.group(5)
            unit = m.group(2) or m.group(4)
            if not num:
                continue
            value = parse_amount(num, unit)
            if value <= 0:
                continue
            ctx = seg.text[m.start():m.end() + 30].lower()
            before = seg.text[max(0, m.start() - 30):m.start()].lower()
            pm = PERIOD_RE.search(ctx) or PERIOD_RE.search(before)
            period = pm.group(1).lower() if pm else ""
            if (unit or "").lower() == "lpa":
                period = "lpa"
            too_high = False
            if any(p in period for p in ("day", "daily")):
                too_high = value >= 1500
            elif "hour" in period or "hr" in period:
                too_high = value >= 800
            elif "week" in period:
                too_high = value >= 15000
            elif "task" in period:
                too_high = value >= 150
            elif any(p in period for p in ("annum", "lpa", "ctc", "annual", "p.a", "pa")):
                too_high = value >= 1_800_000
            elif any(p in period for p in ("month", "p.m", "pm", "stipend")):
                is_intern = bool(re.search(r"\b(intern|internship|student|stipend)\b", text, re.I))
                too_high = value >= (80_000 if is_intern else 150_000)
            if too_high:
                return [_flag("unrealistic_pay", seg, m.group(0),
                              "The pay quoted is far above typical Indian pay for an entry-level, "
                              "intern or part-time role.")]
    return []


RULES: list[Callable[[list[Segment], str], list[Flag]]] = [
    rule_fee, rule_equipment, rule_payment, rule_free_email, rule_domain_mismatch, rule_messaging,
    rule_no_interview, rule_urgency, rule_unrealistic_pay, rule_task, rule_docs, rule_short_link,
]
RULE_IDS = list(RULE_INFO.keys())


def run_rules(text: str) -> list[Flag]:
    """Run every rule and return flags, one per rule at most, in text order."""
    text = text or ""
    segs = segments(text)
    flags: list[Flag] = []
    for rule in RULES:
        flags.extend(rule(segs, text))
    # equipment payment implies a fee; avoid quoting the same line twice under two titles
    rules_hit = {f.rule for f in flags}
    if "pay_for_equipment" in rules_hit and "fee_request" in rules_hit:
        fee = next(f for f in flags if f.rule == "fee_request")
        eq = next(f for f in flags if f.rule == "pay_for_equipment")
        if fee.start == eq.start:
            flags.remove(fee)
    flags.sort(key=lambda f: (f.start, RULE_IDS.index(f.rule)))
    return flags


def rule_vector(flags: list[Flag]) -> list[int]:
    hit = {f.rule for f in flags}
    return [1 if r in hit else 0 for r in RULE_IDS]


# --------------------------------------------------------------------------- classifier input
_DENIABLE = None


def mask_denials(text: str) -> str:
    """Text for the classifier: money and document requests that the offer DENIES ("we never charge a
    registration fee") are replaced by one marker token. A bag-of-words model cannot read negation, so
    without this an anti-fraud disclaimer looks like a scam. The rules themselves never see this text."""
    global _DENIABLE
    if _DENIABLE is None:
        _DENIABLE = (FEE_RE, EQUIP_RE, PAYLINK_RE, DOCS_RE, HI_FEE_RE, HI_EQUIP_RE, HI_DOCS_RE)
    text = normalize(text or "")
    out, pos = [], 0
    spans = []
    for seg in segments(text):
        for pattern in _DENIABLE:
            for m in pattern.finditer(seg.text):
                if _negated(seg.text, m.start()):
                    spans.append((seg.start + m.start(), seg.start + m.end()))
    for a, b in sorted(spans):
        if a < pos:
            continue
        out.append(text[pos:a])
        out.append(" veritasdeniedrequest ")
        pos = b
    out.append(text[pos:])
    return "".join(out)


def mask_denials_batch(texts):
    return [mask_denials(t) for t in texts]
