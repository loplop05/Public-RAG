"""HTTP-only settings, evaluated explicitly when a server is created."""
from dataclasses import dataclass, field
import ipaddress
import json
import os
from pathlib import Path
import re


def _positive_int(name, default):
    value = int(os.getenv(name, str(default)))
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value


@dataclass(frozen=True)
class Credential:
    name: str
    key: str = field(repr=False)
    permissions: frozenset[str] = frozenset()


@dataclass(frozen=True)
class APISettings:
    max_query: int = 4000
    max_top_k: int = 1000
    max_payload: int = 25 * 1024 * 1024
    environment: str = "production"
    auth_required: bool = True
    credentials: tuple[Credential, ...] = field(default=(), repr=False)
    origins: tuple[str, ...] = ()
    rate_limit: int = 120
    max_connections: int = 32
    concurrency: int = 4
    request_timeout: int = 30
    socket_timeout: int = 10
    provider_timeout: int = 20
    ingestion_timeout: int = 300
    journal_capacity: int = 10000
    state_dir: Path | None = None
    public_demo: bool = False

    def validate(self, host):
        if self.environment not in {"production", "development"}:
            raise ValueError("RAG_ENV must be production or development")
        if self.auth_required and not self.credentials:
            raise ValueError("Configure RAG_API_KEYS before starting the HTTP service")
        if self.public_demo and (self.environment != "production" or not self.auth_required):
            raise ValueError("Public demo requires production authentication")
        if not self.auth_required:
            try:
                loopback = host == "localhost" or ipaddress.ip_address(host).is_loopback
            except ValueError:
                loopback = False
            if self.environment != "development" or not loopback:
                raise ValueError("Authentication may be disabled only in explicit development on loopback")
        for origin in self.origins:
            if not re.fullmatch(r"https?://[^/\s]+", origin) or "*" in origin:
                raise ValueError("RAG_API_CORS_ORIGINS must contain exact HTTP(S) origins")
        for name in ("max_query", "max_top_k", "max_payload", "rate_limit", "max_connections", "concurrency",
                     "request_timeout", "socket_timeout", "provider_timeout", "ingestion_timeout", "journal_capacity"):
            if type(getattr(self, name)) is not int or getattr(self, name) < 1:
                raise ValueError(f"{name} must be a positive integer")

    @classmethod
    def from_env(cls):
        credentials = []
        try:
            entries = json.loads(os.getenv("RAG_API_KEYS", "{}"))
            if not isinstance(entries, dict):
                raise ValueError()
            for name, entry in entries.items():
                if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", name) or not isinstance(entry, dict) or set(entry) != {"key", "permissions"}:
                    raise ValueError()
                key, permissions = entry["key"], entry["permissions"]
                if (not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", key)
                        or any(item.key == key for item in credentials) or not isinstance(permissions, list)
                        or not permissions or any(p not in {"retrieve", "generate", "ingest", "admin"} for p in permissions)):
                    raise ValueError()
                credentials.append(Credential(name, key, frozenset(permissions)))
        except (ValueError, TypeError):
            raise ValueError("RAG_API_KEYS must map client IDs to unique 32+ character keys and valid permissions") from None
        auth = os.getenv("RAG_API_AUTH", "true").lower()
        demo = os.getenv("RAG_PUBLIC_DEMO", "false").lower()
        if demo not in {"true", "false"}:
            raise ValueError("RAG_PUBLIC_DEMO must be true or false")
        if auth not in {"true", "false"}:
            raise ValueError("RAG_API_AUTH must be true or false")
        return cls(max_query=_positive_int("RAG_API_MAX_QUERY", 4000),
                   max_top_k=_positive_int("RAG_API_MAX_TOP_K", 1000),
                   max_payload=_positive_int("RAG_API_MAX_PAYLOAD", 25 * 1024 * 1024),
                   environment=os.getenv("RAG_ENV", "production"), auth_required=auth == "true",
                   credentials=tuple(credentials), public_demo=demo == "true",
                   origins=tuple(filter(None, (s.strip() for s in os.getenv("RAG_API_CORS_ORIGINS", "").split(",")))),
                   rate_limit=_positive_int("RAG_API_RATE_LIMIT", 120),
                   max_connections=_positive_int("RAG_API_MAX_CONNECTIONS", 32),
                   concurrency=_positive_int("RAG_API_CONCURRENCY", 4),
                   request_timeout=_positive_int("RAG_API_REQUEST_TIMEOUT", 30),
                   socket_timeout=_positive_int("RAG_API_SOCKET_TIMEOUT", 10),
                   provider_timeout=_positive_int("RAG_API_PROVIDER_TIMEOUT", 20),
                   ingestion_timeout=_positive_int("RAG_API_INGESTION_TIMEOUT", 300),
                   journal_capacity=_positive_int("RAG_API_JOURNAL_CAPACITY", 10000),
                   state_dir=Path(os.environ["RAG_API_STATE_DIR"]) if os.getenv("RAG_API_STATE_DIR") else None)
