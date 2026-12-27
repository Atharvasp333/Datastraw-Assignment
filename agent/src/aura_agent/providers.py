"""Builds the speech-to-text, LLM and text-to-speech components.

All model names and voice IDs live in this one file. Change them here.
The LLM model name comes from LLM_MODEL and the TTS provider from TTS_PROVIDER (.env).
"""

from __future__ import annotations

from livekit.agents import NOT_GIVEN
from livekit.plugins import cartesia, deepgram, google, sarvam

from .config import Config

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
