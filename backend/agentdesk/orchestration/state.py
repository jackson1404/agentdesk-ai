"""Short-lived, single-use demo continuation tokens (not real authentication)."""
from dataclasses import dataclass
from datetime import date, timedelta
import re
from threading import Lock
from time import monotonic
from uuid import uuid4

from agentdesk.orchestration.schemas import Plan, TaskResult
from agentdesk.orchestration.workers import owned_item
from agentdesk.tickets.discovery import normalized

TTL_SECONDS = 1800
MAX_RUNS = 128


@dataclass
class PendingRun:
    plan: Plan
    message: str
    context_id: str | None
    results: dict[str, TaskResult]
    expires_at: float


class Continuations:
    def __init__(self):
        self._runs: dict[str, PendingRun] = {}
        self._lock = Lock()

    def _prune(self):
        for key in list(self._runs):
            if self._runs[key].expires_at <= monotonic():
                del self._runs[key]

    def save(self, plan, message, context_id, results):
        with self._lock:
            self._prune()
            if len(self._runs) >= MAX_RUNS:
                del self._runs[next(iter(self._runs))]
            token = str(uuid4())
            self._runs[token] = PendingRun(plan, message, context_id, dict(results), monotonic()+TTL_SECONDS)
            return token

    def take(self, token, task_id, item_id, tools, message=None):
        with self._lock:
            self._prune()
            run = self._runs.get(token)
            if run and not task_id and not item_id and message:
                task_id, item_id = self._resolve_text(run, message, tools)
            outcome = run.results.get(task_id) if run else None
            if not outcome or outcome.status != "clarification" or outcome.kind != "lookup":
                raise ValueError("Selection unavailable or expired.")
            selected = next((c for c in outcome.candidates if c.item_id == item_id), None)
            if selected is None or not owned_item(tools, selected):
                raise ValueError("Choose a valid displayed purchase.")
            del self._runs[token]
            run.results[task_id] = outcome.model_copy(update={
                "status": "success", "candidates": [selected], "summary": "Customer selected a verified purchase."})
            return run

    @staticmethod
    def _resolve_text(run, message, tools):
        groups = [r for r in run.results.values() if r.kind == "lookup"
                  and r.status == "clarification" and r.candidates]
        text = normalized(message)
        text = re.sub(r"^(?:select|choose|the)\s+", "", text)
        ordinals = {"first": 0, "first one": 0, "second": 1, "second one": 1,
                    "third": 2, "third one": 2}
        if text in ordinals and len(groups) == 1:
            index = ordinals[text]
            if index < len(groups[0].candidates):
                return groups[0].task_id, groups[0].candidates[index].item_id
        matches = []
        for group in groups:
            for candidate in group.candidates:
                if not owned_item(tools, candidate):
                    continue
                order = tools.get_order(candidate.order_id)
                item = next(i for i in order["items"] if i["item_id"] == candidate.item_id)
                names = [candidate.item_id, candidate.order_id, candidate.product_name, *item.get("aliases", [])]
                day_match = (("yesterday" in text and candidate.purchase_date == (date.today()-timedelta(days=1)).isoformat())
                             or ("today" in text and candidate.purchase_date == date.today().isoformat()))
                if any(text == normalized(name) for name in names) or day_match:
                    matches.append((group.task_id, candidate.item_id))
        if len(matches) != 1:
            raise ValueError("That reply does not identify one purchase. Please select an item from the displayed choices.")
        return matches[0]


CONTINUATIONS = Continuations()
