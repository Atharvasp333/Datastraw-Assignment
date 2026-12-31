"""Turn what a caller says (as the speech-to-text wrote it) into digits and yes/no answers.

Plain Python, no LiveKit. Handles English, Hindi (Devanagari) and Hinglish:
"ORD one zero one", "one oh one", "double eight nine zero", "एक शून्य एक", "ek zero ek".
"""

from __future__ import annotations

import re
import string

# Devanagari digits to ASCII.
_DIGIT_TRANSLATION = str.maketrans("०१२३४५६७८९", "0123456789")

# Words that are clearly a digit.
_STRONG_WORDS = {
    "zero": "0", "shunya": "0", "शून्य": "0", "जीरो": "0", "ज़ीरो": "0",
    "one": "1", "ek": "1", "एक": "1",
    "two": "2", "दो": "2",
    "three": "3", "teen": "3", "तीन": "3",
    "four": "4", "char": "4", "chaar": "4", "चार": "4",
    "five": "5", "paanch": "5", "panch": "5", "पांच": "5", "पाँच": "5", "पाच": "5",
    "six": "6", "chhe": "6", "chhah": "6", "chah": "6", "cheh": "6", "छह": "6", "छः": "6", "छे": "6",
    "seven": "7", "saat": "7", "सात": "7",
    "eight": "8", "aath": "8", "आठ": "8",
    "nine": "9", "nau": "9", "नौ": "9",
}  # fmt: skip

# Words that sound like a digit but are also common words ("to", "for", "do").
# They only count when they sit next to a clear digit.
_WEAK_WORDS = {
    "oh": "0", "o": "0",
    "to": "2", "too": "2", "do": "2",
    "for": "4", "fore": "4",
    "won": "1", "ate": "8",
}  # fmt: skip

_MULTIPLIERS = {"double": 2, "dubal": 2, "डबल": 2, "triple": 3, "ट्रिपल": 3}
_HUNDRED = {"hundred", "sau", "सौ"}
_FILLER_AFTER_HUNDRED = {"and", "aur", "और"}

_PUNCTUATION = string.punctuation + "।॥…“”‘’"


def _tokens(text: str) -> list[str]:
    cleaned = text.lower().translate(_DIGIT_TRANSLATION).replace("-", " ").replace("_", " ")
    for separator in ",./:;":
        cleaned = cleaned.replace(separator, " ")
    tokens = [t.strip(_PUNCTUATION) for t in cleaned.split()]
    return [t for t in tokens if t]


def digit_runs(text: str) -> list[str]:
    """Every run of spoken digits in the text, in order. "one oh one, eight eight" gives two runs."""
    tokens = _tokens(text)

    def kind(i: int) -> str:
        t = tokens[i]
        if t.isdigit():
            return "num"
        if t in _STRONG_WORDS:
            return "strong"
        if t in _WEAK_WORDS:
            return "weak"
        if t in _MULTIPLIERS:
            return "mult"
        if t in _HUNDRED:
            return "hundred"
        return "other"

    kinds = [kind(i) for i in range(len(tokens))]
    runs: list[str] = []
    current: list[str] = []
    multiplier = 1
    i = 0
    while i < len(tokens):
        k, t = kinds[i], tokens[i]
        digit: str | None = None
        if k == "num":
            current.extend(t)
        elif k == "strong":
            digit = _STRONG_WORDS[t]
        elif k == "weak":
            next_is_digit = i + 1 < len(tokens) and kinds[i + 1] in ("num", "strong", "mult")
            if current or next_is_digit:
                digit = _WEAK_WORDS[t]
            else:
                _close(runs, current)
        elif k == "mult":
            if i + 1 < len(tokens) and kinds[i + 1] in ("strong", "weak"):
                multiplier = _MULTIPLIERS[t]
            else:
                _close(runs, current)
        elif k == "hundred":
            if current:
                current.extend("00")
                # "one hundred and six": a single digit after "hundred" replaces the last zero.
                j = i + 1
                if j < len(tokens) and tokens[j] in _FILLER_AFTER_HUNDRED:
                    j += 1
                if j < len(tokens) and kinds[j] == "strong" and _STRONG_WORDS[tokens[j]] != "0":
                    current[-1] = _STRONG_WORDS[tokens[j]]
                    i = j
            else:
                _close(runs, current)
        else:
            _close(runs, current)
        if digit is not None:
            current.extend(digit * multiplier)
            multiplier = 1
        i += 1
    _close(runs, current)
    return runs


def _close(runs: list[str], current: list[str]) -> None:
    if current:
        runs.append("".join(current))
        current.clear()


