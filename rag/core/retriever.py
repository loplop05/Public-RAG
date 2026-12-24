from __future__ import annotations

from pathlib import Path
from collections import defaultdict
from datetime import datetime, timezone
from typing import Callable, Self
from functools import wraps
from threading import RLock
from rag.models import Evidence, IndexReaderBackend, EmbeddingBackend, RerankerBackend

from rag.infrastructure.vector_store import (
    IndexReader, read_records, query_records, evidence_positions,
    records_from_chroma as _records_from_chroma, semantic_score as _semantic_score,
)
from rag.core.retrieval_bm25 import _BM25Corpus, _tokenize, _keep_token, _terms, keyword_scores
from rag.core.retrieval_dedup import (
    _DuplicateIndex, _is_duplicate_chunk, _normalized_text, _text_similarity, _ranges_overlap,
)
from rag.core.retrieval_ranking import (
    _canonical_search_mode, _normalize_scores, _is_comprehensive,
    _eligible_chunks, _postprocess_results, _rank_chunks, _rerank_results,
)
from rag.core.evidence_expansion import expand_evidence
from rag.infrastructure.embeddings import SentenceTransformerEmbeddings
from rag.infrastructure.reranker import CrossEncoderReranker
from rag.config import (
    CHUNK_SIZE, OVERLAP, MODEL_NAME, DB_PATH, COLLECTION_NAME,
    RERANK_ENABLED,
    RERANK_MODEL_NAME, RERANK_CANDIDATES, RAG_TOP_K,
    SEMANTIC_CANDIDATE_LIMIT,
    EVIDENCE_EXPANSION,
)


def _synchronized(operation):
    @wraps(operation)
    def locked(self, *args, **kwargs):
        with self._lock:
            return operation(self, *args, **kwargs)
    return locked


