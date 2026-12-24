# Phase 3 final verification

## Scope and checkpoints

Started at `f72a77e` on clean `refactor/modular-architecture`, with 84 original
tests and the preserved 97-chunk/12-document canonical generation. Phase 3 only;
no Phase 4, frontend/framework/dependency changes or remote push.

| Increment | Result | Local commit |
| --- | --- | --- |
| 3.1 BM25 preparation | Source-local reusable corpus/document statistics; exact scores and outputs; 90 tests | `54a8399` |
| 3.2 bounded candidates | Opt-in budgets and exhaustive fallback; measured candidate savings; safe exhaustive default; 95 tests | `ecd5bf9` |
| 3.3 duplicates | Cached representations and source/section grouping; exact thresholds/order; 100 tests | `648856a` |
| 3.4 evidence | Opt-in structural support, 74/74; two intentional call changes; default exact; 107 tests | `0590710` |
| 3.5 reliability | Failure/cleanup/concurrency validation and final regression; 118 tests | Final commit containing this report |

Each increment passed focused tests, full suite, independent canonical worker,
benchmark and retained-data integrity before the next increment. The candidate
experiment preserved per-mode metrics but did not justify a reduced universal
default. Evidence expansion was narrowed twice after inspecting unwanted
comprehensive additions; exploratory captures are excluded from acceptance.
Detailed rationale and per-checkpoint results are in the four companion
`phase3-{bm25,semantic,duplicate-filter,evidence}-verification.md` files.

## Reliability changes and tests

Failed replacement opens explicitly close the replacement while retaining the
live reader and its cache. Cleanup errors are attached to the original error;
owned readers that cannot close remain available for retry. Successful reader
replacement invalidates lexical/neighbor caches. A previous-reader cleanup
failure reports an error while the replacement stays active and the old reader
remains owned until cleanup. Closure immediately disables requests and clears
models/caches, attempts all owned readers, and retains failed cleanup ownership.
Service closure attempts both retriever and generator cleanup, disables requests,
and reports the first error with notes for additional failures. Closed reader
snapshots unregister their atexit callback.

Invalid noninteger/bool k, nonstring questions/sources/modes and unknown modes
fail before model use. Existing blank/None question and empty-collection behavior
is preserved. Embedding failures propagate without querying the database or
polluting caches. Rerank output must contain exactly one finite numeric score per
candidate before metadata is attached; malformed output uses the established
fallback without partial rerank fields. Optional neighbor-read errors report a
fallback to original primary evidence. Expansion errors are no longer mislabeled
as reranker failures.

Eleven focused reliability tests cover those paths, blocking refresh during an
in-flight retrieval, failed initialization/cleanup retry, generation publish and
rollback, missing/corrupt generations and cache ownership. An initial test helper
accidentally constructed a real reranker, causing a test timeout; it was corrected
to inject the intended mock, and all focused tests then passed in 0.092 seconds.
No paid generation was called. The complete isolated suite passed **118/118**,
retaining all original 84 tests unchanged. Existing tests cover HTTP payloads,
upload safety, CLI aliases, import safety, mocked completion/context/citation
compatibility, migrations, rollback, writer locks and evaluation/cache behavior.

## Final performance measurements

Accepted final runs: `benchmarks/phase35-run{1,2}.json`. Fresh sequential CPU
processes, one full warm-up and three measured repetitions, same packages,
offline model flags, workload, original settings and output fingerprints as
Phase 3.0. No test/model verification process overlapped the timing pair. New
candidate-count observation adds a list append inside each vector query; memory
inspection is outside timing. Both new options are disabled for this comparison.

| Canonical measurement (ms) | Baseline run 1 | Baseline run 2 | Final run 1 | Final run 2 |
| --- | ---: | ---: | ---: | ---: |
| Warm mean | 85.287 | 80.490 | 71.114 | 69.589 |
| Warm median | 65.984 | 62.025 | 53.867 | 53.976 |
| Warm P95 | 203.070 | 188.868 | 170.874 | 169.743 |
| First retrieval, lazy models included | 7,316.577 | 7,268.645 | 5,267.195 | 5,277.696 |

The pooled raw-sample canonical mean falls **82.888 → 70.352 ms (15.12%)**;
median 63.802 → 53.867 ms and P95 199.167 → 170.651 ms. These are local paired
observations, not a significance-tested speed guarantee. First-process mean
falls 7.293 → 5.272 seconds; repeated model/file caches may be warm, so a true
cold-OS-start speedup is not established.

