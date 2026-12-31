"""Aria voice agent entry point.

Talk to her from the terminal:   python -m aura_agent.main console
Run as a LiveKit worker:         python -m aura_agent.main dev
"""

from __future__ import annotations

import asyncio
import logging
import string
import sys
from collections.abc import Callable, Mapping

from livekit import rtc
from livekit.agents import (
    AgentServer,
    AgentSession,
    ConversationItemAddedEvent,
    JobContext,
    JobProcess,
    TurnHandlingOptions,
    UserInputTranscribedEvent,
    UserStateChangedEvent,
    cli,
)
from livekit.agents.llm import LLM, ChatMessage
from livekit.agents.metrics import LLMMetrics
from livekit.agents.voice.events import CloseEvent, CloseReason
from livekit.plugins import silero

from .aria import Aria, feed_desk, redact_tool_arguments_in_logs
from .call_record import CallRecorder, CallStore, llm_analyzer
from .call_store import PostgresCallStore
from .config import Config, ConfigError, agent_name, load_config
from .latency import CallStats, format_latency
from .order_desk import OrderDesk, OrderStore
from .order_store import PostgresOrderStore
from .prompt import CHECK_IN_INSTRUCTIONS, GOODBYE_INSTRUCTIONS
from .providers import apply_speech_settings, build_llm_chain, build_stt, build_tts, log_fallbacks
from .settings import DEFAULTS, FIELDS, Settings
from .settings_store import LiveSettings, PostgresSettingsStore, SettingsStore, VoiceChoice
from .speakable import speak_numbers
from .ui_events import UiEvents, end_call, publish_conversation, user_message

logger = logging.getLogger("aria")

# Silence handling: after this many quiet seconds Aria checks in once, then waits
# CHECK_IN_WAIT_S more seconds. If the caller is still silent she says goodbye and hangs up.
USER_AWAY_TIMEOUT_S = 15.0
SHUTDOWN_TIMEOUT_S = 30.0
CHECK_IN_WAIT_S = 10.0

# Interruptions. Adaptive mode runs LiveKit's audio model on LiveKit Inference, using the
# LIVEKIT_API_KEY and LIVEKIT_API_SECRET in .env. It tells a real barge-in ("stop", "wait",
# "ruko") from a backchannel ("hmm", "ok") by sound, so there is no word-count rule. If
# LiveKit Inference is unreachable or the monthly allowance is used up, LiveKit falls back
# to plain voice activity detection. An isolated "stop" or "wait" is borderline for the
# model, so stop_on_command_words() below adds a transcript check for those words.
INTERRUPTION: dict = {
    "mode": "adaptive",
    "min_duration": 0.3,
    "min_words": 0,
    "resume_false_interruption": True,  # if it was only noise, Aria carries on
    "false_interruption_timeout": 1.5,
}


def build_turn_handling(config: Config) -> TurnHandlingOptions:
    """Deepgram Flux decides when the caller has finished (turn_detection="stt")."""
    return TurnHandlingOptions(
        turn_detection="stt",
        # Flux already decides the end of turn, so add no extra wait on top of it.
        endpointing={"min_delay": 0.0, "max_delay": 3.0},
        interruption=INTERRUPTION,
        # With eager end of turn, the LLM starts on Flux's early signal and the reply is
        # kept if the turn really ended, or thrown away if the caller kept talking.
        # Only the LLM runs early; speech synthesis waits for the confirmed turn.
        preemptive_generation={
            "enabled": config.eager_end_of_turn,
            "preemptive_tts": False,
            "max_retries": 3,
        },
    )

