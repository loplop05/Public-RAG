# Modular architecture

## Phase 8 architecture cleanup

The application remains a modular monolith. `rag/core/retriever.py` owns the
existing public `Retriever` interface, resource lifecycle, locking and fallback
orchestration. Focused internal modules now own its algorithms:

| Module | Responsibility |
| --- | --- |
| `core/retrieval_bm25.py` | Tokenization, cached corpus preparation and BM25 scoring |
| `core/retrieval_ranking.py` | Mode aliases, normalization, ranking, reranking, thresholds and source diversity |
| `core/retrieval_dedup.py` | Identity/text/range checks and the selected-chunk duplicate index |
| `core/evidence_expansion.py` | Optional structural support selection using an injected neighbor lookup |
| `infrastructure/vector_store.py` | Chroma query options, result decoding, distance conversion and explicit neighbor positions |
| `infrastructure/index_builder.py` | Candidate database writes and index/manifest consistency checks |

The retriever still owns and invalidates its caches on refresh/close. Ordering,
rounding, thresholds, score arithmetic and opt-in settings retain their existing
rules. Existing retrieval imports and module-level entry points remain available;
the ingestion worker entry point delegates to infrastructure without changing its
subprocess command or publication workflow.

`RetrieverBackend` now declares preparation, dependency checks and snapshot
index-version access; `IndexReaderBackend` declares its generation and dependency
checks. `RAGService` uses the public `index_version()` method rather than private
reader state. Older injected retrievers without that method report an unknown
version (`None`); their private attributes are no longer inspected.

`DocumentService` shares a private staging/ingestion path between direct and
idempotent uploads. Each entry validates contents once, before staging or journal
lookup. HTTP decoding and error mapping stay in the transport adapter; idempotency
response fields and journal behavior remain unchanged.

The workbench asks through `/api/v1/ask`, understands structured errors and reads
mode metadata from the v1 envelope. The rendered form preserves `RAG_TOP_K`; when
that depth exceeds the configured v1 limit, it retains the legacy ask route.
Multipart uploads retain `/api/upload`: v1's base64 encoding would reduce accepted
file sizes under the existing HTTP body limit. Full chunk browsing/downloads and
evaluations also retain their routes because v1 has no equivalent response.

The uncached historical BM25 implementation lives in
`scripts/reference_retrieval.py`, with a lazy compatibility function at its old
location. Offline measurement scripts target the extracted implementations for
instrumentation. The duplicate predicate remains production code because evidence
expansion still uses it. Only the unreferenced internal HTTP quarantine wrapper
was removed; public compatibility names and used helpers were retained.

Validation for this phase is limited to source review, Python/JavaScript syntax
checks and diff whitespace checks. No automated tests, benchmarks, evaluations,
model calls or index/document operations were run. Remaining debt includes the
legacy workbench routes, dictionary-shaped collection contracts, compatibility
facades, snapshot copying overhead and Chroma's private shutdown API inside its
adapter. Runtime parity has not been remeasured in this phase.

## Phase 4 service boundary

The existing HTTP framework is retained. `RAGHTTPServer` owns one initialized
`RAGService` and one `IngestionService`; server closure waits for request threads
before closing the RAG resources exactly once. `RAGService.retrieve(AskRequest)`
adds an evidence-only workflow under the existing lifecycle lock, reusing the
owned retriever without constructing a generator. `web_server.py` remains an
import alias and executable compatibility entry point.

`api/schemas.py` owns transport validation and public serialization;
`api/v1.py` delegates versioned operations; `api/errors.py` defines deliberate
public errors; `api/openapi.py` provides the machine-readable contract.
`rag/services/document_service.py` owns file validation, exclusive staging,
ingestion, refresh and failure quarantine. Existing algorithms and prompts are
unchanged. The reader records its actual generation when opening its snapshot;
responses report that generation rather than a possibly newer active pointer.

