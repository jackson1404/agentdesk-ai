"""Strict extraction/drafting contracts and user-facing ticket preview."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TicketCategory = Literal["delivery_delay", "damaged_item", "missing_item", "general_support"]


class TicketExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: TicketCategory
    order_id: str | None = Field(default=None, pattern=r"^ORD-[A-Za-z0-9-]+$", max_length=32)
    product_name: str | None = Field(default=None, min_length=1, max_length=120)
    purchase_period: str | None = Field(default=None, min_length=1, max_length=40)
    summary: str = Field(min_length=8, max_length=140)


class TicketSubjectDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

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
