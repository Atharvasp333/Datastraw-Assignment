"""The order tools' business rules, in plain Python (no LiveKit).

OrderDesk holds the state of one call and enforces every rule in code:
  - an order is shown only after its ID and the last 4 phone digits match
  - 3 failed matches lock verification for the rest of the call
  - cancelling needs the caller's own "yes" in a later turn, read here from what they said
  - the cancel itself is one atomic database update that only touches Processing orders
  - handoffs are saved with the order ID and whether the caller was verified

The LiveKit side (aria.py) only passes the model's tool arguments in and the caller's turns in.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol, TypeVar

from .spoken import order_number, parse_confirmation, phone_digits

logger = logging.getLogger("aria.tools")

ORDER_NUMBER_DIGITS = 3  # ORD-101
PHONE_DIGITS = 4
MAX_FAILED_ATTEMPTS = 3
ANSWER_WINDOW_TURNS = 2  # a "yes" may arrive split over two turns ("haan" ... "kar do")
DAMAGE_REPORT_HOURS = 48
RETURN_WINDOW_DAYS = 7
DB_TIMEOUT_SECONDS = 6.0

HANDOFF_REASONS = (
    "damaged_item",
    "caller_requested_human",
    "not_covered",
    "verification_failed",
    "system_error",
)

T = TypeVar("T")
# What a tool's result keeps in the call record (never the instruction text for the model, never phone digits).
RECORDED_RESULT_KEYS = ("order_id", "order_status", "verified", "order", "missing", "attempts_left", "hours_since_delivery", "item", "value_inr")


# --- data ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Order:
    order_id: str
    customer_name: str
    phone_last4: str
    item: str
    value_inr: int
    payment_method: str
    status: str
    ordered_at: datetime
    carrier: str | None = None
    tracking_id: str | None = None
    expected_delivery_at: datetime | None = None
    delivered_at: datetime | None = None
    cancelled_at: datetime | None = None
    notes: str | None = None

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> Order:
        fields = cls.__dataclass_fields__
        return cls(**{k: v for k, v in row.items() if k in fields})


class OrderStore(Protocol):
    """Where orders live. Every method is async so a slow database never blocks the audio."""

    async def get_order(self, order_id: str) -> Order | None: ...

    async def cancel_if_processing(self, order_id: str) -> bool:
        """Atomically set Cancelled where status is still Processing. True only if this call did it."""
        ...

    async def save_handoff(
        self,
        *,
        call_id: str | None,
        order_id: str | None,
        customer_name: str | None,
        customer_verified: bool,
        reason: str,
        summary: str,
    ) -> str:
        """Save a handoff, creating the call row first if call_id is None. Returns the call ID."""
        ...


class DatabaseUnavailable(Exception):
    """The order database failed or took too long."""


@dataclass
class ToolResult:
    status: str  # a short code the model and the tests can rely on
    instruction: str  # what the model should do or say next
    data: dict[str, Any] = field(default_factory=dict)

    def for_llm(self) -> str:
        return json.dumps(
            {"status": self.status, "instruction": self.instruction, **self.data},
            ensure_ascii=False,
            default=str,
        )


@dataclass(frozen=True)
class ToolCallRecord:
    """One tool call, kept for the call record. Phone digits are never stored."""

    tool: str
    started_at: datetime
    duration_ms: float
    arguments: dict[str, str]
    result_status: str
    result: dict[str, Any]


@dataclass
class _PendingCancel:
    order_id: str
    asked_after_turn: int  # caller turns so far when the question was asked


# --- helpers ---------------------------------------------------------------------------------

_LONG_DIGITS = re.compile(r"\d(?:[\s\-.]?\d){3,}")


def scrub_digits(text: str, limit: int = 500) -> str:
    """Remove runs of 4 or more digits (phone numbers) and cut the text to a sane length."""
    return _LONG_DIGITS.sub("[digits removed]", text).strip()[:limit]


def _hours(delta: timedelta) -> float:
    return delta.total_seconds() / 3600


def _ago(delta: timedelta) -> str:
    hours = _hours(delta)
    if hours < 1:
        return "less than an hour ago"
    if hours < 48:
        return f"{round(hours)} hours ago"
    return f"{int(hours // 24)} days ago"


def _from_now(delta: timedelta) -> str:
    hours = _hours(delta)
    if hours <= 0:
        return "now due"
    if hours < 48:
        return f"in about {max(1, round(hours))} hours"
    return f"in about {round(hours / 24)} days"


def order_card(order: Order) -> dict[str, Any]:
    """What the caller's screen may show about a verified order. Never the phone digits."""

    def iso(moment: datetime | None) -> str | None:
        return moment.isoformat() if moment else None

    return {
        "order_id": order.order_id,
        "customer_name": order.customer_name,
        "item": order.item,
        "value_inr": order.value_inr,
        "payment_method": order.payment_method,
        "status": order.status,
        "carrier": order.carrier,
        "tracking_id": order.tracking_id,
        "note": order.notes,
        "ordered_at": iso(order.ordered_at),
        "expected_delivery_at": iso(order.expected_delivery_at),
        "delivered_at": iso(order.delivered_at),
    }


