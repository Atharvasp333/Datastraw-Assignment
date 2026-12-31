"""Load environment variables and fail early, naming anything that is missing."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values, load_dotenv

# agent/.env, resolved from this file so it works from any working directory.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
# agent/.env.local holds settings that are only for this computer, such as a test AGENT_NAME. It beats .env.
# `lk agent create --secrets-file .env` uploads .env only, so nothing in .env.local ever reaches the cloud.
ENV_LOCAL_FILE = ENV_FILE.with_name(".env.local")

REQUIRED_VARS: tuple[str, ...] = (
    "LIVEKIT_URL",
    "LIVEKIT_API_KEY",
    "LIVEKIT_API_SECRET",
    "DEEPGRAM_API_KEY",
    "GOOGLE_API_KEY",
    "SARVAM_API_KEY",
    "CARTESIA_API_KEY",
    "DATABASE_URL",
    "LLM_MODEL",
    "TTS_PROVIDER",
)

TTS_PROVIDERS: tuple[str, ...] = ("sarvam", "cartesia")

# Optional settings, used by providers.py and main.py:
#   FALLBACK_LLM_MODEL=<model id>|off   the second LLM, used when the first is rate limited or down (default: Sarvam
#                                       if LLM_MODEL is a Gemini model, Gemini if it is a Sarvam model)
#   FALLBACK_TTS=sarvam|cartesia|off    the second voice provider (default: whichever TTS_PROVIDER is not)
#   EAGER_END_OF_TURN=on|off   (default off)
#   EOT_THRESHOLD=0.5 to 0.9   (default 0.8) how sure Deepgram Flux must be that the caller finished
_ON = {"on", "true", "1", "yes"}
_OFF = {"off", "false", "0", "no"}
DEFAULT_EOT_THRESHOLD = 0.8
EOT_THRESHOLD_RANGE = (0.5, 0.9)  # Deepgram allows up to 1.0, but 1.0 stops Flux ending turns at all


# The second LLM when FALLBACK_LLM_MODEL is not set: the other provider from the first one. Both keys are already
# required above, so no new key is needed.
DEFAULT_FALLBACK_SARVAM_MODEL = "sarvam-105b-conversations"
DEFAULT_FALLBACK_GEMINI_MODEL = "gemini-3.5-flash-lite"
_NO_FALLBACK = {"off", "none", "false", "no", "0"}
class ConfigError(RuntimeError):
    """Raised when the environment is missing a variable or has a bad value."""


@dataclass(frozen=True)
class Config:
    livekit_url: str
    livekit_api_key: str
    livekit_api_secret: str
    deepgram_api_key: str
    google_api_key: str
    sarvam_api_key: str
    cartesia_api_key: str
    database_url: str
    llm_model: str
    tts_provider: str
    eager_end_of_turn: bool = False
    eot_threshold: float = DEFAULT_EOT_THRESHOLD
    fallback_llm_model: str | None = None  # None: no second LLM
    fallback_tts_provider: str | None = None  # None: no second voice

    def __repr__(self) -> str:
        # Keep secrets out of logs and tracebacks.
        return f"Config(llm_model={self.llm_model!r}, tts_provider={self.tts_provider!r})"


_env_files_loaded = False


def load_env_files() -> None:
    """Load .env, then .env.local over it. Real environment variables win over both. Runs once."""
    global _env_files_loaded
    if _env_files_loaded:
        return
    _env_files_loaded = True
    real = set(os.environ)  # what the shell or LiveKit Cloud set, before any file
    load_dotenv(ENV_FILE)
    if ENV_LOCAL_FILE.exists():
        for key, value in dotenv_values(ENV_LOCAL_FILE).items():
            if key not in real and value is not None:
                os.environ[key] = value


def _source(env: Mapping[str, str] | None) -> Mapping[str, str]:
    if env is not None:
        return env
    load_env_files()
    return os.environ


# The name this worker registers under, and the name the web token route asks for. Calls only reach a worker
# whose name matches, so a test worker with its own name never takes a call meant for the cloud agent.
DEFAULT_AGENT_NAME = "aria"
_AGENT_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def agent_name(env: Mapping[str, str] | None = None) -> str:
    """AGENT_NAME from the environment (default "aria"). Letters, digits, dot, dash and underscore, up to 64."""
    raw = (_source(env).get("AGENT_NAME") or "").strip()
    if not raw:
        return DEFAULT_AGENT_NAME
    if not _AGENT_NAME_PATTERN.match(raw):
        raise ConfigError(
            f"AGENT_NAME {raw!r} is not allowed. Use letters, digits, dot, dash or underscore, up to 64 characters."
        )
    return raw


def require(names: Sequence[str], env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Return the named variables, or raise ConfigError listing every missing one.

    A variable that is unset or only whitespace counts as missing.
    """
    source = _source(env)
    values = {name: (source.get(name) or "").strip() for name in names}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise ConfigError(
            "Missing required environment variable(s): "
            + ", ".join(missing)
            + ". Copy agent/.env.example to agent/.env and fill them in."
        )
    return values


