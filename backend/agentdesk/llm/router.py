"""Deterministic model routing; no automatic paid-provider fallback."""
import os
from agentdesk.llm.providers import (
    AzureProvider, CloudflareProvider, LLMProvider, MockProvider, ProviderError,
)

TASK_ROUTES = {
    "intent_classification": "cloudflare",
    "information_extraction": "cloudflare",
    "summarization": "cloudflare",
    "response_draft": "cloudflare",
    "focused_worker": "cloudflare",
    "complex_reasoning": "azure",
    "orchestration": "azure",
    "response_synthesis": "azure",
    "evaluation": "azure",
    "autonomous_tool_selection": "azure",
}


class ModelRouter:
    def __init__(self, mode: str | None = None, providers: dict[str, LLMProvider] | None = None):
        self.mode = mode or os.getenv("LLM_MODE", "mock")
        self.providers = providers if providers is not None else {}
        if self.mode not in {"mock", "hybrid", "azure", "cloudflare"}:
            raise ValueError("LLM_MODE must be mock, hybrid, azure or cloudflare")

    def select_route(self, task: str) -> str:
        if task not in TASK_ROUTES:
            raise ValueError(f"Unknown LLM task: {task}")
        if self.mode == "mock":
            return "mock"
        if self.mode == "hybrid":
            return TASK_ROUTES[task]
        return self.mode

    def generate(self, task: str, system_prompt: str, user_prompt: str, *, max_output_tokens: int | None = None) -> tuple[str, str]:
        route = self.select_route(task)
        if route not in self.providers:
            constructors = {"mock": MockProvider, "cloudflare": CloudflareProvider, "azure": AzureProvider}
            self.providers[route] = constructors[route]()
        provider = self.providers[route]
        try:
            return (provider.generate(system_prompt, user_prompt, max_output_tokens=max_output_tokens)
                    if max_output_tokens is not None else provider.generate(system_prompt, user_prompt)), route
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError(f"{route} provider unavailable") from exc