def order_label(spoken: str) -> str:
    """"ORD-101" for a complete order number, else a short note. Used in logs and records."""
    digits = order_number(spoken)
    if not digits:
        return "(none)"
    return f"ORD-{digits}" if len(digits) >= ORDER_NUMBER_DIGITS else "(partial)"


def _merge(pending: str, new: str, needed: int) -> str:
    """Combine digits kept from an earlier turn with digits heard now."""
    if not new:
        return pending
    if len(new) >= needed or not pending:
        return new
    if new == pending or new.startswith(pending):
        return new
    if len(pending) < needed and len(pending) + len(new) <= needed:
        return pending + new
    return new


# --- the desk --------------------------------------------------------------------------------


class OrderDesk:
    def __init__(
        self,
        store: OrderStore,
        *,
        now: Callable[[], datetime] | None = None,
        db_timeout: float = DB_TIMEOUT_SECONDS,
    ) -> None:
        self._store = store
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._db_timeout = db_timeout
        self._lock = asyncio.Lock()  # tool calls for one call run one at a time

        self.records: list[ToolCallRecord] = []
        self.failed_attempts = 0
        self.call_id: str | None = None
        self.unsaved_handoffs: list[dict[str, Any]] = []
        # Set by the LiveKit side to show cards on the caller's screen. It gets {"type": "order", ...}
        # after a verified lookup or a cancel, and {"type": "handoff", ...} after a handoff.
        self.on_event: Callable[[dict[str, Any]], None] | None = None

        self._turns: list[str] = []
        self._verified: dict[str, str] = {}  # order_id -> customer name
        self._last_verified: str | None = None
        self._pending_id = ""
        self._pending_phone = ""
        self._attempted_id: str | None = None
        self._pending_cancel: _PendingCancel | None = None

    # -- state the glue code can read --------------------------------------------------------

    @property
    def locked(self) -> bool:
        return self.failed_attempts >= MAX_FAILED_ATTEMPTS

    @property
    def verified_order_ids(self) -> set[str]:
        return set(self._verified)

    @property
    def caller_turns(self) -> int:
        return len(self._turns)

    @property
    def awaiting_cancel_answer(self) -> bool:
        """True while Aria has asked "shall I cancel it?" and is waiting for the caller's answer."""
        return self._pending_cancel is not None

    @property
    def last_verified_order(self) -> str | None:
        """The order the caller most recently verified in this call, or None."""
        return self._last_verified
    @property
    def recent_caller_turns(self) -> list[str]:
        """The last two things the caller said. Used to pick the language of the "One moment" filler."""
        return self._turns[-2:]

    def note_caller_turn(self, text: str) -> None:
        """Call this for every caller turn the model is about to answer, before its tools run.

        This is how cancel_order learns what the caller really said. The model's own
        arguments are never used as proof of a "yes".
        """
        self._turns.append(text or "")

    # -- tool 1 ------------------------------------------------------------------------------

    async def get_order_details(self, order_id: str, phone_last4: str) -> ToolResult:
        arguments = {"order_id": order_label(order_id), "phone_last4": "[redacted]"}
        return await self._run("get_order_details", arguments, lambda: self._get_order_details(order_id, phone_last4))

    async def _get_order_details(self, order_id: str, phone_last4: str) -> ToolResult:
        if self.locked:
            return self._locked_result()

        self._pending_id = _merge(self._pending_id, order_number(order_id), ORDER_NUMBER_DIGITS)
        self._pending_phone = _merge(self._pending_phone, phone_digits(phone_last4), PHONE_DIGITS)

        # A partial value is not a failed attempt: keep it and ask for the rest.
        missing = []
        if len(self._pending_id) < ORDER_NUMBER_DIGITS:
            missing.append("order ID")
        if len(self._pending_phone) < PHONE_DIGITS:
            missing.append("last 4 digits of the phone number")
        if missing:
            return ToolResult(
                "need_more_details",
                f"Ask the caller for the {' and the '.join(missing)}. Ask for the digits one at a time. "
                "This is not a failed attempt.",
                {"missing": missing},
            )

        claimed_id = f"ORD-{self._pending_id}"
        claimed_phone = self._pending_phone
        self._pending_id = self._pending_phone = ""
        self._attempted_id = claimed_id

        order = await self._db(lambda: self._store.get_order(claimed_id))
        matches = order is not None and hmac.compare_digest(order.phone_last4, claimed_phone)
        if not matches or order is None:
            self.failed_attempts += 1
            if self.locked:
                return self._locked_result()
            return ToolResult(
                "verification_failed",
                "Say the details did not match, without saying which part was wrong or whether the order exists. "
                "Ask the caller to say the order ID and the last 4 phone digits again, one digit at a time.",
                {"attempts_left": MAX_FAILED_ATTEMPTS - self.failed_attempts},
            )

        self._verified[order.order_id] = order.customer_name
        self._last_verified = order.order_id
        self._emit({"type": "order", "order": order_card(order)})
        return ToolResult(
            "verified",
            "Answer only what the caller asked, in one or two short sentences, from this data. Leave out every other "
            "order detail (item, price, courier, tracking number, order ID) unless the caller asks for it. "
            "Do not read the phone digits back.",
            {"order": self._order_payload(order)},
        )

    def _locked_result(self) -> ToolResult:
        return ToolResult(
            "verification_locked",
            "Verification has failed 3 times. Do not try again. Say you cannot verify the caller and offer "
            "to connect them to a person. If they agree, call transfer_to_human with reason verification_failed.",
        )

    def _order_payload(self, order: Order) -> dict[str, Any]:
        now = self._now()
        payload: dict[str, Any] = {
            "order_id": order.order_id,
            "item": order.item,
            "value_inr": order.value_inr,
            "payment_method": order.payment_method,
            "status": order.status,
            "ordered": _ago(now - order.ordered_at),
        }
        if order.carrier:
            payload["carrier"] = order.carrier
            payload["tracking_id"] = order.tracking_id
        if order.notes:
            payload["courier_note"] = order.notes  # say this as written
        if order.status in ("Shipped", "Out for Delivery"):
            if order.expected_delivery_at and not order.notes:
                payload["expected_delivery"] = _from_now(order.expected_delivery_at - now)
            payload["cancellable"] = False
            payload["refuse_at_door"] = "The caller may refuse the parcel at the door."
        elif order.status == "Processing":
            payload["cancellable"] = True
        elif order.status == "Delivered" and order.delivered_at:
            since = now - order.delivered_at
            payload["delivered"] = _ago(since)
            payload["hours_since_delivery"] = round(_hours(since), 1)
            payload.update(self._delivered_policy(since))
        elif order.status == "Cancelled":
            payload["cancellable"] = False
            if order.cancelled_at:
                payload["cancelled"] = _ago(now - order.cancelled_at)
        return payload

    @staticmethod
    def _delivered_policy(since: timedelta) -> dict[str, Any]:
        return {
            "cancellable": False,
            "return_window_open": since <= timedelta(days=RETURN_WINDOW_DAYS),
            "return_policy": "Returns are accepted within 7 days of delivery, only for unopened, unused items "
            "in original packaging.",
            "damage_report_window_open": since <= timedelta(hours=DAMAGE_REPORT_HOURS),
            "damage_policy": "Damage must be reported within 48 hours of delivery, with photos, for a replacement.",
        }

    # -- tool 2 ------------------------------------------------------------------------------

    async def cancel_order(self, order_id: str) -> ToolResult:
        arguments = {"order_id": order_label(order_id) if order_id else "(none)"}
        return await self._run("cancel_order", arguments, lambda: self._cancel_order(order_id))

    async def _cancel_order(self, order_id: str) -> ToolResult:
        if self.locked:
            return self._locked_result()

        digits = order_number(order_id)
        if len(digits) >= ORDER_NUMBER_DIGITS:
            target = f"ORD-{digits}"
        elif not digits and len(self._verified) == 1:
            target = next(iter(self._verified))
        else:
            return ToolResult("need_more_details", "Ask the caller which order they want to cancel.")

        # Rule: only an order the caller has verified in this call.
        if target not in self._verified:
            return ToolResult(
                "not_verified",
                "Verify the caller first with get_order_details (order ID and last 4 phone digits). "
                "Share nothing about this order yet.",
            )

        order = await self._db(lambda: self._store.get_order(target))
        if order is None:
            return ToolResult("order_not_found", "Say you cannot find that order and offer a person.")

        if order.status != "Processing":
            self._pending_cancel = None
            return self._refusal(order)

        # Rule: needs the caller's own "yes", in a turn after the question was asked.
        pending = self._pending_cancel
        turns = self.caller_turns
        if pending is None or pending.order_id != target or turns > pending.asked_after_turn + ANSWER_WINDOW_TURNS:
            self._pending_cancel = _PendingCancel(target, asked_after_turn=turns)
            return ToolResult(
                "confirmation_required",
                "Nothing is cancelled yet. Say which order will be cancelled (item and price), ask the caller "
                "to say yes to confirm, then stop and wait for their answer.",
                {"order_id": order.order_id, "item": order.item, "value_inr": order.value_inr},
            )

        answer_turns = self._turns[pending.asked_after_turn :]
        if not answer_turns:
            return ToolResult(
                "waiting_for_caller",
                "You have already asked. Wait for the caller to answer. Do not call cancel_order again until they do.",
            )

        decision = parse_confirmation(" ".join(answer_turns))
        if decision == "no":
            self._pending_cancel = None
            return ToolResult("cancellation_declined", "Nothing was cancelled. Tell the caller the order is unchanged.")
        if decision == "unclear":
            pending.asked_after_turn = turns
            return ToolResult(
                "confirmation_unclear",
                "That was not a clear yes. Ask again: should order "
                f"{order.order_id} be cancelled? Wait for a plain yes or no.",
            )

        self._pending_cancel = None
        changed = await self._db(lambda: self._store.cancel_if_processing(target))
        if changed:
            cancelled = replace(order, status="Cancelled", cancelled_at=self._now())
            self._emit({"type": "order", "order": order_card(cancelled)})
            return ToolResult(
                "cancelled",
                "Tell the caller the order is cancelled.",
                {"order_id": target, "refund_note": "Do not promise a refund timeline; none is in the policies."},
            )
        # The status changed between the check and the update: say what it is now.
        fresh = await self._db(lambda: self._store.get_order(target))
        return self._refusal(fresh) if fresh else ToolResult("order_not_found", "Offer a person.")

    def _refusal(self, order: Order) -> ToolResult:
        """Why this order cannot be cancelled, with the policy to quote."""
        data = {"order_id": order.order_id, "order_status": order.status}
        if order.status == "Cancelled":
            return ToolResult("already_cancelled", "Tell the caller this order is already cancelled.", data)
        if order.status in ("Shipped", "Out for Delivery"):
            return ToolResult(
                "not_cancellable",
                "Nothing was cancelled. Explain that an order cannot be cancelled once it is Shipped or Out for "
                "Delivery, but the caller may refuse the parcel at the door.",
                data,
            )
        if order.status == "Delivered" and order.delivered_at:
            since = self._now() - order.delivered_at
            data.update(self._delivered_policy(since))
            data["delivered"] = _ago(since)
            return ToolResult(
                "not_cancellable_delivered",
                "Nothing was cancelled. The order is already delivered. Explain the return policy and whether the "
                "7-day window is still open.",
                data,
            )
        return ToolResult("not_cancellable", "Nothing was cancelled. Cancellation is only possible while Processing.", data)

    # -- tool 3 ------------------------------------------------------------------------------

    async def transfer_to_human(self, reason: str, summary: str) -> ToolResult:
        clean_reason = (reason or "").strip().lower().replace(" ", "_").replace("-", "_")
        arguments = {"reason": clean_reason, "summary": scrub_digits(summary or "", 200)}
        return await self._run("transfer_to_human", arguments, lambda: self._transfer(clean_reason, summary or ""))

    async def _transfer(self, reason: str, summary: str) -> ToolResult:
        if reason not in HANDOFF_REASONS:
            return ToolResult("invalid_reason", f"Use one of these reasons: {', '.join(HANDOFF_REASONS)}.")

        if reason == "verification_failed" and self.failed_attempts == 0:
            return ToolResult(
                "invalid_reason",
                "Verification has not failed. If the caller just wants a person, use caller_requested_human.",
            )

        if reason == "damaged_item":
            if self._last_verified is None:
                return ToolResult(
                    "verify_first",
                    "Verify the order first with get_order_details before handling a damaged item. If verification "
                    "has failed 3 times, use reason verification_failed instead.",
                )
            order = await self._db(lambda: self._store.get_order(self._last_verified))
            if order and order.status == "Delivered" and order.delivered_at:
                if self._now() - order.delivered_at > timedelta(hours=DAMAGE_REPORT_HOURS):
                    return ToolResult(
                        "damage_window_closed",
                        "No handoff was made. Explain that damage must be reported within 48 hours of delivery and "
                        "that this window has passed. Offer to connect the caller to a person. If they say yes, call "
                        "transfer_to_human with reason caller_requested_human.",
                        {"order_id": order.order_id, "hours_since_delivery": round(_hours(self._now() - order.delivered_at), 1)},
                    )

        verified = self._last_verified is not None
        order_id = self._last_verified
        customer = self._verified.get(order_id) if order_id else None
        text = scrub_digits(summary)
        if not verified and self._attempted_id:
            text += f" Order ID given by the caller (not verified): {self._attempted_id}."
        text += f" Caller verified: {'yes' if verified else 'no'}."

        card = {
            "type": "handoff",
            "customer_name": customer,
            "order_id": order_id,
            "reason": reason,
            "summary": scrub_digits(summary),
            "verified": verified,
        }
        try:
            self.call_id = await self._db(
                lambda: self._store.save_handoff(
                    call_id=self.call_id,
                    order_id=order_id,
                    customer_name=customer,
                    customer_verified=verified,
                    reason=reason,
                    summary=text,
                )
            )
        except DatabaseUnavailable:
            self.unsaved_handoffs.append({"reason": reason, "order_id": order_id, "verified": verified, "summary": text})
            self._emit({**card, "saved": False})
            return ToolResult(
                "handoff_not_saved",
                "Tell the caller you are connecting them to a person, and that the system had a problem saving "
                "their details, so they may need to repeat them.",
                {"verified": verified},
            )
        self._emit({**card, "saved": True})
        return ToolResult(
            "handoff_saved",
            "Tell the caller you are connecting them to a person now, who will have the details. "
            "Do not ask anything else.",
            {"verified": verified, "order_id": order_id},
        )

    # -- plumbing ----------------------------------------------------------------------------

    def _emit(self, event: dict[str, Any]) -> None:
        """Tell the screen. A screen problem must never break a tool call."""
        if self.on_event is None:
            return
        try:
            self.on_event(event)
        except Exception as exc:
            logger.warning("could not send %s event: %s", event.get("type"), type(exc).__name__)

    async def _db(self, call: Callable[[], Awaitable[T]]) -> T:
        """Run a store call with a time limit. Any failure becomes DatabaseUnavailable."""
        try:
            return await asyncio.wait_for(call(), self._db_timeout)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # the message may hold connection details, so log the type only
            logger.warning("order database call failed: %s", type(exc).__name__)
            raise DatabaseUnavailable from exc

    async def _run(
        self,
        tool: str,
        arguments: dict[str, str],
        action: Callable[[], Awaitable[ToolResult]],
    ) -> ToolResult:
        async with self._lock:
            started_at = self._now()
            started = time.perf_counter()
            try:
                result = await action()
            except DatabaseUnavailable:
                result = ToolResult(
                    "database_unavailable",
                    "Tell the caller our order system has a problem right now, so you cannot check or change orders. "
                    "Do not say whether anything was changed. Offer to connect them to a person: if they agree, "
                    "call transfer_to_human with reason system_error.",
                )
            duration_ms = (time.perf_counter() - started) * 1000
            self.records.append(
                ToolCallRecord(
                    tool=tool,
                    started_at=started_at,
                    duration_ms=round(duration_ms, 1),
                    arguments=arguments,
                    result_status=result.status,
                    result={k: v for k, v in result.data.items() if k in RECORDED_RESULT_KEYS},
                )
            )
            logger.info("tool %s -> %s (%.0f ms)", tool, result.status, duration_ms)
            return result
