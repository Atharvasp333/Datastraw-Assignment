"""Every order-tool rule, tested with no network and no LiveKit: an in-memory store and a fixed clock."""

import asyncio
import inspect
import json
import logging
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from aura_agent.order_desk import MAX_FAILED_ATTEMPTS, OrderDesk
from aura_agent.order_store import SQL_CANCEL_IF_PROCESSING, InMemoryOrderStore

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)

# From the seed data: id, phone digits, status
#   ORD-101 4321 Out for Delivery   ORD-102 8890 Delivered 14 days ago   ORD-103 1177 Processing
#   ORD-104 5602 Delivered 3 days ago   ORD-105 7345 Shipped   ORD-106 2468 Delivered 1 day ago


def make():
    store = InMemoryOrderStore(NOW)
    return store, OrderDesk(store, now=lambda: NOW)


def run(coro):
    return asyncio.run(coro)


def lookup(desk, order_id, phone):
    return run(desk.get_order_details(order_id, phone))


def verify_103(desk):
    assert lookup(desk, "ORD-103", "1177").status == "verified"


def say(desk, text):
    desk.note_caller_turn(text)


# --- 1. get_order_details -----------------------------------------------------------------


def test_good_lookup_returns_the_order_and_the_courier_note_as_written():
    _, desk = make()
    result = lookup(desk, "ORD-101", "4321")
    assert result.status == "verified"
    order = result.data["order"]
    assert order["status"] == "Out for Delivery"
    assert order["courier_note"] == "Expected by 6 PM today"
    assert order["carrier"] == "BlueDart"
    assert order["cancellable"] is False


def test_spoken_forms_are_understood():
    _, desk = make()
    assert lookup(desk, "ORD one zero one", "four three two one").status == "verified"
    _, desk = make()
    assert lookup(desk, "one oh two", "double eight nine zero").status == "verified"
    _, desk = make()
    assert lookup(desk, "ऑर्डर एक शून्य तीन", "एक एक सात सात").status == "verified"


def test_phone_digits_are_never_in_the_result():
    _, desk = make()
    assert "4321" not in lookup(desk, "ORD-101", "4321").for_llm()


def test_wrong_digits_and_unknown_order_give_the_same_generic_failure():
    _, desk_a = make()
    wrong_digits = lookup(desk_a, "ORD-101", "0000")
    _, desk_b = make()
    unknown_order = lookup(desk_b, "ORD-999", "4321")
    assert wrong_digits.status == unknown_order.status == "verification_failed"
    assert wrong_digits.for_llm() == unknown_order.for_llm()
    text = wrong_digits.for_llm().lower()
    assert "without saying which part was wrong" in text
    assert "ORD-101" not in wrong_digits.for_llm()


def test_the_right_digits_for_a_different_order_fail():
    _, desk = make()
    assert lookup(desk, "ORD-101", "8890").status == "verification_failed"  # 8890 belongs to ORD-102


def test_three_failures_lock_verification_and_offer_a_human():
    _, desk = make()
    assert lookup(desk, "ORD-101", "0001").status == "verification_failed"
    assert lookup(desk, "ORD-101", "0002").status == "verification_failed"
    third = lookup(desk, "ORD-101", "0003")
    assert third.status == "verification_locked"
    assert desk.failed_attempts == MAX_FAILED_ATTEMPTS
    assert "offer to connect them to a person" in third.instruction
    # Even the correct details no longer work.
    assert lookup(desk, "ORD-101", "4321").status == "verification_locked"
    assert desk.verified_order_ids == set()


def test_a_locked_call_cannot_cancel_either():
    _, desk = make()
    for digits in ("0001", "0002", "0003"):
        lookup(desk, "ORD-103", digits)
    assert run(desk.cancel_order("ORD-103")).status == "verification_locked"


def test_both_values_are_required():
    for order_id, phone in [("", ""), ("ORD-101", ""), ("", "4321")]:
        _, desk = make()
        assert lookup(desk, order_id, phone).status == "need_more_details"
        assert desk.failed_attempts == 0


def test_partial_values_are_not_failed_attempts():
    _, desk = make()
    first = lookup(desk, "ORD one zero", "")
    assert first.status == "need_more_details"
    assert first.data["missing"] == ["order ID", "last 4 digits of the phone number"]
    assert desk.failed_attempts == 0


