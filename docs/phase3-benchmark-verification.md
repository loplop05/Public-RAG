# Phase 3.0 retrieval benchmark verification

Phase 3.0 is complete; all verification gates below passed. This increment
adds benchmark orchestration only; retrieval algorithms, public interfaces,
evaluation cases/formulas/thresholds, generation, dependencies and retained data
are unchanged. No Phase 3.1 optimization is included.

## CLI and workload

Run `scripts/benchmark_retrieval.py` in a fresh Python process for each artifact.
`--storage` and `--output` are required. The storage must exist; output must be a
new file outside the supplied/configured index, repository data directories,
configured source directories and the active manifest's processed-document
directory. Resolved paths also protect against symlink aliases. `--warmups`
defaults to one full workload pass; `--repetitions` defaults to three measured
passes. Both must be positive integers. `--parity-capture` supplies the accepted
complete canonical report/calls capture. Without it a run cannot be marked a
normal-path baseline candidate. `--help` documents the command arguments.

The sole dataset is imported from `rag.evaluation_layer.dataset.EVAL_CASES`.
Each full pass contains 154 ordered requests:

1. All 74 authoritative cases, in dataset order, each with k=5 followed by
   k=1000, default configured mode and no explicit source filter: 148 requests.
2. The first source-bearing case in that same dataset (zero-based index 0,
   “What are the prerequisites for AI-101?”, source `course.txt`), k=5:
   keyword without/with source, semantic without/with source, then hybrid
   without/with source: six requests.

The exact ordered request list records request index, dataset case index,
question, source, k and mode. The explicit control source is checked against the
snapshot's exported sources outside timing. Case indices are identities in the
fingerprinted dataset, which has no separate ID field. No dataset is duplicated
in executable code. Each measured pass has 148 canonical samples and one sample
for each of the six controls; three passes yield 462 warm samples, plus one
first-process sample. The warm-up executes all 154 requests without measurement.

## Measurement boundaries and artifact format

Every elapsed duration uses `perf_counter_ns`, with nanoseconds recorded in JSON.
The measurements are sequential and separated as follows:

- Reader initialization: `Retriever.initialize()`, including active-generation
  seal validation, disposable IndexReader snapshot creation/copy and Chroma open.
  Python imports and Retriever construction are outside this measurement.
- First process retrieval: the first canonical k=5 request, immediately after
  initialization. It includes lazy embedding/reranker imports and model loading.
  This is **not a guaranteed cold OS/model-cache measurement**. No prior
  retrieval, export, parity evaluation or model inspection occurs in that process.
- Warm retrieval: each `retrieve()` call after explicit full-workload warm-up.
  Setup, warm-up, bookkeeping, fingerprinting, metadata inspection, JSON writing
  and parity comparison are excluded from these clock intervals.
- Cleanup: `Retriever.close()`, including Chroma shutdown and disposable snapshot
  removal. Reader ownership is also tracked when startup fails before Retriever
  can retain the reader. Cleanup is attempted in `finally` on failure.

Input validation reads active-pointer/manifest path provenance before timing to
protect source directories; it does not open Chroma or run parity. Thus reader
setup also makes no claim about cold filesystem caches. Retained Chroma files are
only copied by the existing IndexReader mechanism, never opened as databases.

Artifact schema `1.0` contains raw successful/failed request samples, lifecycle
durations, per-phase/scenario summaries, settings, measurement boundaries,
workload, output/dataset fingerprints, complete replayed evaluation report,
git commit/dirty state, Python/OS/CPU/device/package information, effective
retrieval settings, model identities and available loaded model revision hashes.
Unknown revisions are explicit; historical index model revisions were never
recorded in the manifest. The local HF cache's `main/config.json` revision and
configuration hash are recorded separately when available; they do not prove
the loaded revision. Runtime model commit hashes are provenance, not new
revision pins. Only the two model offline flags are captured from the environment;
credentials and unrelated environment variables are excluded.

Summaries include sample count, arithmetic mean, median, nearest-rank p95
(`sorted[ceil(0.95*n)-1]`), minimum, maximum and sequential requests/second
(`sample_count * 1e9 / sum(elapsed_ns)`). Throughput excludes between-call
bookkeeping, rather than representing total process throughput. The canonical
summary mixes the prescribed questions and k values; it is not a claim that each
request has the same cost. Each control has only three samples, so its p95 is its
maximum. No speed assertions, speedup target or optimization comparison applies.

