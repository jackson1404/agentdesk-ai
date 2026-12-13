"""Unit tests for the Azure OpenAI v1 adapter (no network or credentials)."""
from types import SimpleNamespace
from unittest.mock import Mock

import openai
import pytest

from agentdesk.llm.providers import AzureProvider, ProviderError
from agentdesk.llm.router import ModelRouter


@pytest.fixture
def azure_env(monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "https://test-resource.example/openai/v1")
    monkeypatch.setenv("OPENAI_MODEL_NAME", "example-deployment")
    monkeypatch.setenv("OPENAI_API_KEY", "fake-key-not-secret")


def test_azure_v1_uses_verified_env_contract_and_responses_api(azure_env, monkeypatch):
    fake_client = Mock()
    fake_client.responses.create.return_value = SimpleNamespace(output_text="  Grounded response.  ")
    sdk_factory = Mock(return_value=fake_client)
    monkeypatch.setattr(openai, "OpenAI", sdk_factory)

    text = AzureProvider().generate("Use verified evidence only", "Why delayed?")

    assert text == "Grounded response."
    sdk_factory.assert_called_once_with(
        base_url="https://test-resource.example/openai/v1/",
        api_key="fake-key-not-secret",
        timeout=30.0,
        max_retries=0,
    )
    fake_client.responses.create.assert_called_once_with(
        model="example-deployment",
        instructions="Use verified evidence only",
        input="Why delayed?",
        max_output_tokens=400,
    )


@pytest.mark.parametrize("missing_name", [
    "OPENAI_BASE_URL", "OPENAI_MODEL_NAME", "OPENAI_API_KEY",
])
def test_missing_azure_environment_is_reported(azure_env, monkeypatch, missing_name):
    monkeypatch.delenv(missing_name)
    with pytest.raises(ProviderError, match="not configured"):
        AzureProvider()


def test_empty_model_output_is_rejected(azure_env, monkeypatch):
    fake_client = Mock()
    fake_client.responses.create.return_value = SimpleNamespace(output_text="")
    monkeypatch.setattr(openai, "OpenAI", Mock(return_value=fake_client))
    with pytest.raises(ProviderError, match="no text response"):
        AzureProvider().generate("rules", "customer message")


def test_provider_failure_returns_normalized_error(azure_env, monkeypatch):
    fake_client = Mock()
    fake_client.responses.create.side_effect = openai.OpenAIError("Provider unavailable")
    monkeypatch.setattr(openai, "OpenAI", Mock(return_value=fake_client))
    with pytest.raises(ProviderError, match="inference request failed"):
        AzureProvider().generate("rules", "customer message")


def test_router_selects_azure_without_cloudflare_fallback(azure_env, monkeypatch):
    fake_client = Mock()
    fake_client.responses.create.return_value = SimpleNamespace(output_text="Draft from Azure")
    monkeypatch.setattr(openai, "OpenAI", Mock(return_value=fake_client))

    text, route = ModelRouter(mode="azure").generate(
        "response_draft", "grounded draft only", "verified evidence"
    )
    assert text == "Draft from Azure"
    assert route == "azure"
