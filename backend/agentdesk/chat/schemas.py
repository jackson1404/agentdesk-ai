"""Validated HTTP and LLM contracts for the unified chat milestone."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from agentdesk.orchestration.schemas import Plan, TaskResult, PendingSelection
from agentdesk.schemas import PolicyEvidence, ShipmentEvidence
from agentdesk.tickets.schemas import OrderSelection, TicketPreview, TicketResult

Intent = Literal["shipment_investigation", "support_ticket", "return_request", "general", "unknown", "orchestration"]
ChatStatus = Literal[
    "draft_ready", "partial_result", "needs_clarification", "needs_review", "timeout_error",
    "model_unavailable", "not_implemented", "ticket_awaiting_confirmation", "ticket_created", "ticket_cancelled", "ticket_awaiting_order_selection",
]


class ChatRequest(BaseModel):
    orchestration_token: str | None = Field(default=None, pattern=r"^[0-9a-f-]{36}$", max_length=36)
    orchestration_task_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{1,32}$")
    orchestration_item_id: str | None = Field(default=None, pattern=r"^ORD-[A-Za-z0-9-]+$", max_length=48)
    order_selection_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", max_length=36)
    selected_item_id: str | None = Field(default=None, pattern=r"^ORD-[A-Za-z0-9-]+$", max_length=48)
    ticket_action: Literal["confirm", "cancel"] | None = None
    ticket_draft_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", max_length=36)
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
    parallel_group: str | None = None
    worker: str | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    task_id: str | None = None
    dependencies: list[str] = Field(default_factory=list)


class ChatResponse(BaseModel):
    request_id: str
    status: ChatStatus
    answer: str
    intent: Intent
    order_id: str | None = None
    classification_provider: str | None = None
    draft_provider: str | None = None
    extraction_provider: str | None = None
    order_selection: OrderSelection | None = None
    ticket_preview: TicketPreview | None = None
    created_ticket: TicketResult | None = None
    is_ai_draft: bool = False
    review_required: bool = False
    evidence: ShipmentEvidence | None = None
    policy_evidence: PolicyEvidence | None = None
    trace: list[TraceEvent] = Field(default_factory=list)
    orchestration_provider: str | None = None
    task_plan: Plan | None = None
    task_results: list[TaskResult] = Field(default_factory=list)
    orchestration_token: str | None = None
    pending_selections: list[PendingSelection] = Field(default_factory=list)
    ticket_previews: list[TicketPreview] = Field(default_factory=list)
