"""Ground model proposals and build a trusted, bounded order-search plan."""
from agentdesk.chat.intent import explicit_order_ids
from agentdesk.tickets.discovery import OrderSearch, literal_evidence, normalized
from agentdesk.tickets.schemas import TicketExtraction


def validate_extraction(extraction: TicketExtraction, message: str,
                        context_order_id: str | None) -> OrderSearch | None:
    """Return None for a non-order issue; raise on missing or inconsistent data.

    Evidence checks verify provenance, not semantic correctness. A customer must
    still review inferred purchase candidates and the final draft.
    """
    ids = explicit_order_ids(message)
    if len(ids) > 1:
        raise ValueError("Multiple order IDs found. Please request one ticket per order.")
    if extraction.order_id and extraction.order_id.upper() not in ids:
        raise ValueError("The model supplied an unverified order ID. Please repeat your request.")
    if not extraction.issue_evidence or not literal_evidence(extraction.issue_evidence, message):
        raise ValueError("Please describe the actual problem, not just the request to open a ticket, and include the order if relevant.")
    if extraction.product_name:
        product = normalized(extraction.product_name)
        if not product or " " + product + " " not in " " + normalized(message) + " ":
            raise ValueError("Please repeat the product name you are referring to.")
    reference = extraction.purchase_reference
    if reference and not literal_evidence(reference.evidence, message):
        raise ValueError("Please repeat the purchase date or order reference.")
    if not extraction.order_related:
        if ids or extraction.product_name or reference or extraction.category != "general_support":
            raise ValueError("I couldn't determine whether the complaint concerns an order. Please clarify.")
        return None
    if reference and reference.kind == "latest_matching" and not extraction.product_name:
        raise ValueError("Which product did you purchase most recently?")
    # New explicit search criteria are stronger than the legacy browser hint.
    order_id = ids[0] if ids else (None if extraction.product_name or reference else context_order_id)
    return OrderSearch(order_id, extraction.product_name, reference)
