"""M2.2 contract/workflow tests with fake hosted providers (no real inference)."""
import json
import sqlite3
from datetime import date
from unittest.mock import Mock

import pytest

from agentdesk.chat.schemas import ChatRequest
from agentdesk.chat.service import answer_chat
from agentdesk.llm.router import ModelRouter
from agentdesk.tickets.discovery import OrderSearch, discover, reference_bounds
from agentdesk.tickets.schemas import PurchaseReference
from agentdesk.tickets.service import prepare_ticket
from agentdesk.tickets.store import TicketStore
from agentdesk.tools.synthetic import SyntheticOrderTools

TODAY = date(2026, 12, 20)


def extraction(**changes):
    return {
        "category": "damaged_item", "order_id": None, "product_name": "headphones",
        "summary": "The headphones stopped producing sound",
        "issue_evidence": "stopped producing sound", "order_related": True,
        "purchase_reference": None, **changes,
    }


def run(tmp_path, message, payload, context=None):
    provider = Mock()
    provider.generate.return_value = json.dumps(payload)
    router = ModelRouter("hybrid", {"cloudflare": provider})
    store = TicketStore(tmp_path / "tickets.sqlite3")
    tools = SyntheticOrderTools()
    result = prepare_ticket(message, context, tools, router, store, reference_date=TODAY)
    return result, provider, router, store, tools


@pytest.mark.parametrize(("message", "reference", "expected"), [
    ("The headphones I just bought stopped producing sound.",
     {"kind":"latest_matching", "evidence":"I just bought"}, {"ORD-1003-1"}),
    ("The headphones I bought five days ago stopped producing sound.",
     {"kind":"days_ago", "evidence":"five days ago", "days":5}, {"ORD-1003-1"}),
    ("The headphones I ordered last Tuesday stopped producing sound.",
     {"kind":"last_weekday", "evidence":"last Tuesday", "weekday":1}, {"ORD-1003-1"}),
    ("The headphones I ordered between December 7 and 9 stopped producing sound.",
     {"kind":"date_range", "evidence":"between December 7 and 9", "date_from":"2026-12-07", "date_to":"2026-12-09"}, {"ORD-1001-1"}),
    ("The headphones I ordered within the last fortnight stopped producing sound.",
     {"kind":"past_days", "evidence":"within the last fortnight", "days":14}, {"ORD-1001-1","ORD-1003-1"}),
])
def test_semantic_variants_use_structured_reference(tmp_path, message, reference, expected):
    result, provider, router, store, tools = run(tmp_path, message, extraction(purchase_reference=reference), "ORD-1002")
    assert result.status == "ticket_awaiting_order_selection"
    assert {candidate.item_id for candidate in result.selection.candidates} == expected
    assert provider.generate.call_count == 1
    assert TODAY.isoformat() in provider.generate.call_args.args[1]
    provider.generate.return_value = '{"subject":"Headphones stopped producing sound"}'
    chosen = result.selection.candidates[0]
    draft = answer_chat(ChatRequest(message="Select purchase", order_selection_id=result.selection.selection_id,
                                    selected_item_id=chosen.item_id), tools, router, store)
    assert draft.status == "ticket_awaiting_confirmation"
    assert draft.ticket_preview.customer_message == message
    assert draft.ticket_preview.item_id == chosen.item_id
    assert provider.generate.call_count == 2
    with sqlite3.connect(store.path) as db:
        assert db.execute("SELECT count(*) FROM tickets").fetchone() == (0,)


def test_latest_order_is_not_latest_matching_product(tmp_path):
    message = "The headphones in my newest order stopped producing sound."
    result, provider, *_ = run(tmp_path, message, extraction(
        purchase_reference={"kind":"latest_order","evidence":"my newest order"}))
    assert result.status == "needs_clarification"
    assert provider.generate.call_count == 1


def test_problem_date_is_not_purchase_date(tmp_path):
    message = "My headphones stopped producing sound yesterday."
    result, *_ = run(tmp_path, message, extraction())
    assert {c.item_id for c in result.selection.candidates} == {"ORD-1001-1", "ORD-1003-1"}