def test_order_id_arrives_over_two_turns():
    _, desk = make()
    assert lookup(desk, "ORD one zero", "").status == "need_more_details"
    still = lookup(desk, "one", "")  # the rest of the ID; the phone digits are still missing
    assert still.data["missing"] == ["last 4 digits of the phone number"]
    assert lookup(desk, "", "four three two one").status == "verified"
    assert desk.failed_attempts == 0


def test_phone_digits_arrive_over_two_turns():
    _, desk = make()
    assert lookup(desk, "ORD-102", "eight eight").status == "need_more_details"
    assert lookup(desk, "ORD-102", "nine zero").status == "verified"
    assert desk.failed_attempts == 0


def test_the_model_repeating_a_partial_value_does_not_double_it():
    _, desk = make()
    lookup(desk, "ORD-102", "eight eight")
    assert lookup(desk, "ORD-102", "eight eight").data["missing"] == ["last 4 digits of the phone number"]
    assert lookup(desk, "ORD-102", "eight eight nine zero").status == "verified"


def test_a_complete_but_wrong_value_after_a_partial_one_counts_as_a_failure():
    _, desk = make()
    lookup(desk, "ORD-102", "eight")
    assert lookup(desk, "ORD-102", "one two three four").status == "verification_failed"
    assert desk.failed_attempts == 1


def test_nothing_about_an_order_is_available_before_verification():
    _, desk = make()
    assert run(desk.cancel_order("ORD-103")).status == "not_verified"
    assert desk.records[-1].result_status == "not_verified"
    assert run(desk.transfer_to_human("damaged_item", "arrived broken")).status == "verify_first"


def test_verification_is_per_order():
    _, desk = make()
    verify_103(desk)
    assert run(desk.cancel_order("ORD-105")).status == "not_verified"  # only ORD-103 was verified


# --- 2. cancel_order ----------------------------------------------------------------------


def test_cancel_has_no_confirmed_flag_the_model_could_set():
    assert list(inspect.signature(OrderDesk.cancel_order).parameters) == ["self", "order_id"]


def test_first_cancel_call_only_asks_for_confirmation():
    store, desk = make()
    verify_103(desk)
    say(desk, "Please cancel order one zero three")
    result = run(desk.cancel_order("ORD-103"))
    assert result.status == "confirmation_required"
    assert result.data["item"] == "Green Tea Face Wash + Toner"
    assert store.orders["ORD-103"].status == "Processing"


def test_calling_again_before_the_caller_answers_cancels_nothing():
    store, desk = make()
    verify_103(desk)
    say(desk, "cancel it, yes yes definitely")  # said before the question: it must not count
    assert run(desk.cancel_order("ORD-103")).status == "confirmation_required"
    assert run(desk.cancel_order("ORD-103")).status == "waiting_for_caller"
    assert run(desk.cancel_order("ORD-103")).status == "waiting_for_caller"
    assert store.orders["ORD-103"].status == "Processing"


@pytest.mark.parametrize("answer", ["yes", "Yes please", "haan", "हाँ कर दो", "haan kar do", "bilkul"])
def test_a_clear_yes_cancels(answer):
    store, desk = make()
    verify_103(desk)
    say(desk, "I want to cancel")
    run(desk.cancel_order("ORD-103"))
    say(desk, answer)
    result = run(desk.cancel_order("ORD-103"))
    assert result.status == "cancelled"
    assert store.orders["ORD-103"].status == "Cancelled"
    assert store.orders["ORD-103"].cancelled_at is not None


@pytest.mark.parametrize("answer", ["no", "nahi", "नहीं", "no no nahi", "yes no wait", "haan nahi nahi"])
def test_any_no_cancels_nothing(answer):
    store, desk = make()
    verify_103(desk)
    say(desk, "cancel it")
    run(desk.cancel_order("ORD-103"))
    say(desk, answer)
    assert run(desk.cancel_order("ORD-103")).status == "cancellation_declined"
    assert store.orders["ORD-103"].status == "Processing"
    # A later bare call starts over and asks again; it does not reuse the old question.
    assert run(desk.cancel_order("ORD-103")).status == "confirmation_required"


