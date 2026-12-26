"""Load environment variables and fail early, naming anything that is missing."""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# agent/.env, resolved from this file so it works from any working directory.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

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

    def __repr__(self) -> str:
        # Keep secrets out of logs and tracebacks.
        return f"Config(llm_model={self.llm_model!r}, tts_provider={self.tts_provider!r})"


def _source(env: Mapping[str, str] | None) -> Mapping[str, str]:
    if env is not None:
        return env
    load_dotenv(ENV_FILE)  # real environment variables win over the file
    return os.environ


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


def load_config(env: Mapping[str, str] | None = None) -> Config:
    """Load and validate every variable the agent needs."""
    values = require(REQUIRED_VARS, env)

    provider = values["TTS_PROVIDER"].lower()
    if provider not in TTS_PROVIDERS:
        raise ConfigError(
            f"TTS_PROVIDER must be one of {', '.join(TTS_PROVIDERS)}, got {values['TTS_PROVIDER']!r}."
        )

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
    )
