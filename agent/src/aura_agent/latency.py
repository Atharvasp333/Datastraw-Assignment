"""Format the per-reply latency breakdown that LiveKit records on each chat message."""

from __future__ import annotations

from collections.abc import Mapping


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
