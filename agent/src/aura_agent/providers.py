"""Builds the speech-to-text, LLM and text-to-speech components.

Model names live in this one file. Change them here.
Voices are chosen in the control panel and listed in the voices table (schema.sql), which the agent and the web app
both read. SARVAM_VOICE and CARTESIA_VOICE_ID below are voice A, the built-in fallback if that table cannot be read.
The LLM model name comes from LLM_MODEL and the TTS provider from TTS_PROVIDER (.env).
"""

from __future__ import annotations

from collections.abc import Mapping

from livekit.agents import NOT_GIVEN
from livekit.plugins import cartesia, deepgram, google, sarvam

from .config import Config
from .settings import Settings
from .settings_store import VoiceChoice

# --- Speech to text: Deepgram Flux multilingual (it also decides when the caller's turn ends) ---
STT_MODEL = "flux-general-multi"
STT_LANGUAGE_HINTS = ["en", "hi"]
# Flux sends an early "eager" end-of-turn signal at this confidence (0.3 to 0.9). LiveKit then starts
# the LLM before the turn is confirmed. Lower is earlier but wrongly triggers more often.
# It must not exceed eot_threshold (EOT_THRESHOLD, default 0.8). Off by default; EAGER_END_OF_TURN=on enables it.
STT_EAGER_EOT_THRESHOLD = 0.4

# --- LLM ---
# Gemini only: thinking is kept at the lowest level, since thinking adds delay before the first word.
# "minimal" is supported by gemini-3.5-flash-lite and gemini-3.1-flash-lite. If you pick a model
# that does not support it (for example gemini-3.8-flash), change or remove this.
LLM_THINKING_LEVEL = "minimal"
LLM_TEMPERATURE = 0.3

# --- Text to speech ---
# Sarvam: bulbul:v4-flash. "enhi" voices are tuned for mixed English and Hindi.
SARVAM_MODEL = "bulbul:v4-flash"
SARVAM_VOICE = "ishita_enhi_customer"
SARVAM_LANGUAGE = "hi-IN"  # Sarvam takes one language code; code-mixed text is supported

# Cartesia: Sonic. "Sana - Friendly Concierge", a Hindi female voice that also reads English.
CARTESIA_MODEL = "sonic-3.6"
CARTESIA_VOICE_ID = "e6b71342-48f1-4c70-a13a-d197b176ff24"
CARTESIA_LANGUAGE = "hi"  # Cartesia advises "hi" for Hindi, Hinglish and Indian English


def build_stt(config: Config) -> deepgram.STTv2:
    return deepgram.STTv2(
        model=STT_MODEL,
        language_hint=STT_LANGUAGE_HINTS,
        eot_threshold=config.eot_threshold,
        eager_eot_threshold=STT_EAGER_EOT_THRESHOLD if config.eager_end_of_turn else NOT_GIVEN,
        api_key=config.deepgram_api_key,
    )


def build_llm(config: Config, model: str | None = None) -> google.LLM | sarvam.LLM:
    """Sarvam if the model name starts with "sarvam", otherwise Gemini."""
    name = (model or config.llm_model).strip()
    if name.lower().startswith("sarvam"):
        return sarvam.LLM(model=name.lower(), api_key=config.sarvam_api_key, temperature=LLM_TEMPERATURE)
    return google.LLM(
        model=name,
        api_key=config.google_api_key,
        temperature=LLM_TEMPERATURE,
        thinking_config={"thinking_level": LLM_THINKING_LEVEL},
    )

def build_tts(config: Config) -> sarvam.TTS | cartesia.TTS:
    if config.tts_provider == "sarvam":
        return sarvam.TTS(
            model=SARVAM_MODEL,
            speaker=SARVAM_VOICE,
            target_language_code=SARVAM_LANGUAGE,
            api_key=config.sarvam_api_key,
        )
    return cartesia.TTS(
        model=CARTESIA_MODEL,
        voice=CARTESIA_VOICE_ID,
        language=CARTESIA_LANGUAGE,
        api_key=config.cartesia_api_key,
    )

def apply_speech_settings(
    tts_engine: sarvam.TTS | cartesia.TTS, provider: str, settings: Settings, voices: Mapping[str, VoiceChoice]
) -> None:
    """Change speed and voice on the running TTS. Both plugins copy their options for every reply they
    synthesise, so this takes effect from the next reply and never touches one already playing.
    The voices come from the database (voices table). If the chosen one is missing, the built-in voice A
    above is used, so a database problem never leaves Aria without a voice."""
    choice = voices.get(settings.voice)
    if provider == "sarvam":
        tts_engine.update_options(speaker=choice.sarvam_speaker if choice else SARVAM_VOICE, pace=settings.speed)
    else:
        tts_engine.update_options(voice=choice.cartesia_voice_id if choice else CARTESIA_VOICE_ID, speed=settings.speed)