# --- hiding digits ---------------------------------------------------------------------------
_NUMERIC_TOKEN = re.compile(r"[0-9][0-9\-().]*")  # "9876543210", "98765-43210", "91" (after Devanagari digits are converted)
_MONEY_WORDS = {"rs", "inr", "rupees", "rupee", "rupaye", "रुपये", "रुपए", "रु"}
def mask_digit_runs(text: str, replacement: str = "[digits removed]", min_digits: int = 4) -> str:
    """Replace every run of `min_digits` or more digits with `replacement`, whether written or spoken.
    "98765 43210", "९८७६५ ४३२१०" and "four three two one" all count, so a phone number stays hidden however the
    speech-to-text wrote it. IDs with a hyphen ("ORD-101", "BD-982103") are not runs of digits and stay, and so
    does a single amount of money ("Rs 1250"). Several digit words in a row are taken as one run, so an order ID
    spoken right before the phone digits is hidden too: hiding a little too much is the safe side.
    """
    matches = list(re.finditer(r"\S+", text))
    cores = [m.group().strip(_PUNCTUATION).lower().translate(_DIGIT_TRANSLATION) for m in matches]
    def kind(i: int) -> str:
        core = cores[i]
        if _NUMERIC_TOKEN.fullmatch(core):
            return "num"
        if core in _STRONG_WORDS:
            return "strong"
        if core in _WEAK_WORDS:
            return "weak"
        if core in _MULTIPLIERS:
            return "mult"
        return "other"
    kinds = [kind(i) for i in range(len(cores))]
    def is_digit_token(i: int) -> bool:
        if kinds[i] in ("num", "strong"):
            return True
        # "oh", "to" and "double" only count next to a clear digit
        near = [kinds[j] for j in (i - 1, i + 1) if 0 <= j < len(kinds)]
        if kinds[i] == "weak":
            return any(k in ("num", "strong", "mult") for k in near)
        if kinds[i] == "mult":
            return i + 1 < len(kinds) and kinds[i + 1] in ("strong", "weak")
        return False
    def digits_in(i: int) -> int:
        if kinds[i] == "num":
            return sum(ch.isdigit() for ch in cores[i])
        if kinds[i] == "mult":
            return _MULTIPLIERS[cores[i]] - 1
        return 1
    edits: list[tuple[int, int]] = []
    i = 0
    while i < len(cores):
        if not is_digit_token(i):
            i += 1
            continue
        start = i
        while i < len(cores) and is_digit_token(i):
            i += 1
        run = range(start, i)
        if sum(digits_in(j) for j in run) < min_digits:
            continue
        if len(run) == 1 and kinds[start] == "num":
            before = cores[start - 1] if start > 0 else ""
            after = cores[start + 1] if start + 1 < len(cores) else ""
            raw_before = matches[start - 1].group() if start > 0 else ""
            if before in _MONEY_WORDS or after in _MONEY_WORDS or "₹" in raw_before or "₹" in matches[start].group():
                continue  # an amount of money, not a phone number
        edits.append((matches[start].start(), matches[i - 1].end()))
    for begin, end in reversed(edits):
        text = text[:begin] + replacement + text[end:]
    return text

def order_number(text: str) -> str:
    """The digits of an order ID: "ORD one oh one" gives "101". Empty if no digits were said."""
    runs = digit_runs(text)
    return runs[0] if runs else ""


def phone_digits(text: str) -> str:
    """The digits of the phone number's last four. If more were said, the last four are used."""
    digits = "".join(digit_runs(text))
    return digits[-4:] if len(digits) > 4 else digits


# --- yes or no -------------------------------------------------------------------------------

_NO_WORDS = {
    "no", "nope", "nah", "not", "dont", "don't", "never",
    "nahi", "nahin", "nahee", "nhi", "नहीं", "नही", "नहिं", "मत", "mat",
    "stop", "wait", "ruko", "रुको", "रुकिए", "रुकिये", "hold",
}  # fmt: skip
_NO_PHRASES = {"रहने दो", "rehne do", "rahne do", "reh ne do"}

_YES_WORDS = {
    "yes", "yeah", "yea", "yep", "yup", "sure", "confirm", "confirmed", "correct",
    "absolutely", "definitely", "affirmative",
    "haan", "haa", "han", "हां", "हाँ", "हा", "haanji", "हाँजी", "हांजी",
    "bilkul", "बिल्कुल", "pakka", "पक्का", "theek", "thik", "ठीक",
    "sahi", "सही", "zaroor", "जरूर", "ज़रूर",
}  # fmt: skip
_YES_PHRASES = {
    "go ahead", "do it", "please do", "i confirm", "that's right", "thats right",
    "kar do", "kardo", "kar dijiye", "kar dijiyega", "कर दो", "कर दीजिए", "कर दीजिये", "कर दीजिएगा",
}  # fmt: skip


def parse_confirmation(text: str) -> str:
    """Read the caller's answer to "shall I cancel it?" as "yes", "no" or "unclear".

    Any "no" or "nahi" wins over a yes ("yes, no, wait"). Words that are only
    acknowledgements ("ok", "hmm", "right", "achha") are not a clear yes.
    """
    normalized = text.lower().replace("’", "'")
    tokens = [t.strip(_PUNCTUATION.replace("'", "")) for t in normalized.split()]
    tokens = [t for t in tokens if t]
    joined = f" {' '.join(tokens)} "

    if any(t in _NO_WORDS for t in tokens) or any(f" {p} " in joined for p in _NO_PHRASES):
        return "no"
    if any(t in _YES_WORDS for t in tokens) or any(f" {p} " in joined for p in _YES_PHRASES):
        return "yes"
    return "unclear"
