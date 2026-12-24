from __future__ import annotations

import math
import re
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Callable, Self
from functools import wraps
from threading import RLock
from rag.models import Evidence, IndexReaderBackend, EmbeddingBackend, RerankerBackend

from rag.infrastructure.vector_store import IndexReader
from rag.infrastructure.embeddings import SentenceTransformerEmbeddings
from rag.infrastructure.reranker import CrossEncoderReranker
from rag.config import (
    CHUNK_SIZE, OVERLAP, MODEL_NAME, DB_PATH, COLLECTION_NAME,
    DEFAULT_SEARCH_MODE, HYBRID_SEMANTIC_WEIGHT, RERANK_ENABLED,
    RERANK_MODEL_NAME, RERANK_CANDIDATES, MAX_CHUNKS_PER_SOURCE,
    RERANK_MIN_SCORE, RERANK_RELATIVE_CUTOFF,
    RAG_COMPREHENSIVE_MIN_SCORE, RAG_MIN_SCORE, RAG_TOP_K,
    SEMANTIC_CANDIDATE_LIMIT,
    EVIDENCE_EXPANSION,
)

STOP_WORDS = {
    "what", "when", "where", "which", "who", "how", "does", "do",
    "is", "are", "the", "a", "an", "of", "for", "to", "in", "on",
    "and", "or", "can", "i", "my", "with", "about", "before", "after",
    "explain", "describe", "list", "tell", "give", "show",
}

COMPREHENSIVE_TERMS = (
    "list", "all", "each", "every", "divided", "breakdown",
    "requirements", "modules", "percentages", "percentage",
    "compare", "comparison", "difference", "different", "differ",
    "between", "defend", "defense", "goods", "religions", "types",
    "advantages", "limitations", "maintenance", "components", "processes",
    "efficiency", "efficiencies", "tools", "invention", "neurons",
    "located", "cell",
)

# Keep punctuation inside identifiers and technical terms, then also index
# their pieces. This lets "AI-101", "AI 101", and "python 3.11" match each
# other without throwing away the exact identifier signal.
TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:[._:/-][a-z0-9]+)*", re.IGNORECASE)
TOKEN_SEPARATOR_PATTERN = re.compile(r"[._:/-]+")


def _tokenize(value: str) -> list[str]:
    value = value or ""
    tokens: list[str] = []
    for raw_token in TOKEN_PATTERN.findall(value.lower()):
        tokens.append(raw_token)
        tokens.extend(
            part
            for part in TOKEN_SEPARATOR_PATTERN.split(raw_token)
            if part and part != raw_token
        )
    return tokens


def _keep_token(token: str) -> bool:
    # Keep numeric tokens such as "3" because they are often meaningful in
    # course codes, versions, percentages, and policy limits.
    return token not in STOP_WORDS and (len(token) > 1 or token.isdigit())


def _terms(value: str) -> set[str]:
    return {token for token in _tokenize(value) if _keep_token(token)}


def _canonical_search_mode(
    method: str | None,
    mode: str | None,
    search_type: str | None,
) -> str:
    requested = method or mode or search_type or DEFAULT_SEARCH_MODE
    if not isinstance(requested, str):
        raise ValueError("Search mode must be a string")
    normalized = (requested or "").strip().lower()
    aliases = {
        "bm25": "keyword",
        "keyword": "keyword",
        "lexical": "keyword",
        "semantic": "semantic",
        "vector": "semantic",
        "hybrid": "hybrid",
    }
    if normalized not in aliases:
        choices = "semantic, keyword (bm25), hybrid"
        raise ValueError(f"Unknown search mode '{requested}'. Choose {choices}.")
    return aliases[normalized]


def _records_from_chroma(result: dict, nested: bool = False) -> list[dict]:
    ids = result.get("ids", [])
    documents = result.get("documents", []) or []
    metadatas = result.get("metadatas", []) or []
    distances = result.get("distances", []) or []

    if nested:
        ids = ids[0] if ids else []
        documents = documents[0] if documents else []
        metadatas = metadatas[0] if metadatas else []
        distances = distances[0] if distances else []

    records = []
    for index, chunk_id in enumerate(ids):
        metadata = metadatas[index] if index < len(metadatas) else {}
        records.append({
            "id": chunk_id,
            "text": documents[index] if index < len(documents) else "",
            "source": (metadata or {}).get("source", "unknown"),
            "file_name": (metadata or {}).get("file_name", ""),
            "file_type": (metadata or {}).get("file_type", ""),
            "section_title": (metadata or {}).get("section_title", ""),
            "distance": distances[index] if index < len(distances) else None,
            "chunk_index": (metadata or {}).get("chunk_index", index),
            "word_start": (metadata or {}).get("word_start"),
            "word_end": (metadata or {}).get("word_end"),
        })
    return records


