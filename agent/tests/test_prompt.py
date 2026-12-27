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