def _fallback_llm_model(source: Mapping[str, str], primary: str) -> str | None:
    raw = (source.get("FALLBACK_LLM_MODEL") or "").strip()
    if raw.lower() in _NO_FALLBACK:
        return None
    if raw:
        return raw
    if primary.lower().startswith("sarvam"):
        return DEFAULT_FALLBACK_GEMINI_MODEL
    return DEFAULT_FALLBACK_SARVAM_MODEL
def _fallback_tts_provider(source: Mapping[str, str], primary: str) -> str | None:
    raw = (source.get("FALLBACK_TTS") or "").strip().lower()
    if raw in _NO_FALLBACK:
        return None
    if not raw:
        return next(name for name in TTS_PROVIDERS if name != primary)
    if raw not in TTS_PROVIDERS:
        raise ConfigError(f"FALLBACK_TTS must be {' or '.join(TTS_PROVIDERS)} or off, got {raw!r}.")
    if raw == primary:
        raise ConfigError("FALLBACK_TTS must be a different provider from TTS_PROVIDER, or off.")
    return raw
def load_config(env: Mapping[str, str] | None = None) -> Config:
    """Load and validate every variable the agent needs."""
    values = require(REQUIRED_VARS, env)

    provider = values["TTS_PROVIDER"].lower()
    if provider not in TTS_PROVIDERS:
        raise ConfigError(
            f"TTS_PROVIDER must be one of {', '.join(TTS_PROVIDERS)}, got {values['TTS_PROVIDER']!r}."
        )

    source = _source(env)
    eager_raw = (source.get("EAGER_END_OF_TURN") or "off").strip().lower()
    if eager_raw not in _ON | _OFF:
        raise ConfigError(f"EAGER_END_OF_TURN must be on or off, got {eager_raw!r}.")

    eot_raw = (source.get("EOT_THRESHOLD") or "").strip()
    low, high = EOT_THRESHOLD_RANGE
    try:
        eot_threshold = float(eot_raw) if eot_raw else DEFAULT_EOT_THRESHOLD
    except ValueError:
        eot_threshold = float("nan")
    if not low <= eot_threshold <= high:
        raise ConfigError(f"EOT_THRESHOLD must be a number from {low} to {high}, got {eot_raw!r}.")

    llm_model = values["LLM_MODEL"]
    fallback_llm_model = _fallback_llm_model(source, llm_model)
    fallback_tts_provider = _fallback_tts_provider(source, provider)
    return Config(
        livekit_url=values["LIVEKIT_URL"],
        livekit_api_key=values["LIVEKIT_API_KEY"],
        livekit_api_secret=values["LIVEKIT_API_SECRET"],
        deepgram_api_key=values["DEEPGRAM_API_KEY"],
        google_api_key=values["GOOGLE_API_KEY"],
        sarvam_api_key=values["SARVAM_API_KEY"],
        cartesia_api_key=values["CARTESIA_API_KEY"],
        database_url=values["DATABASE_URL"],
        llm_model=values["LLM_MODEL"],
        tts_provider=provider,
        eager_end_of_turn=eager_raw in _ON,
        eot_threshold=eot_threshold,
        fallback_llm_model=fallback_llm_model,
        fallback_tts_provider=fallback_tts_provider,
    )
