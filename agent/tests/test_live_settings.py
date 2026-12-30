"""Settings kept current during a call, and applied to the real TTS plugin objects. No network:
the store is in memory and the TTS plugins are only constructed, never asked to speak."""

import asyncio
import inspect
import time
from types import SimpleNamespace

import pytest
from livekit.plugins import cartesia, sarvam

from aura_agent import main
from aura_agent.aria import Aria
from aura_agent.order_desk import OrderDesk
from aura_agent.order_store import InMemoryOrderStore
from aura_agent.providers import CARTESIA_VOICE_ID, SARVAM_VOICE, apply_speech_settings
from aura_agent.settings import DEFAULTS, Settings
from aura_agent.settings_store import (
    SQL_SNAPSHOT,
    InMemorySettingsStore,
    LiveSettings,
    VoiceChoice,
    snapshot_from_row,
)

VOICES = {
    "voice_a": VoiceChoice("voice_a", CARTESIA_VOICE_ID, SARVAM_VOICE),
    "voice_b": VoiceChoice("voice_b", "11111111-2222-3333-4444-555555555555", "simran_enhi_customer"),
}


class Recorder:
    def __init__(self):
        self.calls = []

    async def __call__(self, new, old, voices):
        self.calls.append((new, old))


def run(coro):
    return asyncio.run(coro)


# --- LiveSettings ----------------------------------------------------------------------------


def test_the_first_load_is_applied_even_when_it_equals_the_defaults():
    async def scenario():
        recorder = Recorder()
        live = LiveSettings(InMemorySettingsStore(DEFAULTS, VOICES), recorder)
        assert await live.refresh() is True
        assert len(recorder.calls) == 1

    run(scenario())


def test_an_unchanged_table_is_not_applied_again():
    async def scenario():
        recorder = Recorder()
        live = LiveSettings(InMemorySettingsStore(DEFAULTS, VOICES), recorder)
        await live.refresh()
        assert await live.refresh() is False and await live.refresh() is False
        assert len(recorder.calls) == 1

    run(scenario())


def test_a_change_is_applied_once_with_the_new_and_old_values():
    async def scenario():
        recorder = Recorder()
        store = InMemorySettingsStore(DEFAULTS, VOICES)
        live = LiveSettings(store, recorder)
        await live.refresh()
        store.snapshot = type(store.snapshot)(Settings(tone="Formal", speed=1.2), VOICES)
        assert await live.refresh() is True
        new, old = recorder.calls[-1]
        assert new.tone == "Formal" and new.speed == 1.2 and old.tone == "Friendly"
        assert live.current == new

    run(scenario())


def test_the_background_task_picks_up_a_change_within_its_interval():
    async def scenario():
        recorder = Recorder()
        store = InMemorySettingsStore(DEFAULTS, VOICES)
        live = LiveSettings(store, recorder, interval=0.05)
        live.start()
        await live.wait_for_first_load(1.0)
        store.snapshot = type(store.snapshot)(Settings(language="Hindi"), VOICES)
        await asyncio.sleep(0.3)
        await live.aclose()
        assert recorder.calls[-1][0].language == "Hindi"

    run(scenario())


def test_a_failing_database_keeps_the_last_settings_and_never_raises():
    async def scenario():
        recorder = Recorder()
        store = InMemorySettingsStore(Settings(tone="Empathetic"), VOICES)
        live = LiveSettings(store, recorder)
        await live.refresh()
        store.fail = True
        assert await live.refresh() is False
        assert live.current.tone == "Empathetic"
        assert len(recorder.calls) == 1

    run(scenario())


def test_a_slow_database_is_given_up_on_and_the_defaults_stay():
    async def scenario():
        store = InMemorySettingsStore(Settings(tone="Formal"), VOICES)
        store.delay = 5
        live = LiveSettings(store, Recorder(), timeout=0.1)
        started = time.perf_counter()
        assert await live.refresh() is False
        assert time.perf_counter() - started < 1
        assert live.current == DEFAULTS

    run(scenario())


