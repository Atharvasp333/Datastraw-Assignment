import dataclasses

from livekit.agents import NOT_GIVEN

from aura_agent import main
from aura_agent.config import load_config
from aura_agent.providers import (
    LLM_THINKING_LEVEL,
    STT_EAGER_EOT_THRESHOLD,
    build_llm,
    build_stt,
)

ENV = {
    name: "x"
    for name in (
        "LIVEKIT_URL LIVEKIT_API_KEY LIVEKIT_API_SECRET DEEPGRAM_API_KEY GOOGLE_API_KEY "
        "SARVAM_API_KEY CARTESIA_API_KEY DATABASE_URL"
    ).split()
}
ENV.update(LLM_MODEL="gemini-3.5-flash-lite", TTS_PROVIDER="cartesia")


def config(**overrides):
    return dataclasses.replace(load_config(ENV), **overrides)


def test_no_extra_endpointing_delay():
    assert main.build_turn_handling(config())["endpointing"]["min_delay"] == 0.0


def test_flux_decides_the_end_of_turn():
    assert main.build_turn_handling(config())["turn_detection"] == "stt"


def test_eager_end_of_turn_on_uses_threshold_and_preemptive_generation():
    cfg = config(eager_end_of_turn=True)
    assert build_stt(cfg)._opts.eager_eot_threshold == STT_EAGER_EOT_THRESHOLD == 0.4
    handling = main.build_turn_handling(cfg)
    assert handling["preemptive_generation"]["enabled"] is True
    assert handling["preemptive_generation"]["preemptive_tts"] is False


def test_eager_end_of_turn_is_off_unless_asked_for():
    cfg = load_config(ENV)
    assert cfg.eager_end_of_turn is False
    assert build_stt(cfg)._opts.eager_eot_threshold is NOT_GIVEN
    assert main.build_turn_handling(cfg)["preemptive_generation"]["enabled"] is False


def test_flux_end_of_turn_threshold_comes_from_config():
    assert build_stt(load_config(ENV))._opts.eot_threshold == 0.8
    assert build_stt(config(eot_threshold=0.9))._opts.eot_threshold == 0.9


def test_eager_end_of_turn_off_disables_both():
    cfg = config(eager_end_of_turn=False)
    assert build_stt(cfg)._opts.eager_eot_threshold is NOT_GIVEN
    assert main.build_turn_handling(cfg)["preemptive_generation"]["enabled"] is False


def test_gemini_thinking_level_is_minimal():
    assert LLM_THINKING_LEVEL == "minimal"
    thinking = build_llm(config())._opts.thinking_config
    assert thinking["thinking_level"] == "minimal"


def test_interruption_uses_the_adaptive_model_with_no_word_count_rule():
    assert main.INTERRUPTION["mode"] == "adaptive"
    assert main.INTERRUPTION["min_words"] == 0

def test_stop_words_interrupt():
    for text in ["stop", "Stop.", "Wait!", "wait, what about shipping?", "ruko", "रुको।", "रुकिए"]:
        assert main.is_stop_command(text), text


def test_acknowledgements_and_noise_do_not_count_as_stop_commands():
    for text in ["hmm", "ok", "okay", "yeah", "uh huh", "haan", "अच्छा", "I will wait", "", "   "]:
        assert not main.is_stop_command(text), text