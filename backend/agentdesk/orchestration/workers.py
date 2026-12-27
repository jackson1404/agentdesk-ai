"""Reusable worker adapters. Business data, not LLM output, resolves purchase IDs."""
import os
from datetime import date

from agentdesk.orchestration.schemas import LookupTask, ShipmentTask, PolicyTask, SupportTask, TaskResult
from agentdesk.rag.ingestion import load_chunks
from agentdesk.rag.hybrid import configured_policy
from agentdesk.services.shipment import investigate_shipment
from agentdesk.chat.intent import explicit_order_ids
from agentdesk.tickets.discovery import DEMO_CUSTOMER, OrderSearch, discover, literal_evidence
from agentdesk.tickets.extraction import extract_ticket
from agentdesk.tickets.service import finish_ticket_draft
from agentdesk.tickets.validation import validate_extraction
from agentdesk.tickets.schemas import TicketDraftContext
from agentdesk.tickets.store import TicketStore


def result(task, status, summary, **kwargs):
    return TaskResult(task_id=task.id, kind=task.kind, status=status, summary=summary, **kwargs)


def owned_item(tools, candidate):
    order = tools.get_order(candidate.order_id)
    return bool(order and order.get("customer_id") == DEMO_CUSTOMER and
                any(item["item_id"] == candidate.item_id and item["product_name"] == candidate.product_name
                    for item in order.get("items", [])))


def lookup(task: LookupTask, tools, context_id, **_):
    # A browser hint is not authorization, and never overrides explicit search criteria.
    oid = task.order_id.upper() if task.order_id else None
    if not (oid or task.product or task.reference) and task.scope != "all_orders":
        oid = context_id.upper() if context_id else None
    try:
        candidates = discover(tools, OrderSearch(oid, task.product, task.reference))
    except ValueError as exc:
        return result(task, "clarification", str(exc))
    if task.scope != "item":
        candidates = list({c.order_id: c for c in reversed(candidates)}.values())[::-1]
    if not candidates:
        return result(task, "clarification", f"No matching demo purchase for {task.product or oid or 'your order'}. Please clarify.")
    if len(candidates) > 20:
        return result(task, "clarification", "Too many matching purchases. Narrow the product or date.")
    if len(candidates) > 1 and task.scope != "all_orders":
        return result(task, "clarification", f"Choose the purchase for {task.product or oid or 'your order'}.", candidates=candidates)
    return result(task, "success", "Verified matching purchase(s).", candidates=candidates)


def shipment(task: ShipmentTask, tools, results, **_):
    candidates = results[task.lookup_id].candidates
    lines, evidence = [], []
    for c in candidates:
        if not owned_item(tools, c):
            return result(task, "error", "The selected purchase is no longer available.")
        order = tools.get_order(c.order_id)
        line = f"{c.product_name} ({c.order_id}): {order['status']}."
        if task.investigate_delay:
            record = investigate_shipment(c.order_id, tools.get_order, tools.get_carrier, tools.get_warehouse)
            evidence.append(record)
            if record.status == "resolved":
                line += f" Verified delay reason: {record.delay_reason} ({record.source})."
            else:
                line += " No verified delay reason is available."
        lines.append(line)
    status = "timeout" if any(e.status == "timeout_error" for e in evidence) else (
        "error" if any(e.status != "resolved" for e in evidence) else "success")
    return result(task, status, "\n".join(lines), candidates=candidates, shipment_evidence=evidence)


def policy(task: PolicyTask, **_):
    mode = os.getenv("POLICY_MODE", "json")
    diagnostics = None
    providers = {}
    if mode == "json":
        # Explicit offline mode: read the same approved, versioned source corpus as RAG.
        sections = [c for c in load_chunks() if c.category == task.category]
    elif mode == "rag":
        retrieved = configured_policy(task.evidence, task.category, scope=task.scope)
        sections, diagnostics = retrieved.sections, retrieved.diagnostics
        providers = {k: v for k, v in {"embedding": diagnostics.embedding_model,
                     "reranker": diagnostics.reranker_model}.items() if v}
        if not sections:
            return result(task, "timeout" if retrieved.timed_out else "error",
                          "No verified relevant policy evidence is available.",
                          retrieval_mode=mode, retrieval_diagnostics=diagnostics, providers=providers)
    else:
        raise ValueError("Unsupported policy mode")
    if not sections:
        return result(task, "error", "No verified relevant policy evidence is available.")
    summary = "\n".join(f"{c.title}: {c.content} [{c.policy_id} v{c.version}]" for c in sections)
    return result(task, "success", summary, policy_sections=sections, retrieval_mode=mode,
                  providers=providers, retrieval_diagnostics=diagnostics)


def support(task: SupportTask, tools, results, router, store: TicketStore, **_):
    candidate = None
    if task.lookup_id:
        candidates = results[task.lookup_id].candidates
        if len(candidates) != 1 or not owned_item(tools, candidates[0]):
            return result(task, "clarification", "Please select one valid purchase for the support issue.")
        candidate = candidates[0]
    extraction, extraction_provider = extract_ticket(task.evidence, router, tools, date.today())
    if not extraction.issue_evidence or not literal_evidence(extraction.issue_evidence, task.evidence):
        return result(task, "clarification", "Please describe the actual problem before drafting a ticket.")
    if extraction.order_id and extraction.order_id.upper() not in explicit_order_ids(task.evidence):
        return result(task, "clarification", "The model supplied an unverified order ID.")
    if extraction.product_name and not literal_evidence(extraction.product_name, task.evidence):
        return result(task, "clarification", "The model supplied an unverified product.")
    if extraction.purchase_reference and not literal_evidence(extraction.purchase_reference.evidence, task.evidence):
        return result(task, "clarification", "The model supplied an unverified purchase reference.")
    if candidate is None:
        if validate_extraction(extraction, task.evidence, None) is not None:
            return result(task, "clarification", "Please identify the affected purchase.")
    elif not extraction.order_related:
        return result(task, "clarification", "Please clarify how the issue relates to the selected item.")
    # Use the already verified candidate, never an extracted ID. Reuse M2 draft + confirmation.
    outcome = finish_ticket_draft(task.evidence, TicketDraftContext(category=extraction.category, summary=extraction.summary),
                      candidate.order_id if candidate else None, candidate, router, store, [])
    return result(task, "success" if outcome.preview else "error", outcome.answer,
                  ticket_preview=outcome.preview, providers={"extraction": extraction_provider,
                  **({"draft": outcome.draft_provider} if outcome.draft_provider else {})})


WORKERS = {"lookup": lookup, "shipment": shipment, "policy": policy, "support": support}