def log_reply_latency(session: AgentSession, llm: LLM) -> CallStats:
    """Log each reply's latency, and a summary for the whole call when it ends."""
    stats = CallStats()
    last_user_metrics: dict = {}

    @session.on("conversation_item_added")
    def _on_item(ev: ConversationItemAddedEvent) -> None:
        nonlocal last_user_metrics
        item = ev.item
        if not isinstance(item, ChatMessage):
            return
        if item.role == "user":
            last_user_metrics = dict(item.metrics or {})
        elif item.role == "assistant":
            metrics = item.metrics or {}
            line = format_latency(last_user_metrics, metrics)
            if line:
                logger.info(line)
                stats.reply_latencies.append(metrics["e2e_latency"])

    @llm.on("metrics_collected")
    def _on_llm_metrics(m: LLMMetrics) -> None:
        stats.llm_requests += 1
        stats.llm_cancelled += bool(m.cancelled)

    session.on("close", lambda _ev: logger.info(stats.summary()))
    return stats


# Words that always stop Aria. The adaptive model judges by sound alone and sometimes takes a
# calm, isolated "wait" for a backchannel, so a transcript starting with one of these
# words interrupts her anyway. Interim transcripts count, since they arrive before the final one.
STOP_WORDS = {"stop", "wait", "ruko", "रुको", "रुकिए", "रुकिये"}
_PUNCTUATION = string.punctuation + "।॥…“”‘’"


def is_stop_command(transcript: str) -> bool:
    """True if the caller's first word is one of STOP_WORDS."""
    words = transcript.lower().split()
    return bool(words) and words[0].strip(_PUNCTUATION) in STOP_WORDS


def stop_on_command_words(session: AgentSession) -> None:
    @session.on("user_input_transcribed")
    def _on_transcript(ev: UserInputTranscribedEvent) -> None:
        if session.current_speech is not None and is_stop_command(ev.transcript):
            session.interrupt()


def handle_silence(
    session: AgentSession,
    on_goodbye: Callable[[], None] | None = None,
    is_muted: Callable[[], bool] | None = None,
) -> Callable[[], None]:
    """Check in once when the caller goes quiet, then say goodbye and end the call.

    on_goodbye runs just before the session shuts down, so the caller's screen can say why the call ended.
    While is_muted() is true the caller pressed Mute on purpose, so silence is not a reason to hang up.
    Returns a function to call when the caller unmutes: if they are still quiet, the silence check starts then.
    """
    checked_in = False
    ending = False
    task: asyncio.Task | None = None

    async def _check_in_then_end() -> None:
        nonlocal checked_in, ending
        if not checked_in:
            checked_in = True
            await session.generate_reply(instructions=CHECK_IN_INSTRUCTIONS)
            await asyncio.sleep(CHECK_IN_WAIT_S)
        ending = True  # from here the caller speaking no longer cancels the goodbye
        await session.generate_reply(instructions=GOODBYE_INSTRUCTIONS)
        if on_goodbye is not None:
            on_goodbye()
        session.shutdown()

    def _start() -> None:
        nonlocal task
        if is_muted is not None and is_muted():
            return
        if task is None or task.done():
            task = asyncio.create_task(_check_in_then_end())

    @session.on("user_state_changed")
    def _on_user_state(ev: UserStateChangedEvent) -> None:
        nonlocal task
        if ev.new_state == "away":
            _start()
        elif task is not None and not ending:
            task.cancel()  # the caller is back
            task = None

    @session.on("conversation_item_added")
    def _on_item(ev: ConversationItemAddedEvent) -> None:
        nonlocal checked_in
        if isinstance(ev.item, ChatMessage) and ev.item.role == "user":
            checked_in = False  # a real reply from the caller resets the silence check

    def _on_unmute() -> None:
        if session.user_state == "away":
            _start()

    return _on_unmute


def caller_is_muted(room: rtc.Room) -> bool:
    """True if the caller has muted their microphone (the only other participant is the caller)."""
    return any(
        publication.kind == rtc.TrackKind.KIND_AUDIO and publication.muted
        for participant in room.remote_participants.values()
        for publication in participant.track_publications.values()
    )


# What the text-to-speech receives. The first two are LiveKit's defaults (kept, because setting this list
# replaces them). The last writes numbers as words in each sentence's own language. Cartesia and Sarvam
# would otherwise read every digit in Hindi, since their language code is fixed. See speakable.py.
# The transcript and chat history are not affected: they keep the digits.
TTS_TEXT_TRANSFORMS = ["filter_markdown", "filter_emoji", speak_numbers]


