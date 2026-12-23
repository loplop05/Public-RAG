"""Retrieval evaluation and its existing evidence relevance rules."""

import re
from rag.config import RAG_TOP_K
from .dataset import EVAL_CASES
from .metrics import (recall_at_k, precision_at_k, context_precision, r_precision_at_k,
                      reciprocal_rank, _percentage, _f1_score)


def _source_matches(chunk, expected_source):
    return bool(
        expected_source
        and chunk.get("source", "").replace("\\", "/").endswith(expected_source)
    )


def _relevant_chunk_ids(chunks, case):
    """Build relevance labels from the expected source and answer terms."""
    expected_source = case.get("source")
    all_terms = [term.lower() for term in case.get("terms", [])]
    # Standalone numbers are too broad to label a chunk as relevant (for
    # example, many course chunks may contain the number "3").
    expected_terms = [term for term in all_terms if not term.strip().isdigit()] or all_terms
    if not expected_source or not expected_terms:
        return []

    return [
        chunk["id"]
        for chunk in chunks
        if _source_matches(chunk, expected_source)
        and any(term in chunk.get("text", "").lower() for term in expected_terms)
    ]


_QUESTION_STOP_WORDS = {
    "a", "an", "and", "are", "be", "can", "does", "do", "for", "from",
    "has", "have", "how", "in", "is", "it", "many", "of", "on", "the",
    "to", "was", "what", "when", "where", "which", "who", "why", "with",
    "year", "years",
}


def _question_terms(question):
    return [
        token for token in re.findall(r"[a-z0-9]+", question.lower())
        if token not in _QUESTION_STOP_WORDS and len(token) > 2
    ]


def _has_direct_support(question, chunks):
    """Treat related-but-incomplete evidence as insufficient for abstention tests."""
    terms = _question_terms(question)
    if not terms:
        return bool(chunks)
    for chunk in chunks:
        sentences = re.split(r"[.!?]+", chunk.get("text", "").lower())
        if any(
            all(term in re.findall(r"[a-z0-9]+", sentence) for term in terms)
            for sentence in sentences
        ):
            return True
    return False


def _case_explanation(case, passed, relevant_retrieved, relevant_total, retrieved_count):
    if not case.get("should_answer", True):
        if passed:
            if retrieved_count:
                return "Related chunks were retrieved, but none directly supported the complete question, so the system correctly abstained."
            return "No matching evidence was retrieved, so the system correctly abstained."
        return "Evidence was retrieved for an unsupported question, which can lead to an invented answer."

    if not relevant_total:
        return "No labeled relevant chunk was found for this test case, so it needs manual review."
    if relevant_retrieved == 0:
        return "None of the relevant chunks reached the top results, so the answer would lack evidence."
    if relevant_retrieved < relevant_total:
        return (
            f"The top results contain {relevant_retrieved} of {relevant_total} relevant chunks; "
            "some supporting facts may be missed."
        )
    if retrieved_count > relevant_retrieved:
        return (
            f"All {relevant_total} relevant chunks were found, but "
            f"{retrieved_count - relevant_retrieved} extra chunks were also retrieved."
        )
    return "All labeled relevant chunks were retrieved without extra evidence."


