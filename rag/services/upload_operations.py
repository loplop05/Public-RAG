"""Durable, conservative idempotency for a single service instance.

An interrupted or failed operation is never automatically re-executed. Operators
must reconcile its index generation before clearing the reservation.
"""
import hashlib
import json
import os
from pathlib import Path
import re
from uuid import uuid4


class OperationConflict(ValueError):
    pass


class OperationCapacity(RuntimeError):
    pass


class UploadOperations:
    def __init__(self, directory, capacity=10000):
        self.directory, self.capacity = Path(directory), capacity

    def execute(self, key, documents, operation, *, principal="shared"):
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{8,128}", key):
            raise OperationConflict("Provide an Idempotency-Key of 8 to 128 ASCII letters, digits or ._:-")
        digest = hashlib.sha256(json.dumps([(name, hashlib.sha256(data).hexdigest()) for name, data in documents],
                                          ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
        identity = hashlib.sha256(f"{principal}\0{key}".encode()).hexdigest()
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{identity}.json"
        if not path.exists() and sum(1 for _ in self.directory.glob("*.json")) >= self.capacity:
            raise OperationCapacity("Operation journal is full")
        try:
            with path.open("x", encoding="utf-8") as handle:
                json.dump({"digest": digest, "state": "pending"}, handle)
                handle.flush()
                os.fsync(handle.fileno())
        except FileExistsError:
            try:
                entry = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raise OperationConflict("Operation requires administrative reconciliation") from None
            if entry.get("digest") != digest:
                raise OperationConflict("Idempotency-Key was already used for a different document batch")
            if entry.get("state") == "succeeded":
                return entry["result"]
            raise OperationConflict("Operation is pending or requires administrative reconciliation")
        # Retain pending state on any failure, including a crash after publication.
        result = operation()
        temporary = path.with_suffix(f".{uuid4().hex}.tmp")
        try:
            with temporary.open("x", encoding="utf-8") as handle:
                json.dump({"digest": digest, "state": "succeeded", "result": result}, handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
        return result