def create_session(
    config: Config,
    vad,
    store: OrderStore | None = None,
    events: UiEvents | None = None,
    room: rtc.Room | None = None,
) -> tuple[AgentSession[OrderDesk], CallStats, OrderDesk]:
    """Build the voice session with turn handling, order tools, latency logging and silence handling.

    The OrderDesk is also the session's userdata, so later code can read desk.records
    (every tool call with its result and duration) when it builds the call record.
    With `events` (a browser call), transcript lines and cards are also sent to the caller's screen.
    With `room`, a muted caller is not hung up on for being silent.
    """
    redact_tool_arguments_in_logs()
    llm = build_llm_chain(config)  # the second model is used when the first is rate limited or down
    desk = OrderDesk(store or PostgresOrderStore(config.database_url))
    session = AgentSession(
        stt=build_stt(config),
        llm=llm,
        tts=build_tts(config),
        vad=vad,
        turn_handling=build_turn_handling(config),
        tts_text_transforms=TTS_TEXT_TRANSFORMS,
        user_away_timeout=USER_AWAY_TIMEOUT_S,
        userdata=desk,
    )
    log_fallbacks(llm, session.tts)
    stats = log_reply_latency(session, llm)
    feed_desk(session, desk)
    stop_on_command_words(session)
    if events is None:
        handle_silence(session)
    else:
        desk.on_event = events.send
        publish_conversation(session, events)
        recheck = handle_silence(
            session,
            on_goodbye=lambda: setattr(events, "end_reason", "silence"),
            is_muted=(lambda: caller_is_muted(room)) if room is not None else None,
        )
        if room is not None:
            room.on("track_unmuted", lambda *_args: recheck())
    return session, stats, desk


# The name this worker registers under. The web token route asks LiveKit for the same name (AGENT_NAME in its
# environment, default "aria"), so only a worker with a matching name gets the call. For local testing, put
# AGENT_NAME=aria-dev in agent/.env.local and in web/.env.local, and the cloud agent never sees your test calls.
# The name is read when this file loads, so a wrong value stops the worker at once instead of at the first call.
try:
    AGENT_NAME = agent_name()
except ConfigError as exc:
    sys.exit(f"Config error: {exc}")


# Writing the call record (and asking the model to label it) happens while the call shuts down. LiveKit gives a
# shutting-down call 10 seconds by default; the record needs the database and one model request, so allow more.
server = AgentServer(shutdown_process_timeout=SHUTDOWN_TIMEOUT_S)


def prewarm(proc: JobProcess) -> None:
    proc.userdata["vad"] = silero.VAD.load()
    # Open the settings connection now, before any call, so the first read during a call is one quick query.
    # If the database or the config is not ready, the call opens it later, as it would have anyway.
    try:
        store = PostgresSettingsStore(load_config().database_url)
        store.warm()
        proc.userdata["settings_store"] = store
    except Exception as exc:
        logger.warning("could not prewarm the settings connection: %s", type(exc).__name__)
    try:
        calls = PostgresCallStore(load_config().database_url)
        calls.warm()
        proc.userdata["call_store"] = calls
    except Exception as exc:
        logger.warning("could not prewarm the call record connection: %s", type(exc).__name__)


server.setup_fnc = prewarm


def make_live_settings(
    config: Config, session: AgentSession, aria: Aria, store: SettingsStore | None = None
) -> LiveSettings:
    """Keep this call's voice, speed and prompt in step with the control panel.

    Reads happen in a background task with their own connection, so no reply ever waits on the database.
    A change takes effect from the next reply: the TTS plugins copy their options per reply, and the model
    reads the new instructions on its next request.
    """

    async def on_change(new: Settings, old: Settings, voices: Mapping[str, VoiceChoice]) -> None:
        changed = [name for name in FIELDS if getattr(new, name) != getattr(old, name)]
        logger.info("settings applied (%s)", ", ".join(changed) or "first load")
        apply_speech_settings(session.tts, config.tts_provider, new, voices)
        if new.prompt_part != old.prompt_part:
            await aria.apply_settings(new)

    return LiveSettings(store or PostgresSettingsStore(config.database_url), on_change)


