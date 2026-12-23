"""Opt-in answer evaluation with injected callbacks and unchanged retry rules."""

import re
import sys
import time
from pathlib import Path
from rag.config import RAG_TOP_K, FULL_EVAL_CACHE_PATH, FULL_EVAL_DELAY, FULL_EVAL_RETRIES, evaluation_model
from .dataset import EVAL_CASES
from .metrics import _percentage_from_count
from .cache import _answer_cache_key, _load_answer_cache, _save_answer_cache


def _is_rate_limit_error(error):
    status_code = getattr(error, "status_code", None)
    if status_code == 429:
        return True
    response = getattr(error, "response", None)
    if getattr(response, "status_code", None) == 429:
        return True
    return "429" in str(error)


def _call_with_backoff(generate_fn, question, context, retries):
    for attempt in range(retries + 1):
        try:
            return generate_fn(question, context)
        except Exception as error:
            if not _is_rate_limit_error(error) or attempt >= retries:
                raise
            time.sleep(min(8.0, 0.5 * (2 ** attempt)))
    raise RuntimeError("Generation retry loop ended unexpectedly")


def _generation_metadata(generate_fn):
    owner = getattr(generate_fn, "__self__", None)
    getter = getattr(owner, "get_last_generation_metadata", None)
    if callable(getter):
        metadata = getter()
        return metadata if isinstance(metadata, dict) else {}
    module = sys.modules.get(getattr(generate_fn, "__module__", ""))
    if module is None:
        return {}
    getter = getattr(module, "get_last_generation_metadata", None)
    if callable(getter):
        metadata = getter()
        return metadata if isinstance(metadata, dict) else {}
    metadata = getattr(module, "LAST_GENERATION_METADATA", {})
    return dict(metadata) if isinstance(metadata, dict) else {}


def _match_text(value):
    value = (value or "").lower().replace("%", " percent ")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def _term_matches(term, answer):
    normalized_term = _match_text(term)
    normalized_answer = _match_text(answer)
    return bool(normalized_term) and normalized_term in normalized_answer


def _is_list_question(question):
    normalized = question.lower()
    return (
        bool(re.search(r"\b(and|all|each|every|list|compare|comparison|difference|types|requirements|modules|percentages)\b", normalized))
        or normalized.startswith(("what are", "which "))
    )