`api/security.py` applies shared permissions/rate limits before route dispatch;
`api/execution.py` bounds operations and propagates tracing context. Timed-out work
retains its slot until completion. `api/observability.py` owns bounded metrics and
content-free JSON logs. Services emit lifecycle, latency, refresh and ingestion
events through optional observers. Core fallback instrumentation emits only
static events/messages; no scoring/ranking/prompt logic changed. HTTP startup
prepares the existing local model adapters once; CLI initialization stays lazy.
Graceful closure waits for HTTP threads and owned operations before model cleanup.

This restructuring continues from the verified service-layer state `3964701`.
Index versioning, safe migration and rollback were already complete; they were
relocated without changing their rules. Current working branch:
`refactor/modular-architecture`.

## Current application layout (Phase 8)

Runtime/support structure below omits generated caches, individual corpus files
and historical verification documents. Finalization removed Docker assets and
automated test infrastructure; native Python and evaluation/benchmarks remain.

```text
Public-RAG/
├── api/
│   ├── server.py              # HTTP transport and lifecycle
│   ├── v1.py                  # versioned service adapter
│   ├── schemas.py             # validation and public serialization
│   ├── errors.py
│   ├── settings.py
│   ├── security.py
│   ├── execution.py
│   ├── observability.py
│   └── openapi.py
├── clients/python/public_rag_client.py
├── examples/
│   ├── invoice_inventory.py
│   └── dotnet/{InvoiceInventory.csproj,Program.cs}
├── rag/
│   ├── core/{loader,chunker,retriever,prompt_builder}.py
│   ├── core/{retrieval_bm25,retrieval_ranking,retrieval_dedup,evidence_expansion}.py
│   ├── services/{rag_service,ingestion_service,document_service,upload_operations}.py
│   ├── infrastructure/        # includes vector_store.py and index_builder.py
│   ├── evaluation_layer/      # retained independent evaluation package
│   ├── config.py
│   ├── models.py
│   └── compatibility modules
├── scripts/                  # admin/benchmarks + offline reference_retrieval.py
├── web/{index.html,app.js,style.css}
├── docs/                     # architecture, API, integration, security, deployment, verification
│   └── benchmarks/           # committed JSON evidence
├── data/{raw,processed}/
├── storage/                  # original local storage; never rebuilt during acceptance
├── .env.example
├── requirements.txt
├── requirements-lock.txt
├── web_server.py
├── ingest.py
└── evaluation.py
```

## Historical extraction layout

Generated caches, corpus filenames and unchanged editor configuration are omitted.
The dependency lockfile and existing workflow retain their actual names.

