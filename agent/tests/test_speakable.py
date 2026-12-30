"""Numbers are written as words before text-to-speech, in the language of each sentence. No network.

Cause being fixed: Cartesia ("hi") and Sarvam ("hi-IN") expand digits using their fixed language code, so
"850" in an English reply was spoken in Hindi. See speakable.py.
"""

import asyncio
import re

import pytest
from livekit.agents.voice.transcription.text_transforms import _apply_text_transforms

from aura_agent.main import TTS_TEXT_TRANSFORMS
from aura_agent.speakable import english_number, hindi_number, speak_numbers, to_spoken

# --- English replies get English words ------------------------------------------------------


@pytest.mark.parametrize(
    "written, spoken",
    [
        ("You have 4 items.", "You have four items."),
        ("It costs Rs 850.", "It costs eight hundred fifty rupees."),
        ("It costs ₹850.", "It costs eight hundred fifty rupees."),
        ("Pay 850 rupees at the door.", "Pay eight hundred fifty rupees at the door."),
        ("Shipping is Rs. 50.", "Shipping is fifty rupees."),
        ("That is Rs 1,250 in total.", "That is one thousand two hundred fifty rupees in total."),
        ("The gift box is Rs 2,799.", "The gift box is two thousand seven hundred ninety-nine rupees."),
        ("COD works up to Rs 2,500.", "COD works up to two thousand five hundred rupees."),
        ("Free shipping from 499 rupees.", "Free shipping from four hundred ninety-nine rupees."),
        ("Rs 1,25,000", "one lakh twenty-five thousand rupees"),
        ("Rs 49.50", "forty-nine rupees and fifty paise"),
        ("Rs 1", "one rupee"),
    ],
)
def test_english_amounts_and_numbers(written, spoken):
    assert to_spoken(written) == spoken


@pytest.mark.parametrize(
    "written, spoken",
    [
        ("Your order is ORD-101.", "Your order is O R D one zero one."),
        ("ORD-103", "O R D one zero three"),
        ("Tracking is BD-982103.", "Tracking is B D nine eight two one zero three."),
        ("Tracking is DL-441029.", "Tracking is D L four four one zero two nine."),
        ("Pincode 560001", "Pincode five six zero zero zero one"),
    ],
)
def test_order_ids_and_tracking_numbers_are_read_digit_by_digit(written, spoken):
    assert to_spoken(written) == spoken


@pytest.mark.parametrize(
    "written, spoken",
    [
        ("It takes 3-5 business days.", "It takes three to five business days."),
        ("Return within 7 days.", "Return within seven days."),
        ("Report it within 48 hours.", "Report it within forty-eight hours."),
        ("Vitamin C Serum (30ml)", "Vitamin C Serum (thirty millilitres)"),
        ("Sunscreen SPF 50", "Sunscreen SPF fifty"),
        ("Sunscreen SPF50", "Sunscreen SPF fifty"),
        ("By 6 PM today.", "By six PM today."),
        ("At 6:30 PM.", "At six thirty PM."),
        ("At 6:05 PM.", "At six oh five PM."),
        ("A 10% discount.", "A ten percent discount."),
        ("About 4.5 stars.", "About four point five stars."),
        ("It is 0 degrees.", "It is zero degrees."),
    ],
)
def test_other_numbers_in_english(written, spoken):
    assert to_spoken(written) == spoken


# --- Hindi (Devanagari) replies get Hindi words ----------------------------------------------


@pytest.mark.parametrize(
    "written, spoken",
    [
        ("आपका ऑर्डर 4 दिन में आएगा।", "आपका ऑर्डर चार दिन में आएगा।"),
        ("कुल 850 रुपये हैं।", "कुल आठ सौ पचास रुपये हैं।"),
        ("कुल Rs 850 हैं।", "कुल आठ सौ पचास रुपये हैं।"),
        ("कुल ₹1,250 हैं।", "कुल एक हज़ार दो सौ पचास रुपये हैं।"),
        ("शिपिंग 50 रुपये है।", "शिपिंग पचास रुपये है।"),
        ("499 रुपये से ऊपर फ्री है।", "चार सौ निन्यानवे रुपये से ऊपर फ्री है।"),
        ("आपका ऑर्डर ORD-101 है।", "आपका ऑर्डर ओ आर डी एक शून्य एक है।"),
        ("ट्रैकिंग BD-982103 है।", "ट्रैकिंग बी डी नौ आठ दो एक शून्य तीन है।"),
        ("3-5 दिन लगेंगे।", "तीन से पाँच दिन लगेंगे।"),
        ("७ दिन के अंदर।", "सात दिन के अंदर।"),  # Devanagari digits too
        ("शाम 6 बजे।", "शाम छह बजे।"),
        ("आपका order 850 रुपये का है।", "आपका order आठ सौ पचास रुपये का है।"),  # Hinglish in Devanagari
    ],
)
def test_hindi_replies_get_hindi_numbers(written, spoken):
    assert to_spoken(written) == spoken


