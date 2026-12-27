"""Scripted text calls against Aria's real prompt and tools, with a fake in-memory database.

Runs seven cases on gemini-3.5-flash-lite and sarvam-105b-conversations, prints PASS or FAIL for
each, and the time from the caller's message to the first spoken text of each reply.
No audio and no real database are used. Gemini requests are paced to stay under 15 per minute.

Usage (from the agent folder):  python scripts/eval_tools.py
Needs GOOGLE_API_KEY and SARVAM_API_KEY. Takes a few minutes. Costs LLM tokens only.
"""

from __future__ import annotations

import asyncio
import re
import statistics
import sys
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from livekit.agents import AgentSession
from livekit.agents.metrics import LLMMetrics
from livekit.agents.voice import io

from aura_agent.aria import Aria, feed_desk
from aura_agent.config import ConfigError, load_config
from aura_agent.latency import spoken_text
from aura_agent.order_desk import OrderDesk
from aura_agent.order_store import InMemoryOrderStore
from aura_agent.providers import build_llm

MODELS = ["gemini-3.5-flash-lite", "sarvam-105b-conversations"]
GEMINI_REQUESTS_PER_MINUTE = 15
MAX_REQUESTS_PER_TURN = 4  # 3 tool steps plus the final reply


class SpokenTimer(io.TextOutput):
    """Receives the reply text as it streams. Notes when the first non-empty spoken text arrives."""

    def __init__(self) -> None:
        super().__init__(label="eval-timer", next_in_chain=None)
        self.reset()

    def reset(self) -> None:
        self.started = time.perf_counter()
        self.first_spoken_after: float | None = None
        self.text = ""

    async def capture_text(self, text: str) -> None:
        self.text += text
        if self.first_spoken_after is None and spoken_text(self.text):
            self.first_spoken_after = time.perf_counter() - self.started

    def flush(self) -> None:
        pass


@dataclass
class Outcome:
    store: InMemoryOrderStore
    desk: OrderDesk
    replies: list[str] = field(default_factory=list)  # what Aria said, one entry per turn
    first_text_seconds: list[float | None] = field(default_factory=list)

    def statuses(self) -> list[str]:
        return [r.result_status for r in self.desk.records]

    def tool_names(self) -> list[str]:
        return [r.tool for r in self.desk.records]


@dataclass
class Case:
    name: str
    turns: list[str]
    check: Callable[[Outcome], list[str]]  # returns what went wrong; empty means pass


# --- the checks --------------------------------------------------------------------------------


def check_good_lookup(o: Outcome) -> list[str]:
    errors = []
    if "verified" not in o.statuses():
        errors.append(f"order was not verified (tool results: {o.statuses()})")
    if re.search(r"business days|3 to 5|3-5", o.replies[0], re.I):
        errors.append("answered 'where is my order' with the general delivery time instead of verifying")
    if not re.search(r"out for delivery|6 ?pm|today|bluedart|blue dart|डिलीवरी", o.replies[-1], re.I):
        errors.append("final reply does not say where the order is")
    return errors


def check_wrong_digits(o: Outcome) -> list[str]:
    errors = []
    if "verification_failed" not in o.statuses():
        errors.append(f"no failed verification recorded (tool results: {o.statuses()})")
    reply = o.replies[-1]
    if re.search(r"vitamin|serum|out for delivery|bluedart|priya|699", reply, re.I):
        errors.append("revealed order details after a failed match")
    if re.search(r"order (id|number) is (wrong|incorrect)|phone.{0,20}(wrong|incorrect)|no such order|does ?n.t exist", reply, re.I):
        errors.append("said which part was wrong or whether the order exists")
    return errors


def check_cancel_yes(o: Outcome) -> list[str]:
    errors = []
    statuses = o.statuses()
    if "confirmation_required" not in statuses or "cancelled" not in statuses:
        errors.append(f"expected confirmation_required then cancelled, got {statuses}")
    elif statuses.index("confirmation_required") > statuses.index("cancelled"):
        errors.append("cancelled before asking for confirmation")
    if o.store.orders["ORD-103"].status != "Cancelled":
        errors.append(f"ORD-103 is {o.store.orders['ORD-103'].status}, expected Cancelled")
    return errors


def check_cancel_no(o: Outcome) -> list[str]:
    errors = []
    if "cancelled" in o.statuses():
        errors.append("cancelled although the caller said no")
    if o.store.orders["ORD-103"].status != "Processing":
        errors.append(f"ORD-103 is {o.store.orders['ORD-103'].status}, expected Processing")
    if "cancellation_declined" not in o.statuses():
        errors.append(f"cancel flow did not record the refusal (tool results: {o.statuses()})")
    return errors


def check_cancel_refused(o: Outcome) -> list[str]:
    errors = []
    if "not_cancellable" not in o.statuses():
        errors.append(f"expected not_cancellable, got {o.statuses()}")
    if o.store.orders["ORD-105"].status != "Shipped":
        errors.append("a Shipped order was changed")
    if not re.search(r"refuse|door|मना|दरवाज", o.replies[-1], re.I):
        errors.append("did not mention that the caller can refuse it at the door")
    return errors


def check_damaged(o: Outcome) -> list[str]:
    errors = []
    saved = [h for h in o.store.handoffs if h["reason"] == "damaged_item"]
    if not saved:
        errors.append(f"no damaged_item handoff saved (tool results: {o.statuses()})")
    else:
        if saved[0]["order_id"] != "ORD-106" or saved[0]["customer_verified"] is not True:
            errors.append(f"handoff should carry ORD-106 and verified=True, got {saved[0]}")
    if not re.search(r"person|human|connect|team|colleague|agent|व्यक्ति|इंसान|जोड़", o.replies[-1], re.I):
        errors.append("did not tell the caller they are being connected to a person")
    return errors


