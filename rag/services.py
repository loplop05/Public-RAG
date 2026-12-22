"""Application use cases independent of HTTP handlers and CLI parsing."""

from pathlib import Path
from threading import RLock
from typing import Any, Self

from rag import config
from rag.contracts import AskRequest, AskResult, IngestionResult, RetrieverBackend, GeneratorBackend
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


class RAGService:
    def __init__(self, storage: Path | None = None, *, retriever: RetrieverBackend | None = None,
                 generator: GeneratorBackend | None = None):
        self.storage = Path(storage) if storage is not None else config.STORAGE_DIR
        self.retriever = retriever
        self.generator = generator
        self._initialized = False
        self._lock = RLock()
        self.last_evaluation_run: dict[str, Any] | None = None

    def initialize(self) -> Self:
        with self._lock:
            if not self._initialized:
                if self.retriever is None:
                    from rag.retriever import Retriever
                    self.retriever = Retriever(self.storage)
                self.retriever.initialize()
                self._initialized = True
        return self

    def _require_initialized(self) -> None:
        if not self._initialized:
            raise RuntimeError("Initialize RAGService before using it")

    def _generator(self) -> GeneratorBackend:
        if self.generator is None:
            from rag.generator import AnswerGenerator
            self.generator = AnswerGenerator()
        return self.generator

    def ask(self, request: AskRequest) -> AskResult:
        from rag.prompt_builder import build_context

        with self._lock:
            self._require_initialized()
            question = request.question.strip()
            if not question:
                raise ValueError("Question cannot be empty")
            chunks = self.retriever.retrieve(
                question, k=request.k if request.k is not None else config.RAG_TOP_K,
                source=request.source, method=request.method,
            )
            if not chunks:
                answer, sources = "I don't have enough information to answer this question.", []
            else:
                context, sources = build_context(chunks, question=question)
                answer = self._generator().generate_answer(question, context)
            return {"answer": answer, "sources": sources, "evidence": chunks,
                    "search_mode": chunks[0].get("search_mode", request.method) if chunks else request.method}

    def export_chunks(self) -> dict[str, Any]:
        with self._lock:
            self._require_initialized()
            return self.retriever.get_chunk_export()

    def refresh(self) -> None:
        with self._lock:
            self._require_initialized()
            self.retriever.refresh_collection()

    def evaluate(self, *, full: bool = False, limit: int | None = None,
                 history_path: Path | None = None, record: bool = True) -> dict[str, Any]:
        from rag.evaluation import run_evaluation, run_answer_evaluation, record_evaluation_run
        from rag.prompt_builder import build_context

        with self._lock:
            self._require_initialized()
            self.last_evaluation_run = None
            if full:
                generator = self._generator()
                report = run_answer_evaluation(
                    self.retriever.retrieve, build_context, generator.generate_answer,
                    limit=limit, model=getattr(generator, "model", config.MODEL),
                    cache_path=self.storage / "answer_evaluation_cache.json",
                )
            else:
                report = run_evaluation(self.retriever.retrieve)
            if record:
                entry = record_evaluation_run(
                    report, run_type="full" if full else "retrieval",
                    history_path=history_path if history_path is not None else self.storage / "evaluation_history.jsonl",
                )
                # Keep run identity separate from the stable metric report.
                self.last_evaluation_run = entry
            return report

    def close(self) -> None:
        with self._lock:
            if self.retriever is not None:
                self.retriever.close()
            if self.generator is not None:
                self.generator.close()
            self._initialized = False

    def __enter__(self):
        return self.initialize()

    def __exit__(self, *unused):
        self.close()
