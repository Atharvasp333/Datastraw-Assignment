"""Aria voice agent entry point.

Talk to her from the terminal:   python -m aura_agent.main console
Run as a LiveKit worker:         python -m aura_agent.main dev
"""

from __future__ import annotations

import asyncio
import logging
import sys

from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    ConversationItemAddedEvent,
    JobContext,
    JobProcess,
    TurnHandlingOptions,
    UserStateChangedEvent,
    cli,
)
from livekit.agents.llm import ChatMessage
from livekit.plugins import silero

from .config import ConfigError, load_config
from .latency import format_latency
from .prompt import (
    CHECK_IN_INSTRUCTIONS,
    GOODBYE_INSTRUCTIONS,
    GREETING,
    build_system_prompt,
)
from .providers import build_llm, build_stt, build_tts

logger = logging.getLogger("aria")

# Silence handling: after this many quiet seconds Aria checks in once, then waits
# CHECK_IN_WAIT_S more seconds. If the caller is still silent she says goodbye and hangs up.
USER_AWAY_TIMEOUT_S = 15.0
CHECK_IN_WAIT_S = 10.0

# Turn taking. Deepgram Flux decides when the caller has finished (turn_detection="stt").
TURN_HANDLING = TurnHandlingOptions(
    turn_detection="stt",
    # In STT mode this delay is added on top of Flux's own end-of-turn signal, so keep it small.
    endpointing={"min_delay": 0.2, "max_delay": 3.0},
    interruption={
        "mode": "vad",  # local voice activity detection, no extra service needed
        "min_duration": 0.6,  # coughs and clicks shorter than this do not interrupt
        "min_words": 2,  # "hmm", "ok", "uh-huh" (one word) do not interrupt
        "resume_false_interruption": True,  # if it was only noise, Aria carries on
        "false_interruption_timeout": 1.5,
    },
)


class Aria(Agent):
    def __init__(self) -> None:
        super().__init__(instructions=build_system_prompt())

    async def on_enter(self) -> None:
        # Fixed greeting: no LLM call, so Aria speaks as soon as the call connects.
        self.session.say(GREETING)


def log_reply_latency(session: AgentSession) -> None:
    """Log the time from end of caller speech to first Aria audio, split by stage."""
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
            line = format_latency(last_user_metrics, item.metrics or {})
            if line:
                logger.info(line)


def handle_silence(session: AgentSession) -> None:
    """Check in once when the caller goes quiet, then say goodbye and end the call."""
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
        session.shutdown()

    @session.on("user_state_changed")
    def _on_user_state(ev: UserStateChangedEvent) -> None:
        nonlocal task
        if ev.new_state == "away":
            if task is None or task.done():
                task = asyncio.create_task(_check_in_then_end())
        elif task is not None and not ending:
            task.cancel()  # the caller is back
            task = None

    @session.on("conversation_item_added")
    def _on_item(ev: ConversationItemAddedEvent) -> None:
        nonlocal checked_in
        if isinstance(ev.item, ChatMessage) and ev.item.role == "user":
            checked_in = False  # a real reply from the caller resets the silence check


server = AgentServer()


def prewarm(proc: JobProcess) -> None:
    proc.userdata["vad"] = silero.VAD.load()


server.setup_fnc = prewarm


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    config = load_config()
    session = AgentSession(
        stt=build_stt(config),
        llm=build_llm(config),
        tts=build_tts(config),
        vad=ctx.proc.userdata["vad"],
        turn_handling=TURN_HANDLING,
        user_away_timeout=USER_AWAY_TIMEOUT_S,
    )
    log_reply_latency(session)
    handle_silence(session)
    session.on("close", lambda _ev: ctx.shutdown(reason="call ended"))

    await session.start(agent=Aria(), room=ctx.room)


if __name__ == "__main__":
    try:
        load_config()  # fail early, naming any missing variable
    except ConfigError as exc:
        sys.exit(f"Config error: {exc}")
    cli.run_app(server)
