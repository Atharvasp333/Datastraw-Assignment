"""Aria as a LiveKit agent: the three order tools and the hook that feeds the desk.

The rules live in order_desk.py. This file only passes the model's tool arguments in and
the caller's turns in. It has no business logic of its own.
"""

from __future__ import annotations

import logging

from livekit.agents import Agent, AgentSession, ConversationItemAddedEvent, function_tool
from livekit.agents.llm import ChatMessage

from .order_desk import OrderDesk
from .prompt import GREETING, build_system_prompt


class Aria(Agent):
    def __init__(self, desk: OrderDesk, *, greet: bool = True) -> None:
        super().__init__(instructions=build_system_prompt())
        self._desk = desk
        self._greet = greet

    async def on_enter(self) -> None:
        if self._greet:
            # Fixed greeting: no LLM call, so Aria speaks as soon as the call connects.
            self.session.say(GREETING)

    @function_tool
    async def get_order_details(self, order_id: str, phone_last4: str) -> str:
        """Look up the caller's order. Use this for ANY question about their order: where it is, when it
        arrives, its status, or before cancelling or reporting damage. Never answer such a question with the
        general delivery time. Needs both the order ID and the last 4 digits of the caller's phone number.

        Args:
            order_id: The order ID exactly as the caller said it, for example "ORD one zero one". If they have
                not said it yet, pass an empty string. A partial ID is fine; the tool asks for the rest.
            phone_last4: The last 4 phone digits exactly as the caller said them, for example "double eight
                nine zero". If they have not said them yet, pass an empty string. Never guess either value.
        """
        return (await self._desk.get_order_details(order_id, phone_last4)).for_llm()

    @function_tool
    async def cancel_order(self, order_id: str) -> str:
        """Cancel the caller's order. Only works for an order already verified with get_order_details and
        still in Processing. The first call cancels nothing: it returns the order for you to read back and
        ask the caller to confirm. After the caller answers, call this again with the same order ID. The
        tool decides from what the caller actually said whether it was a clear yes. Never say an order is
        cancelled until this tool returns status "cancelled".

        Args:
            order_id: The ID of the verified order to cancel, for example "ORD-103".
        """
        return (await self._desk.cancel_order(order_id)).for_llm()

    @function_tool
    async def transfer_to_human(self, reason: str, summary: str) -> str:
        """Connect the caller to a person. Use it when an item arrived damaged (within 48 hours of delivery),
        when the caller asks for a human, when their question is not covered by the policies, when
        verification failed 3 times, or when the order system is down.

        Args:
            reason: One of: damaged_item, caller_requested_human, not_covered, verification_failed, system_error.
            summary: One or two plain sentences for the person taking over: what the caller wants and what
                has been done so far. Do not include phone numbers.
        """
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
