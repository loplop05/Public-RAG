"""HTTP-only settings, evaluated explicitly when a server is created."""
from dataclasses import dataclass
import os


def positive(name, default):
    value = int(os.getenv(name, str(default)))
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value


@dataclass(frozen=True)
class APISettings:
    max_query: int = 4000
    max_top_k: int = 1000
    max_payload: int = 25 * 1024 * 1024

    @classmethod
    def from_env(cls):
        return cls(max_query=positive("RAG_API_MAX_QUERY", 4000),
                   max_top_k=positive("RAG_API_MAX_TOP_K", 1000),
                   max_payload=positive("RAG_API_MAX_PAYLOAD", 25 * 1024 * 1024))