```text
Public-RAG/
├── api/
│   ├── __init__.py
│   ├── schemas.py
│   └── server.py
├── rag/
│   ├── __init__.py
│   ├── config.py
│   ├── models.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── loader.py
│   │   ├── chunker.py
│   │   ├── retriever.py
│   │   └── prompt_builder.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── rag_service.py
│   │   └── ingestion_service.py
│   ├── infrastructure/
│   │   ├── __init__.py
│   │   ├── vector_store.py
│   │   ├── embeddings.py
│   │   ├── reranker.py
│   │   ├── llm_client.py
│   │   └── manifest.py
│   ├── evaluation_layer/
│   │   ├── __init__.py
│   │   ├── dataset.py
│   │   ├── metrics.py
│   │   ├── retrieval.py
│   │   ├── answer.py
│   │   ├── history.py
│   │   └── cache.py
│   ├── evaluation.py          # legacy facade and module entry point
│   ├── loader.py              # compatibility alias
│   ├── chunker.py             # compatibility alias
│   ├── retriever.py           # compatibility alias
│   ├── prompt_builder.py      # compatibility alias
│   ├── generator.py           # compatibility alias
│   ├── contracts.py           # compatibility alias
│   ├── indexing.py            # compatibility alias and worker entry point
│   └── index_store.py         # compatibility exports
├── tests/                     # historical tree; removed at finalization
│   ├── __init__.py
│   ├── unit/
│   │   ├── __init__.py
│   │   ├── test_config.py
│   │   ├── test_generator.py
│   │   ├── test_index_comparison.py
│   │   ├── test_infrastructure_adapters.py
│   │   ├── test_prompt_builder.py
│   │   └── test_retriever_filters.py
│   ├── integration/
│   │   ├── __init__.py
│   │   ├── test_architecture_contracts.py
│   │   ├── test_evaluation_interfaces.py
│   │   ├── test_http_services.py
│   │   ├── test_index_versions.py
│   │   ├── test_ingest_empty.py
│   │   ├── test_services.py
│   │   └── test_upload_safety.py
│   └── regression/
│       ├── __init__.py
│       ├── evaluation_scenarios.py
│       ├── fixtures/evaluation-extraction.json
│       ├── test_chunker_loader.py
│       ├── test_evaluation.py
│       └── test_evaluation_extraction.py
├── scripts/
│   ├── __init__.py
│   ├── compare_indexes.py
│   ├── migrate_index.py
│   └── run_tests.py           # historical runner; removed at finalization
├── web/                      # existing index.html, app.js and style.css, unchanged
├── data/                     # existing documents, unchanged
├── storage/                  # local generated data, unchanged by restructuring
├── docs/
│   ├── architecture.md
│   ├── refactor-progress.md
│   ├── evaluation-extraction-verification.md
│   ├── phase2-verification.md
│   ├── foundation-baseline.md
│   ├── index-reproducibility-investigation.md
│   └── index-chunk-differences.md
├── .github/workflows/tests.yml
├── ingest.py
├── evaluation.py
├── web_server.py
├── .env.example
├── .gitignore
├── .python-version
├── requirements.txt
├── requirements-lock.txt
└── README.md
```

## Responsibility and dependency boundaries

- **API** converts requests, validates transport input, stages multipart uploads,
  returns existing response shapes and starts/stops services. It does not perform
  retrieval, construct prompts or call model/database libraries directly.
- **Services** own ask/evaluate/index/migrate/rollback workflows and resource
  lifetimes. The ingestion worker, configuration checks and document snapshot
  orchestration now live in `rag/services/ingestion_service.py`.
- **Core** owns loading/chunking, lexical and hybrid scoring, evidence filtering,
  retrieval decisions, and prompt construction. The loader retains its existing
  PDF/text decoding implementation. Retrieval calls typed collection/model ports;
  its default factories select lightweight infrastructure adapters for compatibility.
- **Infrastructure** owns Chroma construction and snapshots, model/client creation,
  manifest persistence, writer locks, sealed generations and atomic pointer updates.
- **Models** define typed service payloads and backend protocols. **Configuration**
  remains in `rag/config.py`, including existing dotenv precedence and defaults.
  Reading settings does not create storage or model clients.

Core retrieval accepts reader, embedding and reranker factories. Tests can inject
all three and execute the real scoring pipeline without a database or ML model.
`RAGService` retains its higher-level retrieval/generation injection interfaces.
No injection framework or alternate database implementation was introduced.

Embedding and reranking adapters construct their models only on the first encode
or predict call, preserve the selected model names, and forward the same options.
Ingestion and retrieval share the embedding adapter. Existing normalization,
candidate counts, scoring, reranking and duplicate filtering remain unchanged.

## Compatibility and lifecycle

The old core/model/generator modules alias the actual implementation module rather
than copying names. This preserves module identity and mutable patch targets such
as `rag.generator.API_KEY`. `rag.index_store` re-exports the same persistence and
reader classes. `from rag.services import RAGService, IngestionService` is retained
through package exports, alongside imports from the specific service modules.

Existing entry points remain:

```powershell
.\.venv\Scripts\python.exe ingest.py
.\.venv\Scripts\python.exe ingest.py --migrate
.\.venv\Scripts\python.exe ingest.py --rollback
.\.venv\Scripts\python.exe evaluation.py
.\.venv\Scripts\python.exe web_server.py
```