@pytest.mark.parametrize("answer", ["ok", "hmm", "achha", "what about shipping"])
def test_an_unclear_answer_asks_again_and_cancels_nothing(answer):
    store, desk = make()
    verify_103(desk)
    say(desk, "cancel it")
    run(desk.cancel_order("ORD-103"))
    say(desk, answer)
    assert run(desk.cancel_order("ORD-103")).status == "confirmation_unclear"
    assert store.orders["ORD-103"].status == "Processing"
    say(desk, "yes")
    assert run(desk.cancel_order("ORD-103")).status == "cancelled"


def test_a_yes_split_over_two_turns_still_counts():
    store, desk = make()
    verify_103(desk)
    say(desk, "cancel it")
    run(desk.cancel_order("ORD-103"))
    say(desk, "haan")
    say(desk, "kar do")
    assert run(desk.cancel_order("ORD-103")).status == "cancelled"


def test_a_late_yes_after_other_talk_is_stale_and_asks_again():
    store, desk = make()
    verify_103(desk)
    say(desk, "cancel it")
    run(desk.cancel_order("ORD-103"))
    for text in ("what is your shipping charge", "and returns?", "ok thanks", "yes"):
        say(desk, text)
    assert run(desk.cancel_order("ORD-103")).status == "confirmation_required"
    assert store.orders["ORD-103"].status == "Processing"


def test_the_order_status_is_checked_again_at_the_moment_of_cancelling():
    store, desk = make()
    verify_103(desk)
    say(desk, "cancel it")
    run(desk.cancel_order("ORD-103"))
    # Someone ships the order after the question was asked.
    store.orders["ORD-103"] = replace(store.orders["ORD-103"], status="Shipped")
    say(desk, "yes")
    result = run(desk.cancel_order("ORD-103"))
    assert result.status == "not_cancellable"
    assert store.orders["ORD-103"].status == "Shipped"


def test_two_cancels_at_once_cancel_only_once():
    store, desk = make()
    verify_103(desk)
    say(desk, "cancel it")
    run(desk.cancel_order("ORD-103"))
    say(desk, "yes")

    async def both():
        return await asyncio.gather(desk.cancel_order("ORD-103"), desk.cancel_order("ORD-103"))

    first, second = run(both())
    assert sorted([first.status, second.status]) == ["already_cancelled", "cancelled"]


def test_the_store_update_is_atomic_and_only_touches_processing_orders():
    assert "WHERE order_id = %s AND status = 'Processing'" in SQL_CANCEL_IF_PROCESSING
    assert SQL_CANCEL_IF_PROCESSING.count("UPDATE") == 1
    store = InMemoryOrderStore(NOW)
    assert run(store.cancel_if_processing("ORD-103")) is True
    assert run(store.cancel_if_processing("ORD-103")) is False  # already cancelled
    assert run(store.cancel_if_processing("ORD-105")) is False  # Shipped
    assert run(store.cancel_if_processing("ORD-102")) is False  # Delivered
    assert store.orders["ORD-105"].status == "Shipped"


@pytest.mark.parametrize("order_id,phone", [("ORD-105", "7345"), ("ORD-101", "4321")])
def test_shipped_and_out_for_delivery_cannot_be_cancelled_but_can_be_refused_at_the_door(order_id, phone):
    store, desk = make()
    assert lookup(desk, order_id, phone).status == "verified"
    say(desk, "cancel it")
    result = run(desk.cancel_order(order_id))
    assert result.status == "not_cancellable"
    assert "refuse the parcel at the door" in result.instruction
    assert store.orders[order_id].status != "Cancelled"


def test_delivered_order_gets_the_return_policy_not_a_cancellation():
    store, desk = make()
    assert lookup(desk, "ORD-104", "5602").status == "verified"  # delivered 3 days ago
    result = run(desk.cancel_order("ORD-104"))
    assert result.status == "not_cancellable_delivered"
    assert "7 days of delivery" in result.data["return_policy"]
    assert result.data["return_window_open"] is True
    assert store.orders["ORD-104"].status == "Delivered"


