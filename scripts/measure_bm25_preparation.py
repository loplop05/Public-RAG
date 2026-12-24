"""Compare original and cached BM25 using preserved evidence, without models."""
import argparse
import json
import sys
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rag.core import retriever as module
from rag.core import retrieval_bm25 as bm25
from scripts import reference_retrieval as reference


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    calls = json.loads(args.capture.read_text(encoding='utf-8'))['calls']
    records = list({chunk['id']: chunk for call in calls for chunk in call['chunks']}.values())
    questions = [call['question'] for call in calls]
    backend = module.Retriever()
    result = dict(records=len(records), requests=len(questions), boundary='BM25 only; preserved evidence union, no DB/models', exact_scores=True)
    outputs = []
    for name, score, owner in [('original', reference._bm25_scores, reference), ('cached', backend._keyword_scores, bm25)]:
        with patch.object(owner, '_tokenize', wraps=owner._tokenize) as tokenize:
            start = perf_counter_ns()
            values = [score(question, records) for question in questions]
            duration = perf_counter_ns() - start
        outputs.append(values)
        result[name] = dict(elapsed_ns=duration, tokenization_calls=tokenize.call_count)
    assert outputs[0] == outputs[1]
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
