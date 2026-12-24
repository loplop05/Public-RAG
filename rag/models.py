"""Typed contracts between application services and their CLI/HTTP adapters."""

from dataclasses import dataclass
from typing import Any, Protocol, TypedDict


class Evidence(TypedDict, total=False):
    id: str
    text: str
    source: str
    file_name: str
    file_type: str
    chunk_index: int
    section_title: str
    word_start: int
    word_end: int
    distance: float | None
    score: float
    semantic_score: float
    keyword_score: float
    bm25_score: float
    rerank_score: float
    search_mode: str
    evidence_role: str
    supports_chunk_id: str


class SourceReference(TypedDict):
    id: str
    source: str
    chunk_index: int | str
    section_title: str


@dataclass(frozen=True)
class AskRequest:
    question: str
    k: int | None = None
    source: str | None = None
    method: str = "hybrid"


class AskResult(TypedDict):
    answer: str
    sources: list[SourceReference]
    evidence: list[Evidence]
    search_mode: str


class IngestionResult(TypedDict):
    generation: str
    chunks: int
    indexed: list[str]
    skipped: list[str]
    moved: list[str]
    log: str


class RetrieverBackend(Protocol):
    def initialize(self) -> Any: ...
    def prepare(self) -> None: ...
    def check_dependencies(self) -> None: ...
    def index_version(self) -> str | None: ...
    def refresh_collection(self) -> None: ...
    def close(self) -> None: ...
    def retrieve(self, question: str, k: int | None = None, source: str | None = None,
                 method: str | None = None, mode: str | None = None,
                 search_type: str | None = None) -> list[Evidence]: ...
    def get_chunk_export(self) -> dict[str, Any]: ...


class GeneratorBackend(Protocol):
    def generate_answer(self, question: str, context: str) -> str: ...
    def get_last_generation_metadata(self) -> dict[str, Any]: ...
    def close(self) -> None: ...


class CollectionBackend(Protocol):
    def count(self) -> int: ...
    def get(self, **options) -> dict[str, Any]: ...
    def query(self, **options) -> dict[str, Any]: ...
    def upsert(self, **options) -> None: ...
    def delete(self, **options) -> None: ...


class IndexReaderBackend(Protocol):
    client: Any
    generation: str | None
    def open(self) -> CollectionBackend: ...
    def check_dependencies(self) -> None: ...
    def close(self) -> None: ...


class EmbeddingBackend(Protocol):
    def encode(self, texts: Any, *, normalize_embeddings: bool = True) -> Any: ...


class RerankerBackend(Protocol):
    def predict(self, pairs: Any, *, show_progress_bar: bool = False) -> Any: ...
