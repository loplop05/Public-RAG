"""Public errors contain only deliberately selected messages."""

import subprocess

from rag.infrastructure.manifest import IndexBusyError, IndexVersionError


def operational_category(error):
    """Fixed labels only: no exception strings, paths, payloads or provider bodies."""
    if isinstance(error, IndexBusyError):
        return "index_busy"
    if isinstance(error, IndexVersionError):
        return "index_validation"
    if isinstance(error, (TimeoutError, subprocess.TimeoutExpired)):
        return "timeout"
    if isinstance(error, OSError):
        return "storage"
    category = getattr(error, "category", None)
    return category if category in {"timeout", "storage", "index_validation", "worker"} else "dependency"


class APIError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def error_body(error, request_id):
    return {"api_version": "1", "request_id": request_id,
            "error": {"code": error.code, "message": error.message}}
