"""Milestone 1: deterministic conditional investigation, not an autonomous agent."""
from collections.abc import Callable

from agentdesk.schemas import ShipmentEvidence

Lookup = Callable[[str], dict | None]


def investigate_shipment(
    order_id: str,
    order_lookup: Lookup,
    carrier_lookup: Lookup,
    warehouse_lookup: Lookup,
) -> ShipmentEvidence:
    """Investigate a synthetic shipment; stop as soon as evidence is sufficient."""
    trace: list[str] = []

    def review(status: str = "needs_review", reason_code: str = "insufficient_evidence") -> ShipmentEvidence:
        return ShipmentEvidence(
            status=status, order_id=order_id, review_required=True,
            reason_code=reason_code, tool_trace=list(trace),
        )

    def resolved(reason: str, source: str) -> ShipmentEvidence:
        return ShipmentEvidence(
            status="resolved", order_id=order_id, delay_reason=reason,
            source=source, review_required=False, tool_trace=list(trace),
        )

    if not order_id or not order_id.startswith("ORD-"):
        return review(reason_code="invalid_order_id")

    try:
        trace.append("order_lookup")
        order = order_lookup(order_id)
        if not isinstance(order, dict):
            return review(reason_code="order_not_found")
        if order.get("order_id") != order_id:
            return review(reason_code="order_mismatch")

        if isinstance(order.get("delay_reason"), str) and order["delay_reason"].strip():
            return resolved(order["delay_reason"].strip(), "order")

        order_status = order.get("status")
        if order_status == "shipped":
            trace.append("carrier_lookup")
            details = carrier_lookup(order_id)
            source = "carrier"
        elif order_status == "processing":
            trace.append("warehouse_lookup")
            details = warehouse_lookup(order_id)
            source = "warehouse"
        else:
            return review(reason_code="unsupported_order_status")

        if isinstance(details, dict) and isinstance(details.get("delay_reason"), str):
            reason = details["delay_reason"].strip()
            if reason:
                return resolved(reason, source)
        return review()

    except TimeoutError:
        trace.append("lookup_timeout")
        return review(status="timeout_error", reason_code="lookup_timeout")
