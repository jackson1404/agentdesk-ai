"""LLM providers. Credentials are read only from the environment.

External providers are optional and never run in default mock mode.
"""
import json
import os
from typing import Protocol


class ProviderError(RuntimeError):
    """Raised if a provider is unavailable or rejects a generation request."""


class LLMProvider(Protocol):
    def generate(self, system_prompt: str, user_prompt: str) -> str: ...


class MockProvider:
    """Deterministic response using synthetic verified evidence; no inference cost."""

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        del system_prompt
        try:
            payload = json.loads(user_prompt)
            evidence = payload["evidence"]
            return (
                f"Order {evidence['order_id']} is delayed due to "
                f"{evidence['delay_reason']}. This information comes from "
                f"the {evidence['source']} record."
            )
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

    def generate(self, system_prompt: str, user_prompt: str) -> str:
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
                    "max_tokens": 280,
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
    """Optional Azure OpenAI deployment explicitly authorized for this project."""

    def __init__(self):
        self.endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "")
        self.key = os.getenv("AZURE_OPENAI_API_KEY", "")
        self.deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "")
        self.api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21")
        if not all([self.endpoint, self.key, self.deployment]):
            raise ProviderError("Azure OpenAI is not configured")

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        from openai import AzureOpenAI, OpenAIError
        try:
            client = AzureOpenAI(
                api_key=self.key,
                azure_endpoint=self.endpoint,
                api_version=self.api_version,
                timeout=30.0,
                max_retries=0,
            )
            result = client.chat.completions.create(
                model=self.deployment,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            output = result.choices[0].message.content
            if not output:
                raise ProviderError("Azure OpenAI returned no text response")
            return output
        except (OpenAIError, IndexError) as exc:
            raise ProviderError("Azure OpenAI inference request failed") from exc
