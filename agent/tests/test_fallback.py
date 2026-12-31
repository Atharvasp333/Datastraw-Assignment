"""Second LLM and second voice: how they are chosen, that the settings reach both, and that a failing first LLM
hands the reply to the second. No provider is called: the LLMs here are scripted and the TTS engines are only built."""
import asyncio
import dataclasses

import pytest
from livekit.agents import DEFAULT_API_CONNECT_OPTIONS, AgentSession, APIStatusError
from livekit.agents import llm as lk_llm
from livekit.agents import tts as lk_tts
from livekit.plugins import cartesia, google, sarvam

from aura_agent.aria import Aria, feed_desk
from aura_agent.config import (
    DEFAULT_FALLBACK_GEMINI_MODEL,
    DEFAULT_FALLBACK_SARVAM_MODEL,
    ConfigError,
    load_config,
)
from aura_agent.order_desk import OrderDesk
from aura_agent.order_store import InMemoryOrderStore
from aura_agent.providers import SpeechEngines, apply_speech_settings, build_llm_chain, build_tts
from aura_agent.settings import Settings
from aura_agent.settings_store import VoiceChoice
from test_aria_session import NOW, ScriptedLLM

ENV = {
    name: "x"
    for name in (
        "LIVEKIT_URL LIVEKIT_API_KEY LIVEKIT_API_SECRET DEEPGRAM_API_KEY GOOGLE_API_KEY "
        "SARVAM_API_KEY CARTESIA_API_KEY DATABASE_URL"
    ).split()
}
ENV.update(LLM_MODEL="gemini-3.5-flash-lite", TTS_PROVIDER="cartesia")


def env(**overrides):
    return {**ENV, **overrides}


# --- which second providers are chosen ------------------------------------------------------------------------
def test_the_second_llm_is_the_other_provider_by_default():
    assert load_config(env()).fallback_llm_model == DEFAULT_FALLBACK_SARVAM_MODEL
    assert load_config(env(LLM_MODEL="sarvam-105b")).fallback_llm_model == DEFAULT_FALLBACK_GEMINI_MODEL


def test_the_second_voice_is_the_other_provider_by_default():
    assert load_config(env(TTS_PROVIDER="cartesia")).fallback_tts_provider == "sarvam"
    assert load_config(env(TTS_PROVIDER="sarvam")).fallback_tts_provider == "cartesia"


def test_the_second_ones_can_be_chosen_or_switched_off():
    assert load_config(env(FALLBACK_LLM_MODEL="sarvam-105b")).fallback_llm_model == "sarvam-105b"
    assert load_config(env(FALLBACK_LLM_MODEL="off")).fallback_llm_model is None
    assert load_config(env(FALLBACK_TTS="off")).fallback_tts_provider is None
    assert load_config(env(TTS_PROVIDER="sarvam", FALLBACK_TTS="Cartesia")).fallback_tts_provider == "cartesia"


@pytest.mark.parametrize("value", ["cartesia", "elevenlabs"])
def test_a_bad_second_voice_is_refused_at_start(value):
    with pytest.raises(ConfigError, match="FALLBACK_TTS"):
        load_config(env(TTS_PROVIDER="cartesia", FALLBACK_TTS=value))


def test_the_keys_already_required_are_enough():
    # no new key: both providers' keys are in the required list already
    config = load_config(env())
    assert config.sarvam_api_key and config.cartesia_api_key and config.google_api_key


# --- what is built --------------------------------------------------------------------------------------------
def test_the_llm_is_the_first_model_then_the_second():
    llm = build_llm_chain(load_config(env()))
    assert isinstance(llm, lk_llm.FallbackAdapter)
    first, second = llm._llm_instances
    assert isinstance(first, google.LLM) and isinstance(second, sarvam.LLM)


def test_with_the_second_llm_off_it_is_just_the_first():
    assert isinstance(build_llm_chain(load_config(env(FALLBACK_LLM_MODEL="off"))), google.LLM)


def test_the_voice_is_the_first_provider_then_the_other_one():
    voice = build_tts(load_config(env(TTS_PROVIDER="cartesia")))
    assert isinstance(voice, SpeechEngines) and isinstance(voice, lk_tts.FallbackAdapter)
    assert [type(engine) for engine in voice.engines] == [cartesia.TTS, sarvam.TTS]
    voice = build_tts(load_config(env(TTS_PROVIDER="sarvam")))
    assert [type(engine) for engine in voice.engines] == [sarvam.TTS, cartesia.TTS]


def test_with_the_second_voice_off_it_is_just_the_first():
    assert isinstance(build_tts(load_config(env(FALLBACK_TTS="off"))), cartesia.TTS)


def test_speed_and_voice_from_the_panel_reach_both_voices():
    voice = build_tts(load_config(env(TTS_PROVIDER="cartesia")))
    voices = {
        "voice_b": VoiceChoice(key="voice_b", cartesia_voice_id="cart-b", sarvam_speaker="simran_enhi_customer")
    }
    apply_speech_settings(voice, "cartesia", Settings(speed=1.2, voice="voice_b"), voices)
    cart, sarv = voice.engines
    assert cart._opts.voice == "cart-b" and cart._opts.speed == 1.2
    assert sarv._opts.speaker == "simran_enhi_customer" and sarv._opts.pace == 1.2


# --- a failing first model hands over to the second -------------------------------------------------------------
class FailingStream(lk_llm.LLMStream):
    async def _run(self) -> None:
        raise APIStatusError("rate limited", status_code=429, retryable=False)


class RateLimitedLLM(lk_llm.LLM):
    def __init__(self):
        super().__init__()
        self.requests = 0

    def chat(self, *, chat_ctx, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **kwargs):
        self.requests += 1
        return FailingStream(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options)


def converse(llm, turns):
    store = InMemoryOrderStore(NOW)
    desk = OrderDesk(store, now=lambda: NOW)

    async def scenario():
        session = AgentSession(llm=llm, userdata=desk)
        feed_desk(session, desk)
        replies = []
        session.on("conversation_item_added", lambda ev: replies.append(ev.item.text_content) if ev.item.type == "message" and ev.item.role == "assistant" else None)
        await session.start(Aria(desk, greet=False))
        for text in turns:
            await session.run(user_input=text)
        await session.aclose()
        return replies

    return asyncio.run(scenario())


def test_a_rate_limited_first_model_hands_the_reply_to_the_second():
    first, second = RateLimitedLLM(), ScriptedLLM([("say", "Sure, I can help."), ("say", "Anything else?")])
    replies = converse(lk_llm.FallbackAdapter([first, second]), ["hello", "thanks for that, one more thing"])
    assert replies == ["Sure, I can help.", "Anything else?"]
    assert first.requests >= 1


def test_when_every_model_fails_the_call_gets_an_error_not_silence():
    errors = []

    async def scenario():
        session = AgentSession(llm=lk_llm.FallbackAdapter([RateLimitedLLM(), RateLimitedLLM()]))
        session.on("error", lambda ev: errors.append(ev.error))
        await session.start(Aria(OrderDesk(InMemoryOrderStore(NOW), now=lambda: NOW), greet=False))
        try:
            await asyncio.wait_for(session.run(user_input="hello"), 10)
        except Exception:
            pass
        await session.aclose()

    asyncio.run(scenario())
    assert errors and isinstance(errors[0], lk_llm.LLMError)
