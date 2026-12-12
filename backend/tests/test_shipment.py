from unittest.mock import Mock
import pytest
from agentdesk.services.shipment import investigate_shipment


def order(*, status="shipped", delay_reason=None):
    return {"order_id": "ORD-1001", "status": status, "delay_reason": delay_reason}


def test_early_return_from_order_skips_both_downstream_tools():
    carrier, warehouse = Mock(), Mock()
    result = investigate_shipment("ORD-1001", Mock(return_value=order(delay_reason="Weather disruption")), carrier, warehouse)
    assert result.status == "resolved"
    assert result.delay_reason == "Weather disruption"
    assert result.source == "order"
    assert result.tool_trace == ["order_lookup"]
    carrier.assert_not_called()
    warehouse.assert_not_called()


def test_shipped_uses_only_carrier():
    carrier, warehouse = Mock(return_value={"delay_reason": "Distribution center delay"}), Mock()
    result = investigate_shipment("ORD-1001", Mock(return_value=order()), carrier, warehouse)
    assert result.status == "resolved" and result.source == "carrier"
    assert result.tool_trace == ["order_lookup", "carrier_lookup"]
    carrier.assert_called_once_with("ORD-1001")
    warehouse.assert_not_called()


def test_processing_uses_only_warehouse():
    carrier, warehouse = Mock(), Mock(return_value={"delay_reason": "Inventory shortage"})
    result = investigate_shipment("ORD-1001", Mock(return_value=order(status="processing")), carrier, warehouse)
    assert result.status == "resolved" and result.source == "warehouse"
    warehouse.assert_called_once_with("ORD-1001")
    carrier.assert_not_called()


@pytest.mark.parametrize("timed_out", ["order", "carrier", "warehouse"])
def test_timeout_prevents_invented_status(timed_out):
    order_lookup = Mock(return_value=order(status="processing" if timed_out == "warehouse" else "shipped"))
    carrier = Mock(return_value={"delay_reason": "Carrier delay"})
    warehouse = Mock(return_value={"delay_reason": "Warehouse delay"})
    {"order": order_lookup, "carrier": carrier, "warehouse": warehouse}[timed_out].side_effect = TimeoutError()
    result = investigate_shipment("ORD-1001", order_lookup, carrier, warehouse)
    assert result.status == "timeout_error"
    assert result.review_required
    assert result.delay_reason is None and result.source is None
    assert result.tool_trace[-1] == "lookup_timeout"
    if timed_out == "carrier":
        warehouse.assert_not_called()
    if timed_out == "warehouse":
        carrier.assert_not_called()


def test_insufficient_evidence_requires_review():
    result = investigate_shipment("ORD-1001", Mock(return_value=order()), Mock(return_value={"delay_reason": None}), Mock())
    assert result.status == "needs_review" and result.review_required
    assert result.delay_reason is None


def test_unknown_order_returns_review_without_further_lookups():
    carrier, warehouse = Mock(), Mock()
    result = investigate_shipment("ORD-1001", Mock(return_value=None), carrier, warehouse)
    assert result.reason_code == "order_not_found"
    carrier.assert_not_called()
    warehouse.assert_not_called()


def test_unrecognized_status_does_not_guess():
    carrier, warehouse = Mock(), Mock()
    result = investigate_shipment("ORD-1001", Mock(return_value=order(status="delivered")), carrier, warehouse)
    assert result.status == "needs_review"
    carrier.assert_not_called()
    warehouse.assert_not_called()


def test_invalid_id_skips_all_tools():
    order_lookup, carrier, warehouse = Mock(), Mock(), Mock()
    result = investigate_shipment("not-an-order-id", order_lookup, carrier, warehouse)
    assert result.reason_code == "invalid_order_id"
    order_lookup.assert_not_called()
    carrier.assert_not_called()
    warehouse.assert_not_called()