`api.server` is the canonical HTTP implementation. The root `web_server.py` forwards
execution and aliases imports, so existing handler imports and patch targets keep
working. `scripts/migrate_index.py` defaults to explicit migration and also accepts
`--rollback`. The `rag.indexing` worker entry point delegates to the ingestion service.

Importing packages/entry points or constructing services does not open databases,
load models, create API clients or initialize filesystem storage. Initialization
and cleanup remain explicit. The pinned Chroma client is opened only on disposable
reader snapshots or unpublished build candidates; retained index files are preserved.

## Verification and evidence

| Check | Before | After |
| --- | --- | --- |
| Full suite | 47/47 | 55/55, all original tests retained |
| Canonical chunks / evidence checks | 97 / 73 of 74 | Unchanged |
| Precision / recall / MRR | 24.12% / 97.89% / 93.63% | Unchanged |
| Full report and 148 ordered retrieval outputs | Phase 2 captures | Exactly equal, including scores |
| Semantic, keyword, hybrid and source filtering | Phase 2 controls | Exactly equal |
| Prompts, request options, retry and generation metadata | Mocked original requests | Exactly equal |
| Structural equivalence | Original definitions | 47 unchanged definitions |
| Import compatibility and both import orders | Public paths | Passed, without DB/model/file creation |
| HTTP and uploads | Existing routes/payloads | Passed, including failures and quarantine |
| Original document/database hashes and canonical seals | Preserved | Unchanged |
| Dependency compatibility | Existing lockfile | No broken requirements |

No evaluation labels or thresholds were changed. The known Python file-opening
case still fails because its explanation chunk falls below the existing threshold.

The historical suite and runner were removed during Phase 4 finalization.
Recover them from `77e5f29` if needed.

The historical suite ran in isolated storage with placeholder credentials. Full retrieval
parity uses the preserved canonical generation under `.foundation/phase15-v2/`,
with outputs in `.foundation/architecture-results.json` and `architecture-parity.log`.
Other local captures: `architecture-before-tests.log`, `architecture-final-tests.log`,
and the structural/generation parity harnesses. No live paid API calls were made.

## Independent evaluation layer extraction

The subsequent evaluation-only increment starts at `68520f2` on the same branch.
The evaluation package is now implemented, with one-way dependencies:

- `dataset.py` owns the sole ordered 74-case dataset; `metrics.py` owns formulas.
- `retrieval.py` depends on dataset/metrics/configuration and injected retrieval.
- `answer.py` depends on dataset/metrics/cache/configuration and injected callbacks.
- `history.py` owns JSONL persistence, comparisons and runtime configuration capture.
- `cache.py` owns answer fingerprints and atomic JSON persistence.
- `rag/evaluation.py` depends on those modules and preserves legacy imports,
  attribute-based patch targets and the existing module entry point. Extracted
  modules do not import the facade, services, CLI or API during initialization.

Functions are exported by identity with unchanged signatures. A small module facade
forwards assignments to legacy globals to each extracted consumer of that binding;
this preserves `EVAL_CASES` rebinding, configuration overrides and patched helpers.
In-place dataset mutations also retain the shared list identity. Dataset literals
are not duplicated into another implementation or JSON dataset.

The CLI, API, service orchestration and retrieval/model code remain untouched.
All 30 original evaluation functions retain exactly equal ASTs. Tests increased
from 55 to 72, with all original tests retained. The canonical report, all 148
retrieval outputs, mode/source controls and 97-chunk/73-of-74 baseline remain exact.
See [evaluation extraction verification](evaluation-extraction-verification.md)
for test coverage, real CLI checks, integrity evidence and compatibility limits.

## Phase 3.0 retrieval benchmark baseline

`scripts/benchmark_retrieval.py` is import-safe orchestration outside production
retrieval. It uses the real Retriever and its disposable IndexReader snapshots,
the authoritative evaluation dataset and independent evaluation modules. Explicit
storage/output paths protect retained indexes and source documents. Setup, first
process retrieval, warmed requests and cleanup are measured separately; raw
nanosecond samples and runtime/model/configuration provenance are versioned JSON.