def test_the_greeting_waits_a_moment_at_most_for_a_slow_database():
    async def scenario():
        store = InMemorySettingsStore(DEFAULTS, VOICES)
        store.delay = 5
        live = LiveSettings(store, Recorder(), interval=10, timeout=10)
        live.start()
        started = time.perf_counter()
        await live.wait_for_first_load(0.2)
        waited = time.perf_counter() - started
        await live.aclose()
        assert 0.15 < waited < 0.6

    run(scenario())


def test_the_greeting_does_not_wait_when_the_first_load_has_finished():
    async def scenario():
        live = LiveSettings(InMemorySettingsStore(DEFAULTS, VOICES), Recorder(), interval=10)
        live.start()
        await asyncio.sleep(0.05)
        started = time.perf_counter()
        await live.wait_for_first_load(1.0)
        assert time.perf_counter() - started < 0.05
        await live.aclose()

    run(scenario())


def test_a_failed_first_load_does_not_hold_the_greeting_either():
    async def scenario():
        store = InMemorySettingsStore(DEFAULTS, VOICES)
        store.fail = True
        live = LiveSettings(store, Recorder(), interval=10)
        live.start()
        started = time.perf_counter()
        await live.wait_for_first_load(1.0)
        assert time.perf_counter() - started < 0.2
        await live.aclose()

    run(scenario())


def test_an_error_while_applying_is_logged_not_raised():
    async def scenario():
        async def broken(new, old, voices):
            raise RuntimeError("boom")

        live = LiveSettings(InMemorySettingsStore(DEFAULTS, VOICES), broken)
        assert await live.refresh() is True  # the settings were read; applying failed and was swallowed

    run(scenario())


# --- applying speed and voice to the real plugin objects ---------------------------------------


def make_cartesia():
    return cartesia.TTS(api_key="test", model="sonic-3.6", language="hi", voice=CARTESIA_VOICE_ID)


def make_sarvam():
    return sarvam.TTS(
        api_key="test", model="bulbul:v4-flash", speaker=SARVAM_VOICE, target_language_code="hi-IN"
    )


def test_cartesia_gets_the_chosen_voice_and_speed():
    engine = make_cartesia()
    apply_speech_settings(engine, "cartesia", Settings(speed=0.8, voice="voice_b"), VOICES)
    assert engine._opts.voice == VOICES["voice_b"].cartesia_voice_id
    assert engine._opts.speed == 0.8


def test_sarvam_gets_the_chosen_speaker_and_pace():
    engine = make_sarvam()
    apply_speech_settings(engine, "sarvam", Settings(speed=1.3, voice="voice_b"), VOICES)
    assert engine._opts.speaker == "simran_enhi_customer"
    assert engine._opts.pace == 1.3


@pytest.mark.parametrize("speed", [0.7, 1.0, 1.3])
def test_both_ends_of_the_speed_range_are_accepted_by_both_plugins(speed):
    apply_speech_settings(make_cartesia(), "cartesia", Settings(speed=speed), VOICES)
    apply_speech_settings(make_sarvam(), "sarvam", Settings(speed=speed), VOICES)


def test_a_voice_missing_from_the_table_falls_back_to_the_built_in_voice():
    cartesia_engine, sarvam_engine = make_cartesia(), make_sarvam()
    cartesia_engine.update_options(voice="something-else")
    apply_speech_settings(cartesia_engine, "cartesia", Settings(voice="voice_b"), {})
    apply_speech_settings(sarvam_engine, "sarvam", Settings(voice="voice_b"), {})
    assert cartesia_engine._opts.voice == CARTESIA_VOICE_ID
    assert sarvam_engine._opts.speaker == SARVAM_VOICE


