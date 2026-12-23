"""HTTP request conversion; application request contracts live in rag.models."""

from typing import Any
from rag.models import AskRequest


def parse_ask_payload(payload: dict[str, Any]) -> AskRequest:
    """Preserve the existing question coercion and validation contract."""
    question = str(payload.get("question", "")).strip()
    if not question:
        raise ValueError("Question cannot be empty")
    return AskRequest(question)
