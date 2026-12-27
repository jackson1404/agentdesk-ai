"""Validated response contracts shared across UI, services and tests."""
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator
from agentdesk.rag.schemas import PolicyHit, PolicyChunk, RetrievalDiagnostics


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


class PolicyEvidence(BaseModel):
    status: Literal["resolved", "needs_review", "timeout_error"]
    topic: Literal["shipment_delay"]
    guidance: list[Annotated[str, Field(min_length=1, max_length=1200)]] = Field(
        default_factory=list, max_length=5,
    )
    escalation_after_days: int | None = Field(default=None, ge=1, le=30)
    source: Literal["synthetic_support_policy", "pgvector"] | None = None
    retrieval_mode: Literal["json", "rag"] = "json"
    embedding_model: str | None = None
    retrieved_chunks: list[PolicyHit | PolicyChunk] = Field(default_factory=list, max_length=5)
    review_required: bool = True
    reason_code: str | None = None
    retrieval_diagnostics: RetrievalDiagnostics | None = None

    @model_validator(mode="after")
    def validate_consistency(self) -> "PolicyEvidence":
        if self.status == "resolved":
            if not self.guidance or not self.source or self.review_required:
                raise ValueError("Resolved policies need guidance, a source and no review flag")
            if self.retrieval_mode == "rag" and (
                self.source != "pgvector" or (not self.embedding_model and not (self.retrieval_diagnostics and self.retrieval_diagnostics.degraded)) or not self.retrieved_chunks
                or self.guidance != [chunk.content for chunk in self.retrieved_chunks]
            ):
                raise ValueError("RAG guidance must be backed by its retrieved policy chunks")
        elif self.guidance or self.source is not None or self.retrieved_chunks or not self.review_required:
            raise ValueError("Unresolved policies must not expose unverified guidance")
        return self


class ShipmentAnswer(BaseModel):
    status: Literal["draft_ready", "needs_review", "timeout_error", "model_unavailable"]
    answer: str
    evidence: ShipmentEvidence
    policy_evidence: PolicyEvidence
    review_required: bool = False
    worker_durations_ms: dict[str, int] = Field(default_factory=dict)
    model_route: str | None = None
    is_ai_draft: bool = False
