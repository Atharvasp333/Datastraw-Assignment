"""Builds the speech-to-text, LLM and text-to-speech components.

Model names live in this one file. Change them here.
Voices are chosen in the control panel and listed in the voices table (schema.sql), which the agent and the web app
both read. SARVAM_VOICE and CARTESIA_VOICE_ID below are voice A, the built-in fallback if that table cannot be read.
The LLM model name comes from LLM_MODEL and the TTS provider from TTS_PROVIDER (.env).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence

from livekit.agents import NOT_GIVEN, llm, tts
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

def build_llm_chain(config: Config) -> llm.LLM:
    """The model Aria talks with: LLM_MODEL, then the second model if the first is rate limited or down.
    LiveKit's FallbackAdapter tries them in order for every request. If both fail, the call gets an error and the
    caller's screen says so. With FALLBACK_LLM_MODEL=off it is just the first model."""
    first = build_llm(config)
    if not config.fallback_llm_model:
        return first
    return llm.FallbackAdapter([first, build_llm(config, config.fallback_llm_model)])

class SpeechEngines(tts.FallbackAdapter):
    """LiveKit's TTS FallbackAdapter that also keeps its engines, so the control panel's speed and voice reach each."""

    def __init__(self, engines: Sequence[sarvam.TTS | cartesia.TTS]) -> None:
        super().__init__(list(engines))
        self.engines = tuple(engines)

def build_tts_provider(config: Config, provider: str) -> sarvam.TTS | cartesia.TTS:
    if provider == "sarvam":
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

def build_tts(config: Config) -> sarvam.TTS | cartesia.TTS | SpeechEngines:
    """The voice: TTS_PROVIDER, then the other provider if the first is rate limited or down.
    The fallback voice is the same voice choice (A or B) on the other provider, and the control panel's speed
    reaches both. While the first provider is failing, LiveKit checks it now and then by synthesising a short
    phrase and discarding the audio (so a recovered provider is used again). Those checks are provider requests."""
    first = build_tts_provider(config, config.tts_provider)
    if not config.fallback_tts_provider:
        return first
    return SpeechEngines([first, build_tts_provider(config, config.fallback_tts_provider)])

def apply_speech_settings(
    tts_engine: sarvam.TTS | cartesia.TTS | SpeechEngines,
    provider: str,
    settings: Settings,
    voices: Mapping[str, VoiceChoice],
) -> None:
    """Change speed and voice on the running TTS. Both plugins copy their options for every reply they
    synthesise, so this takes effect from the next reply and never touches one already playing.
    The voices come from the database (voices table). If the chosen one is missing, the built-in voice A
    above is used, so a database problem never leaves Aria without a voice."""
    if isinstance(tts_engine, SpeechEngines):
        for engine in tts_engine.engines:
            apply_speech_settings(engine, "sarvam" if isinstance(engine, sarvam.TTS) else "cartesia", settings, voices)
        return
    choice = voices.get(settings.voice)
    if provider == "sarvam":
        tts_engine.update_options(speaker=choice.sarvam_speaker if choice else SARVAM_VOICE, pace=settings.speed)
    else:
        tts_engine.update_options(voice=choice.cartesia_voice_id if choice else CARTESIA_VOICE_ID, speed=settings.speed)

def log_fallbacks(model: llm.LLM, voice: tts.TTS) -> None:
    """Say in the log when a provider is skipped or comes back. Names only, never a key or a request."""
    logger = logging.getLogger("aria.providers")
    def report(kind: str, provider: object, available: bool) -> None:
        name = getattr(provider, "label", type(provider).__name__)
        logger.warning("%s %s is %s", kind, name, "available again" if available else "failing, using the backup")
    if isinstance(model, llm.FallbackAdapter):
        model.on("llm_availability_changed", lambda ev: report("language model", ev.llm, ev.available))
    if isinstance(voice, tts.FallbackAdapter):
        voice.on("tts_availability_changed", lambda ev: report("voice", ev.tts, ev.available))