"""Aria as a LiveKit agent: the three order tools and the hook that feeds the desk.

The rules live in order_desk.py. This file only passes the model's tool arguments in and
the caller's turns in. It has no business logic of its own.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

from livekit.agents import Agent, AgentSession, ConversationItemAddedEvent, RunContext, function_tool
from livekit.agents.llm import ChatContext, ChatMessage, StopResponse

from .goodbye import goodbye_language, goodbye_text, should_end_call
from .order_desk import OrderDesk
from .prompt import GREETING, build_system_prompt
from .settings import DEFAULTS, Settings
from .speakable import one_moment

# An order tool that takes longer than this gets a short "One moment" from the code. Normal lookups
# finish well inside it, so most replies never hear it and are not delayed by it.
SLOW_TOOL_S = 1.0


logger = logging.getLogger("aria")


class Aria(Agent):
    def __init__(
        self,
        desk: OrderDesk,
        *,
        greet: bool = True,
        settings: Settings = DEFAULTS,
        settings_ready: Callable[[], Awaitable[None]] | None = None,
        on_goodbye: Callable[[str, str], None] | None = None,
        on_goodbye_interrupted: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(instructions=build_system_prompt(settings))
        self._desk = desk
        self._greet = greet
        self._language_setting = settings.language
        self._tone = settings.tone
        self._settings_ready = settings_ready
        self._on_goodbye = on_goodbye  # (what the caller said, what Aria says back)
        self._on_goodbye_interrupted = on_goodbye_interrupted
        self._goodbye_task: asyncio.Task | None = None

    async def apply_settings(self, settings: Settings) -> None:
        """Use new settings from the next reply on. The model reads the new instructions on its next request."""
        self._language_setting = settings.language
        self._tone = settings.tone
        await self.update_instructions(build_system_prompt(settings))

    async def on_user_turn_completed(self, turn_ctx: ChatContext, new_message: ChatMessage) -> None:
        """If the caller only said thanks or bye, Aria answers with a short goodbye and hangs up once it has played.

        The decision is made by code (goodbye.py), not by the model, so it is instant and never depends on what
        the model feels like. Anything else, including "thanks, but where is my order?", goes to the model as usual.
        StopResponse tells LiveKit not to ask the model for a reply to this turn.
        """
        caller_text = new_message.text_content or ""
        if not should_end_call(caller_text, self._desk, new_message.transcript_confidence):
            return
        language = goodbye_language(self._language_setting, caller_text, self._desk.recent_caller_turns)
        goodbye = goodbye_text(language, self._tone)
        handle = self.session.say(goodbye, allow_interruptions=True)
        if self._on_goodbye is not None:
            self._on_goodbye(caller_text, goodbye)
        self._goodbye_task = asyncio.create_task(self._hang_up_after(handle))
        raise StopResponse()

    async def _hang_up_after(self, handle) -> None:
        """Hang up when the goodbye has finished playing. If the caller spoke over it, stay on the call."""
        try:
            await handle.wait_for_playout()
        except Exception as exc:  # the speech failed or the session is already closing
            logger.warning("goodbye did not finish: %s", type(exc).__name__)
            return
        if handle.interrupted:
            if self._on_goodbye_interrupted is not None:
                self._on_goodbye_interrupted()
            return
        self.session.shutdown()

    async def on_enter(self) -> None:
        if self._greet:
            if self._settings_ready is not None:
                await self._settings_ready()  # waits a moment at most, so the greeting uses the saved voice
            # Fixed greeting: no LLM call, so Aria speaks as soon as the call connects.
            self.session.say(GREETING)

    def _slow_tool_filler(self, ctx: RunContext):
        """Says "One moment" if the tool is still running after SLOW_TOOL_S, once. The code says it, not the
        model, so it is always short and in the language of the reply. add_to_chat_ctx=False keeps it out of
        the conversation history, so the model never sees a message between its tool call and the result."""

        def say(step: int):
            return ctx.session.say(one_moment(self._language_setting, self._desk.recent_caller_turns), add_to_chat_ctx=False)

        return ctx.with_filler(say, delay=SLOW_TOOL_S, max_steps=1)

    @function_tool
    async def get_order_details(self, ctx: RunContext, order_id: str, phone_last4: str) -> str:
        """Look up the caller's order. Use this for ANY question about their order: where it is, when it
        arrives, its status, or before cancelling or reporting damage. Never answer such a question with the
        general delivery time. Needs both the order ID and the last 4 digits of the caller's phone number.

        Args:
            order_id: The order ID exactly as the caller said it, for example "ORD one zero one". If they have
                not said it yet, pass an empty string. A partial ID is fine; the tool asks for the rest.
            phone_last4: The last 4 phone digits exactly as the caller said them, for example "double eight
                nine zero". If they have not said them yet, pass an empty string. Never guess either value.
        """
        async with self._slow_tool_filler(ctx):
            return (await self._desk.get_order_details(order_id, phone_last4)).for_llm()

    @function_tool
    async def cancel_order(self, ctx: RunContext, order_id: str) -> str:
        """Cancel the caller's order. Only works for an order already verified with get_order_details and
        still in Processing. The first call cancels nothing: it returns the order for you to read back and
        ask the caller to confirm. After the caller answers, call this again with the same order ID. The
        tool decides from what the caller actually said whether it was a clear yes. Never say an order is
        cancelled until this tool returns status "cancelled".

        Args:
            order_id: The ID of the verified order to cancel, for example "ORD-103".
        """
        async with self._slow_tool_filler(ctx):
            return (await self._desk.cancel_order(order_id)).for_llm()

    @function_tool
    async def transfer_to_human(self, ctx: RunContext, reason: str, summary: str) -> str:
        """Connect the caller to a person. Use it when an item arrived damaged (within 48 hours of delivery),
        when the caller asks for a human, when their question is not covered by the policies, when
        verification failed 3 times, or when the order system is down.

        Args:
            reason: One of: damaged_item, caller_requested_human, not_covered, verification_failed, system_error.
            summary: One or two plain sentences for the person taking over: what the caller wants and what
                has been done so far. Do not include phone numbers.
        """
        async with self._slow_tool_filler(ctx):
            return (await self._desk.transfer_to_human(reason, summary)).for_llm()



def feed_desk(session: AgentSession, desk: OrderDesk) -> None:
    """Tell the desk what the caller said, for every turn the model answers.

    LiveKit adds the caller's message to the conversation before it runs any tool for that
    turn, so the desk always has the latest turn when cancel_order asks for it.
    """

    @session.on("conversation_item_added")
    def _on_item(ev: ConversationItemAddedEvent) -> None:
        if isinstance(ev.item, ChatMessage) and ev.item.role == "user":
            desk.note_caller_turn(ev.item.text_content or "")

class _RedactToolArguments(logging.Filter):
    """LiveKit logs every tool call's arguments at DEBUG. For the lookup that includes the phone digits."""

    PII_KEY = "lk.pii.arguments"

    def filter(self, record: logging.LogRecord) -> bool:
        if getattr(record, "function", None) == "get_order_details" and hasattr(record, self.PII_KEY):
            setattr(record, self.PII_KEY, "[redacted]")
        return True


def redact_tool_arguments_in_logs() -> None:
    """Keep the caller's phone digits out of LiveKit's own debug log. Safe to call more than once."""
    logger = logging.getLogger("livekit.agents")
    if not any(isinstance(f, _RedactToolArguments) for f in logger.filters):
        logger.addFilter(_RedactToolArguments())