def run_evaluation(retrieve_fn, k=None):
    """Check whether the top evidence chunks contain the expected answer."""
    if k is None:
        k = RAG_TOP_K
    results = []

    for case in EVAL_CASES:
        question = case["question"]
        expected_source = case["source"]
        expected_terms = case["terms"]
        should_answer = case.get("should_answer", True)
        # Keep the actual context window separate from the larger ranked set
        # used to discover all labeled relevant chunks.
        chunks = retrieve_fn(question, k=k)
        ranked_chunks = retrieve_fn(question, k=max(k, 1000))
        relevant_ids = _relevant_chunk_ids(ranked_chunks, case)
        context_ids = [chunk["id"] for chunk in chunks]
        ranked_ids = [chunk["id"] for chunk in ranked_chunks]
        precision = precision_at_k(context_ids, relevant_ids, k) if relevant_ids else None
        capped_precision = r_precision_at_k(context_ids, relevant_ids, k)
        context_precision_value = context_precision(context_ids, relevant_ids)
        recall = recall_at_k(context_ids, relevant_ids, k) if relevant_ids else None
        top_k_ids = set(context_ids[:k])
        relevant_retrieved = len(top_k_ids & set(relevant_ids))
        reciprocal = reciprocal_rank(ranked_ids, relevant_ids) if relevant_ids else None
        top_chunk = chunks[0] if chunks else {}
        relevant_chunks = [
            chunk for chunk in chunks
            if _source_matches(chunk, expected_source)
        ]
        evidence_text = "\n".join(chunk.get("text", "") for chunk in relevant_chunks).lower()
        found_terms = [term for term in expected_terms if term.lower() in evidence_text]
        missing_terms = [term for term in expected_terms if term.lower() not in evidence_text]
        correct = (
            not _has_direct_support(question, chunks)
            if not should_answer
            else bool(relevant_chunks) and not missing_terms
        )
        results.append({
            "question": question,
            "expected_source": expected_source,
            "expected_answer": case["answer"],
            "should_answer": should_answer,
            "expected_terms": expected_terms,
            "found_terms": found_terms,
            "missing_terms": missing_terms,
            "passed": correct,
            "top_source": top_chunk.get("source"),
            "top_chunk": top_chunk.get("chunk_index"),
            "retrieved_text": "\n".join(chunk.get("text", "") for chunk in relevant_chunks) or top_chunk.get("text", ""),
            "relevant_chunks": len(relevant_ids),
            "precision_at_k": round(precision, 4) if precision is not None else None,
            "capped_precision_at_k": round(capped_precision, 4) if capped_precision is not None else None,
            "context_precision_at_k": round(context_precision_value, 4) if context_precision_value is not None else None,
            "recall_at_k": round(recall, 4) if recall is not None else None,
            "precision_percentage": _percentage(precision),
            "capped_precision_percentage": _percentage(capped_precision),
            "context_precision_percentage": _percentage(context_precision_value),
            "recall_percentage": _percentage(recall),
            "relevant_retrieved": relevant_retrieved,
            "relevant_total": len(relevant_ids),
            "retrieved_count": len(chunks),
            "first_relevant_rank": round(1 / reciprocal, 2) if reciprocal else None,
            "explanation": _case_explanation(
                case,
                correct,
                relevant_retrieved,
                len(relevant_ids),
                len(chunks),
            ),
        })

    passed = sum(result["passed"] for result in results)
    precision_values = [
        result["precision_at_k"]
        for result in results
        if result["precision_at_k"] is not None
    ]
    capped_precision_values = [
        result["capped_precision_at_k"]
        for result in results
        if result["capped_precision_at_k"] is not None
    ]
    context_precision_values = [
        result["context_precision_at_k"]
        for result in results
        if result["context_precision_at_k"] is not None
    ]
    recall_values = [
        result["recall_at_k"]
        for result in results
        if result["recall_at_k"] is not None
    ]
    average_precision = (
        sum(precision_values) / len(precision_values)
        if precision_values else None
    )
    average_capped_precision = (
        sum(capped_precision_values) / len(capped_precision_values)
        if capped_precision_values else None
    )
    average_context_precision = (
        sum(context_precision_values) / len(context_precision_values)
        if context_precision_values else None
    )
    average_recall = (
        sum(recall_values) / len(recall_values)
        if recall_values else None
    )
    f1 = _f1_score(average_precision, average_recall)
    context_f1 = _f1_score(average_context_precision, average_recall)
    reciprocal_values = [
        result["first_relevant_rank"]
        for result in results
        if result["first_relevant_rank"] is not None
    ]
    mean_reciprocal_rank = (
        sum(1 / rank for rank in reciprocal_values) / len(reciprocal_values)
        if reciprocal_values else None
    )
    no_answer_results = [result for result in results if not result["should_answer"]]
    no_answer_passed = sum(result["passed"] for result in no_answer_results)
    pass_rate = passed / len(results) if results else None
    no_answer_rate = (
        no_answer_passed / len(no_answer_results)
        if no_answer_results else None
    )

    if (
        pass_rate is not None
        and pass_rate >= 0.9
        and average_recall is not None
        and average_recall >= 0.9
        and average_context_precision is not None
        and average_context_precision >= 0.6
    ):
        quality_label = "Strong retrieval"
    elif average_recall is not None and average_recall >= 0.8:
        quality_label = "Good coverage; improve focus"
    else:
        quality_label = "Needs retrieval improvement"

    quality_reasons = []
    if average_recall is not None:
        quality_reasons.append(
            f"Recall is {_percentage(average_recall)}%, so the retriever finds most labeled evidence."
        )
    if average_precision is not None:
        quality_reasons.append(
            f"Precision@{k} is {_percentage(average_precision)}%, using the fixed evaluation denominator."
        )
    if average_capped_precision is not None:
        quality_reasons.append(
            f"Capped precision is {_percentage(average_capped_precision)}%, normalizing by the number of relevant chunks."
        )
    if average_context_precision is not None:
        quality_reasons.append(
            f"Context precision is {_percentage(average_context_precision)}%, measuring the chunks sent to the generator."
        )
    if no_answer_rate is not None:
        quality_reasons.append(
            f"Unsupported-question accuracy is {_percentage(no_answer_rate)}%, showing whether the system knows when to abstain."
        )

    return {
        "total": len(results),
        "passed": passed,
        "needs_review": len(results) - passed,
        "k": k,
        "precision_at_k": round(average_precision, 4) if average_precision is not None else None,
        "capped_precision_at_k": round(average_capped_precision, 4) if average_capped_precision is not None else None,
        "context_precision_at_k": round(average_context_precision, 4) if average_context_precision is not None else None,
        "recall_at_k": round(average_recall, 4) if average_recall is not None else None,
        "precision_percentage": _percentage(average_precision),
        "capped_precision_percentage": _percentage(average_capped_precision),
        "context_precision_percentage": _percentage(average_context_precision),
        "recall_percentage": _percentage(average_recall),
        "f1_at_k": round(f1, 4) if f1 is not None else None,
        "f1_percentage": _percentage(f1),
        "context_f1_at_k": round(context_f1, 4) if context_f1 is not None else None,
        "context_f1_percentage": _percentage(context_f1),
        "mean_reciprocal_rank": round(mean_reciprocal_rank, 4) if mean_reciprocal_rank is not None else None,
        "mrr_percentage": _percentage(mean_reciprocal_rank),
        "pass_percentage": _percentage(pass_rate),
        "no_answer_passed": no_answer_passed,
        "no_answer_total": len(no_answer_results),
        "no_answer_percentage": _percentage(no_answer_rate),
        "quality_label": quality_label,
        "quality_explanation": " ".join(quality_reasons),
        "metric_cases": len(precision_values),
        "results": results,
    }
