"""Offline, snapshot-only candidate budget experiment against exhaustive retrieval."""
import argparse
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--storage', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    # Equivalent offline settings to the accepted benchmark, with no credentials.
    from dotenv import dotenv_values
    for key in list(os.environ):
        if key.startswith(('RAG_', 'OPENAI_')) or key == 'EMBEDDING_MODEL':
            del os.environ[key]
    os.environ.update(dotenv_values(ROOT / '.env.example'))
    os.environ.update(PYTHON_DOTENV_DISABLED='1', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
    from rag.core.retriever import Retriever, RERANK_CANDIDATES
    from rag.evaluation_layer.retrieval import run_evaluation
    from scripts.benchmark_retrieval import summarize, fingerprint

    class CountedCollection:
        def __init__(self, collection):
            self.collection = collection
            self.counts = []
        def __getattr__(self, name):
            return getattr(self.collection, name)
        def query(self, **kwargs):
            result = self.collection.query(**kwargs)
            self.counts.append(dict(requested=kwargs['n_results'], returned=len(result['ids'][0])))
            return result

    backend = Retriever(args.storage).initialize()
    output = dict(budget_basis='rerank pool, 2x pool, 4x pool; no reduced default assumed', runs=[])
    try:
        backend.collection = CountedCollection(backend.collection)
        # Load both models before measuring any configuration.
        backend.retrieve('What are the prerequisites for AI-101?')
        for mode in ('hybrid', 'semantic'):
            baseline = None
            for budget in (0, RERANK_CANDIDATES, 2 * RERANK_CANDIDATES, 4 * RERANK_CANDIDATES):
                backend.semantic_candidate_limit = budget
                durations, calls = [], []
                backend.collection.counts.clear()
                def retrieve(question, k):
                    start = perf_counter_ns()
                    chunks = backend.retrieve(question, k=k, method=mode)
                    durations.append(perf_counter_ns() - start)
                    calls.append(dict(question=question, k=k, chunks=chunks))
                    return chunks
                report = run_evaluation(retrieve)
                if baseline is None:
                    baseline = dict(report=report, calls=calls)
                changed = [i for i, (a, b) in enumerate(zip(calls, baseline['calls'])) if a != b]
                regressed = [i for i, (a, b) in enumerate(zip(report['results'], baseline['report']['results'])) if b['passed'] and not a['passed']]
                controls = []
                for source in (None, 'course.txt', 'missing-source.txt'):
                    first = backend.retrieve('What are the prerequisites for AI-101?', k=5, source=source, method=mode)
                    second = backend.retrieve('What are the prerequisites for AI-101?', k=5, source=source, method=mode)
                    assert first == second
                    if source:
                        assert all(chunk['source'] == source for chunk in first)
                    controls.append(dict(source=source, ids=[chunk['id'] for chunk in first]))
                row = dict(mode=mode, budget=budget, metrics={key: value for key, value in report.items() if key not in ('results', 'quality_explanation')},
                           latency=summarize(durations), top_k_latency=summarize(durations[::2]), comprehensive_latency=summarize(durations[1::2]),
                           candidates=backend.collection.counts[:148], changed_call_indices=changed, regressed_case_indices=regressed,
                           ordered_output_fingerprint=fingerprint(calls), deterministic_source_controls=controls)
                output['runs'].append(row)
                print(mode, budget, 'passed', report['passed'], 'changed', len(changed), 'regressed', regressed, flush=True)
    finally:
        backend.close()
    with args.output.open('x', encoding='utf-8') as handle:
        json.dump(output, handle, indent=2)


if __name__ == '__main__':
    main()
