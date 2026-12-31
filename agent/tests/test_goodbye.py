"""Aria says goodbye and hangs up when the caller only says thanks or bye. No network, no audio."""

import asyncio
from types import SimpleNamespace

import pytest
from livekit.agents import AgentSession
from livekit.agents.voice.audio_recognition import _EndOfTurnInfo, _EndOfTurnMetrics

from aura_agent.aria import Aria
from aura_agent.goodbye import (
    GOODBYES,
    MIN_CONFIDENCE,
    goodbye_language,
    goodbye_text,
    is_closing,
    should_end_call,
    words,
)
from aura_agent.order_desk import OrderDesk
from aura_agent.order_store import InMemoryOrderStore
from aura_agent.settings import Settings
from test_aria_settings import NOW, build, say, tool

# --- what counts as a goodbye ------------------------------------------------------------------------------------

ENGLISH = [
    "thank you", "Thank you!", "thanks", "Thanks.", "thanks a lot", "thank you so much", "thank you very much",
    "ok thanks", "okay, thank you", "OK thank you so much!", "no thanks", "no thank you", "No, thanks.",
    "bye", "Bye bye", "goodbye", "ok bye", "thanks, bye", "that's all", "that is all", "that's all, thank you",
    "that's it", "nothing else", "nothing else, thanks", "no, that's all", "I'm good", "i am good, thanks",
    "all good, thank you", "thank you for your help", "thanks for calling", "thank you, have a nice day",
    "great, thanks", "perfect thank you", "thank you thank you", "see you", "take care", "cheers",
]  # fmt: skip
HINGLISH = [
    "dhanyavad", "Dhanyavad!", "dhanyawad ji", "shukriya", "bahut shukriya", "bahut bahut dhanyavad",
    "bas itna hi", "bas itna hi, dhanyavad", "theek hai, dhanyavad", "ok shukriya", "aur kuch nahi",
    "nahi chahiye", "nahi, bas itna hi", "alvida", "bas, shukriya", "dhanyavad aapka",
]  # fmt: skip
HINDI = [
    "धन्यवाद", "धन्यवाद।", "शुक्रिया", "थैंक यू", "थैंक यू सो मच", "थैंक्स", "थैंक्यू", "बहुत बहुत धन्यवाद",
    "बस इतना ही", "बस इतना ही, धन्यवाद", "ठीक है, धन्यवाद", "नहीं, धन्यवाद", "और कुछ नहीं", "अलविदा", "बाय",
    "नो थैंक्स", "बस", "आपका धन्यवाद", "ओके थैंक यू", "आपकी मदद के लिए धन्यवाद",
]  # fmt: skip

NOT_GOODBYES = [
    # something else is being asked or said
    "thank you, where is my order?", "thanks but I have another question", "thank you for the information, can you cancel it",
    "thanks, what about shipping", "bye the way what is the return policy", "no thanks I want to talk to a person",
    "thank you ORD one zero one", "thanks, wait", "that's all I wanted to know about the serum, what about the toner",
    "dhanyavad, mera order kahan hai", "shukriya lekin ek aur sawal hai", "bas ek question hai",
    "शुक्रिया, मेरा ऑर्डर कहाँ है", "धन्यवाद, कैंसल कर दीजिए", "बस एक सवाल और है", "थैंक यू लेकिन रुकिए",
    # not a goodbye at all
    "no", "ok", "okay", "yes", "yes thank you", "hello", "hi", "namaste", "nahi", "ठीक है", "हाँ", "sure", "please",
    "", "   ", "...", "can you repeat that", "what", "so much", "a lot",
]  # fmt: skip


@pytest.mark.parametrize("text", ENGLISH + HINGLISH + HINDI)
def test_these_are_goodbyes(text):
    assert is_closing(text), text


@pytest.mark.parametrize("text", NOT_GOODBYES)
def test_these_are_not_goodbyes(text):
    assert not is_closing(text), text


def test_punctuation_apostrophes_case_and_the_hindi_full_stop_do_not_matter():
    assert words("That’s ALL!!!") == ["thats", "all"]
    assert words("धन्यवाद।जी") == ["धन्यवाद", "जी"]
    assert is_closing("THANK-YOU...")  # read as two words, "thank" and "you"
    assert is_closing("THANK YOU...")


def test_a_goodbye_word_inside_a_longer_request_never_ends_the_call():
    assert not is_closing("thanks, I also want to return the cream")
    assert not is_closing("bye the way, is shipping free")


