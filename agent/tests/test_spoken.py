import pytest

from aura_agent.spoken import digit_runs, order_number, parse_confirmation, phone_digits


@pytest.mark.parametrize(
    "said,expected",
    [
        ("ORD one zero one", "101"),
        ("one oh one", "101"),
        ("ORD-101", "101"),
        ("O R D one oh two", "102"),
        ("ord 1 0 3", "103"),
        ("one hundred and six", "106"),
        ("एक शून्य एक", "101"),
        ("ek zero ek", "101"),
        ("ऑर्डर १०४", "104"),
        ("what is the status of order one zero five please", "105"),
    ],
)
def test_order_numbers_heard_in_many_ways(said, expected):
    assert order_number(said) == expected


@pytest.mark.parametrize(
    "said,expected",
    [
        ("double eight nine zero", "8890"),
        ("eight eight nine zero", "8890"),
        ("88 90", "8890"),
        ("8890", "8890"),
        ("my number ends with four three two one", "4321"),
        ("triple one", "111"),
        ("डबल आठ नौ शून्य", "8890"),
        ("आठ आठ नौ शून्य", "8890"),
        ("char teen do ek", "4321"),
        ("+91 98765 4321", "4321"),  # a whole number: the last four are used
    ],
)
def test_phone_digits_heard_in_many_ways(said, expected):
    assert phone_digits(said) == expected


def test_partial_values_are_kept_short_not_padded():
    assert phone_digits("eight eight") == "88"
    assert order_number("one oh") == "10"


def test_nothing_said_gives_nothing():
    assert order_number("") == ""
    assert order_number("where is my order") == ""
    assert phone_digits("I do not remember") == ""


def test_words_that_sound_like_digits_do_not_count_on_their_own():
    assert digit_runs("I want to know for sure what to do") == []
    assert digit_runs("one to go") == ["12"]  # next to a clear digit, "to" is read as two


@pytest.mark.parametrize(
    "said",
    [
        "yes", "Yes, please", "yeah", "yep", "sure", "correct", "go ahead", "do it", "confirm",
        "haan", "हाँ", "हां कर दो", "haan kar do", "ji haan", "bilkul", "theek hai", "जी हाँ", "कर दीजिए",
    ],
)  # fmt: skip
def test_clear_yes(said):
    assert parse_confirmation(said) == "yes"


@pytest.mark.parametrize(
    "said",
    [
        "no", "No.", "nope", "nahi", "nahin", "नहीं", "नही", "mat karo", "don't cancel it", "do not",
        "yes no", "haan nahi", "yes, wait", "no problem, yes", "ruko", "रुको", "रहने दो", "rehne do",
    ],
)  # fmt: skip
def test_any_no_rejects(said):
    assert parse_confirmation(said) == "no"


@pytest.mark.parametrize("said", ["", "ok", "okay", "hmm", "right", "achha", "अच्छा", "uh huh", "what is the refund", "ji"])
def test_acknowledgements_and_other_talk_are_not_a_clear_yes(said):
    assert parse_confirmation(said) == "unclear"
