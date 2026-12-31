"""Deciding in code that the caller is saying goodbye, and what Aria says back. Plain Python, no LiveKit.

A turn counts as a goodbye only when EVERY word of it is a thank-you, a bye, a "that's all" or a small filler
("ok", "so much", "ji"), and at least one word is a real closing phrase. So "thank you" and "ok bye" end the
call, but "thank you, where is my order?" does not: "where", "is" and "order" are not on the list, so the
caller still has something to ask. The model is not asked, so the decision is quick and always the same.

It never ends a call while a cancellation is waiting for the caller's answer (see OrderDesk), because then
"no thanks" or "thank you" may be the answer to "shall I cancel it?".
"""

from __future__ import annotations

import re
import unicodedata
from typing import Protocol

# --- the words ---------------------------------------------------------------------------------------------------

# At least one of these must be present. Written without punctuation or apostrophes ("thats all").
_CLOSING = """
thank you|thankyou|thanks|thank|thanx|thx|many thanks|bye|byebye|bye bye|goodbye|good bye|see you|see ya|
take care|thats all|that is all|thats it|that is it|nothing else|nothing more|no more|im good|i am good|
all good|no thank you|not now|good night|cheers|
dhanyavad|dhanyawad|dhanyvad|dhanyavaad|dhanaywad|dhanyabad|shukriya|shukria|shukriyaa|bas itna hi|bas itna|
bas|itna hi|alvida|aur kuch nahi|aur kuchh nahi|aur kuch nahin|kuch nahi|kuchh nahi|kuch nahin|
nahi chahiye|nahin chahiye|
धन्यवाद|शुक्रिया|थैंक यू|थैंक्यू|थैंक्स|थैंक|थैन्क यू|बाय|बाय बाय|बाइ|अलविदा|बस इतना ही|बस इतना|बस|इतना ही|
और कुछ नहीं|और कुछ नही|कुछ नहीं|कुछ नही|नहीं चाहिए|नही चाहिए|नो थैंक्स|नो थैंक यू|गुड बाय|गुडबाय|गुड नाइट
"""

# Allowed around a closing phrase, never on their own. "yes" and "haan" are NOT here: "yes, thank you" is an answer.
_FILLER = """
ok|okay|okey|alright|all right|fine|cool|great|perfect|nice|sure|so|very|much|so much|a lot|lot|really|again|
you|too|for|your|the|help|for your help|for helping me|for calling|have|a|day|good|then|that|is|all|ill|call|later|
sir|maam|madam|no|nope|nah|just|it|was|helpful|
theek|thik|hai|acha|accha|achha|chalo|chaliye|ji|jee|bahut|bohot|bahot|bhut|aap|aapka|aapki|madad|ke|liye|
ka|ki|nahi|nahin|na|namaste|namaskar|phir|fir|milte|hain|to|tab|
ओके|ठीक|है|जी|बहुत|आप|आपका|आपकी|मदद|के|लिए|का|की|नहीं|नही|नो|सो|मच|वेरी|यू|फिर|तो|अच्छा|चलिए|चलो|सर|मैडम|नमस्ते|
नमस्कार|हैं|मिलते|इतना
"""


def _phrases(block: str) -> set[tuple[str, ...]]:
    return {tuple(p.split()) for p in block.replace("\n", "").split("|") if p.strip()}


_CLOSING_PHRASES = _phrases(_CLOSING)
_FILLER_PHRASES = _phrases(_FILLER)
_LONGEST = max(len(p) for p in _CLOSING_PHRASES | _FILLER_PHRASES)

_NOT_A_WORD = re.compile(r"[^\w\s\u0900-\u097F]")


def words(text: str) -> list[str]:
    """Lower-case words with punctuation, apostrophes and Devanagari full stops removed."""
    text = unicodedata.normalize("NFKC", text).lower().replace("\u2019", "'").replace("'", "")
    text = text.replace("\u0964", " ").replace("\u0965", " ")  # । and ॥
    return _NOT_A_WORD.sub(" ", text).split()