# --- when the code decides to hang up ------------------------------------------------------------------------------


class FakeDesk:
    def __init__(self, awaiting=False):
        self.awaiting_cancel_answer = awaiting


def test_a_cancellation_waiting_for_an_answer_blocks_the_goodbye():
    assert should_end_call("thank you", FakeDesk())
    for text in ("thank you", "no thanks", "dhanyavad", "bye", "नहीं, धन्यवाद"):
        assert not should_end_call(text, FakeDesk(awaiting=True)), text


def test_a_doubtful_transcript_does_not_hang_up():
    assert should_end_call("thank you", FakeDesk(), confidence=MIN_CONFIDENCE)
    assert should_end_call("thank you", FakeDesk(), confidence=0.97)
    assert should_end_call("thank you", FakeDesk(), confidence=None)  # not every speech-to-text reports one
    assert not should_end_call("thank you", FakeDesk(), confidence=0.2)


def test_a_question_is_never_a_goodbye_whatever_the_confidence():
    assert not should_end_call("thanks, where is my order", FakeDesk(), confidence=1.0)


def test_the_desk_reports_a_waiting_cancellation():
    async def scenario():
        desk = OrderDesk(InMemoryOrderStore(NOW), now=lambda: NOW)
        assert desk.awaiting_cancel_answer is False
        await desk.get_order_details("ORD-103", "1177")
        desk.note_caller_turn("cancel it")
        assert (await desk.cancel_order("ORD-103")).status == "confirmation_required"
        assert desk.awaiting_cancel_answer is True
        desk.note_caller_turn("no, leave it")
        assert (await desk.cancel_order("ORD-103")).status == "cancellation_declined"
        assert desk.awaiting_cancel_answer is False

    asyncio.run(scenario())


# --- the language and the words ----------------------------------------------------------------------------------


def test_a_fixed_language_setting_decides():
    assert goodbye_language("Hindi", "thank you", []) == "Hindi"
    assert goodbye_language("English", "धन्यवाद", ["मेरा ऑर्डर"]) == "English"
    assert goodbye_language("Hinglish", "thank you", []) == "Hinglish"


def test_auto_follows_the_closing_words_first():
    assert goodbye_language("Auto", "thank you", []) == "English"
    assert goodbye_language("Auto", "धन्यवाद", []) == "Hindi"
    assert goodbye_language("Auto", "थैंक यू", ["where is my order"]) == "Hindi"
    assert goodbye_language("Auto", "dhanyavad", []) == "Hinglish"
    assert goodbye_language("Auto", "shukriya ji", ["where is my order"]) == "Hinglish"
    assert goodbye_language("Auto", "thanks, धन्यवाद", []) == "Hinglish"


def test_auto_uses_how_the_caller_has_been_speaking_when_the_closing_words_say_nothing():
    assert goodbye_language("Auto", "thank you", ["मेरा ऑर्डर कहाँ है?", "ऑर्डर एक शून्य एक"]) == "Hindi"
    assert goodbye_language("Auto", "ok bye", ["mera order kahan hai"]) == "Hinglish"
    assert goodbye_language("Auto", "thank you", ["where is my order", "ORD one zero one"]) == "English"


def test_every_language_and_tone_has_a_short_goodbye():
    assert set(GOODBYES) == {"English", "Hindi", "Hinglish"}
    for language, by_tone in GOODBYES.items():
        assert set(by_tone) == {"Friendly", "Formal", "Empathetic"}
        for tone, text in by_tone.items():
            assert 15 < len(text) < 140, (language, tone)
            assert not any(ch.isdigit() for ch in text)
            assert "?" not in text  # a goodbye never asks anything
    assert len({text for by_tone in GOODBYES.values() for text in by_tone.values()}) == 9


def test_the_goodbye_is_in_the_right_script():
    has_hindi = lambda s: any("\u0900" <= ch <= "\u097f" for ch in s)  # noqa: E731
    assert not any(has_hindi(t) for t in GOODBYES["English"].values())
    assert all(has_hindi(t) for t in GOODBYES["Hindi"].values())
    assert all(has_hindi(t) and any(c.isascii() and c.isalpha() for c in t) for t in GOODBYES["Hinglish"].values())


