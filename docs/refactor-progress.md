# Refactor progress

## Phase 4 — stopped at acceptance

4.0 verified the clean `cdbddcc` starting point, all 118 tests, exact default
148-output parity, 73/74 evaluation, opt-in 74/74 and retained data integrity.
Fresh baseline pair and expansion evidence are committed with the Phase 4 report.
4.1 retains the HTTP framework and compatibility entry point, centralizes server
resource closure and adds the synchronized evidence-only service workflow.
4.2 adds versioned contracts and public serialization. 4.3 adds standalone Python
and .NET clients, invoice-assistant examples and durable ingestion idempotency.
4.4 applies secure defaults, shared permissions, bounded requests and safe errors.
4.5 adds JSON tracing, bounded metrics and actual local-model readiness.
4.6 adds Docker/Compose deployment assets; Compose parses successfully, but Linux
engine deployment is blocked because WSL is absent. Final 4.7 software/quality/
integration/integrity checks pass: 134/134 tests, exact default 148-output parity,
73/74 default and 74/74 opt-in expansion, actual Python/.NET HTTP integration.
The matched sequential Phase 3/Phase 4 comparison shows an unresolved 11.39%
warm-mean increase (77.935 → 86.808 ms). Implementation stopped under the owner's
regression rule. Production recommendation is NO-GO. Tests and CI remain because
all acceptance gates did not pass; no cleanup/post-cleanup verification occurred.
No new dependencies, remote pushes or Phase 5 work. See
[final Phase 4 report](phase4-final-verification.md) and its committed evidence.

## Completed foundation and investigation

Starting point: `d592d03` on `refactor/foundation`. See
[foundation verification](foundation-baseline.md) and
[index investigation](index-reproducibility-investigation.md).
The historical index has 94 chunks/74 passing checks; the correct current-code
baseline is 97 chunks/73 passing checks. Evaluation expectations are unchanged.

## Phase 1.5 — versioned indexes, migration and rollback

- Added `CHUNKER_VERSION=markdown-sections-v2` to manifest configuration.
- Normal ingestion refuses absent/outdated configuration before database access.
  `ingest.py --migrate` builds a new generation, preserving old databases/documents.
- Builds use private document snapshots and candidate databases. The worker checks
  manifest IDs, source metadata, text and embedding presence/dimensions before
  publication. An atomic pointer selects the validated generation.
- An OS writer lock rejects simultaneous mutation and releases on process death.
  Failed builds remain unpublished and retained for diagnosis; no automatic deletion.
- Rollback changes only the pointer and verifies retained version fingerprints.
- Readers own disposable snapshots: Chroma startup can change SQLite bytes even
  for queries. This protects the actual version files and the legacy database.
- Unchanged documents reuse existing vectors; uploaded documents move only after
  publication. Migration never moves source documents.

Verification on isolated storage, Windows/Python 3.11:

| Check | Result |
| --- | --- |
| Existing and new tests | 36/36 pass |
| Old manifest without compatible chunker provenance | Refused before worker/database access |
| Explicit migration | 97 chunks, 12 documents |
| Unchanged ingestion | All 12 skipped; no embedding calls |
| Canonical evaluation | 73/74, precision 24.12%, recall 97.89%, MRR 93.63% |
| Original fresh baseline vs Phase 1.5 | Complete report and all 148 retrieval outputs exactly equal |
| Rollback/re-activation | Passed, including return to legacy |
| Failed build, tampering, traversal, writer exclusion | Tests pass |
| Original local document/database hashes | Unchanged |

Detailed local captures: `.foundation/phase15-v2/` and
`.foundation/phase15-tests.log`. An initial verification exposed Chroma's query-time
SQLite writes; reader snapshots corrected this before Phase 1.5 acceptance.

Phase 1.5 was committed as `b34e4c0` on `refactor/foundation` before creating
`refactor/service-layer`.

## Phase 2 — service layer

Implemented on `refactor/service-layer` from the verified Phase 1.5 state:
service implementation commit `16085be`.

- `rag/contracts.py`: typed request/result structures and injected backend protocols.
- `rag/services.py`: `RAGService` and `IngestionService` application use cases,
  explicit lifecycle, per-service synchronization, and storage-scoped evaluation output.
