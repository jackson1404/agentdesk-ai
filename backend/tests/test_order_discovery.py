import sqlite3
from datetime import date, timedelta
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from agentdesk.api import app
from agentdesk.chat.schemas import ChatRequest
from agentdesk.chat.service import answer_chat
from agentdesk.llm.router import ModelRouter
from agentdesk.tickets.discovery import discover
from agentdesk.tickets.schemas import TicketExtraction
from agentdesk.tickets.store import TicketStore
from agentdesk.tools.synthetic import SyntheticOrderTools

client = TestClient(app)


@pytest.fixture(autouse=True)
def configure(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_MODE", "mock")
    monkeypatch.setenv("TICKET_DB_PATH", str(tmp_path / "tickets.sqlite3"))


def send(message, **kwargs):
    response = client.post("/api/chat", json={"message": message, **kwargs})
    assert response.status_code == 200
    return response.json()


def choose(selection, item):
    return send("Select purchase", order_selection_id=selection["selection_id"], selected_item_id=item)


def confirm(draft):
    return send("Confirm ticket", ticket_action="confirm", ticket_draft_id=draft["draft_id"])


def test_ambiguous_product_selection_then_confirm(tmp_path):
    message = "My Sony headphones are broken. Please create a ticket."
    result = send(message)
    assert result["status"] == "ticket_awaiting_order_selection"
    selection = result["order_selection"]
    assert {c["order_id"] for c in selection["candidates"]} == {"ORD-1001", "ORD-1003"}
    assert result["draft_provider"] is None
    with sqlite3.connect(tmp_path / "tickets.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM tickets").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM ticket_drafts").fetchone() == (0,)
    # Reject an item that wasn't returned; do not consume the real selection.
    assert choose(selection, "ORD-1002-1")["status"] == "needs_clarification"
    result = choose(selection, "ORD-1003-1")
    assert result["status"] == "ticket_awaiting_confirmation"
    assert result["classification_provider"] is None
    draft = result["ticket_preview"]
    assert draft["customer_message"] == message
    assert draft["item_id"] == "ORD-1003-1"
    assert draft["product_name"] == "Sony WH-1000XM5 Headphones"
    assert choose(selection, "ORD-1003-1")["status"] == "needs_clarification"
    ticket = confirm(draft)["created_ticket"]
    assert ticket["item_id"] == draft["item_id"]
    assert confirm(draft)["created_ticket"] == ticket


def test_unique_partial_name_overrides_old_context():
    response = send("My Logitech mouse is broken. Create a ticket.", context_order_id="ORD-1001")
    assert [c["order_id"] for c in response["order_selection"]["candidates"]] == ["ORD-1002"]


def test_exact_date_and_latest_and_multiple_items():
    day = (date.today() - timedelta(days=5)).isoformat()
    response = send(f"My Sony headphones purchased {day} are broken. Create a ticket.")
    assert [c["order_id"] for c in response["order_selection"]["candidates"]] == ["ORD-1003"]
    latest = send("My latest order has a missing item. Create a ticket.")
    assert {c["item_id"] for c in latest["order_selection"]["candidates"]} == {"ORD-1005-1", "ORD-1005-2"}
    exact = send("ORD-1005 has a missing item. Create a ticket.")
    assert len(exact["order_selection"]["candidates"]) == 2


def test_general_support_does_not_inherit_old_order():
    response = send("I cannot log into my account. Please create a ticket.", context_order_id="ORD-1001")
    assert response["status"] == "ticket_awaiting_confirmation"
    assert response["ticket_preview"]["order_id"] is None
    ticket = confirm(response["ticket_preview"])["created_ticket"]
    assert ticket["order_id"] is None and ticket["item_id"] is None


def test_unknown_product_and_bad_date():
    assert send("My toaster is broken. Create a ticket.")["status"] == "needs_clarification"
    assert send("My laptop from 2026-99-99 is broken. Create a ticket.")["status"] == "needs_clarification"


def test_expired_selection(tmp_path):
    selection = send("My package is delayed. Create a ticket.")["order_selection"]
    with sqlite3.connect(tmp_path / "tickets.sqlite3") as db:
        db.execute("UPDATE pending_order_selections SET created_at=0")
    assert choose(selection, selection["candidates"][0]["item_id"])["status"] == "needs_clarification"


def test_search_is_scoped_and_calendar_period_is_deterministic():
    tools = SyntheticOrderTools()
    tools.orders["ORD-1003"]["customer_id"] = "OTHER-CUSTOMER"
    extraction = TicketExtraction(category="damaged_item", summary="Headphones broken", product_name="Sony headphones")
    candidates = discover(tools, extraction, "My Sony headphones are broken", today=date(2026, 12, 20))
    assert [c.order_id for c in candidates] == ["ORD-1001"]
    assert discover(tools, extraction, "My Sony headphones are broken", order_id="ORD-1003") == []
    extraction.purchase_period = "last week"
    candidates = discover(tools, extraction, "My Sony headphones from last week are broken", today=date(2026, 12, 20))
    assert [c.order_id for c in candidates] == ["ORD-1001"]


def test_hybrid_prompt_chain_waits_for_selection(tmp_path):
    provider = Mock()
    provider.generate.side_effect = [
        '{"intent":"support_ticket","order_id":null,"confidence":0.99}',
        '{"category":"damaged_item","order_id":null,"summary":"Broken headphones","product_name":"Sony headphones","purchase_period":null}',
        '{"subject":"Broken Sony headphones complaint"}',
    ]
    router = ModelRouter("hybrid", {"cloudflare": provider})
    tools = SyntheticOrderTools()
    store = TicketStore(tmp_path / "tickets.sqlite3")
    response = answer_chat(ChatRequest(message="My Sony headphones are broken. Create a ticket."), tools, router, store)
    assert response.status == "ticket_awaiting_order_selection"
    assert provider.generate.call_count == 2
    result = answer_chat(ChatRequest(message="Select purchase", order_selection_id=response.order_selection.selection_id,
                                      selected_item_id="ORD-1003-1"), tools, router, store)
    assert result.status == "ticket_awaiting_confirmation"
    assert result.draft_provider == "cloudflare"
    assert provider.generate.call_count == 3
    assert "ORD-1003" in str(provider.generate.call_args)


def test_existing_m2_database_migrates_without_data_loss(tmp_path):
    path = tmp_path / "old.sqlite3"
    with sqlite3.connect(path) as db:
        db.executescript("""
        CREATE TABLE ticket_drafts (draft_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, category TEXT NOT NULL,
          subject TEXT NOT NULL, customer_message TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', created_at INTEGER NOT NULL, ticket_id TEXT);
        CREATE TABLE tickets (ticket_id TEXT PRIMARY KEY, draft_id TEXT NOT NULL UNIQUE, order_id TEXT NOT NULL,
          category TEXT NOT NULL, subject TEXT NOT NULL, customer_message TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open', created_at INTEGER NOT NULL);
        INSERT INTO ticket_drafts VALUES ('draft-old','ORD-1001','delivery_delay','Delayed order','Original message','confirmed',0,'TKT-OLD');
        INSERT INTO tickets VALUES ('TKT-OLD','draft-old','ORD-1001','delivery_delay','Delayed order','Original message','open',0);
        """)
    store = TicketStore(path)
    assert store.confirm("draft-old").ticket_id == "TKT-OLD"
    preview = store.save_draft(order_id=None, category="general_support", subject="Account issue", customer_message="Login failed")
    assert store.confirm(preview.draft_id).order_id is None
