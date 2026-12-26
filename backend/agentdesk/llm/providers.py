"""LLM providers. Credentials are read only from the environment.

External providers are optional and never run in default mock mode.
"""
import json
import os
from typing import Protocol


class ProviderError(RuntimeError):
    """Raised if a provider is unavailable or rejects a generation request."""


class LLMProvider(Protocol):
    def generate(self, system_prompt: str, user_prompt: str, *, max_output_tokens: int | None = None) -> str: ...


class MockProvider:
    """Deterministic response using synthetic verified evidence; no inference cost."""

    def generate(self, system_prompt: str, user_prompt: str, *, max_output_tokens: int | None = None) -> str:
        del system_prompt
        try:
            payload = json.loads(user_prompt)
            evidence = payload["evidence"]
            response = (
                f"Order {evidence['order_id']} is delayed due to "
                f"{evidence['delay_reason']}. This information comes from "
                f"the {evidence['source']} record."
            )
            policy = payload.get("policy")
            if isinstance(policy, dict) and policy.get("guidance"):
                response += f" {policy['guidance'][0].rstrip('.')}."
            return response
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderError("Mock provider requires structured evidence") from exc


class CloudflareProvider:
    """Optional hosted inference provider; use only if account access is authorized."""

    def __init__(self):
        self.account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
        self.token = os.getenv("CLOUDFLARE_API_TOKEN", "")
        self.model = os.getenv("CLOUDFLARE_MODEL", "@cf/meta/llama-3.1-8b-instruct")
        if not self.account_id or not self.token:
            raise ProviderError("Cloudflare is not configured")

    def generate(self, system_prompt: str, user_prompt: str, *, max_output_tokens: int | None = None) -> str:
        import httpx
        url = ("https://api.cloudflare.com/client/v4/accounts/"
               f"{self.account_id}/ai/run/{self.model}")
        try:
            response = httpx.post(
                url,
                headers={"Authorization": f"Bearer {self.token}"},
                json={
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "max_tokens": max_output_tokens or 280,
                },
                timeout=30,
            )
            response.raise_for_status()
            data = response.json()
            if not data.get("success"):
                raise ProviderError("Cloudflare did not accept the inference request")
            output = data.get("result", {}).get("response")
            if not isinstance(output, str) or not output.strip():
                raise ProviderError("Cloudflare returned no text response")
            return output.strip()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError("Cloudflare inference request failed") from exc


class AzureProvider:
    """Azure OpenAI v1 Responses API adapter.

    Azure v1 accepts the standard OpenAI Python client when base_url points
    to the resource's /openai/v1 endpoint. Configuration stays server-side.
    """

    def __init__(self):
        self.base_url = os.getenv("OPENAI_BASE_URL", "").strip().rstrip("/")
        self.api_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.model = os.getenv("OPENAI_MODEL_NAME", "").strip()

        if not all((self.base_url, self.api_key, self.model)):
            raise ProviderError(
                "Azure OpenAI v1 is not configured; set OPENAI_BASE_URL, "
                "OPENAI_MODEL_NAME and OPENAI_API_KEY in the private root .env"
            )

        self.base_url += "/"

    def generate(self, system_prompt: str, user_prompt: str, *, max_output_tokens: int | None = None) -> str:
        from openai import OpenAI, OpenAIError

        try:
            client = OpenAI(
                base_url=self.base_url,
                api_key=self.api_key,
                timeout=30.0,
                max_retries=0,
            )
            result = client.responses.create(
                model=self.model,
                instructions=system_prompt,
                input=user_prompt,
                max_output_tokens=max_output_tokens or 400,
            )
        except OpenAIError as exc:
            # Avoid surfacing provider error bodies and potential sensitive text.
            raise ProviderError("Azure OpenAI v1 inference request failed") from exc

        output = getattr(result, "output_text", None)
        if not isinstance(output, str) or not output.strip():
            raise ProviderError("Azure OpenAI v1 returned no text response")
        return output.strip()
