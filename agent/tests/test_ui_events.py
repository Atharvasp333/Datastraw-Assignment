"""What the agent sends to the caller's screen. No network: a fake room and a fake session."""

import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace

from livekit.agents import llm, stt, tts
from livekit.agents.llm import ChatMessage
from livekit.agents.voice.events import CloseEvent, CloseReason

from aura_agent import main
from aura_agent.order_desk import OrderDesk
from aura_agent.order_store import InMemoryOrderStore
from aura_agent.ui_events import TOPIC, UiEvents, end_call, provider_name, publish_conversation

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)


class FakeRoom:
    def __init__(self, fail=False):
        self.sent = []
        self.fail = fail
        self.local_participant = self

    async def send_text(self, text, topic=""):
        if self.fail:
            raise ConnectionError("room closed")
        self.sent.append((topic, json.loads(text)))


class FakeSession:
    def __init__(self):
        self.handlers = {}

    def on(self, event):
        def register(fn):
            self.handlers.setdefault(event, []).append(fn)
            return fn

        return register

    def emit(self, event, payload):
        for fn in self.handlers.get(event, []):
            fn(payload)


def item_event(role, text, metrics=None):
    message = ChatMessage(role=role, content=[text], metrics=metrics or {})
    return SimpleNamespace(item=message)


def run_with_events(scenario, room=None):
    room = room or FakeRoom()

    async def wrapper():
        events = UiEvents(room)
        await scenario(events)
        await events.close()
        return events

    events = asyncio.run(wrapper())
    return room, events


def test_events_arrive_in_order_on_the_aura_topic():
    async def scenario(events):
        for n in range(5):
            events.send({"type": "message", "n": n})

    room, _ = run_with_events(scenario)
    assert [topic for topic, _ in room.sent] == [TOPIC] * 5
    assert [event["n"] for _, event in room.sent] == [0, 1, 2, 3, 4]


def test_a_failing_room_never_raises_into_the_call():
    async def scenario(events):
        events.send({"type": "message"})

    room, _ = run_with_events(scenario, FakeRoom(fail=True))
    assert room.sent == []


def test_hindi_text_is_sent_as_real_characters():
    async def scenario(events):
        events.send({"type": "message", "text": "आपका order"})

    room, _ = run_with_events(scenario)
    assert room.sent[0][1]["text"] == "आपका order"


def test_caller_and_aria_lines_are_published_and_aria_gets_her_response_time():
    session = FakeSession()

    async def scenario(events):
        publish_conversation(session, events)
        session.emit("conversation_item_added", item_event("user", "Where is my order?"))
        session.emit("conversation_item_added", item_event("assistant", "Let me check.", {"e2e_latency": 1.234}))
        session.emit("conversation_item_added", item_event("assistant", "Hello!"))  # the fixed greeting has no latency

    room, _ = run_with_events(scenario)
    messages = [event for _, event in room.sent]
    assert [(m["role"], m["text"], m["response_ms"]) for m in messages] == [
        ("user", "Where is my order?", None),
        ("aria", "Let me check.", 1234),
        ("aria", "Hello!", None),
    ]
    assert all(isinstance(m["at"], int) and m["id"] for m in messages)


def test_empty_lines_and_non_messages_are_skipped():
    session = FakeSession()

    async def scenario(events):
        publish_conversation(session, events)
        session.emit("conversation_item_added", item_event("assistant", "  "))
        session.emit("conversation_item_added", item_event("system", "hidden prompt"))
        session.emit("conversation_item_added", SimpleNamespace(item=llm.FunctionCall(call_id="1", name="x", arguments="{}")))

    room, _ = run_with_events(scenario)
    assert room.sent == []


def test_thinking_blocks_are_not_shown_in_aria_lines():
    session = FakeSession()

    async def scenario(events):
        publish_conversation(session, events)
        session.emit("conversation_item_added", item_event("assistant", "<think>plan</think>Your order is on its way."))

    room, _ = run_with_events(scenario)
    assert room.sent[0][1]["text"] == "Your order is on its way."


# --- how the call ends -------------------------------------------------------------------


def close_event(reason, error=None):
    return CloseEvent(reason=reason, error=error)


def end_with(ev, before=None):
    async def scenario(events):
        if before:
            before(events)
        await end_call(events, ev)

    room, _ = run_with_events(scenario)
    return [event for _, event in room.sent][-1]


def test_a_normal_end_says_ended():
    assert end_with(close_event(CloseReason.PARTICIPANT_DISCONNECTED)) == {"type": "call_ended", "reason": "ended"}


def test_ending_after_silence_says_silence():
    def mark(events):
        events.end_reason = "silence"

    assert end_with(close_event(CloseReason.USER_INITIATED), mark)["reason"] == "silence"