def test_the_tone_changes_the_goodbye():
    assert goodbye_text("English", "Formal") != goodbye_text("English", "Friendly") != goodbye_text("English", "Empathetic")
    assert "!" not in goodbye_text("English", "Formal") and "!" in goodbye_text("English", "Friendly")
    assert goodbye_text("Klingon", "Friendly") == goodbye_text("English", "Friendly")
    assert goodbye_text("Hindi", "nonsense") == goodbye_text("Hindi", "Friendly")


# --- through a real LiveKit session ---------------------------------------------------------------------------------


async def caller_says(session, text):
    """A finished caller turn, entering where the speech pipeline hands it over (so on_user_turn_completed runs).
    session.run(user_input=...) skips that hook, so it can't be used here."""
    info = _EndOfTurnInfo(
        skip_reply=False,
        new_transcript=text,
        transcript_confidence=0.9,
        metrics=_EndOfTurnMetrics(None, None, None, None),
    )
    activity = session._activity
    activity.on_end_of_turn(info)
    await activity._user_turn_completed_atask
    await asyncio.sleep(0.05)
    while session.current_speech is not None and not session.current_speech.done():
        await session.current_speech.wait_for_playout()
        await asyncio.sleep(0.05)


def run_call(turns, *, steps=(), settings=Settings(), spy_say=True, setup=None):
    """Plays caller turns. Returns what Aria said by herself, what the model saw, and whether the call closed."""
    spoken: list[str] = []
    original = AgentSession.say

    def spy(self, text, **kwargs):
        spoken.append(text)
        return original(self, text, **kwargs)

    AgentSession.say = spy  # restored below
    try:

        async def scenario():
            store, desk, llm, session, aria = build(list(steps), settings=settings)
            closed = asyncio.Event()
            session.on("close", lambda _ev: closed.set())
            goodbyes, interrupted, items = [], [], []
            aria._on_goodbye = lambda caller, words_: goodbyes.append((caller, words_))
            aria._on_goodbye_interrupted = lambda: interrupted.append(True)
            session.on(
                "conversation_item_added",
                lambda ev: items.append((ev.item.role, ev.item.text_content)) if ev.item.type == "message" else None,
            )
            await session.start(aria)
            if setup:
                setup(desk, aria)
            for turn in turns:
                await caller_says(session, turn)
            try:
                await asyncio.wait_for(closed.wait(), 1.5)
                was_closed = True
            except asyncio.TimeoutError:
                was_closed = False
            await session.aclose()
            return SimpleNamespace(
                store=store, desk=desk, llm=llm, goodbyes=goodbyes, interrupted=interrupted, items=items, closed=was_closed
            )

        result = asyncio.run(scenario())
    finally:
        AgentSession.say = original
    result.spoken = spoken
    return result


def test_thank_you_ends_the_call_with_a_goodbye_and_the_model_is_never_asked():
    r = run_call(["thank you"])
    assert r.spoken == [GOODBYES["English"]["Friendly"]]
    assert r.closed
    assert r.llm.system_prompts == []  # the model was not called at all
    assert r.goodbyes == [("thank you", GOODBYES["English"]["Friendly"])]


def test_the_goodbye_is_in_the_callers_language():
    assert run_call(["धन्यवाद"]).spoken == [GOODBYES["Hindi"]["Friendly"]]
    assert run_call(["shukriya"]).spoken == [GOODBYES["Hinglish"]["Friendly"]]
    assert run_call(["bas itna hi"]).spoken == [GOODBYES["Hinglish"]["Friendly"]]
    assert run_call(["no thanks"]).spoken == [GOODBYES["English"]["Friendly"]]


def test_a_hindi_conversation_gets_a_hindi_goodbye_even_for_an_english_thank_you():
    r = run_call(["मेरा ऑर्डर कहाँ है?", "thank you"], steps=[say("जी, बताइए।")])
    assert r.spoken == [GOODBYES["Hindi"]["Friendly"]]
    assert r.closed


def test_the_settings_choose_the_goodbyes_language_and_tone():
    assert run_call(["thank you"], settings=Settings(language="Hindi")).spoken == [GOODBYES["Hindi"]["Friendly"]]
    assert run_call(["धन्यवाद"], settings=Settings(language="English", tone="Formal")).spoken == [GOODBYES["English"]["Formal"]]
    assert run_call(["thanks"], settings=Settings(tone="Empathetic")).spoken == [GOODBYES["English"]["Empathetic"]]


