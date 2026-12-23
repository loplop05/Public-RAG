"""Backward-compatible evaluation facade.

Functions retain their original signatures. Writes to legacy evaluation globals
are forwarded to every extracted module that used that binding in the monolith.
This preserves dataset rebinding and unittest.mock patch targets without changing
the evaluation algorithms or their call sites.
"""

import sys as _sys
from types import ModuleType as _ModuleType
from rag.evaluation_layer import dataset, metrics, retrieval, answer, history, cache

_MODULES = (dataset, metrics, retrieval, answer, history, cache)
_OWNERS = {
    'EVAL_CASES': dataset,
    'recall_at_k': metrics,
    'precision_at_k': metrics,
    'context_precision': metrics,
    'r_precision_at_k': metrics,
    'reciprocal_rank': metrics,
    '_percentage': metrics,
    '_f1_score': metrics,
    '_percentage_from_count': metrics,
    '_source_matches': retrieval,
    '_relevant_chunk_ids': retrieval,
    '_QUESTION_STOP_WORDS': retrieval,
    '_question_terms': retrieval,
    '_has_direct_support': retrieval,
    '_case_explanation': retrieval,
    'run_evaluation': retrieval,
    '_is_rate_limit_error': answer,
    '_call_with_backoff': answer,
    '_generation_metadata': answer,
    '_match_text': answer,
    '_term_matches': answer,
    '_is_list_question': answer,
    'run_answer_evaluation': answer,
    '_runtime_evaluation_config': history,
    'record_evaluation_run': history,
    'load_evaluation_history': history,
    '_select_history_run': history,
    'summarize_failures': history,
    'compare_evaluation_runs': history,
    '_answer_cache_key': cache,
    '_load_answer_cache': cache,
    '_save_answer_cache': cache,
    'RAG_TOP_K': retrieval,
    'RAG_MIN_SCORE': history,
    'CHUNK_SIZE': history,
    'OVERLAP': history,
    'FULL_EVAL_CACHE_PATH': answer,
    'EVALUATION_HISTORY_PATH': history,
    'FULL_EVAL_DELAY': answer,
    'FULL_EVAL_RETRIES': answer,
    'evaluation_model': answer,
    'hashlib': cache,
    'json': history,
    're': retrieval,
    'sys': answer,
    'time': answer,
    'datetime': history,
    'timezone': history,
    'Path': history,
    'uuid4': history,
}

for _name, _owner in _OWNERS.items():
    globals()[_name] = getattr(_owner, _name)

__all__ = [name for name in _OWNERS if not name.startswith("_")]


class _EvaluationFacade(_ModuleType):
    def __getattribute__(self, name):
        owners = _ModuleType.__getattribute__(self, "__dict__").get("_OWNERS", {})
        if name in owners:
            return getattr(owners[name], name)
        return _ModuleType.__getattribute__(self, name)

    def __setattr__(self, name, value):
        _ModuleType.__setattr__(self, name, value)
        if name in self._OWNERS:
            for module in self._MODULES:
                if name in vars(module):
                    setattr(module, name, value)


_module = _sys.modules.get(__name__)
if _module is not None and vars(_module) is globals():
    _module.__class__ = _EvaluationFacade

if __name__ == "__main__":
    from rag.services import RAGService

    with RAGService() as service:
        report = service.evaluate(record=False)
    print(f"Evidence checks passed: {report['passed']}/{report['total']}")
    print(f"Needs review: {report['needs_review']}")
    print(f"Precision@{report['k']}: {report['precision_percentage']}%")
    print(f"Recall@{report['k']}: {report['recall_percentage']}%")
    for result in report["results"]:
        status = "CORRECT" if result["passed"] else "CHECK"
        print(f"{status}: {result['question']}")