def test_the_plugins_copy_their_options_for_each_new_reply():
    """Why speed and voice apply from the NEXT reply and never change one that is already playing.
    If a plugin upgrade changes this, the 'applies live' claim in web/src/lib/settings.ts must be rechecked."""
    for stream_class in (
        cartesia.tts.ChunkedStream,
        cartesia.tts.SynthesizeStream,
        sarvam.tts.ChunkedStream,
        sarvam.tts.SynthesizeStream,
    ):
        assert "replace(tts._opts)" in inspect.getsource(stream_class.__init__), stream_class


# --- the worker's glue -------------------------------------------------------------------------


def test_a_saved_change_reaches_the_tts_and_the_instructions_without_a_restart():
    async def scenario():
        engine = make_cartesia()
        desk = OrderDesk(InMemoryOrderStore())
        aria = Aria(desk)
        assert "Tone: Friendly." in aria.instructions
        session = SimpleNamespace(tts=engine)
        config = SimpleNamespace(tts_provider="cartesia")
        store = InMemorySettingsStore(DEFAULTS, VOICES)
        live = main.make_live_settings(config, session, aria, store=store)
        await live.refresh()

        store.snapshot = type(store.snapshot)(
            Settings(tone="Formal", speed=1.2, voice="voice_b", reply_length="Detailed", custom_instructions="Offer: free gift."),
            VOICES,
        )
        await live.refresh()
        assert engine._opts.voice == VOICES["voice_b"].cartesia_voice_id and engine._opts.speed == 1.2
        assert "Tone: Formal." in aria.instructions and "Offer: free gift." in aria.instructions
        assert "Reply length: Detailed." in aria.instructions

    run(scenario())


def test_changing_only_speed_leaves_the_instructions_alone():
    async def scenario():
        engine = make_cartesia()
        aria = Aria(OrderDesk(InMemoryOrderStore()))
        before = aria.instructions
        store = InMemorySettingsStore(DEFAULTS, VOICES)
        live = main.make_live_settings(SimpleNamespace(tts_provider="cartesia"), SimpleNamespace(tts=engine), aria, store=store)
        await live.refresh()
        store.snapshot = type(store.snapshot)(Settings(speed=0.9), VOICES)
        await live.refresh()
        assert aria.instructions == before and engine._opts.speed == 0.9

    run(scenario())

# --- the one-query read ---------------------------------------------------------------------------

VOICE_ROWS = [
    {"key": "voice_a", "cartesia_voice_id": "ca", "sarvam_speaker": "sa"},
    {"key": "voice_b", "cartesia_voice_id": "cb", "sarvam_speaker": "sb"},
]
ROW = {
    "speed": 0.9, "tone": "Formal", "voice": "voice_b", "language": "Hindi", "reply_length": "Detailed",
    "custom_instructions": "Offer: free gift.", "voices": VOICE_ROWS,
}  # fmt: skip


def test_the_snapshot_row_becomes_settings_and_voices():
    snapshot = snapshot_from_row(ROW)
    assert snapshot.settings == Settings(0.9, "Formal", "voice_b", "Hindi", "Detailed", "Offer: free gift.")
    assert snapshot.voices["voice_b"] == VoiceChoice("voice_b", "cb", "sb")


def test_a_missing_settings_row_gives_the_defaults_but_still_the_voices():
    snapshot = snapshot_from_row({**{k: None for k in ROW}, "voices": VOICE_ROWS})
    assert snapshot.settings == DEFAULTS and set(snapshot.voices) == {"voice_a", "voice_b"}


def test_an_empty_voices_table_gives_the_default_voice_and_no_choices():
    snapshot = snapshot_from_row({**ROW, "voices": []})
    assert snapshot.voices == {} and snapshot.settings.voice == DEFAULTS.voice


def test_the_read_is_one_statement_so_it_costs_one_round_trip():
    assert SQL_SNAPSHOT.count(";") == 0 and "SELECT" in SQL_SNAPSHOT and "BEGIN" not in SQL_SNAPSHOT.upper()
