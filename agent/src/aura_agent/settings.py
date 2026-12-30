"""Aria's control-panel settings: what they are, which values are allowed, and how they are cleaned.

Plain Python, no LiveKit and no database. Three layers keep a bad value out:
  1. the web route validates before it saves (web/src/lib/settings.ts, same limits as here),
  2. the database has CHECK constraints (schema.sql),
  3. this module, which the agent runs on whatever it reads. A bad value falls back to the default
     for that one field and never stops a call.
tests/test_settings.py checks that these limits match schema.sql and the web code.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from typing import Any

SPEED_MIN = 0.7
SPEED_MAX = 1.3
TONES = ("Friendly", "Formal", "Empathetic")
LANGUAGES = ("Auto", "English", "Hindi", "Hinglish")
REPLY_LENGTHS = ("Short", "Detailed")
MAX_INSTRUCTIONS_CHARS = 500

DEFAULT_VOICE_KEY = "voice_a"


@dataclass(frozen=True)
class Settings:
    speed: float = 1.0
    tone: str = "Friendly"
    voice: str = DEFAULT_VOICE_KEY
    language: str = "Auto"
    reply_length: str = "Short"
    custom_instructions: str = ""

    @property
    def prompt_part(self) -> tuple[str, str, str, str]:
        """The fields that change what the model is told. Speed and voice only change the speech."""
        return (self.tone, self.language, self.reply_length, self.custom_instructions)

    @property
    def speech_part(self) -> tuple[float, str]:
        return (self.speed, self.voice)


DEFAULTS = Settings()
FIELDS = ("speed", "tone", "voice", "language", "reply_length", "custom_instructions")


class SettingsError(ValueError):
    """One or more fields are not allowed. `errors` maps a field name to a message the panel can show."""

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("; ".join(f"{field}: {message}" for field, message in errors.items()))
        self.errors = errors


_WHITESPACE = re.compile(r"\s+")


def clean_instructions(text: str) -> str:
    """Make custom instructions safe to put in the prompt.

    One plain paragraph: invisible and control characters are removed, line breaks and runs of spaces
    become single spaces, and angle brackets are dropped so the text cannot close the block it sits in.
    """
    text = unicodedata.normalize("NFKC", text)
    text = "".join(ch for ch in text if ch in "\n\t " or unicodedata.category(ch) not in ("Cc", "Cf", "Cs", "Co", "Cn"))
    text = text.replace("<", " ").replace(">", " ")
    return _WHITESPACE.sub(" ", text).strip()


# --- one validator per field: returns the clean value, or raises ValueError with the message to show ---


def _speed(value: Any, _voices: Collection[str]) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("Speed must be a number.")
    if not SPEED_MIN <= value <= SPEED_MAX:
        raise ValueError(f"Speed must be between {SPEED_MIN} and {SPEED_MAX}.")
    return round(float(value), 2)


def _one_of(label: str, allowed: tuple[str, ...]) -> Callable[[Any, Collection[str]], str]:
    def check(value: Any, _voices: Collection[str]) -> str:
        if not isinstance(value, str) or value not in allowed:
            raise ValueError(f"{label} must be one of: {', '.join(allowed)}.")
        return value

    return check


def _voice(value: Any, voices: Collection[str]) -> str:
    if not isinstance(value, str) or value not in voices:
        raise ValueError("Choose one of the listed voices.")
    return value


def _instructions(value: Any, _voices: Collection[str]) -> str:
    too_long = f"Custom instructions can be at most {MAX_INSTRUCTIONS_CHARS} characters."
    if not isinstance(value, str):
        raise ValueError("Custom instructions must be text.")
    if len(value) > MAX_INSTRUCTIONS_CHARS * 4:  # refuse huge input before spending time cleaning it
        raise ValueError(too_long)
    cleaned = clean_instructions(value)
    if len(cleaned) > MAX_INSTRUCTIONS_CHARS:
        raise ValueError(too_long)
    return cleaned


_VALIDATORS: dict[str, Callable[[Any, Collection[str]], Any]] = {
    "speed": _speed,
    "tone": _one_of("Tone", TONES),
    "voice": _voice,
    "language": _one_of("Language", LANGUAGES),
    "reply_length": _one_of("Reply length", REPLY_LENGTHS),
    "custom_instructions": _instructions,
}


def parse_settings(raw: Mapping[str, Any], *, voices: Collection[str]) -> Settings:
    """Validate a complete settings object. Raises SettingsError naming every field that is wrong."""
    values: dict[str, Any] = {}
    errors: dict[str, str] = {}
    for field in FIELDS:
        try:
            values[field] = _VALIDATORS[field](raw.get(field), voices)
        except ValueError as error:
            errors[field] = str(error)
    if errors:
        raise SettingsError(errors)
    return Settings(**values)


def settings_from_row(raw: Mapping[str, Any], *, voices: Collection[str]) -> Settings:
    """What the agent does with a row from the database: keep every valid field, default the rest."""
    values: dict[str, Any] = {}
    for field in FIELDS:
        try:
            values[field] = _VALIDATORS[field](raw.get(field), voices)
        except ValueError:
            values[field] = getattr(DEFAULTS, field)
    return Settings(**values)