def make_recorder(
    config: Config,
    room_name: str,
    session: AgentSession,
    desk: OrderDesk,
    get_settings: Callable[[], Settings],
    store: CallStore | None = None,
) -> CallRecorder:
    """The call's record-keeper: it listens to the conversation now and writes the record when the call ends.
    The model that labels the call is built only then, so a call that never gets that far costs nothing."""
    async def analyze(prompt: str) -> str:
        return await llm_analyzer(build_llm_chain(config))(prompt)
    recorder = CallRecorder(
        room_name=room_name,
        desk=desk,
        get_settings=get_settings,
        store=store or PostgresCallStore(config.database_url),
        analyzer=analyze,
    )
    recorder.attach(session)
    return recorder
def goodbye_callbacks(events: UiEvents, recorder: CallRecorder) -> tuple[Callable[[str, str], None], Callable[[], None]]:
    """What happens around the goodbye Aria says when the caller only thanks her (see goodbye.py).
    The caller's closing words are kept out of the chat history by LiveKit (the model is not asked about them), so
    the first callback records them and shows them on the screen, and notes that the call is ending with a goodbye.
    Aria's own goodbye arrives as a normal conversation item. The second callback undoes the note when the caller
    speaks over the goodbye: the call goes on."""
    def on_goodbye(caller_text: str, _goodbye: str) -> None:
        events.end_reason = "goodbye"
        recorder.add_line("caller", caller_text)
        events.send(user_message(caller_text))
    def on_interrupted() -> None:
        events.end_reason = None
    return on_goodbye, on_interrupted
@server.rtc_session(agent_name=AGENT_NAME)
async def entrypoint(ctx: JobContext) -> None:
    config = load_config()
    events = UiEvents(ctx.room)
    session, _stats, desk = create_session(config, ctx.proc.userdata["vad"], events=events, room=ctx.room)
    live: LiveSettings | None = None
    recorder = make_recorder(
        config,
        ctx.job.room.name,
        session,
        desk,
        get_settings=lambda: live.current if live is not None else DEFAULTS,
        store=ctx.proc.userdata.get("call_store"),
    )
    @session.on("close")
    def _on_close(ev: CloseEvent) -> None:
        # Save the call record (it runs on its own, nothing below waits for it), tell the screen why the call
        # ended, and only then leave the room. The shutdown hook below waits for the record before the job exits.
        failed = ev.reason == CloseReason.ERROR or ev.error is not None
        recorder.finalize("error" if failed else events.end_reason or "ended")
        sent = end_call(events, ev)
        sent.add_done_callback(lambda _t: ctx.shutdown(reason="call ended"))
    async def _finish_record() -> None:
        if recorder.lines or desk.records:  # a call nobody ever joined leaves no record
            await recorder.finalize(events.end_reason or "ended")
    ctx.add_shutdown_callback(_finish_record)
    on_goodbye, on_goodbye_interrupted = goodbye_callbacks(events, recorder)
    aria = Aria(
        desk,
        settings_ready=lambda: live.wait_for_first_load(),
        on_goodbye=on_goodbye,
        on_goodbye_interrupted=on_goodbye_interrupted,
    )
    live = make_live_settings(config, session, aria, store=ctx.proc.userdata.get("settings_store"))
    live.start()  # the first fetch runs while the room connects
    ctx.add_shutdown_callback(live.aclose)
    await session.start(agent=aria, room=ctx.room)
if __name__ == "__main__":
    try:
        load_config()  # fail early, naming any missing variable
    except ConfigError as exc:
        sys.exit(f"Config error: {exc}")
    cli.run_app(server)