Fingerprints are SHA-256 of UTF-8 JSON with sorted keys, compact separators,
Unicode retained, NaN prohibited and list order preserved. Ordered output hashes
cover full evidence records, including all scores/metadata, across all 154
requests. First-process output must match the corresponding warm output; every
warm repetition must have the same ordered output hash. Timing variance is kept.

Retrieval exceptions, reranker fallback, output drift, metadata/parity failure and
cleanup failure produce `status: incomplete`, error details and a nonzero exit.
Failed/degraded samples are retained but excluded from successful summaries.
The benchmark observes and rethrows reranker adapter failures so the existing
Retriever may perform its normal fallback, then refuses baseline acceptance.
CLI validation errors exit before opening resources. Output/write permission
errors still require a writable output location to persist an artifact.

The independent evaluation runner replays saved canonical evidence after all
timing and cleanup. This compares the complete report and all 148 ordered
retrieval calls with the accepted capture. No evaluation history/cache writer,
answer evaluator, generation client or paid API call is used.

## Verification results

Preflight confirmed branch `refactor/modular-architecture`, clean tree and commits
`b528ff2`/`faf0484`. The accepted report/calls and mode/source captures exist.
Canonical generation `f0ef3fe89350476dbdccde1981269f8a` has 97 chunks across
12 documents, valid seals and the same 53-file inventory as the prior acceptance.
The isolated suite passed 72/72 before edits and 84/84 after implementation.
All original tests remain unchanged. The 12 added tests inject fake retrievers
and clocks; none loads real models or asserts wall-clock speed.

Local logs: `.foundation/phase3-before-tests.log`,
`.foundation/phase3-after-tests.log`. Exploratory captures are retained as
`.foundation/phase3-benchmark-run{1,2}.json`; the first startup overlapped the
test suite and these captures preceded the final provenance fields. Both are
excluded from the accepted timing pair in `docs/benchmarks/`.

The final suite also passed **84/84** after the final provenance implementation
(`.foundation/phase3-final-tests.log`). The original test files were not edited.
Both real runs completed without retrieval errors or reranker fallback. Each
contains 463 measured request samples: one first-process plus 462 warm requests.

## Exact execution and acceptance commands

Shell commands use the required RTK prefix. Test logs were redirected to the
paths above. The final benchmark launcher is retained locally at
`.foundation/run_phase3_final_benchmarks.py`; its environment construction and
effective command arguments are reproduced here so the runs can be repeated
without that helper. Use new output filenames when repeating a run.

```python
import os, subprocess, sys
from pathlib import Path
from dotenv import dotenv_values
root = Path.cwd()
env = {k: v for k, v in os.environ.items()
       if not k.startswith(('RAG_', 'OPENAI_')) and k != 'EMBEDDING_MODEL'}
env.update(dotenv_values(root / '.env.example'))
env.update(PYTHON_DOTENV_DISABLED='1', PYTHONIOENCODING='utf-8',
           HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
for number in (1, 2):
    command = [sys.executable, 'scripts/benchmark_retrieval.py',
               '--storage', '.foundation/phase15-v2/storage',
               '--output', f'docs/benchmarks/phase3-run{number}.json',
               '--warmups', '1', '--repetitions', '3',
               '--parity-capture', '.foundation/architecture-results.json']
    with (root / f'.foundation/phase3-final-run{number}.log').open('w', encoding='utf-8') as log:
        result = subprocess.run(command, cwd=root, env=env,
                                stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise SystemExit(result.returncode)
```

The launcher ran both processes sequentially, after the test suite stopped.
No test/parity/model verification process ran concurrently with this pair.
Relevant commands (including underlying harness entry points):

```powershell
rtk proxy ./.venv/Scripts/python.exe scripts/run_tests.py
rtk proxy ./.venv/Scripts/python.exe -m unittest tests.unit.test_benchmark_retrieval -v
rtk proxy ./.venv/Scripts/python.exe .foundation/run_phase3_final_benchmarks.py
rtk proxy ./.venv/Scripts/python.exe .foundation/evaluation_canonical_worker.py
rtk proxy ./.venv/Scripts/python.exe .foundation/check_phase3_integrity.py
rtk git diff --check
```

The existing canonical worker was reused after the timing pair; it independently
ran real retrieval and matched the accepted complete report, every field in all
148 ordered outputs, and the six existing Python-file mode/source controls.
Its output is retained in `.foundation/phase3-parity.log`. The added local
integrity check compared both final artifacts, original data hashes, full index
inventories, active pointer, seals and manifest source hashes; its result is
`.foundation/phase3-integrity-results.json`. One shell wrapper's exit-code guard
expanded incorrectly after the harness had printed success; the independent
integrity command was then run directly and exited zero. The harness itself
completed all assertions successfully.