- `rag/retriever.py`: instance-owned database reader, embedding model, and reranker;
  no database/model initialization on import or construction. Scoring and filtering
  calculations remain unchanged. Compatibility functions require explicit initialization.
- `rag/generator.py`: instance-owned API client and generation metadata, preserving
  prompts, grounding, token limits, and retry behavior. Legacy function adapters remain.
- `web_server.py`, `ingest.py`, `evaluation.py`: thin service adapters; existing
  endpoints, response fields, upload validation/quarantine, and CLI flags remain.
- `rag/evaluation.py`: reads metadata from injected generator instances and supports
  explicit service initialization when run directly. Metric calculations are unchanged.
- `scripts/run_tests.py`: no prebuilt/bootstrapped database needed by the test suite.

Verification:

| Check | Phase 1.5 | Phase 2 |
| --- | --- | --- |
| Tests | 36/36 | 47/47 |
| Canonical chunks | 97 | 97 |
| Evaluation checks | 73/74 | 73/74 |
| Complete reports and 148 retrieval outputs | Baseline | Exactly equal |
| Keyword/semantic/hybrid, with/without source filter | Original controls | Exactly equal |
| Generation prompts/parameters, retries and metadata | Original adapter | Exactly equal using mocked completions |
| HTTP payloads, downloads, full/retrieval evaluation and error responses | Existing contract | Passed adapter integration tests |
| Upload orchestration, refresh and failure quarantine | Existing contract | Passed |
| Import/construction without database or model initialization | Not available | Passed in fresh subprocess |
| Original documents/database hashes | Unchanged | Unchanged |

An additional migration guard test confirms an explicit rebuild can replace a
damaged previous manifest without opening or overwriting that generation.

See [Phase 2 verification](phase2-verification.md) for evidence, commands, and limits.
**Phase 3 has not begun.** The existing missing-explanation case, unbounded semantic
candidate retrieval, repeated BM25 work, and duplicate-filter costs remain visible
for a later authorized performance/reliability phase.

## Modular architecture restructuring

Branch: `refactor/modular-architecture`, from `3964701`. Baseline: 47/47 tests;
reuse the verified 97-chunk/73-of-74 index and prior retrieval captures.

1. Relocated core algorithms, the LLM client, typed models and service classes.
   Legacy module aliases preserve existing imports and patch targets. Loader,
   generator and service tests: 16/16 pass. No algorithm changes.
2. Extracted Chroma readers/build connections, manifest persistence, lazy local
   embedding and reranker adapters. Ingestion logic now lives with its service.
   Index/version/ingestion/service tests: 16/16; injected-provider tests: 3/3.
   The complete report and 148 retrieval outputs plus source/mode controls match
   Phase 2 exactly: 97 chunks, 73/74 checks. Canonical seals remain unchanged.
3. Moved HTTP handling to `api/server.py`, extracted request conversion into
   `api/schemas.py`, and retained `web_server.py` as an executable/import alias.
   Added a migration-script adapter. HTTP/upload tests: 4/4; architecture/import
   contracts: 5/5, including both import orders and no initialization writes.
4. Organized the original tests into unit/integration/regression packages, retaining
   every test. Discovery uses `-s tests -t .`. Environment coverage now includes
   nested modules and API code. Complete suite: 55/55 (47 original + 8 new).
5. Added [architecture and actual layout](architecture.md), updated compatibility
   and service documentation, and repaired relocated test links in prior reports.

Final evidence:

| Check | Before restructuring | After restructuring |
| --- | --- | --- |
| Complete suite | 47/47 | 55/55 |
| Canonical index / evaluation | 97 chunks / 73 of 74 | Unchanged |
| Complete report + 148 ordered retrieval outputs | Phase 2 captures | Exactly equal |
| Keyword, semantic, hybrid and source-filter controls | Phase 2 captures | Exactly equal |
| Generation prompts, parameters, retry and metadata | Original mocked requests | Exactly equal |
| Structural comparison | Prior module definitions | 47 definitions unchanged |
| Legacy imports, mutable patch targets and entry points | Existing contracts | Passed |
| Import orders / initialization | Existing explicit lifecycle | Both orders pass; no DB/model/file creation |
| Canonical seals and original local data hashes | Preserved | Unchanged |
| Dependency compatibility | Pinned existing lockfile | No broken requirements |

