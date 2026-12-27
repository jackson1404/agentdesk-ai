"""Hosted Jina cross-encoder adapter. Returns validated indices/scores only."""
import math
import os
from typing import Protocol

import httpx

DEFAULT_MODEL = "jina-reranker-v2-base-multilingual"


class RerankError(RuntimeError):
    pass


class Reranker(Protocol):
    model: str
    def rank(self, query: str, documents: list[str]) -> list[tuple[int, float]]: ...


class JinaReranker:
    def __init__(self, api_key: str | None = None, model: str = DEFAULT_MODEL, timeout: float = 3.0):
        self.key = api_key if api_key is not None else os.getenv("JINA_API_KEY", "")
        self.model = model
        self.timeout = timeout
        if not self.key.strip() or not self.model.strip():
            raise RerankError("Reranker is not configured")

    def rank(self, query: str, documents: list[str]) -> list[tuple[int, float]]:
        if not query.strip() or not 1 <= len(documents) <= 10 or any(not doc.strip() for doc in documents):
            raise RerankError("Invalid reranking input")
        try:
            response = httpx.post("https://api.jina.ai/v1/rerank",
                                  headers={"Authorization": f"Bearer {self.key}"},
                                  json={"model": self.model, "query": query, "documents": documents,
                                        "top_n": len(documents), "return_documents": False},
                                  timeout=self.timeout)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise RerankError("Invalid reranker response")
            rows = payload.get("results")
            if not isinstance(rows, list) or len(rows) != len(documents):
                raise RerankError("Incomplete reranker response")
            scores = {}
            for row in rows:
                index, score = row["index"], row["relevance_score"]
                if (type(index) is not int or not 0 <= index < len(documents) or index in scores
                        or type(score) not in (int, float) or not math.isfinite(score)
                        or not 0 <= score <= 1):
                    raise RerankError("Invalid reranker result")
                scores[index] = float(score)
            return sorted(scores.items(), key=lambda x: (-x[1], x[0]))
        except httpx.TimeoutException as exc:
            raise TimeoutError("Reranking timed out") from exc
        except (httpx.HTTPError, ValueError, TypeError, KeyError, OverflowError) as exc:
            raise RerankError("Reranker response unavailable or invalid") from exc
