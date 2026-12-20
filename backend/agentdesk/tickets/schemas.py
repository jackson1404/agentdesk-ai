"""Strict extraction/drafting contracts and user-facing ticket preview."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

TicketCategory = Literal["delivery_delay", "damaged_item", "missing_item", "general_support"]


class TicketDraftContext(BaseModel):
    """Only the already-validated information needed to resume drafting."""
    category: TicketCategory
    summary: str = Field(min_length=8, max_length=140)


class PurchaseReference(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: Literal["latest_order", "latest_matching", "days_ago", "past_days",
                  "last_week", "this_week", "last_weekday", "date_range", "ambiguous"]
    evidence: str = Field(min_length=1, max_length=200)
    days: int | None = Field(default=None, strict=True, ge=0, le=3650)
    weekday: int | None = Field(default=None, strict=True, ge=0, le=6)
    date_from: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    date_to: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")

    @model_validator(mode="after")
    def validate_parameters(self):
        present = {field for field in ("days", "weekday", "date_from", "date_to")
                   if getattr(self, field) is not None}
        expected = {
            "days_ago": {"days"}, "past_days": {"days"},
            "last_weekday": {"weekday"}, "date_range": {"date_from", "date_to"},
        }.get(self.kind, set())
        if present != expected:
            raise ValueError("Purchase reference parameters do not match its kind")
        if self.kind == "date_range":
            if date.fromisoformat(self.date_from) > date.fromisoformat(self.date_to):
                raise ValueError("Purchase date range is reversed")
        return self


class TicketExtraction(TicketDraftContext):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    order_id: str | None = Field(pattern=r"^ORD-[A-Za-z0-9-]+$", max_length=32)
    product_name: str | None = Field(min_length=1, max_length=120)
    issue_evidence: str | None = Field(min_length=1, max_length=500)
    order_related: StrictBool
    purchase_reference: PurchaseReference | None


class TicketSubjectDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    subject: str = Field(min_length=8, max_length=120)


class TicketPreview(BaseModel):
    draft_id: str
    order_id: str | None = None
    item_id: str | None = None
    product_name: str | None = None
    category: TicketCategory
    subject: str
    customer_message: str
    status: Literal["pending_confirmation"] = "pending_confirmation"


class TicketResult(BaseModel):
    ticket_id: str
    order_id: str | None = None
    item_id: str | None = None
    product_name: str | None = None
    category: TicketCategory
    subject: str
    customer_message: str
    status: Literal["open"] = "open"


class OrderCandidate(BaseModel):
    order_id: str
    item_id: str
    product_name: str
    purchase_date: str
    order_status: str


class OrderSelection(BaseModel):
    selection_id: str
    candidates: list[OrderCandidate]
