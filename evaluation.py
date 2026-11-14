EVAL_CASES = [
    {
        "question": "What are the prerequisites for AI-101?",
        "source": "course.txt",
        "terms": ["prerequisites for ai-101", "basic python", "introductory statistics"],
    },
    {
        "question": "What is the late submission penalty?",
        "source": "university_policy.txt",
        "terms": ["late submission rule", "10 percent", "calendar day"],
    },
    {
        "question": "How many credit hours is AI-101?",
        "source": "course.txt",
        "terms": ["credit hours", "3"],
    },
    {
        "question": "What software is required?",
        "source": "course.txt",
        "terms": ["required software", "python 3.11", "chromadb", "sentence transformers"],
    },
    {
        "question": "Can students use AI tools for assignments?",
        "source": "university_policy.txt",
        "terms": ["artificial intelligence rule", "ai tools", "instructor", "assignment"],
    },
    {
        "question": "How long do students have to request a grade review?",
        "source": "university_policy.txt",
        "terms": ["grade review rule", "7 calendar days"],
    },
    {
        "question": "What are the final project requirements?",
        "source": "course.txt",
        "terms": ["final project requirement", "two source documents", "ten questions"],
    },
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
    """Measure whether retrieval returns the expected evidence and source."""
    results = []

    for case in EVAL_CASES:
        question = case["question"]
        expected_source = case["source"]
        expected_terms = case["terms"]
        chunks = retrieve_fn(question, k=k)
        relevant_chunks = [
            chunk for chunk in chunks
            if chunk.get("source", "").replace("\\", "/").endswith(expected_source)
            and any(
                term.lower() in chunk.get("text", "").lower()
                for term in expected_terms
            )
        ]
        combined_text = "\n".join(chunk.get("text", "").lower() for chunk in relevant_chunks)
        found_terms = [term for term in expected_terms if term.lower() in combined_text]
        missing_terms = [term for term in expected_terms if term.lower() not in combined_text]
        match_rank = next(
            (
                rank for rank, chunk in enumerate(chunks, start=1)
                if chunk in relevant_chunks and all(
                    term.lower() in chunk.get("text", "").lower()
                    for term in expected_terms
                )
            ),
            None,
        )
        first_relevant_rank = next(
            (rank for rank, chunk in enumerate(chunks, start=1) if chunk in relevant_chunks),
            None,
        )
        coverage = len(found_terms) / len(expected_terms)
        precision = len(relevant_chunks) / len(chunks) if chunks else 0
        results.append({
            "question": question,
            "expected_source": expected_source,
            "expected_terms": expected_terms,
            "found_terms": found_terms,
            "missing_terms": missing_terms,
            "coverage": coverage,
            "precision": precision,
            "passed": coverage == 1 and first_relevant_rank is not None,
            "rank": match_rank or first_relevant_rank,
            "top_source": chunks[0].get("source") if chunks else None,
            "top_chunk": chunks[0].get("chunk_index") if chunks else None,
            "retrieved": [
                {
                    "source": chunk.get("source"),
                    "chunk": chunk.get("chunk_index"),
                    "text": chunk.get("text", "")[:240],
                }
                for chunk in chunks
            ],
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
        "evidence_coverage": (
            sum(result["coverage"] for result in results) / len(results)
            if results else 0
        ),
        "precision_at_k": (
            sum(result["precision"] for result in results) / len(results)
            if results else 0
        ),
        "k": k,
        "results": results,
    }


if __name__ == "__main__":
    from retriever import retrieve

    report = run_evaluation(retrieve)
    print(f"Retrieval evaluation: {report['passed']}/{report['total']} passed")
    print(f"Hit rate@{report['k']}: {report['hit_rate']:.1%}")
    print(f"Precision@{report['k']}: {report['precision_at_k']:.1%}")
    print(f"Evidence coverage: {report['evidence_coverage']:.1%}")
    print(f"MRR: {report['mean_reciprocal_rank']:.3f}")
    for result in report["results"]:
        status = "PASS" if result["passed"] else "FAIL"
        print(
            f"{status}: {result['question']} "
            f"(rank {result['rank'] or '-'}, coverage {result['coverage']:.0%})"
        )
