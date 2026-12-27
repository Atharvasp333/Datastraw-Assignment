"""Time to first spoken word for each LLM, using Aria's real system prompt.

For every model it sends 5 requests, one every 5 seconds at most (12 per minute, under the
Gemini free-tier limit of 15). The time stops at the first non-empty spoken text. Empty
chunks, whitespace and reasoning (<think>...</think> blocks) do not count. Each reply is
printed in full so you can judge the wording, including the Hindi and Hinglish ones.
Prints the median and worst time per model at the end. It does not change any setting.

Usage (from the agent folder):  python scripts/bench_llm.py
Needs GOOGLE_API_KEY and SARVAM_API_KEY. Makes 20 requests, so it takes about two minutes.
"""

from __future__ import annotations

import asyncio
import re
import statistics
import sys
import time

from livekit.agents import APIConnectOptions
from livekit.agents import llm as lk_llm
from livekit.plugins import sarvam

from aura_agent.config import ConfigError, load_config
from aura_agent.prompt import build_system_prompt
from aura_agent.providers import build_llm

REQUESTS_PER_MODEL = 5
MIN_SECONDS_BETWEEN_REQUESTS = 5.0  # 12 requests per minute at most

# Different questions so the provider cannot simply reuse one cached answer.
# Two English, two Hinglish and one Hindi in Devanagari.
QUESTIONS = [
    "Can I return my sunscreen if I opened it yesterday?",
    "mera order kab tak aayega?",
    "क्या मैं खोला हुआ sunscreen वापस कर सकती हूँ?",
    "How much is shipping for a 300 rupee order?",
    "COD kitne rupees tak available hai?",
]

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


async def run_request(llm: lk_llm.LLM, question: str) -> tuple[float, str]:
    """Return (seconds until the first spoken text, the full spoken reply)."""
    chat_ctx = lk_llm.ChatContext.empty()
    chat_ctx.add_message(role="system", content=build_system_prompt())
    chat_ctx.add_message(role="user", content=question)

    raw = ""
    first_spoken: float | None = None
    start = time.perf_counter()
    # max_retry=0: a hidden retry would add requests and break the rate limit.
    async with llm.chat(chat_ctx=chat_ctx, conn_options=APIConnectOptions(max_retry=0)) as stream:
        async for chunk in stream:
            if not (chunk.delta and chunk.delta.content):
                continue
            raw += chunk.delta.content
            if first_spoken is None and spoken_text(raw):
                first_spoken = time.perf_counter() - start
    if first_spoken is None:
        raise RuntimeError("no spoken text came back")
    return first_spoken, spoken_text(raw)


async def main() -> int:
    # Hindi text must print even when the console or a redirect uses a legacy encoding.
    sys.stdout.reconfigure(encoding="utf-8")

    try:
        config = load_config()
    except ConfigError as exc:
        print(f"Config error: {exc}")
        return 1

    models = [
        ("gemini-3.5-flash-lite", build_llm(config, "gemini-3.5-flash-lite")),
        ("gemini-3.1-flash-lite", build_llm(config, "gemini-3.1-flash-lite")),
        ("sarvam-105b", sarvam.LLM(model="sarvam-105b", api_key=config.sarvam_api_key, temperature=0.3)),
        (
            "sarvam-105b-conversations",
            sarvam.LLM(model="sarvam-105b-conversations", api_key=config.sarvam_api_key, temperature=0.3),
        ),
    ]

    results: dict[str, list[float]] = {name: [] for name, _ in models}
    failures: dict[str, int] = {name: 0 for name, _ in models}
    last_request = 0.0

    for name, llm in models:
        print(f"\n{name}")
        for i in range(REQUESTS_PER_MODEL):
            question = QUESTIONS[i % len(QUESTIONS)]
            wait = last_request + MIN_SECONDS_BETWEEN_REQUESTS - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            last_request = time.monotonic()
            print(f"  Q{i + 1}: {question}")
            try:
                seconds, reply = await run_request(llm, question)
                results[name].append(seconds)
                print(f"      {seconds:.2f}s  {reply}")
            except Exception as exc:  # report the type only; messages can be long
                failures[name] += 1
                print(f"      FAILED ({type(exc).__name__})")
        await llm.aclose()

    print("\nTime to first spoken text")
    print(f"{'model':<28}{'median':>9}{'worst':>9}{'ok':>5}")
    for name, times in results.items():
        if times:
            print(f"{name:<28}{statistics.median(times):>8.2f}s{max(times):>8.2f}s{len(times):>5}")
        else:
            print(f"{name:<28}{'n/a':>9}{'n/a':>9}{0:>5}")
    return 1 if any(failures.values()) else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
