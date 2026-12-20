"""Customer-scoped purchase lookup using validated structured search criteria."""
from dataclasses import dataclass
from datetime import date, timedelta
import unicodedata

from agentdesk.tickets.schemas import OrderCandidate, PurchaseReference
from agentdesk.tools.synthetic import SyntheticOrderTools

DEMO_CUSTOMER = "DEMO-CUSTOMER"


def normalized(value: str) -> str:
    """Normalize text for product lookup, including Unicode letters."""
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join("".join(c if c.isalnum() else " " for c in value).split())


def literal_evidence(value: str, message: str) -> bool:
    """Exact quoted evidence, tolerant only of case and whitespace."""
    quote = " ".join(value.casefold().split())
    return bool(quote) and quote in " ".join(message.casefold().split())


@dataclass(frozen=True)
class OrderSearch:
    order_id: str | None
    product_name: str | None
    reference: PurchaseReference | None


def reference_bounds(reference: PurchaseReference | None, today: date) -> tuple[date, date] | None:
    """Resolve bounded calendar operations against the backend's date."""
    if reference is None or reference.kind in ("latest_order", "latest_matching"):
        return None
    kind = reference.kind
    if kind == "ambiguous":
        raise ValueError("Please specify which purchase date or period you mean.")
    if kind == "days_ago":
        day = today - timedelta(days=reference.days)
        bounds = (day, day)
    elif kind == "past_days":
        bounds = (today - timedelta(days=reference.days), today)
    elif kind in ("last_week", "this_week"):
        monday = today - timedelta(days=today.weekday())
        bounds = (monday - timedelta(days=7), monday - timedelta(days=1)) if kind == "last_week" else (monday, today)
    elif kind == "last_weekday":
        day = today - timedelta(days=(today.weekday() - reference.weekday) % 7 or 7)
        bounds = (day, day)
    else:  # validated date_range
        bounds = (date.fromisoformat(reference.date_from), date.fromisoformat(reference.date_to))
    if bounds[1] > today:
        raise ValueError("Purchase dates cannot be in the future.")
    if today - bounds[0] > timedelta(days=3650):
        raise ValueError("Please use a purchase date within the past ten years.")
    return bounds


def discover(tools: SyntheticOrderTools, search: OrderSearch, today: date | None = None) -> list[OrderCandidate]:
    """Never invent purchases; search only trusted records for the demo customer."""
    today = today or date.today()
    product = normalized(search.product_name or "")
    bounds = reference_bounds(search.reference, today)
    kind = search.reference.kind if search.reference else None

    orders = [(oid, record) for oid, record in tools.orders.items()
              if record.get("customer_id") == DEMO_CUSTOMER]
    # Keep all tied orders; dates do not establish an ordering within a day.
    if kind == "latest_order" and orders:
        newest = min(record["purchase_days_ago"] for _, record in orders)
        orders = [(oid, record) for oid, record in orders if record["purchase_days_ago"] == newest]
    matches = []
    for oid, record in orders:
        if search.order_id and oid != search.order_id:
            continue
        purchased = today - timedelta(days=record["purchase_days_ago"])
        if bounds and not bounds[0] <= purchased <= bounds[1]:
            continue
        for item in record["items"]:
            names = [normalized(name) for name in (item["product_name"], *item.get("aliases", []))]
            if product and not any(" " + product + " " in " " + name + " " for name in names):
                continue
            matches.append(OrderCandidate(
                order_id=oid, item_id=item["item_id"], product_name=item["product_name"],
                purchase_date=purchased.isoformat(), order_status=record["status"],
            ))
    matches.sort(key=lambda candidate: (candidate.purchase_date, candidate.order_id, candidate.item_id), reverse=True)
    if kind == "latest_matching" and matches:
        matches = [candidate for candidate in matches if candidate.purchase_date == matches[0].purchase_date]
    return matches