def is_closing(text: str) -> bool:
    """True if the whole turn is a goodbye or a thank-you and nothing else."""
    tokens = words(text)
    found_closing = False
    i = 0
    while i < len(tokens):
        for size in range(min(_LONGEST, len(tokens) - i), 0, -1):
            phrase = tuple(tokens[i : i + size])
            if phrase in _CLOSING_PHRASES:
                found_closing = True
            elif phrase not in _FILLER_PHRASES:
                continue
            i += size
            break
        else:
            return False  # a word that is not a goodbye word: the caller has something else to say
    return found_closing


# --- the decision ---------------------------------------------------------------------------------------------------


class Desk(Protocol):
    @property
    def awaiting_cancel_answer(self) -> bool: ...


MIN_CONFIDENCE = 0.5  # a doubtful transcript (noise heard as "thank you") must not hang up on a caller


def should_end_call(text: str, desk: Desk, confidence: float | None = None) -> bool:
    """Whether Aria should say goodbye and hang up after this turn."""
    if desk.awaiting_cancel_answer:
        return False
    if confidence is not None and confidence < MIN_CONFIDENCE:
        return False
    return is_closing(text)


# --- the language and the words Aria answers with ---------------------------------------------------------------

_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_LATIN = re.compile(r"[A-Za-z]")
# Hindi written in English letters. A caller who types or is transcribed this way is speaking Hinglish.
_ROMAN_HINDI = {
    tuple(p.split())
    for p in (
        "dhanyavad dhanyawad dhanyvad dhanyavaad dhanaywad dhanyabad shukriya shukria shukriyaa alvida "
        "aap aapka aapki mera meri kahan kya hai nahi nahin theek acha accha madad bas itna kuch kuchh chahiye aur ji jee bahut bohot namaste"
    ).split()
}
LANGUAGES = ("English", "Hindi", "Hinglish")


def language_of(texts: list[str]) -> str | None:
    """English, Hindi or Hinglish from the script of the text, or None if it says nothing (like "thank you")."""
    joined = " ".join(texts)
    dev, lat = len(_DEVANAGARI.findall(joined)), len(_LATIN.findall(joined))
    if dev:
        return "Hindi" if dev / (dev + lat) >= 0.6 else "Hinglish"
    tokens = set(words(joined))
    return "Hinglish" if any(marker[0] in tokens for marker in _ROMAN_HINDI) else None


def goodbye_language(setting: str, closing_text: str, earlier_caller_turns: list[str]) -> str:
    """A fixed language setting wins. Otherwise: what the closing words show, then how the caller has been
    speaking, then English."""
    if setting in LANGUAGES:
        return setting
    return language_of([closing_text]) or language_of(earlier_caller_turns) or "English"

GOODBYES: dict[str, dict[str, str]] = {
    "English": {
        "Friendly": "You're welcome! Thanks for calling Aura Skincare. Take care, goodbye!",
        "Formal": "You are most welcome. Thank you for calling Aura Skincare. Goodbye.",
        "Empathetic": "You're welcome. I'm glad I could help. Take care, goodbye.",
    },
    "Hindi": {
        "Friendly": "आपका स्वागत है! Aura Skincare को कॉल करने के लिए धन्यवाद। अपना ध्यान रखिएगा, नमस्ते!",
        "Formal": "आपका स्वागत है। Aura Skincare को कॉल करने के लिए धन्यवाद। नमस्कार।",
        "Empathetic": "आपका स्वागत है। मुझे खुशी है कि मैं मदद कर सकी। अपना ध्यान रखिएगा, नमस्ते।",
    },
    "Hinglish": {
        "Friendly": "आपका स्वागत है! Aura Skincare को call करने के लिए thank you. Take care, goodbye!",
        "Formal": "आपका स्वागत है। Aura Skincare को call करने के लिए धन्यवाद. Goodbye.",
        "Empathetic": "आपका स्वागत है। I'm glad I could help. अपना ध्यान रखिएगा, goodbye.",
    },
}


def goodbye_text(language: str, tone: str) -> str:
    """The short goodbye, in this language and tone. Fixed wording, so it needs no model and starts at once."""
    by_tone = GOODBYES.get(language, GOODBYES["English"])
    return by_tone.get(tone, by_tone["Friendly"])