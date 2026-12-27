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


def test_eager_end_of_turn_defaults_to_off():
    assert load_config(full_env()).eager_end_of_turn is False


@pytest.mark.parametrize("value,expected", [("off", False), ("OFF", False), ("false", False), ("0", False), ("on", True), ("1", True)])
def test_eager_end_of_turn_can_be_switched(value, expected):
    assert load_config(full_env(EAGER_END_OF_TURN=value)).eager_end_of_turn is expected


def test_eager_end_of_turn_rejects_unknown_values():
    with pytest.raises(ConfigError, match="EAGER_END_OF_TURN"):
        load_config(full_env(EAGER_END_OF_TURN="maybe"))

def test_eot_threshold_defaults_to_0_8():
    assert load_config(full_env()).eot_threshold == 0.8


@pytest.mark.parametrize("value,expected", [("0.5", 0.5), ("0.7", 0.7), (" 0.9 ", 0.9)])
def test_eot_threshold_can_be_set(value, expected):
    assert load_config(full_env(EOT_THRESHOLD=value)).eot_threshold == expected


@pytest.mark.parametrize("value", ["0.4", "0.95", "1.0", "high", "nan"])
def test_eot_threshold_rejects_bad_values(value):
    with pytest.raises(ConfigError, match="EOT_THRESHOLD"):
        load_config(full_env(EOT_THRESHOLD=value))