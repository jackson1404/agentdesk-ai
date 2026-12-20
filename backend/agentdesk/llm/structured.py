"""Shared boundary for decoding untrusted model JSON against Pydantic contracts."""
import json
from typing import TypeVar

from pydantic import BaseModel, ValidationError

Model = TypeVar("Model", bound=BaseModel)


class InvalidStructuredOutput(ValueError):
    """The model did not return one valid JSON object matching the contract."""


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(value: str):
    raise ValueError("Non-standard JSON constant")


def decode_structured(raw: str, schema: type[Model]) -> Model:
    try:
        parsed = json.loads(raw.strip(), object_pairs_hook=_unique_object, parse_constant=_reject_constant)
        if not isinstance(parsed, dict):
            raise ValueError("Expected JSON object")
        return schema.model_validate(parsed)
    except (ValueError, TypeError, ValidationError, AttributeError) as exc:
        raise InvalidStructuredOutput("Invalid structured model output") from exc
