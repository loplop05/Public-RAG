"""Bounded in-process metrics and JSON events; never record request content."""
from collections import Counter
from contextvars import ContextVar
import copy
import json
import logging
from threading import Lock
from time import time

from api.security import PERMISSIONS

REQUEST_ID = ContextVar("rag_request_id", default=None)
ROUTES = frozenset(PERMISSIONS) | {"/health/live", "/health/ready", "/", "/index.html", "/app.js", "/style.css"}
EVENTS = {"retrieval", "generation", "resource_initialized", "models_initialized", "resource_shutdown",
          "index_refresh", "ingestion", "reranker_fallback", "evidence_expansion_fallback", "readiness"}


class Metrics:
    def __init__(self):
        self.lock, self.requests, self.statuses, self.events = Lock(), Counter(), Counter(), Counter()
        self.durations, self.index_version, self.dependencies = {}, None, {}
        self.logger = logging.getLogger("public_rag")
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(message)s"))
            self.logger.addHandler(handler)
            self.logger.setLevel(logging.INFO)
            self.logger.propagate = False

    def _duration(self, name, elapsed):
        record = self.durations.setdefault(name, {"count": 0, "total_ns": 0, "max_ns": 0, "first_ns": elapsed})
        record["count"] += 1
        record["total_ns"] += elapsed
        record["max_ns"] = max(record["max_ns"], elapsed)

    def _log(self, event, **fields):
        self.logger.info(json.dumps({"timestamp": time(), "event": event, "request_id": REQUEST_ID.get(), **fields},
                                    separators=(",", ":")))

    def event(self, name, **fields):
        if name not in EVENTS:
            return
        safe = {key: fields[key] for key in ("elapsed_ns", "success", "cold", "index_version", "dependencies") if key in fields}
        with self.lock:
            self.events[name] += 1
            if "elapsed_ns" in safe:
                label = name + ("_cold" if safe.get("cold") else "_warm") if name in {"retrieval", "generation"} else name
                self._duration(label, safe["elapsed_ns"])
            if "index_version" in safe:
                self.index_version = safe["index_version"]
            if "dependencies" in safe:
                self.dependencies = safe["dependencies"]
        self._log(name, **safe)

    def request(self, method, path, status, elapsed_ns):
        route = path if path in ROUTES else "other"
        method = method if method in {"GET", "POST", "HEAD", "OPTIONS"} else "OTHER"
        with self.lock:
            self.requests[f"{method} {route}"] += 1
            self.statuses[str(status)] += 1
            self._duration(f"http {method} {route}", elapsed_ns)
        self._log("http_request", method=method, endpoint=route, status=status, elapsed_ns=elapsed_ns)

    def snapshot(self):
        with self.lock:
            return copy.deepcopy({"requests": dict(self.requests), "statuses": dict(self.statuses),
                                  "events": dict(self.events), "durations": self.durations,
                                  "index_version": self.index_version, "dependencies": self.dependencies})
