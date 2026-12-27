"""Reply latency: the per-reply log line and the per-call summary."""

from __future__ import annotations

import re
import statistics
from collections.abc import Mapping
from dataclasses import dataclass, field


_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)


def spoken_text(raw: str) -> str:
    """The part of a streamed reply that would be spoken aloud so far.

    Removes finished <think>...</think> blocks. While a <think> block is still open,
    nothing is spoken yet, so the result is empty.
    """
    without_finished = _THINK_BLOCK.sub("", raw)
    if "<think>" in without_finished:
        return ""
    return without_finished.strip()


def _seconds(metrics: Mapping, key: str) -> str:
    value = metrics.get(key)
    return "n/a" if value is None else f"{value:.2f}s"


def format_latency(user_metrics: Mapping | None, agent_metrics: Mapping) -> str | None:
    """Build one log line for a reply, or None if the reply has no end-to-end time.

    user_metrics:  metrics of the caller message that triggered the reply
    agent_metrics: metrics of Aria's reply

    total is the time from the end of the caller's speech to the first agent audio.
    The three parts can overlap (the LLM may start before the turn is confirmed),
    so they are not guaranteed to add up to the total.
    """
    if agent_metrics.get("e2e_latency") is None:
        return None
    user_metrics = user_metrics or {}
    return (
        f"reply latency: total={_seconds(agent_metrics, 'e2e_latency')}"
        f" | turn_detection={_seconds(user_metrics, 'end_of_turn_delay')}"
        f" | llm_first_token={_seconds(agent_metrics, 'llm_node_ttft')}"
        f" | tts_first_audio={_seconds(agent_metrics, 'tts_node_ttfb')}"
    )


@dataclass
class CallStats:
    """What happened during one call, for the summary logged when it ends."""

    reply_latencies: list[float] = field(default_factory=list)  # seconds, one per reply
    llm_requests: int = 0  # every request sent to the LLM, including discarded early ones
    llm_cancelled: int = 0  # requests that were cancelled before finishing

    def summary(self) -> str:
        replies = len(self.reply_latencies)
        if not replies:
            return f"call summary: no replies | llm_requests={self.llm_requests}"
        extra = max(0, self.llm_requests - replies)
        return (
            f"call summary: replies={replies}"
            f" | median_latency={statistics.median(self.reply_latencies):.2f}s"
            f" | worst_latency={max(self.reply_latencies):.2f}s"
            f" | llm_requests={self.llm_requests} ({extra} extra, {self.llm_cancelled} cancelled)"
        )
