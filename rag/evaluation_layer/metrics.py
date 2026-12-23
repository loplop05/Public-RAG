"""Existing retrieval and answer metric formulas, unchanged."""


def recall_at_k(ranked_ids, relevant_ids, k):
    relevant_ids = set(relevant_ids)

    if not relevant_ids:
        return None

    retrieved = set(ranked_ids[:k])

    return len(retrieved & relevant_ids) / len(relevant_ids)


def precision_at_k(ranked_ids, relevant_ids, k):
    relevant_ids = set(relevant_ids)

    if k < 1:
        raise ValueError("k must be at least 1")

    retrieved = ranked_ids[:k]

    relevant_count = sum(
        chunk_id in relevant_ids
        for chunk_id in retrieved
    )

    return relevant_count / k


def context_precision(context_ids, relevant_ids):
    """Precision using the chunks actually sent to answer generation."""
    relevant_ids = set(relevant_ids)
    if not context_ids or not relevant_ids:
        return None
    return len(set(context_ids) & relevant_ids) / len(context_ids)


def r_precision_at_k(ranked_ids, relevant_ids, k):
    """Capped precision with a denominator of min(k, number of relevant chunks)."""
    relevant_ids = set(relevant_ids)
    if not relevant_ids:
        return None
    r = min(k, len(relevant_ids))
    if r < 1:
        return None
    retrieved = set(ranked_ids[:r])
    return len(retrieved & relevant_ids) / r


def reciprocal_rank(ranked_ids, relevant_ids):
    relevant_ids = set(relevant_ids)

    for rank, chunk_id in enumerate(ranked_ids, start=1):
        if chunk_id in relevant_ids:
            return 1 / rank

    return 0


def _percentage(value):
    return round(value * 100, 2) if value is not None else None


def _f1_score(precision, recall):
    if precision is None or recall is None or precision + recall == 0:
        return None
    return 2 * precision * recall / (precision + recall)


def _percentage_from_count(numerator, denominator):
    if not denominator:
        return None
    return round(100 * numerator / denominator, 2)
