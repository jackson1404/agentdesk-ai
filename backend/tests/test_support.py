from unittest.mock import Mock
from agentdesk.llm.router import ModelRouter
from agentdesk.llm.providers import MockProvider, ProviderError
from agentdesk.services.support import answer_shipment
from agentdesk.tools.synthetic import SyntheticOrderTools


def test_mock_mode_generates_grounded_draft_without_api():
    result = answer_shipment("Why delayed?", "ORD-1001", SyntheticOrderTools(), ModelRouter("mock"))
    assert result.status == "draft_ready"
    assert result.model_route == "mock"
    assert not result.is_ai_draft
    assert "Distribution center delay" in result.answer
    assert "Continue monitoring" in result.answer
    assert result.evidence.tool_trace == ["order_lookup", "carrier_lookup"]
    assert result.policy_evidence.status == "resolved"
    assert set(result.worker_durations_ms) == {"shipment_evidence", "support_policy"}


def test_unknown_evidence_does_not_call_llm():
    mock_llm = Mock(spec=MockProvider)
    result = answer_shipment("Why delayed?", "ORD-1004", SyntheticOrderTools(), ModelRouter("mock", {"mock": mock_llm}))
    assert result.status == "needs_review" and not result.is_ai_draft
    assert result.review_required
    mock_llm.generate.assert_not_called()


def test_provider_failure_returns_grounded_deterministic_fallback():
    provider = Mock()
    provider.generate.side_effect = ProviderError("not available")
    result = answer_shipment("Why delayed?", "ORD-1001", SyntheticOrderTools(), ModelRouter("mock", {"mock": provider}))
    assert result.status == "model_unavailable"
    assert "Distribution center delay" in result.answer
    assert "Continue monitoring" in result.answer
    assert not result.is_ai_draft


def test_route_table_and_mock_override():
    assert ModelRouter("hybrid").select_route("intent_classification") == "cloudflare"
    assert ModelRouter("hybrid").select_route("orchestration") == "azure"
    assert ModelRouter("mock").select_route("orchestration") == "mock"