def run_answer_evaluation(
    retrieve_fn,
    build_context_fn,
    generate_fn,
    k=None,
    limit=None,
    cache_path=None,
    model=None,
    delay=None,
    retries=None,
):
    """Run opt-in answer checks with a disk cache and quota-safe retries."""
    if k is None:
        k = RAG_TOP_K
    if limit is not None and limit < 1:
        raise ValueError("limit must be at least 1")
    cases = EVAL_CASES[:limit] if limit is not None else EVAL_CASES
    cache_path = Path(cache_path or FULL_EVAL_CACHE_PATH)
    cache = _load_answer_cache(cache_path)
    model = model or evaluation_model()
    delay = FULL_EVAL_DELAY if delay is None else max(float(delay), 0.0)
    retries = FULL_EVAL_RETRIES if retries is None else max(int(retries), 0)
    results = []
    cache_hits = 0
    api_calls = 0

    for case in cases:
        question = case["question"]
        chunks = retrieve_fn(question, k=k)
        expected_terms = case["terms"]
        should_answer = case.get("should_answer", True)
        answer = ""
        metadata = {}
        cached = False
        error_message = None

        if not chunks:
            answer = "I don't have enough information to answer this question."
            metadata = {"finish_reason": "not_applicable", "truncated": False, "attempts": 0}
        else:
            built_context = build_context_fn(chunks)
            context = built_context[0] if isinstance(built_context, tuple) else built_context
            context = context or ""
            cache_key, context_hash = _answer_cache_key(model, question, context)
            cached_entry = cache.get(cache_key)
            if isinstance(cached_entry, dict) and "answer" in cached_entry:
                answer = cached_entry.get("answer", "")
                metadata = cached_entry.get("metadata", {}) or {}
                cached = True
                cache_hits += 1
            else:
                if api_calls and delay:
                    time.sleep(delay)
                try:
                    answer = _call_with_backoff(generate_fn, question, context, retries)
                    metadata = _generation_metadata(generate_fn)
                    cache[cache_key] = {
                        "model": model,
                        "question": question,
                        "context_hash": context_hash,
                        "answer": answer,
                        "metadata": metadata,
                    }
                    _save_answer_cache(cache_path, cache)
                    api_calls += 1
                except Exception as generation_error:
                    error_message = str(generation_error)
                    answer = ""
                    metadata = {"finish_reason": "error", "truncated": False, "attempts": 0}

        answer = answer or ""
        citations = re.findall(r"\[S(\d+)\]", answer)
        citation_numbers = [int(citation) for citation in citations]
        valid_citations = (
            bool(citations)
            and all(1 <= citation <= len(chunks) for citation in citation_numbers)
        )
        abstained = "i don't have enough information to answer this question" in answer.lower()
        answer_terms_found = [term for term in expected_terms if _term_matches(term, answer)]
        missing_terms = [term for term in expected_terms if term not in answer_terms_found]
        term_completeness = (
            len(answer_terms_found) / len(expected_terms)
            if expected_terms else None
        )
        list_completeness = term_completeness if _is_list_question(question) else None
        truncated = bool(metadata.get("truncated", False))
        if should_answer:
            passed = (
                bool(chunks)
                and not error_message
                and not truncated
                and term_completeness == 1
                and valid_citations
            )
            unsupported_claims = None
        else:
            passed = not error_message and abstained
            unsupported_claims = not abstained
            # No citation is expected for the exact abstention response.
            valid_citations = not citations

        results.append({
            "question": question,
            "expected_source": case.get("source"),
            "expected_answer": case["answer"],
            "should_answer": should_answer,
            "answer": answer,
            "passed": passed,
            "citations": [f"S{citation}" for citation in citations],
            "valid_citations": valid_citations,
            "answer_terms_found": answer_terms_found,
            "missing_terms": missing_terms,
            "term_completeness": term_completeness,
            "list_completeness": list_completeness,
            "abstained": abstained,
            "unsupported_claims": unsupported_claims,
            "truncated": truncated,
            "finish_reason": metadata.get("finish_reason"),
            "generation_attempts": metadata.get("attempts", 0),
            "cached": cached,
            "error": error_message,
        })

    passed = sum(result["passed"] for result in results)
    answerable_results = [result for result in results if result["term_completeness"] is not None]
    list_results = [result for result in results if result["list_completeness"] is not None]
    citation_results = [result for result in answerable_results]
    unsupported_results = [result for result in results if result["unsupported_claims"] is not None]
    term_values = [result["term_completeness"] for result in answerable_results]
    list_values = [result["list_completeness"] for result in list_results]

    return {
        "total": len(results),
        "passed": passed,
        "needs_review": len(results) - passed,
        "k": k,
        "limit": limit,
        "term_completeness_percentage": round(100 * sum(term_values) / len(term_values), 2) if term_values else None,
        "citation_validity_percentage": round(100 * sum(result["valid_citations"] for result in citation_results) / len(citation_results), 2) if citation_results else None,
        "unsupported_claims": sum(result["unsupported_claims"] for result in unsupported_results),
        "unsupported_claims_percentage": _percentage_from_count(sum(result["unsupported_claims"] for result in unsupported_results), len(unsupported_results)),
        "list_completeness_percentage": round(100 * sum(list_values) / len(list_values), 2) if list_values else None,
        "list_cases": len(list_results),
        "truncated_responses": sum(result["truncated"] for result in results),
        "cache_hits": cache_hits,
        "api_calls": api_calls,
        "results": results,
    }