| Acceptance gate | Result |
| --- | --- |
| Baseline / final isolated suite | 72/72 → 84/84; all originals retained |
| Two final real runs | Complete; no errors or fallback |
| Workload and complete ordered-output fingerprints | Identical across both runs and every warm repetition |
| Complete canonical report and 148 outputs, including scores/metadata | Exactly equal to accepted architecture capture |
| Existing keyword/semantic/hybrid and source controls | Exactly equal to accepted Phase 2 controls |
| Canonical counts / checks | 97 chunks, 12 documents, 73/74; known failure retained |
| Original local documents/storage files | All 21 file hashes and inventory unchanged |
| Retained canonical index, seals and active pointer | All 53 file hashes and inventory unchanged |
| Canonical source documents | All 12 match retained manifest hashes |
| Paid generation, rebuild, ingestion, migrations or optimization | None |

## Measured baseline and variability

Accepted machine artifacts:
[run 1](benchmarks/phase3-run1.json) and [run 2](benchmarks/phase3-run2.json).
These are the real measured results, not fake-clock samples. The environment is
Windows x64, Python 3.11.8, Intel64 Family 6 Model 186 Stepping 2, 16 logical CPUs,
with both models on CPU. Package versions are identical in both artifacts.
The base commit is `b528ff2ac086c6dc8b07d490fc98039948d368cc`; dirty is explicitly
true because the benchmark increment was uncommitted during measurement.

| Lifecycle measurement | Run 1 | Run 2 |
| --- | ---: | ---: |
| Reader initialization including snapshot | 1,270.005 ms | 908.465 ms |
| First retrieval including lazy models | 7,316.577 ms | 7,268.645 ms |
| Cleanup | 3.563 ms | 4.053 ms |

Warm summaries below use milliseconds and retrieval-only sequential requests/s.
Each artifact additionally retains medians, minima, maxima and every raw sample.

| Scenario | Samples/run | Run 1 mean / p95 (ms) | Run 2 mean / p95 (ms) | Run 1 / run 2 requests/s |
| --- | ---: | ---: | ---: | ---: |
| Canonical, all cases and both k values | 444 | 85.287 / 203.070 | 80.490 / 188.868 | 11.725 / 12.424 |
| Keyword, unfiltered | 3 | 19.671 / 25.264 | 17.983 / 18.555 | 50.836 / 55.609 |
| Keyword, filtered | 3 | 13.274 / 14.545 | 11.546 / 12.124 | 75.337 / 86.607 |
| Semantic, unfiltered | 3 | 59.467 / 82.661 | 51.690 / 54.420 | 16.816 / 19.346 |
| Semantic, filtered | 3 | 27.837 / 38.973 | 21.776 / 23.139 | 35.923 / 45.922 |
| Hybrid, unfiltered | 3 | 52.168 / 69.312 | 41.316 / 42.241 | 19.169 / 24.204 |
| Hybrid, filtered | 3 | 20.846 / 24.756 | 20.404 / 21.026 | 47.972 / 49.010 |

Canonical medians were 65.984 / 62.025 ms; minima 13.287 / 13.681 ms and maxima
280.360 / 265.604 ms. The second canonical mean was about 5.6% lower with identical
outputs and no algorithm changes. This is retained runtime variability, not an
optimization result. Startup/snapshot timing also varies with filesystem caches
and host scheduling. Three control samples and two processes are a baseline,
not a statistically robust hardware comparison. This is sequential local CPU
retrieval, with no concurrency/load test or hosted CI measurement.

Shared fingerprints using the benchmark serialization defined above:

- Dataset: `6d9806d13332fbfd6194fab8c142d3775c80e9a24dbe3282cf53686e9e5a063f`
- Ordered workload: `37570c00ec35a90b6cdd02094df4c78e1891e62a929749edba5efd8e41c0284f`
- Ordered 154-request outputs: `088758ed4749234d1341167e22bbe9dae1e97302d206b6a8cd952f3a15df4ffb`

The loaded configurations did not expose `_commit_hash`; those revision fields
remain `unknown`. Available cached-main revisions were embedding
`1110a243fdf4706b3f48f1d95db1a4f5529b4d41` and reranker
`233902d25c440f23af6f7d6e94d2946bac0bee0a`, with configuration hashes in JSON.
Historical index model revisions remain unknown. No dependency or model version
was changed to resolve this provenance limit. Missing models/canonical artifacts
would have blocked real acceptance; both were present. Phase 3.0 is complete.
Stop here; retrieval optimization and Phase 3.1 remain unimplemented.
