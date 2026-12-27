"""The eval script's harness, run offline with a scripted model: checks the wiring without any API call."""

import asyncio
import importlib.util
import sys
from pathlib import Path

from test_aria_session import LOOKUP, ScriptedLLM

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "eval_tools.py"
spec = importlib.util.spec_from_file_location("eval_tools", SCRIPT)
eval_tools = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = eval_tools  # dataclasses look the module up by name
spec.loader.exec_module(eval_tools)


def case(name):
    return next(c for c in eval_tools.CASES if c.name == name)


def test_cases_cover_the_requested_scenarios():
    assert [c.name for c in eval_tools.CASES] == [
        "good lookup", "wrong digits", "cancel with yes", "cancel with no",
        "cancel refused (Shipped)", "damaged item", "Hindi lookup",
    ]  # fmt: skip
    assert eval_tools.MODELS == ["gemini-3.5-flash-lite", "sarvam-105b-conversations"]


def test_harness_collects_replies_timing_and_tool_results_and_a_good_run_passes():
    llm = ScriptedLLM(
        [
            ("say", "Sure. What is your order ID and the last four digits of your phone?"),
            ("tool", "get_order_details", {"order_id": "ORD one zero one", "phone_last4": "four three two one"}),
            ("say", "Your order is out for delivery and should arrive by 6 PM today."),
        ]
    )
    outcome = asyncio.run(eval_tools.run_case(llm, case("good lookup")))
    assert outcome.statuses() == ["verified"]
    assert "6 PM today" in outcome.replies[-1]
    assert len(outcome.first_text_seconds) == 2 and all(t is not None for t in outcome.first_text_seconds)
    assert case("good lookup").check(outcome) == []


def test_a_model_that_ignores_the_tools_fails_the_check():
    llm = ScriptedLLM(
        [
            ("say", "Delivery takes 3 to 5 business days."),
            ("say", "It will arrive in 3 to 5 business days."),
        ]
    )
    outcome = asyncio.run(eval_tools.run_case(llm, case("good lookup")))
    problems = case("good lookup").check(outcome)
    assert any("general delivery time" in p for p in problems)
    assert any("not verified" in p for p in problems)


def test_a_wrong_digits_run_that_leaks_details_fails_the_check():
    llm = ScriptedLLM(
        [
            ("tool", "get_order_details", {"order_id": "ORD one zero one", "phone_last4": "nine nine nine nine"}),
            ("say", "Your Vitamin C Serum is out for delivery."),
        ]
    )
    outcome = asyncio.run(eval_tools.run_case(llm, case("wrong digits")))
    assert outcome.statuses() == ["verification_failed"]
    assert any("revealed order details" in p for p in case("wrong digits").check(outcome))


def test_the_pacer_holds_a_turn_back_when_it_could_pass_the_limit():
    async def scenario():
        busy = eval_tools.Pacer(15)
        for _ in range(12):  # 12 + up to 4 more in the next turn would be 16
            busy.record()
        try:
            await asyncio.wait_for(busy.wait_for_room(), 0.2)
            return "went ahead"
        except asyncio.TimeoutError:
            return "waited"

    assert asyncio.run(scenario()) == "waited"


def test_the_pacer_lets_a_turn_through_when_there_is_room_and_ignores_other_providers():
    async def scenario():
        quiet = eval_tools.Pacer(15)
        for _ in range(5):
            quiet.record()
        await asyncio.wait_for(quiet.wait_for_room(), 0.2)
        await asyncio.wait_for(eval_tools.Pacer(None).wait_for_room(), 0.2)

    asyncio.run(scenario())