Local captures: `.foundation/architecture-before-tests.log`,
`architecture-final-tests.log`, `architecture-parity.log`, and
`architecture-results.json`. Implementation increments: `d175f67` (packages and
aliases), `5f87af2` (infrastructure/ingestion), `76caa28` (HTTP separation).

Evaluation extraction remains a later independent increment; the existing
`rag/evaluation.py` is retained without changing cases, metrics or expectations.
No placeholder evaluation/benchmark modules were added. **Architecture
restructuring is complete; retrieval optimization and Phase 3 have not begun.**

## Independent evaluation layer extraction

Continued on `refactor/modular-architecture` from `68520f2`, as a separate increment
before Phase 3. Preflight confirmed the branch, clean working tree, 55 passing
tests, canonical generation/seals, 97 chunks across 12 documents and availability
of the accepted report/148-call and mode/source verification artifacts.

Extracted `rag/evaluation_layer/{dataset,metrics,retrieval,answer,history,cache}.py`
with an inert package initializer. All 30 function ASTs, signatures and the sole
ordered 74-case dataset are preserved. `rag/evaluation.py` is a compatibility
facade that preserves legacy imports, globals/settings rebinding, helper patch
targets and `python -m rag.evaluation`. Root CLI, services and API code are unchanged.

| Gate | Before | After |
| --- | --- | --- |
| Complete suite | 55/55 | 72/72; all original tests retained |
| Canonical documents/chunks | 12/97 | Unchanged |
| Retrieval checks | 73/74 | Unchanged |
| Precision / recall / MRR | 24.12% / 97.89% / 93.63% | Unchanged |
| Complete canonical report and 148 ordered retrieval records | Accepted capture | Exactly equal |
| Keyword/semantic/hybrid and source filters | Accepted controls | Exactly equal |
| Deterministic full-answer/cache/retry/metadata behavior | Monolith golden capture | Exactly equal |
| Cases/order, formulas and function signatures | Monolith | Exactly equal |
| Legacy globals, helper patches, import safety and CLI/API/service contracts | Existing contracts | Passed |
| Original files and complete canonical inventory/seals | Preserved | Unchanged |

Evidence: `.foundation/evaluation-before-tests.log`, `evaluation-after-tests.log`,
`evaluation-before.py`, `evaluation-golden.json`, `evaluation-parity.log`,
`evaluation-results.json`, and real CLI smoke logs. Golden regression fixtures
contain hashes/signatures, not a duplicate authoritative dataset. All history
and cache writes during verification use isolated temporary storage. No paid API
calls, index rebuilds, threshold changes or failed-case fixes were performed.

See [evaluation extraction verification](evaluation-extraction-verification.md)
for module boundaries, compatibility behavior, commands and remaining limitations.
**Stop point: this increment is complete; Phase 3 has not begun.**

## Phase 3.0 — reproducible retrieval performance baseline

Completed from `b528ff2` / `faf0484` on `refactor/modular-architecture`, after
confirming the clean tree, accepted canonical artifacts and 72 passing tests.
Added an import-safe standalone benchmark CLI and 12 deterministic fake/clock
tests. Production retrieval, evaluation definitions, interfaces, generation and
dependencies remain unchanged.

Two sequential real CPU runs each measured first-process retrieval and three
warm repetitions after one full unmeasured warm-up. Each pass preserves all
148 canonical calls and adds six deterministic mode/source controls. Versioned
JSON records raw timings, summaries, fingerprints and runtime/model provenance;
failures and reranker fallback prevent normal-path baseline acceptance.

All gates passed: **84/84 tests**, exact complete report and 148 ordered retrieval
outputs including scores/metadata, exact existing mode/source controls, identical
workload/output fingerprints across both runs, 97 chunks across 12 documents and
73/74 checks. All 53 retained canonical files, original data hashes, canonical
source documents, seals and active pointer are unchanged. Canonical warm means:
85.287 / 80.490 ms; first retrieval including lazy models: 7.317 / 7.269 seconds.
Timing variance is retained; no speedup claim applies.

Evidence: `docs/benchmarks/phase3-run{1,2}.json` and
[Phase 3.0 verification](phase3-benchmark-verification.md), with commands, complete
results, integrity evidence and limitations. **Phase 3.0 is complete. Stop before
Phase 3.1; no retrieval optimization, ingestion, migration or index rebuild.**

