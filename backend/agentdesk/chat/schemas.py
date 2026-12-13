"""Validated HTTP and LLM contracts for the unified chat milestone."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from agentdesk.schemas import ShipmentEvidence

Intent = Literal["shipment_investigation", "support_ticket", "return_request", "general", "unknown"]
ChatStatus = Literal[
    "draft_ready", "needs_clarification", "needs_review", "timeout_error",
    "model_unavailable", "not_implemented",
]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    # Stateless continuity for synthetic demo orders only; never trust as authorization.
    context_order_id: str | None = Field(
        default=None, pattern=r"^ORD-[A-Za-z0-9-]+$", max_length=32
    )

    @field_validator("message")
    @classmethod
    def nonempty_message(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("Message must not be empty")
        return clean


class IntentClassification(BaseModel):
    """Strictly validated untrusted classifier output."""

    model_config = ConfigDict(extra="forbid")

    intent: Intent
    order_id: str | None = Field(
        default=None, pattern=r"^ORD-[A-Za-z0-9-]+$", max_length=32
    )
    confidence: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)


class TraceEvent(BaseModel):
    stage: str
    outcome: Literal["success", "error", "skipped", "info"]
    detail: str
    provider: str | None = None


class ChatResponse(BaseModel):
    request_id: str
    status: ChatStatus
    answer: str
    intent: Intent
    order_id: str | None = None
    classification_provider: str | None = None
    draft_provider: str | None = None
    is_ai_draft: bool = False
    review_required: bool = False
    evidence: ShipmentEvidence | None = None
    trace: list[TraceEvent] = Field(default_factory=list)
