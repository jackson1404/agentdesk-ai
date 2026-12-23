"""Small Jina API adapter; independent of the response-drafting providers."""
import math
import os
from typing import Literal, Protocol

import httpx

MODEL = "jina-embeddings-v3"
DIMENSIONS = 1024
Task = Literal["retrieval.passage", "retrieval.query"]


class EmbeddingError(RuntimeError):
    pass


class Embedder(Protocol):
    def embed(self, texts: list[str], task: Task) -> list[list[float]]: ...


def validate_vector(values: object) -> list[float]:
    if not isinstance(values, list) or len(values) != DIMENSIONS:
        raise EmbeddingError("Unexpected embedding dimensions")
    if any(type(value) not in (int, float) or not math.isfinite(value)
           or abs(value) > 1e6 for value in values):
        raise EmbeddingError("Invalid embedding values")
    if not any(values):
        raise EmbeddingError("Zero embedding cannot be used with cosine distance")
    return [float(value) for value in values]


class JinaEmbedder:
    def __init__(self, api_key: str | None = None, timeout: float = 3.0):
        self.api_key = api_key if api_key is not None else os.getenv("JINA_API_KEY", "")
        self.timeout = timeout
        if not self.api_key.strip():
            raise EmbeddingError("Jina API key is not configured")

    def embed(self, texts: list[str], task: Task) -> list[list[float]]:
        if not 1 <= len(texts) <= 32 or any(not text.strip() for text in texts):
            raise EmbeddingError("Expected 1–32 nonempty embedding inputs")
        try:
            response = httpx.post(
                "https://api.jina.ai/v1/embeddings",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"model": MODEL, "task": task, "dimensions": DIMENSIONS,
                      "embedding_type": "float", "input": texts},
                timeout=self.timeout,
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise EmbeddingError("Invalid embedding response")
            if payload.get("model", MODEL) != MODEL:
                raise EmbeddingError("Unexpected embedding model")
            rows = payload["data"]
            if not isinstance(rows, list) or len(rows) != len(texts):
                raise EmbeddingError("Incomplete embedding response")
            ordered: dict[int, list[float]] = {}
            for row in rows:
                index = row["index"]
                if type(index) is not int or not 0 <= index < len(texts) or index in ordered:
                    raise EmbeddingError("Invalid embedding response index")
                ordered[index] = validate_vector(row["embedding"])
            return [ordered[i] for i in range(len(texts))]
        except httpx.TimeoutException as exc:
            raise TimeoutError("Embedding request timed out") from exc
        except (httpx.HTTPError, ValueError, KeyError, TypeError, OverflowError) as exc:
            raise EmbeddingError("Embedding API response unavailable or invalid") from exc
