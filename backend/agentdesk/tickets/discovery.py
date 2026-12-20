"""Deterministic customer-scoped search over synthetic purchased items."""
import re
from datetime import date, timedelta

from agentdesk.tickets.schemas import OrderCandidate, TicketExtraction
from agentdesk.tools.synthetic import SyntheticOrderTools

DEMO_CUSTOMER = "DEMO-CUSTOMER"
DATE_PATTERN = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|last week|this week|today|yesterday|(?:last|past) \d{1,2} days)\b", re.I)
LATEST_PATTERN = re.compile(r"\b(?:latest|most recent|last) (?:order|purchase)\b", re.I)


def normalized(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.lower()))


def literal_product(message: str, tools: SyntheticOrderTools) -> str | None:
    """Mock mode: extract known aliases from text, longest match first."""
    text = " " + normalized(message) + " "
    candidates = {
        normalized(alias)
        for order in tools.orders.values()
        for item in order.get("items", [])
        for alias in [item["product_name"], *item.get("aliases", []), *[token for token in normalized(item["product_name"]).split() if len(token) >= 4]]
        if normalized(alias) and (" " + normalized(alias) + " ") in text
    }
    return max(candidates, key=lambda x: (len(x), x), default=None)


def date_bounds(value: str, today: date) -> tuple[date, date]:
    value = value.lower()
    if value == "today":
        return today, today
    if value == "yesterday":
        yesterday = today - timedelta(days=1)
        return yesterday, yesterday
    if value in ("last week", "this week"):
        monday = today - timedelta(days=today.weekday())
        return (monday - timedelta(days=7), monday - timedelta(days=1)) if value == "last week" else (monday, today)
    match = re.fullmatch(r"(?:last|past) (\d{1,2}) days", value)
    if match:
        return today - timedelta(days=int(match[1])), today
    exact = date.fromisoformat(value)
    return exact, exact


def discover(tools: SyntheticOrderTools, extraction: TicketExtraction, message: str,
             order_id: str | None = None, today: date | None = None) -> list[OrderCandidate]:
    today = today or date.today()
    product = normalized(extraction.product_name or "")
    # Only literal search terms from the customer may constrain the search.
    if product and (" " + product + " ") not in (" " + normalized(message) + " "):
        raise ValueError("Please repeat the product name you are referring to.")
    # Support bounded calendar expressions even when the hosted extractor omits them.
    literal_dates = list(dict.fromkeys(m.group(0).lower() for m in DATE_PATTERN.finditer(message)))
    if len(literal_dates) > 1:
        raise ValueError("Please provide just one purchase date or period.")
    period = extraction.purchase_period
    if period and period.lower() not in literal_dates:
        raise ValueError("Please give a purchase date as YYYY-MM-DD, last week, or past N days.")
    bounds = date_bounds(period or literal_dates[0], today) if period or literal_dates else None
    latest = bool(LATEST_PATTERN.search(message))
    matches = []
    for oid, record in tools.orders.items():
        if record.get("customer_id") != DEMO_CUSTOMER or (order_id and oid != order_id):
            continue
        purchased = today - timedelta(days=record["purchase_days_ago"])
        if bounds and not bounds[0] <= purchased <= bounds[1]:
            continue
        for item in record["items"]:
            names = [normalized(x) for x in (item["product_name"], *item.get("aliases", []))]
            if product and not any(" " + product + " " in " " + name + " " for name in names):
                continue
            matches.append(OrderCandidate(order_id=oid, item_id=item["item_id"], product_name=item["product_name"],
                                          purchase_date=purchased.isoformat(), order_status=record["status"]))
    matches.sort(key=lambda c: (c.purchase_date, c.order_id, c.item_id), reverse=True)
    if latest and matches:
        matches = [candidate for candidate in matches if candidate.order_id == matches[0].order_id]
    return matches
