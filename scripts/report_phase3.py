"""Recompute paired Phase 3.0/final summaries from raw benchmark samples."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.benchmark_retrieval import summarize


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=Path('docs/benchmarks'))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    groups = {name: [json.loads((args.directory / f'{prefix}-run{i}.json').read_text(encoding='utf-8')) for i in (1, 2)]
              for name, prefix in (('before', 'phase3'), ('after', 'phase35'))}
    runs = groups['before'] + groups['after']
    for run in runs:
        assert run['status'] == 'complete' and not run['errors']
        assert run['parity']['status'] == 'exact_match'
        for key in ('workload_fingerprint', 'ordered_output_fingerprint', 'dataset_fingerprint'):
            assert run[key] == runs[0][key]
        assert run['evaluation_report'] == runs[0]['evaluation_report']
        assert run['environment']['packages'] == runs[0]['environment']['packages']
        assert run['environment']['model_loading_flags'] == runs[0]['environment']['model_loading_flags']
        for key, value in runs[0]['retrieval_configuration'].items():
            assert run['retrieval_configuration'][key] == value
    summaries = {}
    for label, pair in groups.items():
        values = {}
        for run in pair:
            for sample in run['samples']:
                scenario = f"{sample['phase']}/{sample['scenario']}"
                values.setdefault(scenario, []).append(sample['elapsed_ns'])
                if sample['phase'] == 'warm' and sample['scenario'] == 'canonical':
                    k = run['workload'][sample['request_index']]['k']
                    values.setdefault(f'warm/canonical/k={k}', []).append(sample['elapsed_ns'])
        summaries[label] = {name: summarize(samples) for name, samples in values.items()}
    comparisons = {name: dict(before=before, after=summaries['after'][name],
                             mean_reduction_percentage=100 * (before['mean'] - summaries['after'][name]['mean']) / before['mean'])
                   for name, before in summaries['before'].items()}
    output = dict(comparisons=comparisons, pair_conditions='same packages, model offline flags, workload, original retrieval settings and exact outputs; new options disabled',
                  memory=[run['provenance']['process_memory'] for run in groups['after']],
                  memory_baseline='not recorded; no before/after comparison',
                  candidates=[dict(vector_queries=len(run['database_candidate_counts']),
                                   requested=sum(item['requested'] for item in run['database_candidate_counts']),
                                   returned=sum(item['returned'] for item in run['database_candidate_counts'])) for run in groups['after']],
                  candidate_default='exhaustive, unchanged; opt-in savings in phase32-candidates.json',
                  caveats='paired local CPU samples; no significance test, no OS-cache-cold claim; three samples per mode/source/run; memory includes Python/models; final query-count append is inside timing')
    with args.output.open('x', encoding='utf-8') as handle:
        json.dump(output, handle, indent=2)
    for name, item in comparisons.items():
        print(name, 'before/after mean ms', round(item['before']['mean']/1e6, 3), round(item['after']['mean']/1e6, 3), 'reduction %', round(item['mean_reduction_percentage'], 2))


if __name__ == '__main__':
    main()
