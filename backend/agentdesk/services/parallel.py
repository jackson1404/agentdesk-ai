"""Bounded parallel workers for independent shipment-support evidence."""
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
import os
from time import perf_counter
from typing import Any, Callable, Literal

from agentdesk.schemas import PolicyEvidence, ShipmentEvidence
from agentdesk.services.policy import lookup_support_policy, unavailable_policy
from agentdesk.services.shipment import investigate_shipment
from agentdesk.rag.retriever import configured_retrieval, rag_unavailable
from agentdesk.tools.synthetic import SyntheticOrderTools

DEFAULT_WORKER_TIMEOUT_SECONDS = 12.0
PARALLEL_GROUP = "shipment_assistance"


@dataclass(frozen=True)
class ParallelShipmentResult:
    shipment: ShipmentEvidence
    policy: PolicyEvidence
    durations_ms: dict[str, int]


def _timed(worker: Callable[[], Any]) -> tuple[Any, int]:
    started = perf_counter()
    result = worker()
    return result, max(0, round((perf_counter() - started) * 1000))


def _shipment_failure(
    order_id: str,
    status: Literal["needs_review", "timeout_error"],
    reason_code: str,
) -> ShipmentEvidence:
    return ShipmentEvidence(
        status=status,
        order_id=order_id,
        review_required=True,
        reason_code=reason_code,
    )


def investigate_with_policy(
    order_id: str,
    tools: SyntheticOrderTools,
    timeout_seconds: float = DEFAULT_WORKER_TIMEOUT_SECONDS,
    *,
    question: str = "What is the shipment delay policy?",
) -> ParallelShipmentResult:
    """Run independent shipment and policy workers with one bounded deadline."""
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")

    mode = os.getenv("POLICY_MODE", "json")

    def policy_task() -> PolicyEvidence:
        if mode == "rag":
            return configured_retrieval(question)
        if mode == "json":
            return lookup_support_policy("shipment_delay", tools.get_support_policy)
        return unavailable_policy("shipment_delay", reason_code="invalid_policy_mode")

    def policy_failure(reason: str, timed_out: bool = False) -> PolicyEvidence:
        if mode == "rag":
            return rag_unavailable(reason, timed_out)
        return unavailable_policy("shipment_delay",
                                  "timeout_error" if timed_out else "needs_review", reason)

    executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="agentdesk-worker")
    futures: dict[str, Future] = {
        "shipment_evidence": executor.submit(
            _timed,
            lambda: investigate_shipment(
                order_id, tools.get_order, tools.get_carrier, tools.get_warehouse,
            ),
        ),
        "support_policy": executor.submit(
            _timed,
            policy_task,
        ),
    }

    done, pending = wait(futures.values(), timeout=timeout_seconds)
    for future in pending:
        future.cancel()
    # Workers are read-only and have their own bounded tool contract. Do not make
    # this request wait for a timed-out thread to finish before returning safely.
    executor.shutdown(wait=False, cancel_futures=True)

    durations: dict[str, int] = {}

    shipment_future = futures["shipment_evidence"]
    if shipment_future not in done:
        shipment = _shipment_failure(order_id, "timeout_error", "shipment_worker_timeout")
        durations["shipment_evidence"] = round(timeout_seconds * 1000)
    else:
        try:
            shipment, durations["shipment_evidence"] = shipment_future.result()
        except Exception:
            shipment = _shipment_failure(order_id, "needs_review", "shipment_worker_error")
            durations["shipment_evidence"] = 0

    policy_future = futures["support_policy"]
    if policy_future not in done:
        policy = policy_failure("policy_worker_timeout", timed_out=True)
        durations["support_policy"] = round(timeout_seconds * 1000)
    else:
        try:
            policy, durations["support_policy"] = policy_future.result()
        except Exception:
            policy = policy_failure("policy_worker_error")
            durations["support_policy"] = 0

    return ParallelShipmentResult(
        shipment=shipment,
        policy=policy,
        durations_ms=durations,
    )