def test_return_window_is_closed_after_seven_days():
    _, desk = make()
    lookup(desk, "ORD-102", "8890")  # delivered 14 days ago
    assert run(desk.cancel_order("ORD-102")).data["return_window_open"] is False


def test_already_cancelled_order():
    store, desk = make()
    verify_103(desk)
    say(desk, "cancel")
    run(desk.cancel_order("ORD-103"))
    say(desk, "yes")
    run(desk.cancel_order("ORD-103"))
    assert run(desk.cancel_order("ORD-103")).status == "already_cancelled"
    assert lookup(desk, "ORD-103", "1177").data["order"]["status"] == "Cancelled"


def test_cancel_with_no_order_id_uses_the_only_verified_order():
    store, desk = make()
    verify_103(desk)
    say(desk, "cancel it")
    assert run(desk.cancel_order("")).data["order_id"] == "ORD-103"


# --- 3. transfer_to_human -----------------------------------------------------------------


def test_handoff_is_saved_with_the_order_id_and_verified_flag():
    store, desk = make()
    verify_103(desk)
    result = run(desk.transfer_to_human("caller_requested_human", "Caller wants a person about a refund."))
    assert result.status == "handoff_saved"
    saved = store.handoffs[0]
    assert saved["order_id"] == "ORD-103"
    assert saved["customer_verified"] is True
    assert saved["customer_name"] == "Ananya Patel"
    assert saved["reason"] == "caller_requested_human"
    assert saved["call_id"] == desk.call_id


def test_unverified_handoff_is_saved_as_unverified_and_keeps_the_claimed_id_in_the_summary():
    store, desk = make()
    lookup(desk, "ORD-101", "0000")
    run(desk.transfer_to_human("verification_failed", "Could not verify."))
    saved = store.handoffs[0]
    assert saved["customer_verified"] is False
    assert saved["order_id"] is None
    assert "Order ID given by the caller (not verified): ORD-101" in saved["summary"]
    assert "Caller verified: no" in saved["summary"]


@pytest.mark.parametrize("reason", ["caller_requested_human", "not_covered", "system_error"])
def test_other_reasons_are_saved(reason):
    store, desk = make()
    assert run(desk.transfer_to_human(reason, "x")).status == "handoff_saved"
    assert store.handoffs[0]["reason"] == reason


def test_unknown_reasons_are_rejected():
    store, desk = make()
    assert run(desk.transfer_to_human("because", "x")).status == "invalid_reason"
    assert store.handoffs == []


def test_verification_failed_needs_a_failed_verification():
    store, desk = make()
    assert run(desk.transfer_to_human("verification_failed", "x")).status == "invalid_reason"
    lookup(desk, "ORD-101", "0000")
    assert run(desk.transfer_to_human("verification_failed", "x")).status == "handoff_saved"


def test_damaged_item_inside_48_hours_is_handed_off():
    store, desk = make()
    assert lookup(desk, "ORD-106", "2468").status == "verified"  # delivered 24 hours ago
    assert lookup(desk, "ORD-106", "2468").data["order"]["damage_report_window_open"] is True
    assert run(desk.transfer_to_human("damaged_item", "Rose toner bottle arrived cracked")).status == "handoff_saved"
    assert store.handoffs[0]["order_id"] == "ORD-106"


def test_damaged_item_after_48_hours_explains_the_limit_and_does_not_hand_off():
    store, desk = make()
    first = lookup(desk, "ORD-104", "5602")  # delivered 72 hours ago
    assert first.data["order"]["damage_report_window_open"] is False
    result = run(desk.transfer_to_human("damaged_item", "Cream jar cracked"))
    assert result.status == "damage_window_closed"
    assert "48 hours" in result.instruction
    assert store.handoffs == []
    # If the caller then asks for a person, that goes through.
    assert run(desk.transfer_to_human("caller_requested_human", "Wants help with a damaged cream")).status == "handoff_saved"


def test_phone_numbers_in_a_summary_are_removed():
    store, desk = make()
    run(desk.transfer_to_human("not_covered", "Caller's number is 98765 43210 and last 4 are 4 3 2 1. Asked about Dubai." + "x" * 600))
    summary = store.handoffs[0]["summary"]
    assert "98765" not in summary and "4 3 2 1" not in summary
    assert "[digits removed]" in summary
    assert len(summary) < 700


