"""Turn digits in Aria's reply into words, just before text-to-speech. Plain Python, no LiveKit.

Why: Cartesia and Sarvam both expand digits themselves, following the language code we give them
(Cartesia "hi", Sarvam "hi-IN"). That code is fixed for the whole call, so "4" in an English reply
was spoken "char" and "850" "aat sau pachas". The LiveKit plugins send one fixed language and cannot
change it per reply (Cartesia's API has a separate `normalization` field, but plugin 1.9.7 never
sends it). So the numbers are written out as words here, in the language of each sentence.

Only the speech changes. The transcript and the chat history keep the digits the model wrote,
because LiveKit applies text transforms to the text-to-speech input only.

Language of a sentence: Devanagari in it means Hindi words, otherwise English words.
What is spoken, for example:
  "Rs 850", "850 rupees"  ->  "eight hundred fifty rupees"   /  "आठ सौ पचास रुपये"   (an amount)
  "ORD-101", "BD-982103"  ->  "O R D one zero one"          /  "ओ आर डी एक शून्य एक"   (digit by digit)
  "3-5 days", "7 days"    ->  "three to five days"           /  "तीन से पाँच दिन"
  any other number        ->  cardinal words; 5 or more digits, or a leading zero, digit by digit
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterable, AsyncIterator

# --- English ---------------------------------------------------------------------------------

_EN_ONES = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
    "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen",
]  # fmt: skip
_EN_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def _en_below_100(n: int) -> str:
    if n < 20:
        return _EN_ONES[n]
    tens, ones = divmod(n, 10)
    return _EN_TENS[tens] + (f"-{_EN_ONES[ones]}" if ones else "")


def _en_below_1000(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    parts = []
    if hundreds:
        parts.append(f"{_EN_ONES[hundreds]} hundred")
    if rest:
        parts.append(_en_below_100(rest))
    return " ".join(parts)


def english_number(n: int) -> str:
    """850 -> "eight hundred fifty". Indian grouping: 150000 -> "one lakh fifty thousand"."""
    if n == 0:
        return "zero"
    crore, rest = divmod(n, 10_000_000)
    lakh, rest = divmod(rest, 100_000)
    thousand, rest = divmod(rest, 1000)
    parts = []
    if crore:
        parts.append(f"{english_number(crore)} crore")
    if lakh:
        parts.append(f"{_en_below_100(lakh)} lakh")
    if thousand:
        parts.append(f"{_en_below_100(thousand)} thousand")
    if rest:
        parts.append(_en_below_1000(rest))
    return " ".join(parts)


# --- Hindi (Devanagari) ----------------------------------------------------------------------

# Hindi has its own word for every number up to 99.
_HI_BELOW_100 = [
    "शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ",
    "दस", "ग्यारह", "बारह", "तेरह", "चौदह", "पंद्रह", "सोलह", "सत्रह", "अठारह", "उन्नीस",
    "बीस", "इक्कीस", "बाईस", "तेईस", "चौबीस", "पच्चीस", "छब्बीस", "सत्ताईस", "अट्ठाईस", "उनतीस",
    "तीस", "इकतीस", "बत्तीस", "तैंतीस", "चौंतीस", "पैंतीस", "छत्तीस", "सैंतीस", "अड़तीस", "उनतालीस",
    "चालीस", "इकतालीस", "बयालीस", "तैंतालीस", "चौवालीस", "पैंतालीस", "छियालीस", "सैंतालीस", "अड़तालीस", "उनचास",
    "पचास", "इक्यावन", "बावन", "तिरपन", "चौवन", "पचपन", "छप्पन", "सत्तावन", "अट्ठावन", "उनसठ",
    "साठ", "इकसठ", "बासठ", "तिरसठ", "चौंसठ", "पैंसठ", "छियासठ", "सड़सठ", "अड़सठ", "उनहत्तर",
    "सत्तर", "इकहत्तर", "बहत्तर", "तिहत्तर", "चौहत्तर", "पचहत्तर", "छिहत्तर", "सतहत्तर", "अठहत्तर", "उन्यासी",
    "अस्सी", "इक्यासी", "बयासी", "तिरासी", "चौरासी", "पचासी", "छियासी", "सत्तासी", "अट्ठासी", "नवासी",
    "नब्बे", "इक्यानवे", "बानवे", "तिरानवे", "चौरानवे", "पंचानवे", "छियानवे", "सत्तानवे", "अट्ठानवे", "निन्यानवे",
]  # fmt: skip
assert len(_HI_BELOW_100) == 100


def hindi_number(n: int) -> str:
    """850 -> "आठ सौ पचास". 1250 -> "एक हज़ार दो सौ पचास"."""
    if n < 100:
        return _HI_BELOW_100[n]
    crore, rest = divmod(n, 10_000_000)
    lakh, rest = divmod(rest, 100_000)
    thousand, rest = divmod(rest, 1000)
    hundreds, rest = divmod(rest, 100)
    parts = []
    if crore:
        parts.append(f"{hindi_number(crore)} करोड़")
    if lakh:
        parts.append(f"{_HI_BELOW_100[lakh]} लाख")
    if thousand:
        parts.append(f"{_HI_BELOW_100[thousand]} हज़ार")
    if hundreds:
        parts.append(f"{_HI_BELOW_100[hundreds]} सौ")
    if rest:
        parts.append(_HI_BELOW_100[rest])
    return " ".join(parts)


# How a letter is named when an ID is spelled out ("ORD" -> "O R D", "ओ आर डी").
_HI_LETTERS = dict(
    zip(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        ["ए", "बी", "सी", "डी", "ई", "एफ", "जी", "एच", "आई", "जे", "के", "एल", "एम",
         "एन", "ओ", "पी", "क्यू", "आर", "एस", "टी", "यू", "वी", "डब्ल्यू", "एक्स", "वाई", "ज़ेड"],
    )
)  # fmt: skip


# --- one language's words, in one place ------------------------------------------------------


class _Words:
    def __init__(self, hindi: bool) -> None:
        self.hindi = hindi

    def number(self, n: int) -> str:
        return hindi_number(n) if self.hindi else english_number(n)

    def digits(self, digits: str) -> str:
        table = _HI_BELOW_100 if self.hindi else _EN_ONES
        return " ".join(table[int(d)] for d in digits)

    def letters(self, letters: str) -> str:
        if self.hindi:
            return " ".join(_HI_LETTERS[c] for c in letters.upper())
        return " ".join(letters.upper())

    def amount(self, number: str) -> str:
        """"1,250" or "49.50" as an amount of rupees."""
        whole, _, fraction = number.replace(",", "").partition(".")
        rupees, paise = int(whole), int((fraction + "00")[:2]) if fraction else 0
        parts = []
        if rupees or not paise:
            one, many = ("रुपया", "रुपये") if self.hindi else ("rupee", "rupees")
            parts.append(f"{self.number(rupees)} {one if rupees == 1 else many}")
        if paise:
            parts.append(f"{self.number(paise)} {'पैसे' if self.hindi else 'paise'}")
        return (" और " if self.hindi else " and ").join(parts)

    def plain(self, number: str) -> str:
        """Any other number, as it is usually read."""
        if "," in number:
            return self.number(int(number.replace(",", "")))
        whole, dot, fraction = number.partition(".")
        if dot:
            point = "दशमलव" if self.hindi else "point"
            return f"{self.plain(whole)} {point} {self.digits(fraction)}"
        if len(whole) >= 5 or (len(whole) > 1 and whole.startswith("0")):
            return self.digits(whole)  # tracking numbers, pincodes, codes
        return self.number(int(whole))

    @property
    def to(self) -> str:
        return "से" if self.hindi else "to"

    @property
    def percent(self) -> str:
        return "प्रतिशत" if self.hindi else "percent"

    @property
    def millilitres(self) -> str:
        return "मिलीलीटर" if self.hindi else "millilitres"


# --- finding the numbers ---------------------------------------------------------------------

_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# 1,250 or 1,25,000 or 850 or 49.50 (a comma only counts when 2 or 3 digits follow it)
_NUM = r"\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_RS_BEFORE = re.compile(rf"(?<![A-Za-z])(?:rs\.?|inr|₹)\s?({_NUM})(?![\d])", re.IGNORECASE)
_RS_AFTER = re.compile(
    rf"(?<![\d,.])({_NUM})\s?(?:rupees?(?![A-Za-z])|rupaye(?![A-Za-z])|rupaya(?![A-Za-z])"
    r"|rs\.?(?![A-Za-z])|inr(?![A-Za-z])|रुपये|रुपए|रुपया|रू\.?|रु\.?)",
    re.IGNORECASE,
)
_ID = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{2,4})-?(\d{3,})(?![A-Za-z0-9])")
_TIME = re.compile(r"(?<![\d:])(\d{1,2}):(\d{2})(?![\d:])")
_RANGE = re.compile(r"(?<![\d.,])(\d+)\s?[-–]\s?(\d+)(?![\d.,])")
_PERCENT = re.compile(rf"({_NUM})\s?%")
_MILLILITRES = re.compile(rf"({_NUM})\s?(?:ml|मिली)(?![A-Za-z])", re.IGNORECASE)
_ANY_NUMBER = re.compile(rf"(?<![\d.,])({_NUM})(?![\d])")


def to_spoken(text: str) -> str:
    """Write every number in the text as words, in Hindi if the text has Devanagari, else English."""
    text = text.translate(_DEVANAGARI_DIGITS)
    if not any(c.isdigit() for c in text):
        return text
    w = _Words(hindi=bool(_DEVANAGARI.search(text)))

    # Order matters: the more specific patterns run first and leave no digits for the later ones.
    text = _RS_BEFORE.sub(lambda m: w.amount(m.group(1)), text)
    text = _RS_AFTER.sub(lambda m: w.amount(m.group(1)), text)
    text = _ID.sub(lambda m: f"{w.letters(m.group(1))} {w.digits(m.group(2))}", text)
    text = _TIME.sub(lambda m: _time(w, int(m.group(1)), int(m.group(2))), text)
    text = _RANGE.sub(lambda m: f"{w.plain(m.group(1))} {w.to} {w.plain(m.group(2))}", text)
    text = _PERCENT.sub(lambda m: f"{w.plain(m.group(1))} {w.percent}", text)
    text = _MILLILITRES.sub(lambda m: f"{w.plain(m.group(1))} {w.millilitres}", text)
    return _ANY_NUMBER.sub(lambda m: _apart(m, w.plain(m.group(1))), text)


def _apart(match: re.Match[str], words: str) -> str:
    """"SPF50" must not become "SPFfifty": add a space where the number touched a letter."""
    text = match.string
    before = " " if match.start() > 0 and text[match.start() - 1].isalpha() else ""
    after = " " if match.end() < len(text) and text[match.end()].isalpha() else ""
    return f"{before}{words}{after}"


def _time(w: _Words, hour: int, minute: int) -> str:
    if w.hindi:
        return f"{w.number(hour)} बजे" if minute == 0 else f"{w.number(hour)} बजकर {w.number(minute)} मिनट"
    if minute == 0:
        return w.number(hour)
    return f"{w.number(hour)} {'oh ' if minute < 10 else ''}{w.number(minute)}"


# --- the streaming transform LiveKit calls ----------------------------------------------------

# Numbers and IDs must not be cut in two, and the language is decided per sentence, so the text
# is held until a sentence ends. If a long stretch has no sentence end, the safety cut below applies.
_SENTENCE_END = re.compile(r"[.!?।॥]+|\n")
_CURRENCY_BEFORE_CUT = re.compile(r"(?<![A-Za-z])(?:rs\.?|inr|₹)\s*$", re.IGNORECASE)
MAX_HELD_CHARS = 300


def _sentence_end(buffer: str) -> int | None:
    """Index just after the first finished sentence (and the space after it), or None."""
    for match in _SENTENCE_END.finditer(buffer):
        start, end = match.span()
        before, after = buffer[:start], buffer[end : end + 1]
        if match.group().startswith("."):
            if after.isdigit():
                continue  # a decimal point: 49.50
            if _CURRENCY_BEFORE_CUT.search(before + "."):
                continue  # "Rs. 850"
            if not after and before[-1:].isdigit():
                return None  # "49." may still become "49.50"; wait for the next chunk
        while end < len(buffer) and buffer[end] in " \t":
            end += 1
        return end
    return None


def _safe_cut(buffer: str) -> int | None:
    """Where to cut a very long sentence: at a space, but never between "Rs" and its number."""
    cut = buffer.rfind(" ")
    while cut > 0:
        if not _CURRENCY_BEFORE_CUT.search(buffer[:cut]):
            return cut + 1
        cut = buffer.rfind(" ", 0, cut)
    return None


async def speak_numbers(text: AsyncIterable[str]) -> AsyncIterator[str]:
    """A LiveKit tts_text_transforms entry: the same text, with every number written as words."""
    buffer = ""
    async for chunk in text:
        buffer += chunk
        while (cut := _sentence_end(buffer)) is not None:
            yield to_spoken(buffer[:cut])
            buffer = buffer[cut:]
        if len(buffer) > MAX_HELD_CHARS and (cut := _safe_cut(buffer)) is not None:
            yield to_spoken(buffer[:cut])
            buffer = buffer[cut:]
    if buffer:
        yield to_spoken(buffer)

# --- the short line said while an order tool is slow --------------------------------------------

ONE_MOMENT_EN = "One moment."
ONE_MOMENT_HI = "एक मिनट।"


def one_moment(language_setting: str, recent_caller_turns: list[str]) -> str:
    """"One moment" in the language Aria is about to reply in. Said by the code, not by the model.

    A fixed language setting decides it. With Auto, Aria follows the caller, so Devanagari in what the
    caller said recently means Hindi, anything else means English. Hinglish uses the Hindi line, which is
    how a Hinglish speaker says it.
    """
    if language_setting == "English":
        return ONE_MOMENT_EN
    if language_setting in ("Hindi", "Hinglish"):
        return ONE_MOMENT_HI
    return ONE_MOMENT_HI if any(_DEVANAGARI.search(turn) for turn in recent_caller_turns) else ONE_MOMENT_EN
