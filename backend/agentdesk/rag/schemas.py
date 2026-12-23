"""Shared policy chunk and retrieval contracts."""
from typing import Literal

from pydantic import BaseModel, Field

Category = Literal["shipment", "return", "order", "product"]


class PolicyChunk(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    policy_id: str = Field(pattern=r"^[A-Z]{3}-[0-9]{3}$")
    version: str = Field(pattern=r"^[0-9]+\.[0-9]+$")
    category: Category
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=1200)
    filename: str = Field(min_length=1, max_length=100)

    def embedding_text(self) -> str:
        return f"{self.title}\n{self.content}"


class PolicyHit(PolicyChunk):
    similarity: float = Field(ge=-1, le=1, allow_inf_nan=False)