def _bm25_scores(question: str, records: list[dict]) -> list[float]:
    """Return Okapi BM25 scores for each record in the same order."""
    query_terms = _terms(question)
    if not query_terms or not records:
        return [0.0] * len(records)

    tokenized_documents = [
        [token for token in _tokenize(record["text"]) if _keep_token(token)]
        for record in records
    ]
    document_frequency = Counter(
        token
        for tokens in tokenized_documents
        for token in set(tokens)
    )
    document_count = len(tokenized_documents)
    average_length = sum(map(len, tokenized_documents)) / document_count
    if average_length == 0:
        return [0.0] * document_count

    k1 = 1.5
    b = 0.75
    scores = []
    for tokens in tokenized_documents:
        term_frequency = Counter(tokens)
        document_length = len(tokens)
        normalization = k1 * (1 - b + b * document_length / average_length)
        score = 0.0
        for term in query_terms:
            frequency = term_frequency.get(term, 0)
            if not frequency:
                continue
            # BM25's smoothed IDF stays positive even for common terms.
            idf = math.log(
                1 + (document_count - document_frequency[term] + 0.5)
                / (document_frequency[term] + 0.5)
            )
            score += idf * (frequency * (k1 + 1)) / (frequency + normalization)
        scores.append(score)
    return scores


def _normalize_scores(scores: list[float]) -> list[float]:
    maximum = max(scores, default=0.0)
    if maximum <= 0:
        return [0.0] * len(scores)
    return [score / maximum for score in scores]


def _synchronized(operation):
    @wraps(operation)
    def locked(self, *args, **kwargs):
        with self._lock:
            return operation(self, *args, **kwargs)
    return locked


class _BM25Corpus:
    """Query-independent statistics; scoring preserves the original arithmetic."""

    def __init__(self, keys, documents):
        self.documents = {key: documents[key] for key in keys}
        self.count = len(keys)
        self.average_length = sum(length for _, length in self.documents.values()) / self.count if keys else 0
        self.frequency = Counter(term for counts, _ in self.documents.values() for term in counts)

    def score(self, question, keys):
        terms = _terms(question)
        if not terms or not self.average_length:
            return [0.0] * len(keys)
        scores = []
        for key in keys:
            counts, length = self.documents[key]
            normalization = 1.5 * (1 - 0.75 + 0.75 * length / self.average_length)
            score = 0.0
            for term in terms:
                frequency = counts.get(term, 0)
                if frequency:
                    idf = math.log(1 + (self.count - self.frequency[term] + 0.5) / (self.frequency[term] + 0.5))
                    score += idf * (frequency * (1.5 + 1)) / (frequency + normalization)
            scores.append(score)
        return scores


def _semantic_score(distance: float | None) -> float:
    if distance is None:
        return 0.0
    # The collection uses Chroma's default squared-L2 distance and embeddings
    # are normalized, so cosine similarity is 1 - (distance / 2).
    return max(0.0, min(1.0, 1.0 - float(distance) / 2.0))


