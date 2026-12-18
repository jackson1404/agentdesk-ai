"""Strict extraction/drafting contracts and user-facing ticket preview."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TicketCategory = Literal["delivery_delay", "damaged_item", "missing_item", "general_support"]


class TicketExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: TicketCategory
    order_id: str | None = Field(default=None, pattern=r"^ORD-[A-Za-z0-9-]+$", max_length=32)
    summary: str = Field(min_length=8, max_length=140)


class TicketSubjectDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str = Field(min_length=8, max_length=120)


class TicketPreview(BaseModel):
    draft_id: str
    order_id: str
    category: TicketCategory
    subject: str
    customer_message: str
    status: Literal["pending_confirmation"] = "pending_confirmation"


class TicketResult(BaseModel):
    ticket_id: str
    order_id: str
    category: TicketCategory
    subject: str
    customer_message: str
    status: Literal["open"] = "open"