class Retriever:
    """Instance-owned retrieval resources; construction never opens a database."""

    def __init__(self, storage=None, collection_name=COLLECTION_NAME,
                 model_name=MODEL_NAME, rerank_model_name=RERANK_MODEL_NAME, *,
                 reader_factory: Callable[..., IndexReaderBackend] = IndexReader,
                 embedding_factory: Callable[[str], EmbeddingBackend] = SentenceTransformerEmbeddings,
                 reranker_factory: Callable[[str], RerankerBackend] = CrossEncoderReranker,
                 semantic_candidate_limit: int = SEMANTIC_CANDIDATE_LIMIT,
                 evidence_expansion: bool = EVIDENCE_EXPANSION):
        if isinstance(semantic_candidate_limit, bool) or not isinstance(semantic_candidate_limit, int) or semantic_candidate_limit < 0:
            raise ValueError("semantic_candidate_limit must be zero or a positive integer")
        self.semantic_candidate_limit = semantic_candidate_limit
        if not isinstance(evidence_expansion, bool):
            raise ValueError("evidence_expansion must be a boolean")
        self.evidence_expansion = evidence_expansion
        self.storage = Path(storage) if storage is not None else Path(DB_PATH).parent
        self.collection_name = collection_name
        self.model_name = model_name
        self.rerank_model_name = rerank_model_name
        self.collection = None
        self.client = None
        self._reader = None
        self._model = None
        self._reranker = None
        self.event_sink = None
        self._reader_factory = reader_factory
        self._embedding_factory = embedding_factory
        self._reranker_factory = reranker_factory
        self._lock = RLock()
        self._bm25_documents = {}
        self._bm25_corpora = {}
        self._evidence_neighbors = {}
        self._retired_readers = []

    @_synchronized
    def initialize(self) -> Self:
        if self.collection is None:
            self.refresh_collection()
        return self

    def _require_initialized(self) -> None:
        if self.collection is None:
            raise RuntimeError("Initialize the retriever before using it")

    @_synchronized
    def refresh_collection(self) -> None:
        replacement = self._reader_factory(self.storage, self.collection_name)
        try:
            refreshed = replacement.open()
        except BaseException as error:
            try:
                replacement.close()
            except Exception as cleanup_error:
                self._retired_readers.append(replacement)
                error.add_note(f"Replacement cleanup also failed: {cleanup_error}")
            raise
        previous = self._reader
        self._reader, self.collection, self.client = replacement, refreshed, replacement.client
        self._bm25_documents.clear()
        self._bm25_corpora.clear()
        self._evidence_neighbors.clear()
        if previous is not None:
            self._retired_readers.append(previous)
            previous.close()
            self._retired_readers.remove(previous)

    @_synchronized
    def close(self) -> None:
        readers = self._retired_readers + ([self._reader] if self._reader is not None else [])
        self._retired_readers = []
        self._reader = self.collection = self.client = None
        self._model = self._reranker = None
        self._bm25_documents.clear()
        self._bm25_corpora.clear()
        self._evidence_neighbors.clear()
        errors = []
        for reader in readers:
            try:
                reader.close()
            except Exception as error:
                self._retired_readers.append(reader)
                errors.append(error)
        if errors:
            for error in errors[1:]:
                errors[0].add_note(f"Additional reader cleanup failed: {error}")
            raise errors[0]

    @_synchronized
    def get_chunk_export(self) -> dict:
        """Return every indexed chunk grouped under its source document."""
        self._require_initialized()
        records = read_records(self.collection)
        records.sort(key=lambda record: (
            record.get("source", ""),
            record.get("chunk_index", 0),
            record.get("id", ""),
        ))

        documents_by_source = defaultdict(list)
        for record in records:
            documents_by_source[record.get("source", "unknown")].append(record)

        documents = []
        for source, source_records in documents_by_source.items():
            first_record = source_records[0]
            documents.append({
                "source": source,
                "file_name": first_record.get("file_name", ""),
                "file_type": first_record.get("file_type", ""),
                "chunk_count": len(source_records),
                "chunks": [
                    {
                        "id": record.get("id"),
                        "chunk_index": record.get("chunk_index"),
                        "section_title": record.get("section_title", ""),
                        "word_start": record.get("word_start"),
                        "word_end": record.get("word_end"),
                        "text": record.get("text", ""),
                    }
                    for record in source_records
                ],
            })

        return {
            "schema_version": "1.0",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "collection": self.collection_name,
            "chunking": {
                "chunk_size": CHUNK_SIZE,
                "overlap": OVERLAP,
            },
            "total_documents": len(documents),
            "total_chunks": len(records),
            "documents": documents,
        }

    def _get_model(self) -> EmbeddingBackend:
        if self._model is None:
            self._model = self._embedding_factory(self.model_name)
        return self._model

    def _get_reranker(self) -> RerankerBackend:
        if self._reranker is None:
            self._reranker = self._reranker_factory(self.rerank_model_name)
        return self._reranker

    def _operational_event(self, name):
        if self.event_sink is not None:
            try:
                self.event_sink(name)
            except Exception:
                pass

    @_synchronized
    def prepare(self):
        """Initialize local models explicitly for HTTP readiness, outside queries."""
        self._require_initialized()
        self._get_model().encode(["readiness"], normalize_embeddings=True)
        if RERANK_ENABLED:
            self._get_reranker().predict([("readiness", "readiness")], show_progress_bar=False)

    @_synchronized
    def index_version(self) -> str | None:
        """Generation owned by this snapshot, rather than the active pointer."""
        self._require_initialized()
        return getattr(self._reader, "generation", None)

    @_synchronized
    def check_dependencies(self):
        """Use prepared model state and a connection heartbeat, never retrieval."""
        self._require_initialized()
        if self._model is None or (RERANK_ENABLED and self._reranker is None):
            raise RuntimeError("Local models are not prepared")
        self._reader.check_dependencies()

    @_synchronized
    def _keyword_scores(self, question, records, source=None):
        return keyword_scores(question, records, source, self._bm25_documents, self._bm25_corpora)

    def _load_records(self, question: str, mode: str, source: str | None, k: int = RAG_TOP_K) -> list[dict]:
        if mode in {"semantic", "hybrid"}:
            count = self.collection.count()
            if count == 0:
                return []
            limit = self.semantic_candidate_limit
            if limit and k <= limit and not _is_comprehensive(question):
                count = min(count, max(k, limit, RERANK_CANDIDATES if RERANK_ENABLED else 0))
            question_vector = self._get_model().encode(
                question,
                normalize_embeddings=True,
            ).tolist()
            return query_records(self.collection, question_vector, count, source)

        return read_records(self.collection, source)

    def _expand_evidence(self, selected, ranked, k, comprehensive):
        return expand_evidence(
            selected, ranked, k, comprehensive, enabled=self.evidence_expansion,
            neighbors=self._evidence_neighbors,
            load_positions=lambda source: evidence_positions(self.collection, source),
            on_fallback=self._operational_event,
        )

    @_synchronized
    def retrieve(
        self,
        question: str,
        k: int | None = None,
        source: str | None = None,
        method: str | None = None,
        mode: str | None = None,
        search_type: str | None = None,
    ) -> list[Evidence]:
        """Retrieve relevant chunks with semantic, BM25, or hybrid ranking.

        ``hybrid`` combines normalized semantic similarity with normalized BM25
        scores. ``method``, ``mode``, and ``search_type`` are accepted aliases.
        """
        self._require_initialized()
        if question is not None and not isinstance(question, str):
            raise ValueError("Question must be a string")
        if source is not None and not isinstance(source, str):
            raise ValueError("Source must be a string")
        question = question or ""
        if not question.strip():
            return []
        if k is None:
            k = RAG_TOP_K
        if type(k) is not int or k < 1:
            raise ValueError("k must be at least 1")
        selected_mode = _canonical_search_mode(method, mode, search_type)
        chunks = self._load_records(question, selected_mode, source, k)
        if not chunks:
            return []

        raw_keyword_scores = self._keyword_scores(question, chunks, source)
        _rank_chunks(chunks, raw_keyword_scores, selected_mode)
        eligible, is_comprehensive = _eligible_chunks(chunks, question)

        if RERANK_ENABLED and eligible:
            candidates = _postprocess_results(
                eligible,
                k,
                is_comprehensive,
                limit=max(k, RERANK_CANDIDATES),
            )
            try:
                pairs = [(question, chunk["text"]) for chunk in candidates]
                rerank_scores = self._get_reranker().predict(
                    pairs,
                    show_progress_bar=False,
                )
                selected = _rerank_results(candidates, rerank_scores, k, is_comprehensive)
            except Exception as error:
                # Retrieval remains usable if the optional reranker model cannot
                # be downloaded or loaded in the current environment.
                self._operational_event("reranker_fallback")
                print("Reranker unavailable; using hybrid ranking")
                for chunk in chunks:
                    chunk.pop('rerank_score', None)
            else:
                return self._expand_evidence(selected, chunks, k, is_comprehensive)

        return self._expand_evidence(_postprocess_results(eligible, k, is_comprehensive), chunks, k, is_comprehensive)


def _bm25_scores(question: str, records: list[dict]) -> list[float]:
    """Compatibility entry point; the historical implementation is offline-only."""
    from scripts.reference_retrieval import _bm25_scores as reference_scores
    return reference_scores(question, records)


_default = None


def initialize(storage=None):
    global _default
    replacement = Retriever(storage).initialize()
    previous, _default = _default, replacement
    if previous is not None:
        previous.close()
    return replacement


def _initialized_default():
    if _default is None:
        raise RuntimeError("Call rag.retriever.initialize() before retrieval")
    return _default


def retrieve(question, k=None, source=None, method=None, mode=None, search_type=None):
    return _initialized_default().retrieve(question, k, source, method, mode, search_type)


def refresh_collection():
    _initialized_default().refresh_collection()


def get_chunk_export():
    return _initialized_default().get_chunk_export()
