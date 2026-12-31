"""Events the agent sends to the caller's browser: transcript lines, order and handoff cards, call end.

They travel as small JSON messages on one LiveKit text-stream topic ("aura.events"). The browser
registers a handler for that topic. Nothing here is stored: if the browser is not connected, the
event is lost, which is fine for a screen that only mirrors the call.

Event shapes (all JSON objects with a "type"):
  message     {id, role: "user" | "aria", text, at (ms since epoch), response_ms (Aria replies only)}
  order       {order: {...}}                      after a verified lookup, and again after a cancel
  handoff     {customer_name, order_id, reason, summary, verified, saved}
  call_ended  {reason: "ended" | "silence" | "goodbye" | "error", provider?: "stt" | "llm" | "tts"}

Live text while someone is speaking comes from LiveKit's own "lk.transcription" stream; the browser
shows it as a draft until the "message" event for that turn arrives.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from livekit.agents import AgentSession, ConversationItemAddedEvent, llm, stt, tts
from livekit.agents.llm import ChatMessage
from livekit.agents.voice.events import CloseEvent, CloseReason

from .latency import spoken_text

logger = logging.getLogger("aria.ui")

TOPIC = "aura.events"
FLUSH_TIMEOUT_S = 3.0


class UiEvents:
    """Sends events in order, one at a time, without ever blocking the call."""

    def __init__(self, room: Any) -> None:
        self._room = room
        self._queue: asyncio.Queue[str | None] = asyncio.Queue()
        self._worker = asyncio.create_task(self._run())
        self.end_reason: str | None = None  # set to "silence" when Aria hangs up on a quiet caller
        self.closing: asyncio.Task | None = None

    def send(self, event: dict[str, Any]) -> None:
        self._queue.put_nowait(json.dumps(event, ensure_ascii=False, default=str))

    async def close(self) -> None:
        """Send everything still waiting (up to FLUSH_TIMEOUT_S), then stop."""
        self._queue.put_nowait(None)
        try:
            await asyncio.wait_for(self._worker, FLUSH_TIMEOUT_S)
        except Exception as exc:  # includes a timeout
            logger.warning("some screen events were not sent: %s", type(exc).__name__)
            self._worker.cancel()

    async def _run(self) -> None:
        while (payload := await self._queue.get()) is not None:
            try:
                await self._room.local_participant.send_text(payload, topic=TOPIC)
            except Exception as exc:  # the call goes on even if the screen cannot be updated
                logger.warning("screen event failed: %s", type(exc).__name__)


def publish_conversation(session: AgentSession, events: UiEvents) -> None:
    """Send every committed line of the conversation, with Aria's response time on her replies."""

    @session.on("conversation_item_added")
    def _on_item(ev: ConversationItemAddedEvent) -> None:
        item = ev.item
        if not isinstance(item, ChatMessage) or item.role not in ("user", "assistant"):
            return
        text = item.text_content or ""
        if item.role == "assistant":
            text = spoken_text(text)
        text = text.strip()
        if not text:
            return
        message: dict[str, Any] = {
            "type": "message",
            "id": item.id,
            "role": "aria" if item.role == "assistant" else "user",
            "text": text,
            "at": int(item.created_at * 1000),
            "response_ms": None,
        }
        if item.role == "assistant":
            seconds = (item.metrics or {}).get("e2e_latency")
            if seconds is not None:
                message["response_ms"] = round(seconds * 1000)
        events.send(message)


def user_message(text: str, at_ms: int | None = None) -> dict[str, Any]:
    """A caller line the conversation stream did not carry (their closing "thank you"), in the "message" shape."""
    now = at_ms if at_ms is not None else int(time.time() * 1000)
    return {"type": "message", "id": f"caller-{now}", "role": "user", "text": text.strip(), "at": now, "response_ms": None}

def provider_name(error: object) -> str | None:
    """Which provider an LLMError, STTError or TTSError came from, or None."""
    if isinstance(error, stt.STTError):
        return "stt"
    if isinstance(error, llm.LLMError):
        return "llm"
    if isinstance(error, tts.TTSError):
        return "tts"
    return None


def end_call(events: UiEvents, ev: CloseEvent) -> asyncio.Task:
    """Tell the screen why the call ended, and return a task that finishes once it was sent."""
    if ev.reason == CloseReason.ERROR or ev.error is not None:
        event = {"type": "call_ended", "reason": "error", "provider": provider_name(ev.error)}
    else:
        event = {"type": "call_ended", "reason": events.end_reason or "ended"}
    events.send(event)
    events.closing = asyncio.create_task(events.close())  # kept on the object so it is not garbage collected
    return events.closing
