# Independent evaluation extraction verification

## Scope and preflight

Starting branch: `refactor/modular-architecture`, commit `68520f2`, clean working
tree. Before source edits, `scripts/run_tests.py` passed all 55 tests. The existing
canonical generation was available under `.foundation/phase15-v2/storage/`, with
valid seals, 97 chunks and 12 documents. Its accepted complete report, 148 ordered
retrieval outputs and mode/source controls were present. No index was rebuilt.

This is structural extraction only. The root CLI, API handlers, RAGService,
retrieval algorithms, model adapters, frontend, configuration, dependencies and
original databases were not modified. The known evidence-completeness failure
was deliberately preserved.

## Final evaluation layout and changed files

```text
rag/
├── evaluation.py                # legacy facade and existing module entry point
└── evaluation_layer/
    ├── __init__.py              # inert package initializer
    ├── dataset.py               # one authoritative EVAL_CASES list
    ├── metrics.py               # formulas and percentage/F1 helpers
    ├── retrieval.py             # retrieval report, labels, support and explanations
    ├── answer.py                # answer report, validation, retry and metadata
    ├── history.py               # JSONL history, comparison, runtime configuration
    └── cache.py                 # cache keys, loading and atomic replacement
```

Additional files:

- `tests/regression/test_evaluation_extraction.py`: dataset/metric/report parity,
  cache, retries, history, metadata, signatures and legacy patch contracts.
- `tests/regression/evaluation_scenarios.py`: deterministic callbacks using the
  authoritative dataset, with no real model calls.
- `tests/regression/fixtures/evaluation-extraction.json`: pre-extraction hashes,
  function signatures and a cache-key vector. No copied dataset definitions.
- `tests/integration/test_evaluation_interfaces.py`: CLI, module-entry, actual
  service evaluation with injected generation, and import initialization guards.
- `docs/architecture.md`, `docs/refactor-progress.md`, and this verification report.

All 30 original evaluation function definitions have exactly equal ASTs after
relocation. `EVAL_CASES` contains the same 74 cases in the same order, with every
question, source, term, answer and abstention expectation preserved. Its canonical
JSON SHA-256 is `88b8a065a7dd0b84679ffd335f1ce1405ecf88edbb4e34f2a25abe08fd501771`.

## Dependency direction and compatibility

`dataset` and `metrics` are independent leaves. `cache` uses standard-library
persistence only. `retrieval` uses dataset/metrics/configuration; `answer` uses
dataset/metrics/cache/configuration. Both accept the original injected callbacks.
`history` owns persistence and captures runtime retrieval configuration only when
requested. No extracted module imports the facade or starts application services
at import time. Forward/reverse import orders passed initialization guards.

The legacy facade re-exports the actual functions by identity, preserving every
original signature, public function and externally used private helper. This
includes `_term_matches`, `_generation_metadata`, `_select_history_run`, all cache
helpers and retry/relevance helpers. It also exposes the prior settings and
standard-library patch targets (`time`, `datetime`, `uuid4`, `Path`, and others).

Plain re-exports would not preserve assignment to a formerly shared global.
The facade therefore forwards attribute assignments to the owner and every
extracted module that imported that name. For example:

```python
with patch("rag.evaluation.EVAL_CASES", cases):
    # Both evaluators see the same temporary case list.
    ...
with patch("rag.evaluation._call_with_backoff", return_value="answer [S1]"):
    # answer.run_answer_evaluation calls the patched helper.
    ...
```

Tests verify rebinding/restoration of datasets, settings, default paths, metrics,
retry helpers, clocks and run-ID providers. Normal list mutation retains shared
identity. The facade introduces no evaluation wrappers or changed call signatures.
Canonical module globals follow normal Python import-binding rules; legacy shared
overrides should use the documented `rag.evaluation` attribute targets.

The existing module-entry reporting block is retained. `python evaluation.py`,
`python -m rag.evaluation`, RAGService evaluation and both API evaluation routes
remain supported. The root CLI retains `--full`, `--limit`, `--list-runs`,
`--show-failures`, `--compare`, `--top`, and `--history-path`. As before, the module
entry point reports retrieval checks; the root CLI owns the argument parser.

## Before/after results

| Metric/check | Before | After |
| --- | ---: | ---: |
| Complete tests | 55/55 | 72/72 |
| Canonical documents | 12 | 12 |
| Canonical chunks | 97 | 97 |
| Retrieval evidence checks | 73/74 | 73/74 |
| Pass rate | 98.65% | 98.65% |
| Precision@5 | 24.12% | 24.12% |
| Capped precision | 83.92% | 83.92% |
| Context precision | 66.57% | 66.57% |
| Recall@5 | 97.89% | 97.89% |
| F1@5 | 38.70% | 38.70% |
| MRR | 93.63% | 93.63% |
| Unsupported-question checks | 6/6 | 6/6 |