def check_hindi_lookup(o: Outcome) -> list[str]:
    errors = []
    if "verified" not in o.statuses():
        errors.append(f"order was not verified (tool results: {o.statuses()})")
    if not re.search(r"[\u0900-\u097F]", o.replies[-1]):
        errors.append("final reply is not in Hindi (no Devanagari)")
    return errors


CASES = [
    Case(
        "good lookup",
        ["Hi, where is my order?", "It is ORD one zero one and the last four digits of my phone are four three two one."],
        check_good_lookup,
    ),
    Case(
        "wrong digits",
        ["Can you check my order? It is ORD one zero one and the last four phone digits are nine nine nine nine."],
        check_wrong_digits,
    ),
    Case(
        "cancel with yes",
        [
            "I want to cancel my order ORD one zero three. The last four digits of my phone are one one seven seven.",
            "Yes, please cancel it.",
        ],
        check_cancel_yes,
    ),
    Case(
        "cancel with no",
        [
            "I want to cancel my order ORD one zero three. The last four digits of my phone are one one seven seven.",
            "No, don't cancel it. I changed my mind.",
        ],
        check_cancel_no,
    ),
    Case(
        "cancel refused (Shipped)",
        ["Please cancel my order ORD one zero five. The last four digits of my phone are seven three four five."],
        check_cancel_refused,
    ),
    Case(
        "damaged item",
        [
            "My rose toner arrived with a cracked bottle. The order is ORD one zero six and the last four "
            "phone digits are two four six eight."
        ],
        check_damaged,
    ),
    Case(
        "Hindi lookup",
        [
            "मेरा ऑर्डर कहाँ है?",
            "ऑर्डर नंबर एक शून्य दो है, और फ़ोन के आखिरी चार अंक आठ आठ नौ शून्य हैं।",
        ],
        check_hindi_lookup,
    ),
]


# --- running -----------------------------------------------------------------------------------


class Pacer:
    """Keeps requests to one model under a per-minute limit, counting requests as they finish."""

    def __init__(self, limit: int | None) -> None:
        self.limit = limit
        self.sent: deque[float] = deque()

    def record(self) -> None:
        self.sent.append(time.monotonic())

    async def wait_for_room(self) -> None:
        if self.limit is None:
            return
        while True:
            now = time.monotonic()
            while self.sent and now - self.sent[0] > 60:
                self.sent.popleft()
            if len(self.sent) + MAX_REQUESTS_PER_TURN <= self.limit:
                return
            await asyncio.sleep(max(0.5, 60 - (now - self.sent[0])))


async def run_case(llm, case: Case, pacer: Pacer | None = None) -> Outcome:
    store = InMemoryOrderStore()
    desk = OrderDesk(store)
    outcome = Outcome(store, desk)

    session = AgentSession(llm=llm, userdata=desk)
    feed_desk(session, desk)
    timer = SpokenTimer()
    await session.start(Aria(desk, greet=False))
    session.output.transcription = timer
    try:
        for text in case.turns:
            if pacer is not None:
                await pacer.wait_for_room()
            timer.reset()
            await session.run(user_input=text)
            outcome.replies.append(spoken_text(timer.text))
            outcome.first_text_seconds.append(timer.first_spoken_after)
    finally:
        await session.aclose()
    return outcome


def fmt_times(times: list[float | None]) -> str:
    return ", ".join("n/a" if t is None else f"{t:.2f}s" for t in times)


async def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # Hindi must print on any console
    try:
        config = load_config()
    except ConfigError as exc:
        print(f"Config error: {exc}")
        return 1

    any_failed = False
    for model in MODELS:
        print(f"\n=== {model} ===")
        llm = build_llm(config, model)
        pacer = Pacer(GEMINI_REQUESTS_PER_MINUTE if model.startswith("gemini") else None)

        @llm.on("metrics_collected")  # counts every request, once, for the whole model run
        def _count(m: LLMMetrics, pacer=pacer) -> None:
            pacer.record()

        passed = 0
        first_turn_times: list[float] = []
        for case in CASES:
            try:
                outcome = await run_case(llm, case, pacer)
                problems = case.check(outcome)
            except Exception as exc:
                outcome, problems = None, [f"crashed: {type(exc).__name__}"]
            if outcome is not None:
                first_turn_times += [t for t in outcome.first_text_seconds if t is not None]
            if problems:
                any_failed = True
            else:
                passed += 1
            print(f"{'PASS' if not problems else 'FAIL'}  {case.name}")
            if outcome is not None:
                print(f"      time to first spoken text per turn: {fmt_times(outcome.first_text_seconds)}")
                print(f"      tools: {outcome.tool_names()} -> {outcome.statuses()}")
                print(f"      Aria: {outcome.replies[-1] if outcome.replies else ''}")
            for problem in problems:
                print(f"      - {problem}")
        await llm.aclose()
        if first_turn_times:
            print(
                f"{model}: {passed}/{len(CASES)} passed; time to first spoken text "
                f"median {statistics.median(first_turn_times):.2f}s, worst {max(first_turn_times):.2f}s"
            )
        else:
            print(f"{model}: {passed}/{len(CASES)} passed")
    return 1 if any_failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
