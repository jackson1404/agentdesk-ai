"""Validated response contracts shared across UI, services and tests."""
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ShipmentEvidence(BaseModel):
    status: Literal["resolved", "needs_review", "timeout_error"]
    order_id: str
    delay_reason: str | None = None
    source: Literal["order", "carrier", "warehouse"] | None = None
    review_required: bool = True
    reason_code: str | None = None
    tool_trace: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_consistency(self) -> "ShipmentEvidence":
        if self.status == "resolved":
            if not self.delay_reason or not self.source or self.review_required:
                raise ValueError("Resolved investigations need evidence and no review flag")
        elif self.delay_reason is not None or self.source is not None or not self.review_required:
            raise ValueError("Unresolved investigations must not contain a verified delay reason")
        return self


class ShipmentAnswer(BaseModel):
    status: Literal["draft_ready", "needs_review", "timeout_error", "model_unavailable"]
    answer: str
    evidence: ShipmentEvidence
    model_route: str | None = None
    is_ai_draft: bool = False