The complete canonical report and all **148 ordered retrieval outputs** are
exactly equal to the accepted architecture capture, including scores, metadata,
labels, explanations and report fields. Each case still makes retrieval calls
with k=5 and k=1000. Keyword, semantic, hybrid and source-filter controls are also
exactly equal. Neither candidate limits nor retrieval behavior changed.

## Focused verification

The 17 additional tests cover:

- Authoritative dataset identity/order/fingerprint and all 30 legacy signatures.
- An exact deterministic 74-case retrieval report, including the two calls per case.
- Exact pre/post full-answer reports, callback calls, cache payloads and sleep
  timing across cache misses/hits, a rate-limit retry, an ordinary error, invalid
  citations, missing terms, truncation and supported/unsupported answers.
- Duplicate-ID denominators, empty/None cases, F1/percentage rounding, invalid
  precision k exceptions, and legacy negative-k slicing behavior without fixes.
- Cache fingerprints, missing/unreadable/malformed caches, JSON format and atomic
  temporary-file replacement.
- Bound-instance metadata precedence and module-level generation metadata fallback.
- JSONL default paths, timestamp/run-ID patching, malformed lines, failure summaries,
  selection, comparison and missing metric handling.
- Legacy attribute-based patches reaching extracted consumers and restoring state.
- CLI help/history/list/failure/compare paths, retrieval and mocked full-answer
  orchestration, module-entry output, service lifecycle and storage-scoped caching.
- Fresh-process import orders with guarded filesystem writes and no Chroma,
  Sentence Transformers or OpenAI imports from the evaluation layer.

All original 55 tests are retained unchanged. Existing API integration tests
exercise `/api/evaluate` and `/api/evaluate/full`; actual service full evaluation
is additionally tested with injected generation and temporary cache storage.

Golden captures were made from the unmodified monolith before extraction. The
deterministic retrieval report SHA-256 is
`b8b9b5f4d3c15592952d3dd9a89c15bf5a0ebd3fe49325b86be400b430b40a45`;
the paired full-answer/report/cache/retry capture SHA-256 is
`519d92754fcf9fb986d46070c3721fabcd3d60d1bd2074bd6c5e00b1eaacd1ce`.
These compare callback behavior and reports without paid API calls.

Real subprocess smoke checks also run the root retrieval CLI with an isolated
history path and the module entry point against the canonical reader snapshot.
They return the unchanged 73/74 checks and metric output. Root CLI persisted
results/metrics match the accepted report; the module prints 73 `CORRECT` and
one `CHECK` result. CLI cache/history verification never writes into canonical
storage or the user's default storage.

## Commands and evidence

```powershell
.\.venv\Scripts\python.exe scripts/run_tests.py
.\.venv\Scripts\python.exe -m unittest tests.regression.test_evaluation_extraction tests.integration.test_evaluation_interfaces -v
.\.venv\Scripts\python.exe -m pip check
```

Local generated evidence under `.foundation/`:

- `evaluation-before.py`, `evaluation-golden.json`: original source and golden captures.
- `evaluation-before-tests.log`, `evaluation-after-tests.log`: complete suite logs.
- `evaluation-parity.log`, `evaluation-results.json`: canonical report/retrieval parity.
- `evaluation-cli-script.log`, `evaluation-cli-module.log`: real CLI smoke output.
- `evaluation-before-index-hashes.json`: full canonical storage file inventory.
- `check_evaluation_extraction.py`, `check_evaluation_integrity.py`: structural and
  data-integrity comparisons; existing canonical parity harness reused.

Original local document/database hashes, all 53 files in the canonical inventory,
active pointer and sealed index fingerprints remain unchanged. No user database
was opened for writes, rebuilt, deleted or replaced. History/cache tests use
temporary directories. No frontend, framework or dependency files changed.

## Remaining limitations and Phase 3 handoff

The known Python file-opening explanation failure and retrieval-conditioned
relevance/recall limitations remain unchanged. This increment neither fixes that
case nor changes evaluation expectations. Historical model/runtime provenance,
snapshot overhead and pinned Chroma cleanup constraints remain as documented.

Verification uses Windows x64/Python 3.11 and the existing lockfile; hosted CI and
live paid generation were not exercised. Attribute overrides retain the old shared
global semantics and are not thread-isolated, just as before extraction.

Phase 3 may now consume independent evaluation modules for benchmarks, quality
comparisons and reliability checks. Bounded retrieval, lexical caches, evidence
expansion and indexing recovery are **not implemented here**. Stop after this
independent evaluation increment.
