"""Shared authorization for legacy and versioned routes; bounded rate state."""
from collections import OrderedDict
import hashlib
import hmac
from threading import Lock
from time import monotonic

from api.errors import APIError


PERMISSIONS = {
    "/api/v1/retrieve": {"retrieve"}, "/api/v1/documents": {"retrieve"},
    "/api/v1/ask": {"retrieve", "generate"}, "/api/v1/ingest": {"ingest"},
    "/api/v1/openapi.json": set(), "/api/v1/metrics": {"admin"},
    "/api/ask": {"retrieve", "generate"}, "/api/upload": {"ingest"},
    "/api/chunks": {"retrieve"}, "/api/evaluate": {"admin", "retrieve"},
    "/api/evaluate/full": {"admin", "retrieve", "generate"},
}


class RateLimiter:
    def __init__(self, limit, capacity=1024):
        self.limit, self.capacity = limit, capacity
        self.entries, self.lock = OrderedDict(), Lock()

    def check(self, identity):
        now = monotonic()
        with self.lock:
            started, count = self.entries.pop(identity, (now, 0))
            if now - started >= 60:
                started, count = now, 0
            self.entries[identity] = (started, count + 1)
            while len(self.entries) > self.capacity:
                self.entries.popitem(last=False)
            if count >= self.limit:
                raise APIError(429, "rate_limited", "Request rate limit exceeded")


def authorize(headers, path, settings, rate_limiter, address):
    if settings.public_demo and path.startswith("/api/") and path not in {
        "/api/v1/retrieve", "/api/v1/documents", "/api/v1/openapi.json"
    }:
        rate_limiter.check("demo-denied:" + address)
        raise APIError(403, "demo_restricted", "This endpoint is disabled in the public demo")
    if not path.startswith("/api/"):
        return "public"
    # Failed authentication is rate-limited by transport peer, never by supplied key.
    if not settings.auth_required:
        rate_limiter.check("development")
        return "development"
    supplied = headers.get_all("X-API-Key", [])
    token = supplied[0] if len(supplied) == 1 else ""
    candidate = hashlib.sha256(token.encode("utf-8")).digest()
    selected = None
    for credential in settings.credentials:
        if hmac.compare_digest(candidate, hashlib.sha256(credential.key.encode("utf-8")).digest()):
            selected = credential
    if selected is None:
        rate_limiter.check("unauthenticated:" + address)
        raise APIError(401, "unauthorized", "Valid API credentials are required")
    rate_limiter.check("client:" + selected.name)
    required = PERMISSIONS.get(path, {"admin"})
    if not required.issubset(selected.permissions):
        raise APIError(403, "forbidden", "API credential lacks the required permissions")
    return selected.name
