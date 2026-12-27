"""Bounded task graph contracts. Dependencies are derived, never executable code."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

from agentdesk.rag.schemas import Category, PolicyChunk, PolicyHit, RetrievalDiagnostics
from agentdesk.schemas import ShipmentEvidence
from agentdesk.tickets.schemas import OrderCandidate, PurchaseReference, TicketPreview

TaskId = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,32}$")]
Quote = Annotated[str, Field(min_length=1, max_length=1000)]


class TaskBase(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: TaskId
    evidence: Quote


class LookupTask(TaskBase):
    kind: Literal["lookup"]
    order_id: str | None = Field(default=None, pattern=r"^ORD-[A-Za-z0-9-]+$", max_length=32)
    product: str | None = Field(default=None, min_length=1, max_length=120)
    reference: PurchaseReference | None = None
    scope: Literal["order", "item", "all_orders"] = "order"


class ShipmentTask(TaskBase):
    kind: Literal["shipment"]
    lookup_id: TaskId
    investigate_delay: bool = False


class PolicyTask(TaskBase):
    kind: Literal["policy"]
    category: Category
    scope: Literal["auto", "general", "specific"] = "auto"


class SupportTask(TaskBase):
    kind: Literal["support"]
    lookup_id: TaskId | None = None


Task = Annotated[LookupTask | ShipmentTask | PolicyTask | SupportTask, Field(discriminator="kind")]


def dependencies(task: Task) -> list[str]:
    return [task.lookup_id] if isinstance(task, (ShipmentTask, SupportTask)) and task.lookup_id else []


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tasks: list[Task] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def validate_graph(self):
        by_id = {task.id: task for task in self.tasks}
        if len(by_id) != len(self.tasks):
            raise ValueError("Duplicate task IDs")
        referenced = set()
        for task in self.tasks:
            for dep in dependencies(task):
                lookup = by_id.get(dep)
                if not isinstance(lookup, LookupTask):
                    raise ValueError("Dependent task must reference an existing lookup")
                if isinstance(task, SupportTask) and lookup.scope != "item":
                    raise ValueError("Order-related support requires an individual item")
                referenced.add(dep)
        if any(isinstance(t, LookupTask) and t.id not in referenced for t in self.tasks):
            raise ValueError("Lookup must have a consumer")
        return self


class TaskResult(BaseModel):
    task_id: TaskId
    kind: Literal["lookup", "shipment", "policy", "support"]
    status: Literal["success", "clarification", "blocked", "error", "timeout"]
    summary: str
    candidates: list[OrderCandidate] = Field(default_factory=list)
    shipment_evidence: list[ShipmentEvidence] = Field(default_factory=list)
    policy_sections: list[PolicyChunk | PolicyHit] = Field(default_factory=list)
    ticket_preview: TicketPreview | None = None
    duration_ms: int = 0
    providers: dict[str, str] = Field(default_factory=dict)
    retrieval_mode: Literal["json", "rag"] | None = None
    retrieval_diagnostics: RetrievalDiagnostics | None = None


class PendingSelection(BaseModel):
    task_id: TaskId
    target: str
    candidates: list[OrderCandidate]
