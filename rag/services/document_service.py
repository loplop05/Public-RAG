"""Upload validation and ingestion orchestration, independent of HTTP handlers."""
from io import BytesIO
from pathlib import Path, PureWindowsPath
from threading import Lock
from uuid import uuid4
from time import perf_counter_ns


UPLOAD_LOCK = Lock()


def quarantine(paths, failed_dir):
    destination_dir = Path(failed_dir)
    moved = []
    for path in paths:
        path = Path(path)
        if path.exists():
            destination_dir.mkdir(parents=True, exist_ok=True)
            destination = destination_dir / path.name
            if destination.exists():
                destination = destination_dir / f"{path.stem}-{uuid4().hex}{path.suffix}"
            path.replace(destination)
            moved.append(destination)
    return moved


class DocumentError(ValueError):
    pass


def validate_documents(documents, limit):
    names = set()
    if not documents or len(documents) > 20 or sum(len(data) for _, data in documents) > limit:
        raise DocumentError("Upload must contain 1 to 20 documents within the size limit")
    for name, data in documents:
        if (not name or len(name) > 160 or name != Path(name).name or name.startswith(".") or PureWindowsPath(name).is_reserved()
                or any(char in name for char in '/\\:\x00<>|?*"') or name.endswith((".", " "))
                or any(ord(char) < 32 for char in name)):
            raise DocumentError("Invalid document filename")
        suffix = Path(name).suffix.lower()
        if suffix not in {".txt", ".md", ".pdf"} or not data:
            raise DocumentError("Use nonempty TXT, MD or PDF documents")
        if name.casefold() in names:
            raise DocumentError("Duplicate filename in upload")
        names.add(name.casefold())
        if suffix == ".pdf":
            try:
                from pypdf import PdfReader
                if not data.startswith(b"%PDF-"):
                    raise ValueError()
                reader = PdfReader(BytesIO(data), strict=True)
                if reader.is_encrypted or not reader.pages:
                    raise ValueError()
            except Exception:
                raise DocumentError("PDF must be valid, nonempty and unencrypted") from None
        else:
            try:
                text = data.decode("utf-8-sig")
                if "\x00" in text or not text.strip():
                    raise ValueError()
            except (UnicodeError, ValueError):
                raise DocumentError("Text uploads must contain nonempty UTF-8 text") from None


class DocumentService:
    def __init__(self, rag_service, ingestion_service):
        self.rag, self.ingestion = rag_service, ingestion_service
        self.observer = None

    def ingest(self, documents, *, raw, processed, failed, limit, timeout=300):
        validate_documents(documents, limit)
        return self._ingest_validated(documents, raw=raw, processed=processed, failed=failed, timeout=timeout)

    def ingest_idempotent(self, documents, *, operations, key, principal, raw, processed, failed, limit, timeout=300):
        """Validate before journal lookup, without parsing each PDF a second time."""
        validate_documents(documents, limit)

        def ingest():
            result = self._ingest_validated(documents, raw=raw, processed=processed, failed=failed, timeout=timeout)
            return {"files": [name for name, _ in documents], "index_version": result.get("generation"),
                    "status": "indexed"}

        return operations.execute(key, documents, ingest, principal=principal)

    def _ingest_validated(self, documents, *, raw, processed, failed, timeout):
        raw, processed = Path(raw), Path(processed)
        with UPLOAD_LOCK:
            raw.mkdir(parents=True, exist_ok=True)
            destinations = [raw / name for name, _ in documents]
            if raw.is_symlink() or processed.is_symlink():
                raise DocumentError("Upload directories must not be symbolic links")
            if any(path.exists() or path.is_symlink() or (processed / path.name).exists()
                   or (processed / path.name).is_symlink() for path in destinations):
                raise DocumentError("Document already exists; replacement requires an administrative workflow")
            written = []
            started, success = perf_counter_ns(), False
            result = None
            try:
                for path, (_, data) in zip(destinations, documents):
                    with path.open("xb") as handle:
                        handle.write(data)
                    written.append(path)
                result = self.ingestion.ingest(timeout=timeout)
                self.ingestion.reader_refresh_started(result["generation"])
                self.rag.refresh()
                self.ingestion.reader_refreshed(result["generation"])
                success = True
                return result
            except Exception as error:
                if result is None and not getattr(error, "published", False):
                    quarantine(written, failed)
                raise
            finally:
                if self.observer is not None:
                    try:
                        self.observer("ingestion", elapsed_ns=perf_counter_ns() - started, success=success)
                    except Exception:
                        pass
