import dataclasses

from livekit.plugins import google, sarvam

from aura_agent.config import load_config
from aura_agent.providers import build_llm

ENV = {
    name: "x"
    for name in (
        "LIVEKIT_URL LIVEKIT_API_KEY LIVEKIT_API_SECRET DEEPGRAM_API_KEY GOOGLE_API_KEY "
        "SARVAM_API_KEY CARTESIA_API_KEY DATABASE_URL"
    ).split()
}
ENV.update(LLM_MODEL="gemini-3.5-flash-lite", TTS_PROVIDER="cartesia")


def config(model):
    return dataclasses.replace(load_config(ENV), llm_model=model)


def test_a_model_starting_with_sarvam_uses_sarvam():
    for model in ("sarvam-105b", "sarvam-105b-conversations", "Sarvam-105b"):
        assert isinstance(build_llm(config(model)), sarvam.LLM)


def test_anything_else_uses_gemini():
    for model in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite"):
        assert isinstance(build_llm(config(model)), google.LLM)


def test_the_model_can_be_overridden_per_call():
    assert isinstance(build_llm(config("gemini-3.5-flash-lite"), "sarvam-105b-conversations"), sarvam.LLM)
    assert isinstance(build_llm(config("sarvam-105b"), "gemini-3.1-flash-lite"), google.LLM)


def test_gemini_keeps_minimal_thinking_and_sarvam_has_no_thinking_setting():
    assert build_llm(config("gemini-3.5-flash-lite"))._opts.thinking_config["thinking_level"] == "minimal"
    assert not hasattr(build_llm(config("sarvam-105b"))._opts, "thinking_config")