@pytest.mark.parametrize("changes", [
    {"issue_evidence":None},
    {"issue_evidence":"message never stated this"},
    {"product_name":"toaster"},
    {"order_id":"ORD-1001"},
    {"order_related":False},
    {"order_related":"true"},
    {"purchase_reference":{"kind":"days_ago","evidence":"invented timing","days":2}},
    {"purchase_reference":{"kind":"days_ago","evidence":"five days ago","days":-5}},
    {"purchase_reference":{"kind":"days_ago","evidence":"five days ago","days":"5"}},
    {"purchase_reference":{"kind":"latest_order","evidence":"five days ago","days":5}},
    {"purchase_reference":{"kind":"date_range","evidence":"five days ago","date_from":"2026-12-22","date_to":"2026-12-21"}},
    {"purchase_reference":{"kind":"date_range","evidence":"five days ago","date_from":"2026-12-21","date_to":"2026-12-21"}},
    {"purchase_reference":{"kind":"ambiguous","evidence":"five days ago"}},
    {"unexpected":"extra"},
])
def test_invalid_or_ambiguous_extraction_stops_before_drafting(tmp_path, changes):
    message = "My headphones bought five days ago stopped producing sound."
    result, provider, _, store, _ = run(tmp_path, message, extraction(**changes))
    assert result.status == "needs_clarification"
    assert result.selection is None and result.preview is None
    assert provider.generate.call_count == 1
    with sqlite3.connect(store.path) as db:
        assert db.execute("SELECT count(*) FROM ticket_drafts").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM pending_order_selections").fetchone() == (0,)


def test_missing_required_live_field_fails_closed(tmp_path):
    payload = extraction()
    del payload["issue_evidence"]
    result, provider, *_ = run(tmp_path, "My headphones stopped producing sound.", payload)
    assert result.status == "needs_clarification"
    assert provider.generate.call_count == 1


def test_general_support_without_keyword_gate(tmp_path):
    message = "Every time I open the settings page it spins forever."
    provider = Mock()
    provider.generate.side_effect = [
        json.dumps(extraction(category="general_support", product_name=None,
                    issue_evidence="it spins forever", order_related=False,
                    summary="Settings page never loads")),
        '{"subject":"Settings page never loads"}',
    ]
    result = prepare_ticket(message, "ORD-1001", SyntheticOrderTools(),
                            ModelRouter("hybrid", {"cloudflare":provider}),
                            TicketStore(tmp_path / "tickets.sqlite3"), reference_date=TODAY)
    assert result.status == "ticket_awaiting_confirmation"
    assert result.preview.order_id is None


def test_latest_same_day_ties_are_not_arbitrarily_discarded():
    tools = SyntheticOrderTools()
    tools.orders["ORD-1001"]["purchase_days_ago"] = 5
    ref = PurchaseReference(kind="latest_matching", evidence="most recent")
    assert {c.order_id for c in discover(tools, OrderSearch(None,"headphones",ref), TODAY)} == {"ORD-1001","ORD-1003"}


def test_last_weekday_is_strictly_prior():
    ref = PurchaseReference(kind="last_weekday", evidence="last Sunday", weekday=6)
    assert reference_bounds(ref, TODAY) == (date(2026,12,13), date(2026,12,13))


def test_m21_pending_selection_remains_usable(tmp_path):
    store = TicketStore(tmp_path / "tickets.sqlite3")
    result = prepare_ticket("My headphones are broken. Create a ticket.", None,
                            SyntheticOrderTools(), ModelRouter("mock"), store)
    selection = result.selection
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE pending_order_selections SET extraction=? WHERE selection_id=?",
                   (json.dumps({"category":"damaged_item","summary":"Broken headphones",
                                "order_id":None,"product_name":"headphones","purchase_period":None}), selection.selection_id))
    resumed = answer_chat(ChatRequest(message="Select purchase", order_selection_id=selection.selection_id,
                                     selected_item_id=selection.candidates[0].item_id),
                          SyntheticOrderTools(), ModelRouter("mock"), store)
    assert resumed.status == "ticket_awaiting_confirmation"


@pytest.mark.parametrize("raw", [
    '{"subject":"First subject","subject":"Other subject"}',
    '{"subject":NaN}',
    '{"subject":"        "}',
    '["A subject"]',
    'Here is the answer: {"subject":"Some subject"}',
])
def test_shared_json_boundary_rejects_invalid_payloads(raw):
    from agentdesk.llm.structured import InvalidStructuredOutput, decode_structured
    from agentdesk.tickets.schemas import TicketSubjectDraft
    with pytest.raises(InvalidStructuredOutput):
        decode_structured(raw, TicketSubjectDraft)