def test_the_language_follows_each_sentence():
    assert to_spoken("Your total is 850 rupees.") == "Your total is eight hundred fifty rupees."
    assert to_spoken("कुल 850 रुपये हैं।") == "कुल आठ सौ पचास रुपये हैं।"


def test_the_english_and_hindi_words_are_right():
    assert [english_number(n) for n in (0, 4, 19, 20, 99, 100, 101, 850, 1000, 1250, 99999, 100000, 10_000_000)] == [
        "zero", "four", "nineteen", "twenty", "ninety-nine", "one hundred", "one hundred one",
        "eight hundred fifty", "one thousand", "one thousand two hundred fifty",
        "ninety-nine thousand nine hundred ninety-nine", "one lakh", "one crore",
    ]  # fmt: skip
    assert [hindi_number(n) for n in (0, 4, 19, 21, 50, 99, 100, 850, 1000, 1250, 100000, 10_000_000)] == [
        "शून्य", "चार", "उन्नीस", "इक्कीस", "पचास", "निन्यानवे", "एक सौ", "आठ सौ पचास", "एक हज़ार",
        "एक हज़ार दो सौ पचास", "एक लाख", "एक करोड़",
    ]  # fmt: skip


def test_no_digit_is_left_for_the_provider_to_read():
    samples = [
        "Order ORD-102 (Rs 499) was delivered 14 days ago by Delhivery DL-441029, 3-5 days, 10% off, 30ml, 4.5.",
        "ऑर्डर ORD-104, 1,250 रुपये, 3 दिन पहले, 5602 नहीं, 7-8 दिन।",
        "Pay Rs 2,799 or 850 rupees at 6:30 PM, SPF50, 0123, 98765432.",
    ]
    for sample in samples:
        assert not re.search(r"\d", to_spoken(sample)), to_spoken(sample)


def test_text_without_numbers_is_untouched():
    text = "Sure, let me check that for you.  Just a moment!"
    assert to_spoken(text) == text


def test_markers_that_are_not_numbers_stay():
    assert to_spoken("Aura Skincare, order ID please.") == "Aura Skincare, order ID please."
    assert to_spoken("Hours 24") == "Hours twenty-four"


# --- the streaming transform ------------------------------------------------------------------


def run(chunks):
    async def source():
        for chunk in chunks:
            yield chunk

    async def collect():
        return [piece async for piece in speak_numbers(source())]

    return asyncio.run(collect())


def test_a_number_split_across_chunks_is_still_one_number():
    pieces = run(["Your total is R", "s 8", "50. Anything", " else?"])
    assert "".join(pieces) == "Your total is eight hundred fifty rupees. Anything else?"


def test_an_id_split_across_chunks_is_still_one_id():
    pieces = run(["It is OR", "D-1", "01", ". Thanks"])
    assert "".join(pieces) == "It is O R D one zero one. Thanks"


def test_sentences_are_sent_as_soon_as_they_finish():
    pieces = run(["First is 4.", " Second is 5.", " Third"])
    assert pieces == ["First is four. ", "Second is five. ", "Third"]


def test_a_decimal_point_is_not_a_sentence_end():
    assert "".join(run(["It is 49.", "50 rupees."])) == "It is forty-nine rupees and fifty paise."


def test_rs_dot_is_not_a_sentence_end():
    assert "".join(run(["It is Rs.", " 850 only."])) == "It is eight hundred fifty rupees only."


def test_each_sentence_gets_its_own_language():
    pieces = "".join(run(["Total is 850 rupees. ", "कुल 850 रुपये हैं।"]))
    assert pieces == "Total is eight hundred fifty rupees. कुल आठ सौ पचास रुपये हैं।"


def test_a_very_long_run_without_a_full_stop_is_still_sent():
    long_text = ("word " * 80) + "Rs 850 more words"
    pieces = run([long_text])
    assert "".join(pieces) == ("word " * 80) + "eight hundred fifty rupees more words"


def test_empty_stream_gives_nothing():
    assert run([]) == []


# --- wiring: the speech gets words, the transcript keeps digits -------------------------------


def test_the_session_transforms_keep_livekits_defaults_and_add_ours():
    assert TTS_TEXT_TRANSFORMS == ["filter_markdown", "filter_emoji", speak_numbers]


def test_livekit_applies_our_transform_to_the_tts_input():
    async def source():
        for chunk in ["The total is **Rs 850**", " for ORD-103. ", "Thanks 🙂"]:
            yield chunk

    async def collect():
        return "".join([piece async for piece in _apply_text_transforms(source(), TTS_TEXT_TRANSFORMS)])

    spoken = asyncio.run(collect())
    assert "eight hundred fifty rupees" in spoken and "O R D one zero three" in spoken
    assert "*" not in spoken and "🙂" not in spoken and not re.search(r"\d", spoken)


def test_the_transcript_is_not_built_from_the_transformed_text():
    """LiveKit uses the TTS-aligned transcript (which would hold the words) only when asked to. We never ask."""
    import inspect

    from aura_agent import main

    assert "use_tts_aligned_transcript" not in inspect.getsource(main)
