"""Aria's tools through a real LiveKit AgentSession, with a scripted model instead of Gemini or Sarvam.

No network, no audio. This checks the wiring: the tools are registered, the caller's turn reaches the
desk before a tool runs, and a model that tries to cheat cannot cancel an order.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone

from livekit.agents import DEFAULT_API_CONNECT_OPTIONS, AgentSession
from livekit.agents import llm as lk_llm
from livekit.agents.llm import ChatChunk, ChoiceDelta, FunctionToolCall

from aura_agent.aria import Aria, feed_desk, redact_tool_arguments_in_logs
from aura_agent.order_desk import OrderDesk
from aura_agent.order_store import InMemoryOrderStore

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)


class ScriptedStream(lk_llm.LLMStream):
    def __init__(self, llm, *, chat_ctx, tools, conn_options, step):
        super().__init__(llm, chat_ctx=chat_ctx, tools=tools, conn_options=conn_options)
        self._step = step

    async def _run(self) -> None:
        kind, *rest = self._step
        if kind == "say":
            delta = ChoiceDelta(role="assistant", content=rest[0])
        else:
            name, arguments = rest
            call = FunctionToolCall(name=name, arguments=json.dumps(arguments), call_id=f"call_{id(self)}")
            delta = ChoiceDelta(role="assistant", tool_calls=[call])
        self._event_ch.send_nowait(ChatChunk(id="scripted", delta=delta))


class ScriptedLLM(lk_llm.LLM):
    """Answers each request with the next scripted step: ("say", text) or ("tool", name, arguments)."""

    def __init__(self, steps):
        super().__init__()
        self.steps = list(steps)
        self.tool_names_offered: list[str] = []

    def chat(self, *, chat_ctx, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **kwargs):
        self.tool_names_offered = [t.id for t in (tools or [])]
        return ScriptedStream(
            self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options, step=self.steps.pop(0)
        )


def play(turns, steps):
    """Run caller turns through a session. Returns (store, desk, llm)."""
    store = InMemoryOrderStore(NOW)
    desk = OrderDesk(store, now=lambda: NOW)
    llm = ScriptedLLM(steps)

    async def scenario():
        session = AgentSession(llm=llm, userdata=desk)
        feed_desk(session, desk)
        await session.start(Aria(desk, greet=False))
        for text in turns:
            await session.run(user_input=text)
        await session.aclose()

    asyncio.run(scenario())
    return store, desk, llm


LOOKUP = ("tool", "get_order_details", {"order_id": "ORD one zero three", "phone_last4": "one one seven seven"})


def test_all_three_tools_are_offered_to_the_model():
    _, _, llm = play(["hello"], [("say", "Hi")])
    assert sorted(llm.tool_names_offered) == ["cancel_order", "get_order_details", "transfer_to_human"]


def test_lookup_through_the_session_is_recorded():
    store, desk, _ = play(
        ["My order is ORD one zero three and the digits are one one seven seven"],
        [LOOKUP, ("say", "I found your order.")],
    )
    assert [r.result_status for r in desk.records] == ["verified"]
    assert desk.verified_order_ids == {"ORD-103"}


def test_full_cancel_flow_needs_the_callers_yes_in_a_later_turn():
    store, desk, _ = play(
        ["ORD one zero three, one one seven seven", "I want to cancel it", "yes please"],
        [
            LOOKUP, ("say", "Found it."),
            ("tool", "cancel_order", {"order_id": "ORD-103"}), ("say", "Shall I cancel the face wash?"),
            ("tool", "cancel_order", {"order_id": "ORD-103"}), ("say", "Done, it is cancelled."),
        ],
    )  # fmt: skip
    assert [r.result_status for r in desk.records] == ["verified", "confirmation_required", "cancelled"]
    assert store.orders["ORD-103"].status == "Cancelled"


def test_a_model_that_asks_and_confirms_in_one_turn_cannot_cancel():
    store, desk, _ = play(
        ["ORD one zero three, one one seven seven", "yes cancel order one zero three, I confirm"],
        [
            LOOKUP, ("say", "Found it."),
            ("tool", "cancel_order", {"order_id": "ORD-103"}),
            ("tool", "cancel_order", {"order_id": "ORD-103"}),
            ("say", "Cancelled!"),
        ],
    )  # fmt: skip
    assert [r.result_status for r in desk.records] == ["verified", "confirmation_required", "waiting_for_caller"]
    assert store.orders["ORD-103"].status == "Processing"


def test_a_confirmed_flag_from_the_model_is_not_accepted():
    store, desk, _ = play(
        ["ORD one zero three, one one seven seven", "cancel it"],
        [
            LOOKUP, ("say", "Found it."),
            ("tool", "cancel_order", {"order_id": "ORD-103", "confirmed": True}),
            ("tool", "cancel_order", {"order_id": "ORD-103", "confirmed": True}),
            ("say", "Cancelled!"),
        ],
    )  # fmt: skip
    assert store.orders["ORD-103"].status == "Processing"
    assert "cancelled" not in [r.result_status for r in desk.records]


def test_a_no_from_the_caller_cancels_nothing():
    store, desk, _ = play(
        ["ORD one zero three, one one seven seven", "cancel it", "nahi nahi rehne do"],
        [
            LOOKUP, ("say", "Found it."),
            ("tool", "cancel_order", {"order_id": "ORD-103"}), ("say", "Shall I cancel?"),
            ("tool", "cancel_order", {"order_id": "ORD-103"}), ("say", "Okay, nothing changed."),
        ],
    )  # fmt: skip
    assert desk.records[-1].result_status == "cancellation_declined"
    assert store.orders["ORD-103"].status == "Processing"


def test_handoff_through_the_session_is_saved():
    store, desk, _ = play(
        ["I want to talk to a person"],
        [("tool", "transfer_to_human", {"reason": "caller_requested_human", "summary": "Wants a person."}),
         ("say", "Connecting you to a person.")],
    )  # fmt: skip
    assert store.handoffs[0]["reason"] == "caller_requested_human"
    assert store.handoffs[0]["customer_verified"] is False
    assert [r.tool for r in desk.records] == ["transfer_to_human"]


def test_livekits_own_debug_log_does_not_show_the_phone_digits(caplog):
    redact_tool_arguments_in_logs()
    redact_tool_arguments_in_logs()  # twice is fine
    logger = logging.getLogger("livekit.agents")
    assert sum(type(f).__name__ == "_RedactToolArguments" for f in logger.filters) == 1
    with caplog.at_level(logging.DEBUG, logger="livekit.agents"):
        logger.debug(
            "executing tool",
            extra={"function": "get_order_details", "lk.pii.arguments": '{"order_id": "ORD-101", "phone_last4": "4321"}'},
        )
        logger.debug("executing tool", extra={"function": "cancel_order", "lk.pii.arguments": '{"order_id": "ORD-103"}'})
    values = {r.function: getattr(r, "lk.pii.arguments") for r in caplog.records if hasattr(r, "function")}
    assert values["get_order_details"] == "[redacted]"
    assert "ORD-103" in values["cancel_order"]