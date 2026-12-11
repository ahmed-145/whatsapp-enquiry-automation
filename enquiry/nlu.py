"""Understanding an inbound message: English and Egyptian/Gulf Arabic.

Rule-based on purpose. The demo has to run offline, deterministically, and a
rule set in the repo can be audited by the client; a prompt cannot. The
functions are narrow so a model can replace any one of them later without
touching the pipeline (see docs/design.md).
"""
from __future__ import annotations

import re
import unicodedata

from .config import Config

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_TASHKEEL = re.compile(r"[\u064B-\u0652\u0670\u0640]")

OPT_OUT = "opt_out"
HUMAN = "human"
BOOK_VIEWING = "book_viewing"
GREETING = "greeting"
OTHER = "other"

_OPT_OUT_WORDS = [
    "stop", "unsubscribe", "remove me", "do not message", "dont message",
    "don't message", "leave me alone", "بلاش رسايل", "لا ترسل", "وقف الرسائل",
    "الغاء الاشتراك", "مش عايز رسايل",
]
_HUMAN_WORDS = [
    "human", "real person", "an agent", "agent please", "call me",
    "speak to someone", "talk to someone", "manager", "موظف", "حد بشري",
    "اتكلم مع حد", "كلمني", "مسؤول",
]
_BOOK_WORDS = [
    "viewing", "view it", "see it", "see the flat", "see the apartment",
    "visit", "appointment", "book a viewing", "معاينة", "زيارة", "اشوف",
    "موعد", "عايز اشوف", "ازور",
]
_GREETING_WORDS = [
    "hi", "hello", "hey", "good morning", "good evening", "salam",
    "السلام عليكم", "مرحبا", "اهلا", "ازيك", "هاي", "صباح الخير",
]

_MULTIPLIERS = {
    "million": 1_000_000, "m": 1_000_000, "mn": 1_000_000,
    "مليون": 1_000_000, "thousand": 1_000, "k": 1_000, "الف": 1_000,
}
_BUDGET_WITH_MULT = re.compile(
    r"(\d[\d,]*(?:\.\d+)?)\s*(million|thousand|mn|m|k|مليون|الف)(?![a-z])"
)
_BUDGET_BARE = re.compile(
    r"(\d[\d,]*(?:\.\d+)?)\s*(?:aed|dhs?|dirham|درهم|usd|\$)"
)

_TIMING_RULES = [
    ("asap", ["asap", "as soon as possible", "today", "tonight", "right now",
              "النهارده", "اليوم", "حالا", "دلوقتي"]),
    ("weekend", ["this weekend", "weekend", "saturday", "sunday", "sat", "sun",
                 "الويك اند", "نهاية الاسبوع", "السبت", "الاحد"]),
    ("next_week", ["next week", "الاسبوع الجاي", "الاسبوع القادم"]),
    ("this_week", ["this week", "during the week", "weekday", "this thursday",
                   "الاسبوع ده", "هذا الاسبوع", "خلال الاسبوع"]),
    ("tomorrow", ["tomorrow", "tmrw", "بكرة", "بكره", "غدا"]),
    ("flexible", ["flexible", "anytime", "any time", "مرن", "اي وقت"]),
]

_RENT_WORDS = ["rent", "rental", "renting", "per year", "yearly", "annual",
               "ايجار", "للايجار", "سنوي"]
_BUY_WORDS = ["buy", "buying", "purchase", "to own", "شراء", "اشتري", "تمليك", "تملك"]


def normalize(text: str) -> str:
    """Lowercase, strip Arabic diacritics, unify alef/ya/ta-marbuta, ASCII digits."""
    t = unicodedata.normalize("NFKC", text or "")
    t = t.translate(_AR_DIGITS).lower()
    t = _TASHKEEL.sub("", t)
    for src, dst in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه")):
        t = t.replace(src, dst)
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def _has_phrase(text: str, phrase: str) -> bool:
    p = normalize(phrase).strip()
    if not p:
        return False
    if p.isalnum() and len(p) <= 3:
        return re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", text) is not None
    return p in text


def detect_intent(text: str) -> str:
    t = normalize(text)
    if any(_has_phrase(t, w) for w in _OPT_OUT_WORDS):
        return OPT_OUT
    if any(_has_phrase(t, w) for w in _HUMAN_WORDS):
        return HUMAN
    if any(_has_phrase(t, w) for w in _BOOK_WORDS):
        return BOOK_VIEWING
    if any(_has_phrase(t, w) for w in _GREETING_WORDS):
        return GREETING
    return OTHER


def extract_area(text: str, cfg: Config) -> str | None:
    """Longest alias wins, so 'jumeirah beach residence' beats 'jbr'."""
    t = normalize(text)
    best: tuple[int, str] | None = None
    for area in cfg.areas:
        for alias in area["aliases"]:
            a = normalize(alias)
            if _has_phrase(t, a) and (best is None or len(a) > best[0]):
                best = (len(a), area["name"])
    return best[1] if best else None


def extract_budget(text: str) -> int | None:
    """A budget in AED, or None.

    Requires a multiplier ('1.2m', '900k', '2 مليون') or a currency word, so
    '3 bed' and '2 bathrooms' are not read as budgets.
    """
    t = normalize(text)
    for match in _BUDGET_WITH_MULT.finditer(t):
        number = float(match.group(1).replace(",", ""))
        value = number * _MULTIPLIERS[match.group(2)]
        if 20_000 <= value <= 60_000_000:
            return int(value)
    for match in _BUDGET_BARE.finditer(t):
        value = float(match.group(1).replace(",", ""))
        if 20_000 <= value <= 60_000_000:
            return int(value)
    return None


def extract_timing(text: str) -> str | None:
    t = normalize(text)
    for label, phrases in _TIMING_RULES:
        if any(_has_phrase(t, p) for p in phrases):
            return label
    return None


def extract_deal_type(text: str) -> str | None:
    t = normalize(text)
    rent = any(_has_phrase(t, w) for w in _RENT_WORDS)
    buy = any(_has_phrase(t, w) for w in _BUY_WORDS)
    if rent and not buy:
        return "rent"
    if buy and not rent:
        return "buy"
    return None


_SPAM_PHRASES = [
    "sell your property", "we sell leads", "guaranteed leads", "cheap leads",
    "seo services", "crypto", "loan offer", "bulk messaging", "marketing services",
]


def looks_like_spam(text: str) -> bool:
    """Obvious cold spam, so we do not answer it.

    Answering spam confirms a live business number and buys more of it. The
    rules are deliberately narrow: a phrase from the list, or a link together
    with mostly-capitalised shouting. A real enquiry that happens to contain a
    link is caught by neither.
    """
    t = normalize(text)
    if any(phrase in t for phrase in _SPAM_PHRASES):
        return True
    has_link = "http" in t or "www." in t or ".com" in t or ".example" in t
    letters = [c for c in text if c.isalpha()]
    shouting = bool(letters) and sum(1 for c in letters if c.isupper()) / len(letters) > 0.6
    return has_link and shouting


def score_lead(lead: dict, cfg: Config) -> int:
    """0-100. Only counts fields the person actually gave us."""
    score = 0
    if lead.get("area"):
        score += 35
    if lead.get("budget_aed"):
        score += 30
    if lead.get("timing"):
        score += 15
    if lead.get("deal_type"):
        score += 10
    if lead.get("status") == "booked":
        score += 10
    return min(score, 100)


def next_question(lead: dict) -> str | None:
    """The first thing we still need, in the order a person would ask it."""
    for field in ("area", "budget_aed", "timing"):
        if not lead.get(field):
            return "budget" if field == "budget_aed" else field
    return None