def test_a_provider_failure_names_the_provider():
    error = tts.TTSError(timestamp=0, label="bulbul", error=Exception("boom"), recoverable=False)
    assert end_with(close_event(CloseReason.ERROR, error)) == {"type": "call_ended", "reason": "error", "provider": "tts"}


def test_provider_names():
    assert provider_name(stt.STTError(timestamp=0, label="x", error=Exception(), recoverable=False)) == "stt"
    assert provider_name(llm.LLMError(timestamp=0, label="x", error=Exception(), recoverable=False)) == "llm"
    assert provider_name(None) is None


def test_silence_handler_marks_the_reason_before_shutting_down(monkeypatch):
    monkeypatch.setattr(main, "CHECK_IN_WAIT_S", 0.01)
    order = []

    class Session:
        def __init__(self):
            self.handlers = {}

        def on(self, event):
            def register(fn):
                self.handlers.setdefault(event, []).append(fn)
                return fn

            return register

        async def generate_reply(self, instructions):
            order.append("reply")

        def shutdown(self):
            order.append("shutdown")

    async def scenario():
        session = Session()
        main.handle_silence(session, on_goodbye=lambda: order.append("goodbye"))
        session.handlers["user_state_changed"][0](SimpleNamespace(new_state="away"))
        await asyncio.sleep(0.1)

    asyncio.run(scenario())
    assert order == ["reply", "reply", "goodbye", "shutdown"]


# --- cards pushed by the desk --------------------------------------------------------------


def desk_with_events():
    store = InMemoryOrderStore(NOW)
    desk = OrderDesk(store, now=lambda: NOW)
    seen = []
    desk.on_event = seen.append
    return desk, seen


def test_a_verified_lookup_pushes_an_order_card_without_phone_digits():
    desk, seen = desk_with_events()
    asyncio.run(desk.get_order_details("ORD-101", "4321"))
    assert [e["type"] for e in seen] == ["order"]
    card = seen[0]["order"]
    assert card["order_id"] == "ORD-101" and card["customer_name"] == "Priya Sharma"
    assert card["status"] == "Out for Delivery" and card["note"] == "Expected by 6 PM today"
    assert "4321" not in json.dumps(seen)


def test_a_failed_or_partial_lookup_pushes_nothing():
    desk, seen = desk_with_events()
    asyncio.run(desk.get_order_details("ORD-101", "0000"))
    asyncio.run(desk.get_order_details("ORD-10", ""))
    assert seen == []


def test_cancelling_pushes_the_updated_card():
    desk, seen = desk_with_events()
    asyncio.run(desk.get_order_details("ORD-103", "1177"))
    desk.note_caller_turn("cancel my order")
    asyncio.run(desk.cancel_order("ORD-103"))  # asks for confirmation, changes nothing
    assert [e["order"]["status"] for e in seen] == ["Processing"]
    desk.note_caller_turn("yes, cancel it")
    asyncio.run(desk.cancel_order("ORD-103"))
    assert [e["order"]["status"] for e in seen] == ["Processing", "Cancelled"]


def test_a_handoff_pushes_a_handoff_card():
    desk, seen = desk_with_events()
    asyncio.run(desk.get_order_details("ORD-106", "2468"))
    asyncio.run(desk.transfer_to_human("damaged_item", "Rose toner bottle arrived cracked. Call 9876543210."))
    handoff = seen[-1]
    assert handoff["type"] == "handoff"
    assert handoff["customer_name"] == "Imran Khan" and handoff["order_id"] == "ORD-106"
    assert handoff["reason"] == "damaged_item" and handoff["verified"] is True and handoff["saved"] is True
    assert "9876543210" not in handoff["summary"]


def test_an_unverified_handoff_has_no_customer():
    desk, seen = desk_with_events()
    asyncio.run(desk.transfer_to_human("caller_requested_human", "Caller wants a person."))
    assert seen[-1]["customer_name"] is None and seen[-1]["order_id"] is None and seen[-1]["verified"] is False


def test_a_handoff_that_could_not_be_saved_says_so():
    store = InMemoryOrderStore(NOW)
    desk = OrderDesk(store, now=lambda: NOW)
    seen = []
    desk.on_event = seen.append
    store.fail = True
    asyncio.run(desk.transfer_to_human("system_error", "Order system is down."))
    assert seen[-1]["type"] == "handoff" and seen[-1]["saved"] is False


def test_a_broken_screen_does_not_break_the_tool():
    desk, _ = desk_with_events()

    def explode(_event):
        raise RuntimeError("screen gone")

    desk.on_event = explode
    assert asyncio.run(desk.get_order_details("ORD-101", "4321")).status == "verified"
