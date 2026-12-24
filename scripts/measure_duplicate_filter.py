"""Measure duplicate work against the retained original predicate on saved evidence."""
import argparse
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag.core import retriever as module
from rag.core import retrieval_dedup as dedup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    calls = json.loads(args.capture.read_text(encoding='utf-8'))['calls']
    records = list({chunk['id']: chunk for call in calls for chunk in call['chunks']}.values())
    output = dict(records=len(records), repetitions=20, exact_output=True, boundary='duplicate selection only, saved evidence union; mock counting overhead included')
    selected_outputs = []
    for name in ('original', 'optimized'):
        with patch.object(dedup, '_normalized_text', wraps=dedup._normalized_text) as normalize, patch.object(dedup, '_ranges_overlap', wraps=dedup._ranges_overlap) as overlap:
            start = perf_counter_ns()
            for _ in range(20):
                if name == 'original':
                    selected = []
                    for record in records:
                        if not module._is_duplicate_chunk(record, selected):
                            selected.append(record)
                else:
                    selected = module._postprocess_results(records, 1000, True)
            elapsed = perf_counter_ns() - start
        selected_outputs.append(selected)
        output[name] = dict(elapsed_ns=elapsed, normalization_calls=normalize.call_count, range_checks=overlap.call_count)
    assert selected_outputs[0] == selected_outputs[1]
    args.output.write_text(json.dumps(output, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(output))


if __name__ == '__main__':
    main()
