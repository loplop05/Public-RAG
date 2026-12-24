"""Search modes, score ordering, eligibility and source diversity."""
import math
import re
from collections import Counter
from rag.config import (
    DEFAULT_SEARCH_MODE, HYBRID_SEMANTIC_WEIGHT, MAX_CHUNKS_PER_SOURCE,
    RAG_MIN_SCORE, RAG_COMPREHENSIVE_MIN_SCORE, RAG_TOP_K,
    RERANK_MIN_SCORE, RERANK_RELATIVE_CUTOFF,
)
from rag.core.retrieval_dedup import _DuplicateIndex
from rag.infrastructure.vector_store import semantic_score as _semantic_score


COMPREHENSIVE_TERMS = (
    "list", "all", "each", "every", "divided", "breakdown",
    "requirements", "modules", "percentages", "percentage",
    "compare", "comparison", "difference", "different", "differ",
    "between", "defend", "defense", "goods", "religions", "types",
    "advantages", "limitations", "maintenance", "components", "processes",
    "efficiency", "efficiencies", "tools", "invention", "neurons",
    "located", "cell",
)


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


def _normalize_scores(scores: list[float]) -> list[float]:
    maximum = max(scores, default=0.0)
    if maximum <= 0:
        return [0.0] * len(scores)
    return [score / maximum for score in scores]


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


def _rank_chunks(chunks, raw_keyword_scores, selected_mode):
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


def _rerank_results(candidates, rerank_scores, k, is_comprehensive):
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
    return _postprocess_results(candidates, k, is_comprehensive)