| Scenario, pooled mean ms | Before | After | Measured reduction |
| --- | ---: | ---: | ---: |
| Canonical k=5 | 77.528 | 65.841 | 15.07% |
| Comprehensive k=1000 | 88.249 | 74.862 | 15.17% |
| Keyword unfiltered | 18.827 | 14.664 | 22.11% |
| Keyword source-filtered | 12.410 | 11.835 | 4.63% |
| Semantic unfiltered | 55.578 | 45.473 | 18.18% |
| Semantic source-filtered | 24.807 | 21.087 | 15.00% |
| Hybrid unfiltered | 46.742 | 38.834 | 16.92% |
| Hybrid source-filtered | 20.625 | 20.240 | 1.87% |

Each mode/source control has only six samples across the pair. Every raw sample,
median/P95, scenario summary and measured reduction is reproducible using
`scripts/report_phase3.py`; `benchmarks/phase35-comparison.json` is its output.
First-process, initialization and cleanup measurements remain separately
available in each benchmark artifact. No speed target was used as a test gate.

Candidate defaults remain exhaustive: each final process recorded 609 actual
vector queries across first retrieval, warm-up and measurements, 59,073 requested
and 58,441 returned records. Source-filtered queries can return fewer than the
requested total. This is unchanged work by default, not an invented reduction.
Opt-in budget 10 reduced returned canonical candidates 14,356 → 10,615 (26.06%)
with unchanged measured quality; larger-corpus/unseen-query quality is unproven.

BM25-only preparation tokenizations fell 13,764 → 240 with exact scores. Duplicate
work fell 85,600 → 1,840 normalizations and 83,720 → 20 range checks over 20 passes.
Those instrumented 92-record-union work checks are separate from whole-system
latency. Phase 3.3's standalone benchmark was slower than its preceding checkpoint;
no per-increment latency benefit is claimed for that noisy run.

Windows process working sets after the final workload were 751,661,056 /
748,613,632 bytes; peak working sets 806,166,528 / 813,768,704 bytes. These include
Python, models and caches. Baseline memory was not recorded; no memory improvement
is claimed.

## Quality, parity and compatibility

| Metric | Original / final default | Opt-in expansion |
| --- | ---: | ---: |
| Evidence checks | 73/74 | 74/74 |
| Precision at 5 | 24.12% | 24.41% |
| Recall at 5 | 97.89% | 97.89% |
| F1 | 38.70% | 39.08% |
| MRR | 93.63% | 93.63% |
| Context precision | 66.57% | 66.57% |
| Unsupported accuracy | 6/6, 100% | 6/6, 100% |

The independent final canonical worker and both final default benchmarks match
the complete original report and **148/148 ordered outputs**, including all
scores/metadata. Existing keyword/semantic/hybrid and source controls are exact.
The ordered 154-request fingerprint remains
`088758ed4749234d1341167e22bbe9dae1e97302d206b6a8cd952f3a15df4ffb`.
No generation implementation, request options, evaluation dataset/formulas,
thresholds or public CLI/API routes changed. Mocked completions and original
golden full-answer/cache/retry/metadata captures pass in the full suite.

The final expanded benchmark (`phase35-expanded-run1.json`) independently matches
the accepted expanded capture. Exactly 146/148 original outputs remain equal;
calls 100/101 append the real same-source introductory chunk to the file-opening
case, preserving original hits and scores. All other calls, including pandas,
remain exact. There are no regressions across the original 73 passing checks.
Expansion stays opt-in because labeled generalization is limited to one improved
case and requires reliable structural metadata. Out-of-dataset probe behavior is
unchanged; generated abstention on those probes was not tested with a paid model.

## Additional final acceptance

All additional checks completed successfully, sequentially after the timing pair:

- `phase35-lifecycle.json`: real offline migration in a disposable copy produces
  the same 97 chunks/12 documents, exact complete chunk export and keyword
  retrieval. Successful refresh and rollback invalidate caches and restore exact
  outputs. Corrupt/missing generations are refused without replacing the live
  reader/cache. Three reader snapshots clean up completely. The previous copied
  generation and all 13 copied files (12 documents plus ancillary file) remain
  unchanged. No retained or user index is migrated, published or corrupted.
