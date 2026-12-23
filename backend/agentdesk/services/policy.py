"""Read and validate synthetic support policy; never invent business guidance."""
from collections.abc import Callable
from typing import Literal

from pydantic import ValidationError

from agentdesk.schemas import PolicyEvidence

PolicyLookup = Callable[[str], dict | None]


def lookup_support_policy(
    topic: Literal["shipment_delay"], policy_lookup: PolicyLookup,
) -> PolicyEvidence:
    try:
        record = policy_lookup(topic)
    except TimeoutError:
        return unavailable_policy(topic, "timeout_error", "policy_lookup_timeout")

    if not isinstance(record, dict) or record.get("topic") != topic:
        return unavailable_policy(topic, "needs_review", "policy_not_found")

    try:
        return PolicyEvidence(
            status="resolved",
            topic=topic,
            guidance=record.get("guidance", []),
            escalation_after_days=record.get("escalation_after_days"),
            source=record.get("source"),
            review_required=False,
        )
    except ValidationError:
        return unavailable_policy(topic, "needs_review", "invalid_policy_record")


def unavailable_policy(
    topic: Literal["shipment_delay"],
    status: Literal["needs_review", "timeout_error"] = "needs_review",
    reason_code: str = "policy_worker_error",
) -> PolicyEvidence:
    return PolicyEvidence(
        status=status,
        topic=topic,
        review_required=True,
        reason_code=reason_code,
    )
