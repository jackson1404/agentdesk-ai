"""Milestone 2: prompt chaining and confirmation. No external inference calls."""
import sqlite3
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from agentdesk.api import app
from agentdesk.chat.schemas import ChatRequest
from agentdesk.chat.service import answer_chat
from agentdesk.llm.router import ModelRouter
from agentdesk.tickets.store import DraftUnavailable, TicketStore
from agentdesk.tools.synthetic import SyntheticOrderTools

client = TestClient(app)

@pytest.fixture(autouse=True)
def mock_mode_and_isolated_database(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_MODE", "mock")
    monkeypatch.setenv("TICKET_DB_PATH", str(tmp_path / "tickets.sqlite3"))


def send(message, **kwargs):
    return client.post("/api/chat", json={"message": message, **kwargs})


def draft(message="My order ORD-1001 is delayed. Please create a support ticket.", **kwargs):
    response = send(message, **kwargs)
    assert response.status_code == 200
    return response.json()


def test_ticket_prompt_chain_prepares_draft_but_does_not_create_ticket(tmp_path):
    data = draft()
    assert data["status"] == "ticket_awaiting_confirmation"
    assert data["intent"] == "support_ticket"
    assert data["classification_provider"] == "mock"
    assert data["extraction_provider"] == "mock"
    assert data["draft_provider"] == "mock"
    assert data["ticket_preview"]["order_id"] == "ORD-1001"
    assert data["ticket_preview"]["category"] == "delivery_delay"
    assert data["ticket_preview"]["customer_message"].startswith("My order ORD-1001")
    assert data["created_ticket"] is None
    assert [e["stage"] for e in data["trace"]] == [
        "request_validation", "intent_classification", "workflow_dispatch",
        "ticket_extraction", "order_discovery", "ticket_validation", "ticket_draft",
        "ticket_draft_storage",
    ]
    with sqlite3.connect(tmp_path / "tickets.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM ticket_drafts").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 0


def test_confirm_then_retry_is_idempotent(tmp_path):
    pending = draft()
    draft_id = pending["ticket_preview"]["draft_id"]
    payload = {"ticket_action": "confirm", "ticket_draft_id": draft_id}
    first = send("Confirm ticket", **payload).json()
    second = send("Confirm ticket", **payload).json()
    assert first["status"] == second["status"] == "ticket_created"
    assert first["created_ticket"]["ticket_id"] == second["created_ticket"]["ticket_id"]
    assert first["created_ticket"]["status"] == "open"
    assert first["intent"] == "support_ticket"
    assert first["classification_provider"] is None
    assert any(x["stage"] == "ticket_confirmation" for x in first["trace"])
    with sqlite3.connect(tmp_path / "tickets.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 1
    # A new repository instance can still read persisted data.
    assert TicketStore(tmp_path / "tickets.sqlite3").confirm(draft_id).ticket_id == first["created_ticket"]["ticket_id"]


def test_cancel_prevents_creation(tmp_path):
    pending = draft()
    draft_id = pending["ticket_preview"]["draft_id"]
    data = send("Cancel ticket", ticket_action="cancel", ticket_draft_id=draft_id).json()
    assert data["status"] == "ticket_cancelled"
    cannot_confirm = send("Confirm ticket", ticket_action="confirm", ticket_draft_id=draft_id).json()
    assert cannot_confirm["status"] == "needs_clarification"
    with sqlite3.connect(tmp_path / "tickets.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 0


def test_missing_issue_information_asks_for_clarification(tmp_path):
    data = draft("Please open a support ticket for ORD-1001.")
    assert data["status"] == "needs_clarification"
    assert data["ticket_preview"] is None


def test_missing_order_id_and_unknown_order():
    missing = draft("My parcel is delayed. Please open a support ticket.")
    assert missing["status"] == "ticket_awaiting_order_selection"
    assert missing["order_selection"]["candidates"]
    unknown = draft("My order ORD-9999 is delayed. Please create a ticket.")
    assert unknown["status"] == "needs_clarification"


def test_existing_synthetic_order_context_can_fill_missing_id():
    data = draft("My delivery is delayed. Please create a ticket.",
                 context_order_id="ORD-1003")
    assert data["status"] == "ticket_awaiting_confirmation"
    assert data["order_id"] == "ORD-1003"


def test_two_orders_prepare_separate_drafts_but_never_create_tickets(tmp_path):
    data = draft("Please create a ticket: ORD-1001 and ORD-1002 are delayed.")
    assert data["status"] == "ticket_awaiting_confirmation"
    assert {d["order_id"] for d in data["ticket_previews"]} == {"ORD-1001", "ORD-1002"}
    with sqlite3.connect(tmp_path / "tickets.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 0


def test_unverified_model_supplied_order_id_is_rejected(tmp_path):
    provider = Mock()
    provider.generate.side_effect = [
        '{"intent":"support_ticket","order_id":"ORD-1001","confidence":0.98}',
        '{"category":"delivery_delay","order_id":"ORD-9999","summary":"Order is delayed for support","product_name":null,"issue_evidence":"delayed","order_related":true,"purchase_reference":null}',
    ]
    router = ModelRouter("hybrid", providers={"cloudflare": provider})
    result = answer_chat(
        ChatRequest(message="My order ORD-1001 is delayed. Please create a ticket."),
        tools=SyntheticOrderTools(), router=router,
        ticket_store=TicketStore(tmp_path / "tickets.sqlite3"),
    )
    assert result.status == "needs_clarification"
    assert result.ticket_preview is None
    assert provider.generate.call_count == 2


def test_hosted_model_two_prompt_steps_use_cloudflare_in_hybrid(tmp_path):
    provider = Mock()
    provider.generate.side_effect = [
        '{"intent":"support_ticket","order_id":"ORD-1001","confidence":0.98}',
        '{"category":"delivery_delay","order_id":"ORD-1001","summary":"Delivery is delayed","product_name":null,"issue_evidence":"delayed","order_related":true,"purchase_reference":null}',
        '{"subject":"Complaint regarding delayed order ORD-1001"}',
    ]
    router = ModelRouter("hybrid", providers={"cloudflare": provider})
    result = answer_chat(
        ChatRequest(message="My order ORD-1001 is delayed. Please create a ticket."),
        tools=SyntheticOrderTools(), router=router,
        ticket_store=TicketStore(tmp_path / "tickets.sqlite3"),
    )
    assert result.status == "ticket_awaiting_confirmation"
    assert result.ticket_preview.subject == "Complaint regarding delayed order ORD-1001"
    assert result.extraction_provider == "cloudflare"
    assert result.draft_provider == "cloudflare"
    assert provider.generate.call_count == 3
    with sqlite3.connect(tmp_path / "tickets.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 0


def test_invalid_extraction_json_does_not_create_draft(tmp_path):
    provider = Mock()
    provider.generate.side_effect = [
        '{"intent":"support_ticket","order_id":"ORD-1001","confidence":0.98}',
        '{"oops":"unexpected"}',
    ]
    result = answer_chat(
        ChatRequest(message="My order ORD-1001 is delayed. Please open a ticket."),
        tools=SyntheticOrderTools(),
        router=ModelRouter("hybrid", providers={"cloudflare": provider}),
        ticket_store=TicketStore(tmp_path / "tickets.sqlite3"),
    )
    assert result.status == "needs_clarification"
    assert result.ticket_preview is None
    assert result.trace[-1].stage == "ticket_extraction"
    assert result.trace[-1].outcome == "error"


def test_invalid_draft_json_does_not_create_ticket(tmp_path):
    provider = Mock()
    provider.generate.side_effect = [
        '{"intent":"support_ticket","order_id":"ORD-1001","confidence":0.98}',
        '{"category":"delivery_delay","order_id":"ORD-1001","summary":"Delivery is delayed","product_name":null,"issue_evidence":"delayed","order_related":true,"purchase_reference":null}',
        'not-json',
    ]
    result = answer_chat(
        ChatRequest(message="My order ORD-1001 is delayed. Please open a ticket."),
        tools=SyntheticOrderTools(),
        router=ModelRouter("hybrid", providers={"cloudflare": provider}),
        ticket_store=TicketStore(tmp_path / "tickets.sqlite3"),
    )
    assert result.status == "needs_clarification"
    assert result.ticket_preview is None


def test_unconfigured_provider_never_falls_back_to_paid_model(tmp_path):
    from agentdesk.llm.providers import ProviderError
    provider = Mock()
    provider.generate.side_effect = [
        '{"intent":"support_ticket","order_id":"ORD-1001","confidence":0.98}',
        ProviderError("Cloudflare unavailable"),
    ]
    result = answer_chat(
        ChatRequest(message="My order ORD-1001 is delayed. Please open a ticket."),
        tools=SyntheticOrderTools(),
        router=ModelRouter("hybrid", providers={"cloudflare": provider}),
        ticket_store=TicketStore(tmp_path / "tickets.sqlite3"),
    )
    assert result.status == "model_unavailable"
    assert result.ticket_preview is None
    assert provider.generate.call_count == 2


def test_invalid_ticket_action_requires_draft_id():
    data = send("Confirm ticket", ticket_action="confirm").json()
    assert data["status"] == "needs_clarification"
    assert send("Confirm ticket", ticket_action="confirm", ticket_draft_id="bad").status_code == 422
    unknown = send("Confirm ticket", ticket_action="confirm", ticket_draft_id=str(uuid4())).json()
    assert unknown["status"] == "needs_clarification"


def test_expired_draft_cannot_be_confirmed(monkeypatch, tmp_path):
    import agentdesk.tickets.store as store_module
    store = TicketStore(tmp_path / "tickets.sqlite3")
    pending = store.save_draft(
        order_id="ORD-1001", category="delivery_delay",
        subject="Delayed shipment needs investigation",
        customer_message="My order ORD-1001 is delayed.",
    )
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE ticket_drafts SET created_at=0 WHERE draft_id=?", (pending.draft_id,))
    with pytest.raises(DraftUnavailable):
        store.confirm(pending.draft_id)


def test_shipment_path_remains_unchanged():
    result = send("Why is ORD-1001 delayed?").json()
    assert result["intent"] == "shipment_investigation"
    assert result["status"] == "draft_ready"
    assert result["ticket_preview"] is None
    assert result["evidence"]["source"] == "carrier"
