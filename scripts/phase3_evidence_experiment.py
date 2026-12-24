"""Offline structural evidence expansion evaluation using disposable snapshots."""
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
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--capture-output', type=Path, required=True)
    args = parser.parse_args()
    from dotenv import dotenv_values
    for key in list(os.environ):
        if key.startswith(('RAG_', 'OPENAI_')) or key == 'EMBEDDING_MODEL':
            del os.environ[key]
    os.environ.update(dotenv_values(ROOT / '.env.example'))
    os.environ.update(PYTHON_DOTENV_DISABLED='1', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
    from rag.core.retriever import Retriever
    from rag.evaluation_layer.retrieval import run_evaluation
    from rag.evaluation_layer.retrieval import _has_direct_support
    from scripts.benchmark_retrieval import summarize, fingerprint
    baseline = json.loads(args.baseline.read_text(encoding='utf-8'))
    backend = Retriever(args.storage, evidence_expansion=True).initialize()
    calls, durations = [], []
    try:
        backend.retrieve('What are the prerequisites for AI-101?')
        def retrieve(question, k):
            start = perf_counter_ns()
            chunks = backend.retrieve(question, k=k)
            durations.append(perf_counter_ns() - start)
            calls.append(dict(question=question, k=k, chunks=chunks))
            return chunks
        report = run_evaluation(retrieve)
        controls = []
        # Unlabeled out-of-dataset probes are reported as observations, not scores.
        for question in ('How do I safely manage a Python file handle?', 'How can I operate a fusion reactor with Python?', 'Who won the lunar chess tournament in 2080?'):
            chunks = backend.retrieve(question, k=5)
            backend.evidence_expansion = False
            original = backend.retrieve(question, k=5)
            backend.evidence_expansion = True
            controls.append(dict(question=question, before=original, after=chunks, exact_match=original == chunks,
                                 before_direct_support=_has_direct_support(question, original), after_direct_support=_has_direct_support(question, chunks)))
    finally:
        backend.close()
    differences = [dict(call_index=i, question=actual['question'], k=actual['k'],
                        before_ids=[c['id'] for c in expected['chunks']], after_ids=[c['id'] for c in actual['chunks']],
                        supporting_chunks=[c for c in actual['chunks'] if c.get('evidence_role') == 'supporting'])
                   for i, (actual, expected) in enumerate(zip(calls, baseline['calls'])) if actual != expected]
    result = dict(before={k: v for k, v in baseline['report'].items() if k not in ('results', 'quality_explanation')},
                  after={k: v for k, v in report.items() if k not in ('results', 'quality_explanation')},
                  regressed_cases=[i for i, (a, b) in enumerate(zip(report['results'], baseline['report']['results'])) if b['passed'] and not a['passed']],
                  differences=differences, latency=summarize(durations), ordered_output_fingerprint=fingerprint(calls), unlabeled_generalization_probes=controls)
    for path, value in ((args.output, result), (args.capture_output, dict(report=report, calls=calls))):
        with path.open('x', encoding='utf-8') as handle:
            json.dump(value, handle, indent=2)
    print(json.dumps(dict(passed=report['passed'], changed_calls=len(differences), regressed_cases=result['regressed_cases'])))


if __name__ == '__main__':
    main()
