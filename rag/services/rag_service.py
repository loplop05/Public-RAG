"""RAG application workflows with an explicit resource lifecycle."""

from pathlib import Path
from threading import RLock
from typing import Any, Self
from time import perf_counter_ns

from rag import config
from rag.models import AskRequest, AskResult, RetrieverBackend, GeneratorBackend

class RAGService:
    def __init__(self, storage: Path | None = None, *, retriever: RetrieverBackend | None = None,
                 generator: GeneratorBackend | None = None, generator_timeout: float | None = None, observer=None):
        self.storage = Path(storage) if storage is not None else config.STORAGE_DIR
        self.retriever = retriever
        self.generator = generator
        self.generator_timeout = generator_timeout
        self.observer = observer
        self._prepared = False
        self._retrieval_count = self._generation_count = 0
        self._initialized = False
        self._lock = RLock()
        # Always acquire generation before lifecycle when both are needed.
        # Generation owns only materialized evidence, never an index reader.
        self._generation_lock = RLock()
        self.last_evaluation_run: dict[str, Any] | None = None

    def _emit(self, event, **fields):
        if self.observer is not None:
            try:
                self.observer(event, **fields)
            except Exception:
                pass

    def initialize(self) -> Self:
        with self._lock:
            if not self._initialized:
                started = perf_counter_ns()
                if self.retriever is None:
                    from rag.core.retriever import Retriever
                    self.retriever = Retriever(self.storage)
                self.retriever.initialize()
                self._initialized = True
                if hasattr(self.retriever, "event_sink"):
                    self.retriever.event_sink = self._emit
                self._emit("resource_initialized", elapsed_ns=perf_counter_ns() - started, success=True,
                           index_version=self.index_version())
        return self

    def prepare(self):
        """HTTP startup warms local model dependencies without any paid call."""
        with self._lock:
            self._require_initialized()
            if not self._prepared:
                started = perf_counter_ns()
                self.retriever.prepare()
                self._prepared = True
                self._emit("models_initialized", elapsed_ns=perf_counter_ns() - started, success=True)

    def readiness(self):
        with self._lock:
            self._require_initialized()
            if not self._prepared:
                raise RuntimeError("Local model dependencies are not prepared")
            try:
                check = getattr(self.retriever, "check_dependencies", None)
                if check is not None:
                    check()
            except Exception:
                self._emit("readiness", success=False, dependencies={"index": "unavailable"})
                raise
            dependencies = {"index": "available", "embedding": "prepared",
                            "reranker": "prepared" if config.RERANK_ENABLED else "disabled",
                            "generation": "configured_unprobed" if config.API_KEY and config.API_KEY != "your_openai_api_key_here" else "unconfigured"}
            self._emit("readiness", success=True, dependencies=dependencies, index_version=self.index_version())
            return {"status": "ready", "index_version": self.index_version(), "dependencies": dependencies}

    def _require_initialized(self) -> None:
        if not self._initialized:
            raise RuntimeError("Initialize RAGService before using it")

    def _generator(self) -> GeneratorBackend:
        if self.generator is None:
            from rag.infrastructure.llm_client import AnswerGenerator
            self.generator = AnswerGenerator(transport_timeout=self.generator_timeout)
        return self.generator

    def ask(self, request: AskRequest) -> AskResult:
        return self._ask_snapshot(request)[0]

    def _ask_snapshot(self, request: AskRequest):
        from rag.core.prompt_builder import build_context

        with self._generation_lock:
            question = request.question.strip()
            if not question:
                raise ValueError("Question cannot be empty")
            with self._lock:
                self._require_initialized()
                chunks = self.retrieve(AskRequest(question, request.k, request.source, request.method))
                version = self.index_version()
                generator = self._generator() if chunks else None
            if not chunks:
                answer, sources = "I don't have enough information to answer this question.", []
            else:
                context, sources = build_context(chunks, question=question)
                if not sources:
                    return {"answer": "I don't have enough information to answer this question.",
                            "sources": [], "evidence": chunks,
                            "search_mode": chunks[0].get("search_mode", request.method)}, version
                started, success = perf_counter_ns(), False
                try:
                    answer = generator.generate_answer(question, context)
                    success = True
                finally:
                    self._emit("generation", elapsed_ns=perf_counter_ns() - started, success=success, cold=self._generation_count == 0)
                    self._generation_count += 1
            return {"answer": answer, "sources": sources, "evidence": chunks,
                    "search_mode": chunks[0].get("search_mode", request.method) if chunks else request.method}, version

    def retrieve(self, request: AskRequest) -> list:
        """Evidence-only workflow using the same owned reader and lifecycle lock."""
        with self._lock:
            self._require_initialized()
            started, success = perf_counter_ns(), False
            try:
                chunks = self.retriever.retrieve(request.question,
                    k=request.k if request.k is not None else config.RAG_TOP_K,
                    source=request.source, method=request.method)
                success = True
                return chunks
            finally:
                self._emit("retrieval", elapsed_ns=perf_counter_ns() - started, success=success, cold=self._retrieval_count == 0)
                self._retrieval_count += 1

    def query_snapshot(self, request: AskRequest, *, generate: bool = False):
        """Capture the evidence version before allowing refresh during generation."""
        if generate:
            return self._ask_snapshot(request)
        with self._lock:
            result = self.retrieve(request)
            return result, self.index_version()

    def documents_snapshot(self):
        with self._lock:
            return self.export_chunks(), self.index_version()

    def export_chunks(self) -> dict[str, Any]:
        with self._lock:
            self._require_initialized()
            return self.retriever.get_chunk_export()

    def index_version(self) -> str | None:
        with self._lock:
            self._require_initialized()
            # Older injected backends may not expose version metadata yet.
            version = getattr(self.retriever, "index_version", None)
            return version() if version is not None else None

    def refresh(self) -> None:
        with self._lock:
            self._require_initialized()
            started, success = perf_counter_ns(), False
            try:
                self.retriever.refresh_collection()
                success = True
            finally:
                self._emit("index_refresh", elapsed_ns=perf_counter_ns() - started, success=success,
                           index_version=self.index_version())

    def evaluate(self, *, full: bool = False, limit: int | None = None,
                 history_path: Path | None = None, record: bool = True) -> dict[str, Any]:
        from rag.evaluation import run_evaluation, run_answer_evaluation, record_evaluation_run
        from rag.core.prompt_builder import build_context

        with self._generation_lock, self._lock:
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
        with self._generation_lock, self._lock:
            self._initialized = False
            self._prepared = False
            errors = []
            for resource in (self.retriever, self.generator):
                if resource is not None:
                    try:
                        resource.close()
                    except Exception as error:
                        errors.append(error)
            self._emit("resource_shutdown", success=not errors)
            if errors:
                for error in errors[1:]:
                    errors[0].add_note(f"Additional resource cleanup failed: {error}")
                raise errors[0]

    def __enter__(self):
        return self.initialize()

    def __exit__(self, *unused):
        self.close()

