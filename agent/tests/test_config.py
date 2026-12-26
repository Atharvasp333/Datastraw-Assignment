import pytest

from aura_agent.config import REQUIRED_VARS, ConfigError, load_config, require


def full_env(**overrides):
    env = {name: f"value-for-{name}" for name in REQUIRED_VARS}
    env["TTS_PROVIDER"] = "sarvam"
    env.update(overrides)
    return env


def test_loads_all_values():
    cfg = load_config(full_env(LLM_MODEL="gemini-2.5-flash"))
    assert cfg.llm_model == "gemini-2.5-flash"
    assert cfg.tts_provider == "sarvam"
    assert cfg.database_url == "value-for-DATABASE_URL"


def test_missing_variable_is_named():
    env = full_env()
    del env["DEEPGRAM_API_KEY"]
    with pytest.raises(ConfigError, match="DEEPGRAM_API_KEY"):
        load_config(env)


def test_all_missing_variables_are_listed_together():
    env = full_env()
    del env["LIVEKIT_URL"]
    del env["SARVAM_API_KEY"]
    with pytest.raises(ConfigError) as err:
        load_config(env)
    assert "LIVEKIT_URL" in str(err.value)
    assert "SARVAM_API_KEY" in str(err.value)
    assert "GOOGLE_API_KEY" not in str(err.value)


@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_value_counts_as_missing(blank):
    with pytest.raises(ConfigError, match="GOOGLE_API_KEY"):
        load_config(full_env(GOOGLE_API_KEY=blank))


def test_tts_provider_is_case_insensitive():
    assert load_config(full_env(TTS_PROVIDER="Cartesia")).tts_provider == "cartesia"


def test_unknown_tts_provider_is_rejected():
    with pytest.raises(ConfigError, match="TTS_PROVIDER"):
        load_config(full_env(TTS_PROVIDER="elevenlabs"))


def test_require_only_checks_requested_names():
    assert require(["DATABASE_URL"], {"DATABASE_URL": "x"}) == {"DATABASE_URL": "x"}
    with pytest.raises(ConfigError, match="DATABASE_URL"):
        require(["DATABASE_URL"], {})


def test_repr_hides_secrets():
    text = repr(load_config(full_env(GOOGLE_API_KEY="super-secret")))
    assert "super-secret" not in text
