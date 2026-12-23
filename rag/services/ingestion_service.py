"""Indexing application workflow and explicit migration/rollback entry points."""

from pathlib import Path
from rag import config
from rag.models import IngestionResult
from rag.index_store import IndexStore

class IngestionService:
    def __init__(self, storage: Path | None = None, raw: Path | None = None,
                 processed: Path | None = None):
        self.storage = Path(storage) if storage is not None else config.STORAGE_DIR
        self.raw = Path(raw) if raw is not None else config.RAW_DOCS
        self.processed = Path(processed) if processed is not None else config.PROCESSED_DOCS

    def ingest(self, *, migrate: bool = False, timeout: float | None = None) -> IngestionResult:
        from rag.indexing import ingest
        return ingest(storage=self.storage, raw=self.raw, processed=self.processed, migrate=migrate, timeout=timeout)

    def rollback(self) -> str | None:
        return IndexStore(self.storage).rollback()