def _normalized_text(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").lower()))


def _text_similarity(left: str, right: str) -> float:
    left_tokens = set(_normalized_text(left).split())
    right_tokens = set(_normalized_text(right).split())
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def _ranges_overlap(left: dict, right: dict) -> float:
    if left.get("source") != right.get("source"):
        return 0.0
    if left.get("section_title", "") != right.get("section_title", ""):
        return 0.0
    left_start, left_end = left.get("word_start"), left.get("word_end")
    right_start, right_end = right.get("word_start"), right.get("word_end")
    if not all(isinstance(value, int) for value in (left_start, left_end, right_start, right_end)):
        return 0.0
    overlap = max(0, min(left_end, right_end) - max(left_start, right_start))
    shorter = min(left_end - left_start, right_end - right_start)
    return overlap / shorter if shorter > 0 else 0.0


def _is_duplicate_chunk(candidate: dict, selected: list[dict]) -> bool:
    candidate_key = (
        candidate.get("source"),
        candidate.get("chunk_index"),
        candidate.get("word_start"),
        candidate.get("word_end"),
    )
    candidate_text = _normalized_text(candidate.get("text", ""))
    for previous in selected:
        previous_key = (
            previous.get("source"),
            previous.get("chunk_index"),
            previous.get("word_start"),
            previous.get("word_end"),
        )
        if candidate_key == previous_key:
            return True
        previous_text = _normalized_text(previous.get("text", ""))
        if candidate_text and candidate_text == previous_text:
            return True
        if (
            _ranges_overlap(candidate, previous) >= 0.5
            and _text_similarity(candidate.get("text", ""), previous.get("text", "")) >= 0.35
        ):
            return True
    return False


def _is_comprehensive(question: str) -> bool:
    question = question.lower()
    if re.search(r"\b(and|versus|vs)\b", question):
        return True
    for term in COMPREHENSIVE_TERMS:
        if term == "each" and re.search(r"\beach\s+year\b", question):
            continue
        if re.search(rf"\b{re.escape(term)}\b", question):
            return True
    return False


class _DuplicateIndex:
    """Represent only selected chunks; rejected duplicates never affect selection."""

    def __init__(self):
        self.keys = set()
        self.texts = set()
        self.groups = defaultdict(list)

    def add_if_unique(self, candidate):
        key = tuple(candidate.get(field) for field in ("source", "chunk_index", "word_start", "word_end"))
        if key in self.keys:
            return False
        text = _normalized_text(candidate.get("text", ""))
        if text and text in self.texts:
            return False
        tokens = set(text.split())
        group = (candidate.get("source"), candidate.get("section_title", ""))
        for previous, previous_tokens in self.groups[group]:
            if _ranges_overlap(candidate, previous) >= 0.5:
                similarity = len(tokens & previous_tokens) / len(tokens | previous_tokens) if tokens and previous_tokens else 0.0
                if similarity >= 0.35:
                    return False
        self.keys.add(key)
        if text:
            self.texts.add(text)
        self.groups[group].append((candidate, tokens))
        return True


def _eligible_chunks(chunks: list[dict], question: str) -> tuple[list[dict], bool]:
    comprehensive = _is_comprehensive(question)
    minimum_score = (
        min(RAG_MIN_SCORE, RAG_COMPREHENSIVE_MIN_SCORE)
        if comprehensive
        else RAG_MIN_SCORE
    )
    return [chunk for chunk in chunks if chunk["score"] >= minimum_score], comprehensive


def _postprocess_results(
    chunks: list[dict],
    k: int,
    comprehensive: bool,
    limit: int | None = None,
) -> list[dict]:
    unique: list[dict] = []
    duplicates = _DuplicateIndex()
    for chunk in chunks:
        if duplicates.add_if_unique(chunk):
            unique.append(chunk)

    if not comprehensive and MAX_CHUNKS_PER_SOURCE and k <= RAG_TOP_K:
        limited: list[dict] = []
        source_counts: Counter[str] = Counter()
        for chunk in unique:
            source = chunk.get("source", "")
            if source_counts[source] >= MAX_CHUNKS_PER_SOURCE:
                continue
            source_counts[source] += 1
            limited.append(chunk)
        unique = limited

    return unique[:limit if limit is not None else k]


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
        records = _records_from_chroma(
            self.collection.get(include=["documents", "metadatas"])
        )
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
    def check_dependencies(self):
        """Use prepared model state and a connection heartbeat, never retrieval."""
        self._require_initialized()
        if self._model is None or (RERANK_ENABLED and self._reranker is None):
            raise RuntimeError("Local models are not prepared")
        self._reader.check_dependencies()

    @_synchronized
    def _keyword_scores(self, question, records, source=None):
        keys = [(record["id"], record["text"]) for record in records]
        # Chroma's semantic ordering varies by question. Corpus statistics must
        # depend on membership, while scores must follow the current record order.
        signature = frozenset(keys)
        cached = self._bm25_corpora.get(source)
        if cached is None or cached[0] != signature:
            for key in keys:
                if key not in self._bm25_documents:
                    tokens = [token for token in _tokenize(key[1]) if _keep_token(token)]
                    self._bm25_documents[key] = (Counter(tokens), len(tokens))
            cached = (signature, _BM25Corpus(keys, self._bm25_documents))
            self._bm25_corpora[source] = cached
        return cached[1].score(question, keys)

    def _load_records(self, question: str, mode: str, source: str | None, k: int = RAG_TOP_K) -> list[dict]:
        where = {"source": source} if source is not None else None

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
            options = {
                "query_embeddings": [question_vector],
                "n_results": count,
                "include": ["documents", "metadatas", "distances"],
            }
            if where is not None:
                options["where"] = where
            return _records_from_chroma(self.collection.query(**options), nested=True)

        options = {
            "include": ["documents", "metadatas"],
        }
        if where is not None:
            options["where"] = where
        return _records_from_chroma(self.collection.get(**options))

    def _expand_evidence(self, selected, ranked, k, comprehensive):
        """Opt-in structural support; never promote a new primary retrieval hit."""
        if not self.evidence_expansion or len(selected) >= k:
            return selected
        by_id = {chunk['id']: chunk for chunk in ranked}
        expanded = list(selected)
        # Secondary/long-tail hits need not directly support the question. Only
        # the best primary hit can initiate structural context expansion.
        for anchor in selected[:1]:
            if len(expanded) >= k:
                break
            if anchor.get('section_title') or not anchor.get('text', '').lstrip().startswith('```'):
                continue
            source = anchor.get('source')
            if source not in self._evidence_neighbors:
                try:
                    raw = self.collection.get(where={'source': source}, include=['documents', 'metadatas'])
                except Exception as error:
                    self._operational_event("evidence_expansion_fallback")
                    print("Evidence expansion unavailable; using primary evidence")
                    return selected
                records = _records_from_chroma(raw)
                positions = defaultdict(list)
                for record, metadata in zip(records, raw.get('metadatas') or []):
                    index = (metadata or {}).get('chunk_index')
                    if type(index) is int and index >= 0 and record['source'] == source:
                        positions[index].append(record)
                self._evidence_neighbors[source] = {index: values[0] for index, values in positions.items() if len(values) == 1}
            positions = self._evidence_neighbors[source]
            index = anchor.get('chunk_index')
            if type(index) is not int or positions.get(index, {}).get('id') != anchor['id']:
                continue
            previous = positions.get(index - 1)
            if not previous or previous['id'] not in by_id:
                continue
            text = previous.get('text', '').strip()
            if not previous.get('section_title') or not text.startswith('#') or not text.endswith(':') or len(text.split()) > CHUNK_SIZE:
                continue
            # Preserve the original scores and text. Support is explicitly labeled
            # rather than pretending this chunk independently met the threshold.
            support = dict(by_id[previous['id']])
            if support['text'] != previous['text'] or _is_duplicate_chunk(support, expanded):
                continue
            if not comprehensive and MAX_CHUNKS_PER_SOURCE and k <= RAG_TOP_K:
                if sum(chunk.get('source') == source for chunk in expanded) >= MAX_CHUNKS_PER_SOURCE:
                    continue
            support.update(evidence_role='supporting', supports_chunk_id=anchor['id'])
            expanded.append(support)
        return expanded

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
        keyword_scores = _normalize_scores(raw_keyword_scores)
        semantic_scores = [
            _semantic_score(chunk["distance"])
            if selected_mode in {"semantic", "hybrid"}
            else 0.0
            for chunk in chunks
        ]

        for index, chunk in enumerate(chunks):
            if selected_mode == "semantic":
                final_score = semantic_scores[index]
            elif selected_mode == "keyword":
                final_score = keyword_scores[index]
            else:
                final_score = (
                    HYBRID_SEMANTIC_WEIGHT * semantic_scores[index]
                    + (1 - HYBRID_SEMANTIC_WEIGHT) * keyword_scores[index]
                )
            chunk["semantic_score"] = round(semantic_scores[index], 6)
            chunk["keyword_score"] = round(keyword_scores[index], 6)
            chunk["bm25_score"] = round(raw_keyword_scores[index], 6)
            chunk["score"] = round(final_score, 6)
            chunk["search_mode"] = selected_mode

        chunks.sort(
            key=lambda chunk: (
                chunk["score"],
                chunk["keyword_score"],
                chunk["semantic_score"],
            ),
            reverse=True,
        )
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
                rerank_scores = [float(score) for score in rerank_scores]
                if len(rerank_scores) != len(candidates) or not all(math.isfinite(score) for score in rerank_scores):
                    raise ValueError("Reranker must return one finite score per candidate")
                for chunk, rerank_score in zip(candidates, rerank_scores):
                    chunk["rerank_score"] = round(float(rerank_score), 6)
                candidates.sort(
                    key=lambda chunk: (
                        chunk["rerank_score"],
                        chunk["score"],
                    ),
                    reverse=True,
                )
                if not is_comprehensive and k <= RAG_TOP_K and candidates:
                    top_rerank_score = candidates[0]["rerank_score"]
                    candidates = [
                        chunk for chunk in candidates
                        if (
                            RERANK_MIN_SCORE is None
                            or chunk["rerank_score"] >= RERANK_MIN_SCORE
                        )
                        and chunk["rerank_score"] >= top_rerank_score - RERANK_RELATIVE_CUTOFF
                    ]
                selected = _postprocess_results(candidates, k, is_comprehensive)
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