def test_a_tone_changed_mid_call_is_used_for_the_goodbye():
    async def scenario():
        spoken = []
        original = AgentSession.say
        AgentSession.say = lambda self, text, **kw: (spoken.append(text), original(self, text, **kw))[1]
        try:
            store, desk, llm, session, aria = build([])
            await session.start(aria)
            await aria.apply_settings(Settings(tone="Formal"))
            await caller_says(session, "thank you")
            await asyncio.sleep(0.3)
            await session.aclose()
        finally:
            AgentSession.say = original
        return spoken

    assert asyncio.run(scenario()) == [GOODBYES["English"]["Formal"]]


def test_a_thank_you_with_a_question_goes_to_the_model_and_the_call_stays_open():
    r = run_call(["thanks, where is my order?"], steps=[say("Sure. What is your order ID?")])
    assert r.spoken == []
    assert len(r.llm.system_prompts) == 1  # the model answered
    assert not r.closed and r.goodbyes == []


def test_a_waiting_cancellation_keeps_the_call_open_and_no_thanks_means_no():
    steps = [
        tool("get_order_details", order_id="ORD-103", phone_last4="1177"),
        tool("cancel_order", order_id="ORD-103"),
        say("Shall I cancel the Green Tea set for 850 rupees? Please say yes."),
        tool("cancel_order", order_id="ORD-103"),
        say("Okay, I will leave it as it is."),
    ]
    r = run_call(["cancel ORD one zero three, phone one one seven seven", "no thanks"], steps=steps)
    assert [rec.result_status for rec in r.desk.records] == ["verified", "confirmation_required", "cancellation_declined"]
    assert r.store.orders["ORD-103"].status == "Processing"
    assert r.spoken == [] and not r.closed and r.goodbyes == []


def test_a_thank_you_after_the_cancellation_was_answered_does_end_the_call():
    steps = [
        tool("get_order_details", order_id="ORD-103", phone_last4="1177"),
        tool("cancel_order", order_id="ORD-103"),
        say("Shall I cancel it? Please say yes."),
        tool("cancel_order", order_id="ORD-103"),
        say("Done, it is cancelled."),
    ]
    r = run_call(["cancel ORD one zero three, phone one one seven seven", "yes cancel it", "thank you"], steps=steps)
    assert r.store.orders["ORD-103"].status == "Cancelled"
    assert r.spoken == [GOODBYES["English"]["Friendly"]] and r.closed


def test_the_closing_turn_is_kept_out_of_the_model_history_but_the_goodbye_is_in_the_transcript():
    r = run_call(["thank you"])
    roles = [role for role, _ in r.items]
    assert "user" not in roles  # LiveKit discards a turn that raises StopResponse, so main.py records it itself
    assert ("assistant", GOODBYES["English"]["Friendly"]) in r.items


# --- hanging up, and staying if the caller speaks --------------------------------------------------------------------


class FakeHandle:
    def __init__(self, interrupted):
        self.interrupted = interrupted
        self.waited = False

    async def wait_for_playout(self):
        self.waited = True


class BrokenHandle(FakeHandle):
    async def wait_for_playout(self):
        raise RuntimeError("session closing")


def hang_up(handle):
    async def scenario():
        calls = SimpleNamespace(shutdown=0, interrupted=0)
        aria = Aria(OrderDesk(InMemoryOrderStore(NOW)), on_goodbye_interrupted=lambda: setattr(calls, "interrupted", calls.interrupted + 1))
        aria._session = SimpleNamespace(shutdown=lambda: setattr(calls, "shutdown", calls.shutdown + 1))
        type(aria).session = property(lambda self: self._session)  # the real one needs a running session
        try:
            await aria._hang_up_after(handle)
        finally:
            del type(aria).session
        return calls

    return asyncio.run(scenario())


def test_it_hangs_up_after_the_goodbye_has_finished_playing():
    handle = FakeHandle(interrupted=False)
    calls = hang_up(handle)
    assert handle.waited and calls.shutdown == 1 and calls.interrupted == 0


def test_if_the_caller_speaks_during_the_goodbye_it_stays_on_the_call():
    calls = hang_up(FakeHandle(interrupted=True))
    assert calls.shutdown == 0 and calls.interrupted == 1


def test_a_goodbye_that_could_not_play_does_not_hang_up_or_crash():
    calls = hang_up(BrokenHandle(interrupted=False))
    assert calls.shutdown == 0 and calls.interrupted == 0
