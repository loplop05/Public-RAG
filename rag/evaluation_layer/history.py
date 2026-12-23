"""Evaluation JSONL history, comparisons and runtime configuration capture."""

import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from rag.config import RAG_TOP_K, RAG_MIN_SCORE, CHUNK_SIZE, OVERLAP, EVALUATION_HISTORY_PATH


def _runtime_evaluation_config(k):
    from rag import retriever

    return {
        "search_mode": retriever.DEFAULT_SEARCH_MODE,
        "hybrid_semantic_weight": retriever.HYBRID_SEMANTIC_WEIGHT,
        "min_score": RAG_MIN_SCORE,
        "comprehensive_min_score": retriever.RAG_COMPREHENSIVE_MIN_SCORE,
        "rerank_enabled": retriever.RERANK_ENABLED,
        "rerank_model": retriever.RERANK_MODEL_NAME,
        "rerank_candidates": retriever.RERANK_CANDIDATES,
        "rerank_min_score": retriever.RERANK_MIN_SCORE,
        "rerank_relative_cutoff": retriever.RERANK_RELATIVE_CUTOFF,
        "max_chunks_per_source": retriever.MAX_CHUNKS_PER_SOURCE,
        "chunk_size": CHUNK_SIZE,
        "overlap": OVERLAP,
        "k": k,
    }


def record_evaluation_run(report, run_type="retrieval", history_path=None):
    """Append one evaluation report to the local JSONL history."""
    path = Path(history_path or EVALUATION_HISTORY_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "run_id": uuid4().hex[:12],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "type": run_type,
        "config": _runtime_evaluation_config(report.get("k", RAG_TOP_K)),
        "metrics": {
            key: value
            for key, value in report.items()
            if key not in {"results", "quality_explanation"}
        },
        "results": report.get("results", []),
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def load_evaluation_history(history_path=None):
    path = Path(history_path or EVALUATION_HISTORY_PATH)
    if not path.exists():
        return []
    runs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            runs.append(record)
    return runs


def _select_history_run(runs, identifier):
    for index, run in enumerate(runs):
        if str(index) == str(identifier) or run.get("run_id") == identifier:
            return index, run
    raise ValueError(f"Evaluation run not found: {identifier}")


def summarize_failures(runs, limit=10):
    failures = {}
    for run in runs:
        for result in run.get("results", []):
            if result.get("passed"):
                continue
            key = (result.get("question", ""), result.get("expected_source"))
            entry = failures.setdefault(
                key,
                {"question": key[0], "source": key[1], "count": 0, "run_ids": []},
            )
            entry["count"] += 1
            entry["run_ids"].append(run.get("run_id"))
    return sorted(
        failures.values(),
        key=lambda item: (-item["count"], item["question"]),
    )[:limit]


def compare_evaluation_runs(left, right):
    metric_names = (
        "precision_percentage", "capped_precision_percentage",
        "context_precision_percentage", "recall_percentage", "f1_percentage",
        "mrr_percentage", "no_answer_percentage", "pass_percentage",
    )
    left_metrics = left.get("metrics", {})
    right_metrics = right.get("metrics", {})
    return {
        name: {
            "left": left_metrics.get(name),
            "right": right_metrics.get(name),
            "delta": (
                right_metrics.get(name) - left_metrics.get(name)
                if isinstance(left_metrics.get(name), (int, float))
                and isinstance(right_metrics.get(name), (int, float))
                else None
            ),
        }
        for name in metric_names
    }