## Phase 3.1 — BM25 caching

Preflight: clean `refactor/modular-architecture`, original 84 tests passing,
baseline artifacts available; 53 canonical/21 original file inventories, seals,
pointer and 12 document hashes unchanged. Instance/source-local lexical caches
now reuse document preparation and corpus statistics under a lifecycle lock.
90 tests pass; complete canonical report, all 148 outputs and mode/source
controls match exactly. Warm mean 70.091 ms; measured preparation tokenizations
13,764 → 240 on the captured 92-record union, with exact scores. Integrity passed.
See [verification](phase3-bm25-verification.md) and `benchmarks/phase31-*.json`.

## Phase 3.2 — bounded semantic candidates

Added opt-in budgets with exhaustive comprehensive/large-k fallback. 95 tests
pass; canonical report/148 outputs and mode/source controls remain exact under
the safe zero default. Budgets 10/20/40 preserve each mode's passing cases and
metrics on this corpus; 10 reduces candidates 14,356 → 10,615 (26.06%). Opt-in
top-k score/output changes are explicit; all comprehensive outputs remain exact.
No reduced default is justified for unseen/growing corpora by these measurements.
Warm checkpoint mean 68.867 ms. Integrity unchanged. See
[verification](phase3-semantic-verification.md), `benchmarks/phase32-*.json`.

## Phase 3.3 — duplicate-filter optimization

Selected-chunk identity/text sets and source/section groups reuse normalized
tokens. 100 tests pass; complete report/148 outputs remain exact against original
and Phase 3.2, with unchanged controls and data integrity. Measured 20-pass
normalizations 85,600 → 1,840; range checks 83,720 → 20, exact selection.
Warm mean 73.978 ms is slower than the preceding checkpoint; no incremental
wall-clock speedup claimed. See [verification](phase3-duplicate-filter-verification.md)
and `benchmarks/phase33-*.json`.

## Phase 3.4 — evidence completeness

Diagnosed a heading/introduction excluded before reranking beside an unheaded
code block. Added opt-in, best-primary-hit-only structural support with explicit
unique neighbor metadata, unchanged primary thresholds/IDs/scores and existing
k/source caps. Two broader experiments were narrowed after exposing an unrelated
comprehensive addition; their local captures are excluded from acceptance.
107 tests pass. Default report/148 outputs/controls remain exact; opt-in reaches
74/74, changes only calls 100/101, improves precision 24.12 → 24.41% and F1
38.70 → 39.08%, preserving recall/MRR/context precision/6-of-6 unsupported checks.
Default/expanded warm means 68.414 / 68.548 ms; integrity unchanged. Default flag
remains false pending broader validation. See [verification](phase3-evidence-verification.md).

## Phase 3.5 — reliability and final acceptance

Strengthened failed-open cleanup, retryable cleanup ownership, cache invalidation,
service closure, invalid input checks, finite/complete rerank scores and optional
support-read fallback. Eleven focused reliability tests pass; final full suite
**118/118**, with all original 84 tests unchanged. Independent canonical report,
148 outputs and existing mode/source controls are exact. Final expanded benchmark
matches 74/74 capture, with only calls 100/101 intentionally changed.

Two final benchmark repetitions: warm means 71.114 / 69.589 ms; pooled mean
82.888 → 70.352 ms (15.12% measured reduction), median 63.802 → 53.867 ms,
P95 199.167 → 170.651 ms. Default candidate retrieval remains exhaustive; opt-in
candidate/expansion decisions and all limitations are explicit. Memory and actual
candidate counts are recorded, without an unsupported baseline memory comparison.

Real offline migration in a disposable copy, refresh, corrupt/missing generation
refusal, rollback, cleanup and real root CLI all pass; complete chunk export and
keyword outputs remain exact through lifecycle operations. All 53 canonical and
21 original file inventories/hashes, 12 document hashes, seals and pointer remain
unchanged. Dependency check passes. No paid API calls, remote push or active-index
mutation. See [final report](phase3-final-verification.md), `benchmarks/phase35-*.json`.
**Phase 3 is complete. See the current Phase 4 status at the top of this document.**
