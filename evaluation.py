import re


EVAL_CASES = [
    ("What are the prerequisites for AI-101?", "Prerequisites for AI-101"),
    ("What is the late submission penalty?", "Late submission rule"),
    ("How many credit hours is AI-101?", "Credit hours"),
    ("What software is required?", "Required software"),
    ("Can students use AI tools for assignments?", "Artificial intelligence rule"),
    ("How long do students have to request a grade review?", "Grade review rule"),
    ("What are the final project requirements?", "Final project requirement"),
]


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


def reciprocal_rank(ranked_ids, relevant_ids):
    relevant_ids = set(relevant_ids)

    for rank, chunk_id in enumerate(ranked_ids, start=1):
        if chunk_id in relevant_ids:
            return 1 / rank

    return 0


def run_evaluation(retrieve_fn, k=3):
    """Evaluate whether retrieval returns the expected fact for each test question."""
    results = []

    for question, expected_text in EVAL_CASES:
        chunks = retrieve_fn(question, k=k)
        expected = expected_text.lower()
        match_rank = next(
            (
                rank
                for rank, chunk in enumerate(chunks, start=1)
                if expected in chunk.get("text", "").lower()
            ),
            None,
        )
        results.append({
            "question": question,
            "expected": expected_text,
            "passed": match_rank is not None,
            "rank": match_rank,
            "top_source": chunks[0].get("source") if chunks else None,
        })

    passed = sum(result["passed"] for result in results)
    reciprocal_scores = [
        1 / result["rank"] for result in results if result["rank"] is not None
    ]

    return {
        "total": len(results),
        "passed": passed,
        "hit_rate": passed / len(results) if results else 0,
        "mean_reciprocal_rank": (
            sum(reciprocal_scores) / len(results) if results else 0
        ),
        "k": k,
        "results": results,
    }


if __name__ == "__main__":
    from retriever import retrieve

    report = run_evaluation(retrieve)
    print(f"Retrieval evaluation: {report['passed']}/{report['total']} passed")
    print(f"Hit rate@{report['k']}: {report['hit_rate']:.1%}")
    print(f"MRR: {report['mean_reciprocal_rank']:.3f}")
    for result in report["results"]:
        status = "PASS" if result["passed"] else "FAIL"
        print(f"{status}: {result['question']} (rank {result['rank'] or '-'})")