def test_the_call_id_is_reused_for_a_second_handoff():
    store, desk = make()
    run(desk.transfer_to_human("not_covered", "a"))
    run(desk.transfer_to_human("caller_requested_human", "b"))
    assert len(store.calls) == 1
    assert store.handoffs[0]["call_id"] == store.handoffs[1]["call_id"]


# --- database failures --------------------------------------------------------------------


def test_database_failure_says_so_offers_a_human_and_is_not_a_failed_verification():
    store, desk = make()
    store.fail = True
    result = lookup(desk, "ORD-101", "4321")
    assert result.status == "database_unavailable"
    assert "order system has a problem" in result.instruction
    assert "transfer_to_human" in result.instruction
    assert desk.failed_attempts == 0
    store.fail = False
    assert lookup(desk, "ORD-101", "4321").status == "verified"


def test_database_failure_while_cancelling_never_claims_a_cancel():
    store, desk = make()
    verify_103(desk)
    say(desk, "cancel it")
    run(desk.cancel_order("ORD-103"))
    say(desk, "yes")
    store.fail = True
    result = run(desk.cancel_order("ORD-103"))
    assert result.status == "database_unavailable"
    store.fail = False
    assert store.orders["ORD-103"].status == "Processing"


def test_a_slow_database_times_out():
    store = InMemoryOrderStore(NOW)
    store.delay = 1.0
    desk = OrderDesk(store, now=lambda: NOW, db_timeout=0.05)
    assert lookup(desk, "ORD-101", "4321").status == "database_unavailable"


def test_a_handoff_still_works_when_the_database_cannot_save_it():
    store, desk = make()
    store.fail = True
    result = run(desk.transfer_to_human("system_error", "database down"))
    assert result.status == "handoff_not_saved"
    assert "connecting them to a person" in result.instruction
    assert len(desk.unsaved_handoffs) == 1


def test_a_slow_database_does_not_block_other_work_on_the_event_loop():
    store = InMemoryOrderStore(NOW)
    store.delay = 0.3
    desk = OrderDesk(store, now=lambda: NOW)
    ticks = []

    async def scenario():
        async def ticker():
            while True:
                ticks.append(1)
                await asyncio.sleep(0.01)

        task = asyncio.create_task(ticker())
        await desk.get_order_details("ORD-101", "4321")
        task.cancel()

    run(scenario())
    assert len(ticks) >= 15  # the loop kept running while the lookup waited


# --- records ------------------------------------------------------------------------------


def test_each_tool_call_is_recorded_with_result_and_duration():
    _, desk = make()
    lookup(desk, "ORD-103", "1177")
    say(desk, "cancel it")
    run(desk.cancel_order("ORD-103"))
    run(desk.transfer_to_human("caller_requested_human", "wants a person"))
    assert [r.tool for r in desk.records] == ["get_order_details", "cancel_order", "transfer_to_human"]
    assert [r.result_status for r in desk.records] == ["verified", "confirmation_required", "handoff_saved"]
    assert all(r.duration_ms >= 0 for r in desk.records)
    assert all(r.started_at == NOW for r in desk.records)
    assert desk.records[0].arguments == {"order_id": "ORD-103", "phone_last4": "[redacted]"}


def test_phone_digits_never_reach_the_records_or_the_logs(caplog):
    _, desk = make()
    with caplog.at_level(logging.DEBUG):
        lookup(desk, "ORD one zero three", "one one seven seven")
        lookup(desk, "ORD-103", "1177")
        lookup(desk, "ORD-101", "9999")
        run(desk.transfer_to_human("not_covered", "caller said 1177 and 9999 9999"))
    everything = repr(desk.records) + caplog.text
    for secret in ("1177", "9999", "one one seven seven"):
        assert secret not in everything


def test_records_survive_a_failed_call():
    store, desk = make()
    store.fail = True
    lookup(desk, "ORD-101", "4321")
    assert desk.records[0].result_status == "database_unavailable"


def test_results_are_valid_json_for_the_model():
    _, desk = make()
    data = json.loads(lookup(desk, "ORD-102", "8890").for_llm())
    assert data["status"] == "verified"
    assert data["order"]["delivered"] == "14 days ago"
