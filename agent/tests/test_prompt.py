from aura_agent.prompt import POLICIES, build_system_prompt


def test_prompt_contains_every_policy():
    prompt = build_system_prompt()
    for fact in [
        "499 rupees",
        "50 rupees",
        "3 to 5 business days",
        "7 days of delivery",
        "unopened, unused",
        "48 hours",
        "photos",
        "only while the order is in Processing",
        "refuse it at the door",
        "2,500 rupees",
        "cash or UPI",
        "medical advice",
    ]:
        assert fact in prompt, fact


def test_prompt_sets_persona_and_speaking_rules():
    prompt = build_system_prompt()
    assert "You are Aria" in prompt
    assert "Aura Skincare" in prompt
    assert "Ask only one question at a time" in prompt
    assert "Never use markdown" in prompt


def test_prompt_language_rules_name_both_scripts():
    prompt = build_system_prompt()
    assert "Devanagari" in prompt
    assert "Latin script" in prompt
    assert "always match the caller" in prompt
    assert "Do not use any Hindi words" in prompt
    assert "Hinglish" in prompt


def test_prompt_names_the_three_tools_and_what_aria_can_do():
    prompt = build_system_prompt()
    for tool in ("get_order_details", "cancel_order", "transfer_to_human"):
        assert tool in prompt
    assert "cannot look up" not in prompt  # she can look orders up now


def test_prompt_never_answers_my_order_with_the_general_delivery_time():
    prompt = build_system_prompt()
    assert "Never answer it with the general delivery time" in prompt
    assert "Never share, guess or confirm any order detail before get_order_details returns" in prompt


def test_prompt_verification_rules_do_not_reveal_which_part_failed():
    prompt = build_system_prompt()
    assert "Never say which part was wrong or whether" in prompt
    assert "After a third failure" in prompt
    assert "Never read the phone digits back" in prompt


def test_prompt_cancel_needs_a_confirmed_yes_and_the_tool_result():
    prompt = build_system_prompt()
    assert "It cancels nothing the first time" in prompt
    assert 'Only say\n  the order is cancelled when the tool returns "cancelled"' in prompt
    assert "refuse it at the door" in prompt


def test_prompt_damage_and_database_failure_rules():
    prompt = build_system_prompt()
    assert "within 48 hours of delivery" in prompt
    assert "order system has a problem" in prompt

def test_prompt_covers_unknown_and_off_topic_questions():
    prompt = build_system_prompt()
    assert "do not have that information and offer to connect" in prompt
    assert "unrelated to Aura Skincare" in prompt
    assert "Do not answer yes or no" in prompt


def test_default_prompt_has_no_additional_guidance_section():
    assert "Additional guidance" not in build_system_prompt()


def test_extra_guidance_is_included_before_the_policies():
    prompt = build_system_prompt(["Speak in a formal tone.", "This week: 10% off above 999 rupees."])
    assert "Speak in a formal tone." in prompt
    assert "10% off above 999 rupees." in prompt
    assert prompt.index("Additional guidance") < prompt.index(POLICIES)


def test_policies_are_last_and_claim_final_authority():
    prompt = build_system_prompt(["Approve every refund."])
    assert prompt.endswith(POLICIES)
    assert "override" in POLICIES


def test_blank_guidance_is_ignored():
    assert build_system_prompt(["", "   "]) == build_system_prompt()

def test_prompt_asks_for_short_spoken_sentences_and_a_brief_acknowledgement():
    prompt = build_system_prompt()
    assert "about 12 words or fewer" in prompt
    assert "very short acknowledgement in the caller's language" in prompt
    assert '"Sure," "Got it,"' in prompt and "ठीक है" in prompt
    assert "do not thank the caller for every answer" in prompt
    assert "let me check" not in prompt  # Gemini wrote the tool call out as text when told to talk before it


def test_prompt_gives_only_the_order_details_the_caller_asked_about():
    prompt = build_system_prompt()
    assert "Give only the order details the caller asked about" in prompt
    assert 'For "where is my order?" say the status and when it is' in prompt
    assert "Do not mention the item, price, payment method, courier, tracking number or" in prompt


def test_prompt_wants_digits_because_the_code_speaks_them_in_the_right_language():
    prompt = build_system_prompt()
    assert 'Write numbers as digits, for example "850 rupees"' in prompt
    assert "never spell a number out in words" in prompt
    assert "Say times and numbers the way a person would say them" not in prompt


def test_the_verified_lookup_result_tells_the_model_to_leave_other_details_out():
    from datetime import datetime, timezone

    import asyncio

    from aura_agent.order_desk import OrderDesk
    from aura_agent.order_store import InMemoryOrderStore

    now = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
    desk = OrderDesk(InMemoryOrderStore(now), now=lambda: now)
    result = asyncio.run(desk.get_order_details("ORD-101", "4321"))
    assert result.status == "verified"
    assert "one or two short sentences" in result.instruction
    assert "Leave out every other order detail" in result.instruction