Two real CPU runs with one full warm-up and three measured repetitions have
identical workload/output fingerprints and exact accepted report/148-output and
mode/source parity. Canonical warm means were 85.287 and 80.490 ms; first retrieval
including lazy models took 7.317 and 7.269 seconds. All 84 tests pass (72 originals
plus 12 focused benchmark tests). The 97-chunk/12-document, 73-of-74 baseline,
source documents, retained file inventory/seals and active pointer are unchanged.
Artifacts live in `docs/benchmarks/phase3-run{1,2}.json`; see
[Phase 3.0 verification](phase3-benchmark-verification.md) for exact commands,
measurement boundaries, timing variability and provenance limits.

## Phase 3.1 lexical preparation

Retriever instances cache document tokens/counts and source-local BM25 corpus
statistics, independent of query order. An instance RLock serializes retrieval,
export and resource transitions. Successful refresh (including after migration
or rollback) and closure invalidate caches. Scoring and all canonical outputs
remain exact; see [BM25 verification](phase3-bm25-verification.md).

Phase 3.2 adds `RAG_SEMANTIC_CANDIDATE_LIMIT` / constructor
`semantic_candidate_limit`. Zero (default) preserves exhaustive semantic/hybrid
retrieval. Positive budgets clamp vector pools while preserving source filters
and rerank capacity; comprehensive questions and requests above the budget retain
exhaustive retrieval. Candidate-local scoring can intentionally differ when opted
in. See [candidate measurements and default decision](phase3-semantic-verification.md).

Phase 3.3 uses a per-filter-pass duplicate index: identity/text sets and cached
token sets grouped by source/section. The original duplicate predicate remains
as a compatibility/reference helper. Thresholds, source diversity and ranking
remain exact; see [duplicate-filter verification](phase3-duplicate-filter-verification.md).

Phase 3.4 adds opt-in `RAG_EVIDENCE_EXPANSION` / `evidence_expansion` (false
by default). A highest-ranked unheaded fenced-code hit can attach its immediate
same-source heading/introduction when explicit unique chunk positions prove the
relationship. Support retains real IDs/text/scores and carries its role and anchor
ID; it respects k/source caps. Neighbor metadata shares the generation lifecycle.
The canonical opt-in experiment improves 73/74 to 74/74 with only two intentional
call changes; see [evidence verification](phase3-evidence-verification.md).

## Deferred work and limitations

Phase 3 is complete. Instance retrieval and resource transitions share an RLock.
Failed reader replacement retains the live generation/cache and cleans up the
replacement; failed cleanup ownership remains retryable. Closure invalidates
request state and caches, attempts all resources, and reports cleanup errors.
Rerank scores are validated for length/finiteness before mutation; malformed
output uses the established fallback without partial metadata. Optional support
lookup failures preserve primary evidence. Closed snapshots unregister atexit
callbacks. No new application layer or dependency was introduced.

Final verification: 118 tests, all 84 originals retained; exact default complete
report/148 outputs and mode/source controls; opt-in evidence 74/74 with two
intentional call changes. Two final warm means are 71.114 / 69.589 ms; pooled
before/after means 82.888 / 70.352 ms (15.12% measured reduction). A real offline
migration/refresh/rollback in a disposable copy passes, and all retained/original
file inventories, source hashes, seals and pointer remain unchanged. See
[final verification](phase3-final-verification.md) for full metrics, commands,
failure-path coverage, artifacts and commit references.

This remains a modular monolith using the existing HTTP server. Candidate limits
and structural support remain opt-in; small-corpus evaluation does not establish
broader quality guarantees. Snapshot disk overhead, Chroma's internal shutdown API
and model revision provenance retain earlier limitations. Windows x64/Python 3.11
with the existing lockfile is verified; hosted CI, static type checking and paid
live LLM interoperability were not exercised in Phase 3. Current Phase 4 work and
acceptance limitations are recorded in [Phase 4 verification](phase4-final-verification.md).
