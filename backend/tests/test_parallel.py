"""Milestone 3 parallel sectioning, aggregation and failure-path tests."""
from threading import Barrier
from time import sleep
from unittest.mock import Mock

from agentdesk.llm.providers import MockProvider
from agentdesk.llm.router import ModelRouter
from agentdesk.services.support import answer_shipment
from agentdesk.tools.synthetic import SyntheticOrderTools


def test_independent_workers_start_concurrently():
    tools = SyntheticOrderTools()
    rendezvous = Barrier(2)
    get_order = tools.get_order
    get_policy = tools.get_support_policy

    def synchronized_order(order_id):
        rendezvous.wait(timeout=1)
        return get_order(order_id)

    def synchronized_policy(topic):
        rendezvous.wait(timeout=1)
        return get_policy(topic)

    tools.get_order = synchronized_order
    tools.get_support_policy = synchronized_policy

    result = answer_shipment(
        "Why is ORD-1001 delayed and what can I do?",
        "ORD-1001",
        tools,
        ModelRouter("mock"),
        worker_timeout_seconds=1,
    )

    assert result.status == "draft_ready"
    assert result.evidence.status == "resolved"
    assert result.policy_evidence.status == "resolved"


def test_policy_timeout_fails_closed_without_drafting():
    tools = SyntheticOrderTools()
    get_policy = tools.get_support_policy
    provider = Mock(spec=MockProvider)

    def slow_policy(topic):
        sleep(0.05)
        return get_policy(topic)

    tools.get_support_policy = slow_policy
    result = answer_shipment(
        "Why is ORD-1001 delayed?",
        "ORD-1001",
        tools,
        ModelRouter("mock", {"mock": provider}),
        worker_timeout_seconds=0.01,
    )

    assert result.status == "timeout_error"
    assert result.review_required
    assert result.evidence.status == "resolved"
    assert result.policy_evidence.reason_code == "policy_worker_timeout"
    provider.generate.assert_not_called()


def test_missing_policy_preserves_verified_fact_but_requires_review():
    tools = SyntheticOrderTools()
    tools.get_support_policy = lambda topic: None
    provider = Mock(spec=MockProvider)

    result = answer_shipment(
        "Why is ORD-1001 delayed?",
        "ORD-1001",
        tools,
        ModelRouter("mock", {"mock": provider}),
    )

    assert result.status == "needs_review"
    assert result.review_required
    assert result.evidence.delay_reason == "Distribution center delay"
    assert result.policy_evidence.reason_code == "policy_not_found"
    assert "Support policy guidance is unavailable" in result.answer
    provider.generate.assert_not_called()


def test_worker_exception_is_bounded_and_requires_review():
    tools = SyntheticOrderTools()

    def broken_policy(topic):
        raise RuntimeError("synthetic failure")

    tools.get_support_policy = broken_policy
    result = answer_shipment(
        "Why is ORD-1001 delayed?", "ORD-1001", tools, ModelRouter("mock"),
    )

    assert result.status == "needs_review"
    assert result.policy_evidence.reason_code == "policy_worker_error"