- Real root `evaluation.py --history-path <temporary path>` exits zero; every
  persisted result and metric equals the original canonical report. All history
  writes use a temporary directory. Existing HTTP integration and mocked
  generation checks passed with the full suite.
- `phase35-integrity.json`: all 53 retained canonical file hashes/inventory,
  21 original local file hashes/inventory, 12 source-document hashes, ready seals
  and active pointer remain unchanged. Generation remains
  `f0ef3fe89350476dbdccde1981269f8a`; canonical count remains 97/12. No user's
  active database was opened for writes. Experiments use disposable snapshots
  or the explicitly isolated lifecycle copy.
- Final `pip check`: **No broken requirements found**. No dependency additions
  or upgrades. Final whitespace check passes. No paid API calls or remote pushes.

Local logs: `.foundation/phase35-{tests,parity,run1,run2,expanded-final,lifecycle,
cli,dependencies,integrity-final}.log`. The accepted benchmark pair and expanded
benchmark have no recorded retrieval errors or reranker fallback.

## Files and reproduction

Production changes: `.env.example`, `rag/config.py`, `rag/core/retriever.py`,
`rag/infrastructure/vector_store.py`, `rag/services/rag_service.py`.
Benchmark orchestration: `scripts/benchmark_retrieval.py`.
New reproducible measurement/verification scripts:
`scripts/measure_bm25_preparation.py`, `scripts/measure_duplicate_filter.py`,
`scripts/phase3_candidate_experiment.py`, `scripts/phase3_evidence_experiment.py`,
`scripts/phase3_lifecycle_verification.py`, `scripts/report_phase3.py`.
Five added test modules: `tests/unit/test_{bm25_cache,semantic_candidates,
duplicate_index,evidence_expansion,retrieval_reliability}.py`.
Updated `docs/architecture.md` and `docs/refactor-progress.md`; five Phase 3
verification documents and accepted JSON artifacts under `docs/benchmarks/`.
No original test, document, database, seal, pointer or dependency file changed.

Representative commands (RTK prefix required):

```powershell
rtk proxy ./.venv/Scripts/python.exe scripts/run_tests.py
rtk proxy ./.venv/Scripts/python.exe .foundation/evaluation_canonical_worker.py
rtk proxy ./.venv/Scripts/python.exe scripts/benchmark_retrieval.py --storage .foundation/phase15-v2/storage --output docs/benchmarks/NEW-run.json --warmups 1 --repetitions 3 --parity-capture .foundation/architecture-results.json
rtk proxy ./.venv/Scripts/python.exe scripts/phase3_candidate_experiment.py --storage .foundation/phase15-v2/storage --output docs/benchmarks/NEW-candidates.json
rtk proxy ./.venv/Scripts/python.exe scripts/phase3_evidence_experiment.py --storage .foundation/phase15-v2/storage --baseline .foundation/architecture-results.json --output docs/benchmarks/NEW-evidence.json --capture-output docs/benchmarks/NEW-expanded-capture.json
rtk proxy ./.venv/Scripts/python.exe scripts/phase3_lifecycle_verification.py --storage .foundation/phase15-v2/storage --output docs/benchmarks/NEW-lifecycle.json
rtk proxy ./.venv/Scripts/python.exe scripts/report_phase3.py --output docs/benchmarks/NEW-comparison.json
rtk proxy ./.venv/Scripts/python.exe -m pip check
rtk git diff --check
```

For benchmark commands, use the sanitized `.env.example` environment construction
documented in Phase 3.0, plus HF_HUB_OFFLINE=1 and TRANSFORMERS_OFFLINE=1. Use
RAG_EVIDENCE_EXPANSION=true and the expanded capture for the opt-in benchmark.
Local sequential launchers/logs live under `.foundation/run_phase3_checkpoint.py`,
`run_phase34_expanded.py`, `run_phase35_extra.py` and `phase3*-*.log`.

## Remaining limits

Keep exhaustive candidate defaults until a representative larger corpus supports
a lower budget. Expansion is deliberately narrow and opt-in; it cannot reconstruct
missing candidates or unreliable metadata. The benchmark is sequential local CPU,
not a load/concurrency throughput study. Snapshot initialization/copy costs and
Chroma's private shutdown API remain; loaded model revision provenance retains
the Phase 3.0 limitations. Hosted CI and live paid LLM interoperability were not
exercised. Phase 3 ends here; Phase 4 has not begun.
