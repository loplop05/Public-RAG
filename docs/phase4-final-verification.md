# Phase 4 verification

## Focused follow-up — 2026-12-24

One warm profiling pass found reranking consumed **0.989 of 1.325 seconds
(74.6%)** across 19 requests. Focused comparison of `cdbddcc` to Phase 4 found
only startup model preparation, fallback instrumentation and an initialization
generation label in retrieval-related code. Service instrumentation is outside
the direct benchmark boundary; the LLM timeout applies only to generation.
No evidence supports changing retrieval code, so **no runtime fix was applied**.

One short matched comparison used 13 evenly spaced canonical k=5 requests and
the six existing mode/source controls, one warm pass per implementation, then
one measured pass each with alternating execution order. Phase 3 code was loaded
from `cdbddcc`; both implementations used the same process, interpreter, cached
model instances and canonical generation, with separate reader/BM25 caches.

| Implementation | Mean ms | Median ms | Requests |
| --- | ---: | ---: | ---: |
| Phase 3 reference | 71.682 | 50.861 | 19 |
| Current Phase 4 | 68.140 | 54.444 | 19 |

Ordered outputs were identical for **19/19** requests. Mean change was **−4.94%**;
the historical 11.39% slowdown **was not reproduced on this short workload**.
This is a reference/current comparison, not a before/after fix claim. It omits
canonical k=1000 calls and cannot resolve the earlier full-workload result or
establish significance, causation, or production performance acceptance. No
additional profiling, repeated benchmarks, automated tests or paid calls were run.
[Profile and raw matched timings](benchmarks/phase4-focused-profile.json).

Native smoke used the real `web_server.py` subprocess with production auth and
offline local models. A disposable canonical copy was explicitly migrated to
its isolated document path before startup. Liveness/readiness returned 200;
missing/invalid credentials returned 401; a retrieve-only key's ingest returned
403. Authorized retrieval returned a v1 envelope, request ID and evidence. Real
keyed ingestion increased inventory from 12 to 13 documents, changed generation,
and made the uploaded document retrievable. Replaying the key reused its
generation. Graceful shutdown exited 0. Hashes of 87 original document/index
files (normal and canonical storage) were unchanged. No generation endpoint or
paid provider was called. [Smoke results](benchmarks/phase4-native-smoke.json).
These limited checks do not establish full production acceptance.

## Finalization — 2026-12-24

This note supersedes the cleanup/deployment status in the historical report below.
Removed Docker/Compose configuration and the container-only readiness command,
the complete `tests/` tree, its runner and test CI. Native Python deployment,
HTTP readiness routes, authentication, API clients, evaluation, benchmarks and
historical evidence remain. Neither requirements file contains test-only packages;
both remain unchanged. Documents and indexes were not modified. No automated
tests were run during finalization.

Focused inspection against `cdbddcc` found no justified retrieval fix: core changes
only add explicit startup preparation and fallback events; the reader adds a
generation label at initialization. The benchmark invokes `Retriever` directly,
so service/API timing instrumentation is outside the measured path. Configuration,
benchmark script and model adapters are unchanged; the LLM timeout change affects
generation only. Existing structural evidence confirms normal-path equivalence.
The historical **77.935 → 86.808 ms (+11.39%)** result remains unresolved. No new
performance measurement or speculative optimization was made; production
performance acceptance remains open.

The removed container probe is the clearly unnecessary Phase 4 runtime complexity
for native deployment. Other service controls remain necessary for API behavior.
Historical tests can be recovered from `77e5f29`; their recorded results below
describe that earlier checkpoint, not the finalized tree.

## 4.0 — verified starting point

Verified locally on 2026-12-24, branch `refactor/modular-architecture`, HEAD
`cdbddcc`, initially clean. All six Phase 3 commits and their verification
documents/artifacts are present. Read architecture, progress and Phase 3 final
verification before implementation; inspected only relevant API, services,
configuration, infrastructure, dependency and evaluation files.

- Complete original suite: **118/118**, twice (24.704 s / 25.716 s).
- Independent canonical worker: **148/148 exact ordered outputs**, complete
  report **73/74**, all existing mode/source controls exact.
- Fresh opt-in expansion: **74/74**, two changed calls, no regressed cases.
- Integrity: **53 canonical files**, **21 original local files**, **12 source
  documents**, manifests, seals and active pointer unchanged. Active generation
  `f0ef3fe89350476dbdccde1981269f8a`, **97 chunks / 12 documents**.
- Dependency check: no broken requirements.
- Fresh sequential baseline pair, existing Phase 3 benchmark, offline models,
  one full warm-up / three measured repetitions: means **72.665 / 73.980 ms**,
  medians **57.226 / 56.433 ms**, P95 **170.076 / 185.362 ms**. Historical
  Phase 3 pooled mean was 70.352 ms; timing is variable, not an exact invariant.
  Both fresh runs have complete status, no errors, exact accepted parity.

Evidence: [run 1](benchmarks/phase40-run1.json),
[run 2](benchmarks/phase40-run2.json),
[expansion](benchmarks/phase40-evidence.json). Local logs:
`.foundation/phase40-{tests,parity,run1,run2,integrity}.log`.

Current transport is Python's existing threaded HTTP server; lifecycle is
explicit, resources are service-owned, retrieval/refresh already synchronize.
Legacy frontend uses ask, upload, chunks and evaluation routes. Legacy error
payloads currently expose raw exceptions; safe replacements are an intentional
security compatibility exception. Existing successful response contracts and
CLI aliases must remain compatible. Paid generation remains untested and is
not authorized by this task.

Docker client 29.8.0 is installed, but its Linux engine is unavailable
(`dockerDesktopLinuxEngine` pipe missing). Container deployment is unverified.

## Acceptance state

4.1 passed: **120/120 tests**, including original 118 and two lifecycle/evidence
workflow checks. One initialized service per server; idempotent resource closure
after HTTP threads finish; existing routes and import aliases pass unchanged.

4.2 passed: **122/122 tests**, retaining original 118. Versioned query, answer,
document, upload and health transport; strict query contracts, public evidence
serialization, generated request IDs and machine-readable OpenAPI. Upload
validation/orchestration moved to DocumentService; service layer retains all
retrieval/generation/index ownership. Existing successful legacy tests pass.

4.3 passed: **125/125 tests**, original suite retained. A separate Python process
using only the copied standard-library client consumed retrieve, ask, documents
and keyed ingest over real loopback HTTP. Mocked services avoided paid calls;
repeated ingestion invoked the document service once. Durable journal tests
cover replay after reconstructing the store, changed-payload conflicts, principal
scope and uncertain-failure suppression. .NET 8 example built with SDK 10.0.401,
zero warnings/errors. Full .NET HTTP execution is part of final integration.

4.4 passed: **131/131 tests**. Original 118 cases retained; two original legacy
assertions were intentionally updated to require safe public errors instead of
raw worker/provider exceptions. Successful legacy contracts still pass. Explicit
development settings were added to the isolated test runner. Production defaults
fail closed; permission checks cover legacy and v1, strict JSON rejects duplicate
keys/nonfinite numbers, uploads are validated before reservation/staging, and
bounded connection/operation/rate state and deadlines are enforced. API generator
transports disable implicit SDK retries and use a finite timeout; CLI generation
defaults and truncation retry/prompt behavior are unchanged. Query/inventory
results and their actual reader generation are captured under one refresh lock.
Early suite checks caught missing `.env.example` entries; the example and parser
were completed and all configuration checks now pass.

4.5 passed: **134/134 tests** (local `.foundation/phase45-tests.log`). JSON request
and lifecycle events, request IDs propagated to operation threads, bounded
endpoint/status/stage counters and duration aggregates, cold/warm service call
measurements, fallback/ingestion/refresh events, reader version and dependency
state are implemented. Log privacy and bounded label cardinality are tested.
Readiness requires prepared local models and a readable index; liveness remains
responsive independently. Provider availability is configured/unprobed, without
paid calls. One intermediate Windows HTTP run ended in a connection-aborted
error while files were still being edited; the stable full rerun passed 134/134.
PowerShell's stderr redirection marked the shell result nonzero despite unittest
reporting OK; final evidence will use a subprocess logger with explicit exit codes.

4.6 implementation complete, deployment gate **blocked**: Dockerfile, Compose,
allowlist dockerignore, secure environment example, configurable bind/port,
signal-driven drain, non-root runtime, persistent storage/cache, readiness probe,
backup/restore/rollback/model/HTTPS guidance. Compose configuration, frontend JS
syntax and dependency checks pass. Stable software checkpoint: **134/134**,
explicit subprocess exit code 0 (`.foundation/phase4-tests.log`). No dependency
changes. Docker Desktop startup was attempted; Linux engine remains unavailable
and `wsl --status` confirms WSL is not installed. No clean image/build/runtime
success is claimed. [Deployment evidence](benchmarks/phase46-deployment.json).

Phase 4.0–4.5 passed; 4.6 deployment verification and 4.7 performance acceptance
are blocked. Implementation stopped under the owner's regression stop rule.
Tests remain; the conditional cleanup was not performed.

## 1. Executive result

**NO-GO for production.** The standalone service and integration/deployment assets
are implemented. Software, quality, real independent HTTP integration and retained
data checks pass. Two gates remain unresolved: clean Docker deployment is
unavailable on this host, and the matched retrieval timing comparison shows an
11.39% warm-mean increase. No Phase 5, paid provider calls or remote pushes.

## 2. Increment results

| Increment | Result | Local commit |
| --- | --- | --- |
| 4.0 | Verified starting branch, clean tree, original 118 tests, parity, quality and integrity | `753a061` |
| 4.1 | One service owner, graceful resource closure, synchronized retrieve workflow | `7b1a185` |
| 4.2 | V1 routes/contracts, public IDs/metadata, OpenAPI, service-owned uploads | `785559a` |
| 4.3 | Python/.NET examples and durable keyed ingestion | `b08bda1` |
| 4.4 | Fail-closed auth, explicit scopes, shared legacy controls, limits/deadlines | `a88b6c7` |
| 4.5 | Structured tracing, bounded metrics, model readiness | `9d895d5` |
| 4.6 | Deployment assets complete; clean deployment blocked by absent WSL/engine | `5a7fade` |
| 4.7 | Software/quality/integration/integrity pass; performance unresolved; cleanup withheld | Final evidence commit containing this report |
| Integration correction | Buffered .NET Content-Length and authenticated workbench downloads | `77e5f29` |

## 3. Actual folder structure

The current runtime/support tree is in [architecture](architecture.md#current-application-layout-phase-4).
`api/` contains server, v1, schemas, errors, settings, security, execution,
observability, OpenAPI and healthcheck modules. Added `clients/python/`,
`examples/invoice_inventory.py`, `examples/dotnet/`, document/idempotency services,
`scripts/benchmark_api.py` and `scripts/report_phase4.py`. Existing `rag/core/`,
`rag/infrastructure/`, independent `rag/evaluation_layer/`, compatibility facades,
CLI files, `web/`, original data/indexes, benchmark scripts and `tests/` remain.
Dockerfile, compose.yaml and dockerignore live at the root.

## 4. API endpoints and contracts

| Method | Route | Contract / permissions |
| --- | --- | --- |
| POST | `/api/v1/retrieve` | question, optional top_k/mode/source → evidence + retrieval metadata; retrieve |
| POST | `/api/v1/ask` | same query → answer, citations, evidence, metadata; retrieve + generate |
| POST | `/api/v1/ingest` | base64 document batch + Idempotency-Key → files/status/generation; ingest |
| GET | `/api/v1/documents` | stable document IDs, relative source names, type/count metadata; retrieve |
| GET | `/api/v1/metrics` | bounded operational aggregates; admin |
| GET | `/api/v1/openapi.json` | OpenAPI 3.1 contract; valid credential |
| GET | `/health/live` | public process liveness |
| GET | `/health/ready` | public local dependency/reader readiness; no provider probe |

V1 envelopes have api_version and generated request_id; errors use stable public
codes/messages and HTTP statuses. X-Request-ID correlates logs and replies.
Content-Length and UTF-8 application/json are required for v1 request bodies;
chunked transfer is rejected. Default limits: 4,000 query characters, top_k 1–1,000,
25 MiB request body, 20 files, 120 API requests/minute/client, 32 connections,
four operations, 30-second response deadline. Source filters and three existing
retrieval modes remain supported. See [full reference](api-reference.md).
Legacy successful response shapes/entry points remain; errors/worker logs are
intentionally sanitized. The workbench supplies keys for requests and downloads.

## 5. Security and authorization

Environment-provisioned scoped API keys, secure fixed-length digest comparison,
explicit retrieve/generate/ingest/admin permissions, authentication by default,
loopback-only explicit development bypass, exact CORS origins, bounded request
state, finite provider/subprocess timeouts, safe errors and strict upload/path
validation. Legacy APIs cannot bypass the checks. The durable journal suppresses
duplicate ingestion after retries and uncertain failures; it requires operator
reconciliation for interrupted operations. This is a **shared knowledge base**,
without tenant/document ACL isolation. [Security model](security-model.md).

## 6. External integration results

Separate Python and .NET client processes consumed the actual local-model-backed
service over loopback HTTP on disposable storage. Python retrieved real evidence,
used grounded-answer transport, ingested a policy and replayed its key without
another publication. .NET retrieved evidence, exercised answer transport and
ingested a second document. Its initial chunked-body interoperability failure was
fixed by buffering JSON; rebuild and complete rerun passed. Target is net8.0,
SDK 10.0.401; Major runtime roll-forward was enabled in this host verification.

Generation used an explicitly injected local stub throughout: no paid calls or
live provider quality/availability claim. The canonical copy migrated offline,
grew from 12 to 14 documents, handled 12 concurrent reads plus refresh, quarantined
an injected worker failure without pointer change, rolled back and closed resources.
Only disposable copies were changed. The actual Invoice-to-Inventory Assistant
repository was untouched. [Integration evidence](benchmarks/phase47-integration.json).

## 7. Performance — unresolved acceptance

All measurements use the existing Phase 3 workload/configuration: 148 canonical
calls plus six mode/source controls, one full warm-up, three repetitions, local
CPU, offline cached models. Default candidate/expansion options stay disabled.
No acceptance thresholds or workloads were changed.

| Internal canonical retrieval | Mean ms | Median ms | P95 ms | First lazy retrieval ms |
| --- | ---: | ---: | ---: | ---: |
| Historical Phase 3 pooled | 70.352 | 53.867 | 170.651 | 5,272.446 |
| Phase 4 preflight pooled | 73.322 | 56.881 | 179.556 | 5,436.691 |
| Initial final pair pooled | 77.003 | 57.789 | 182.961 | 7,160.087 |
| Matched untouched `cdbddcc` control | 77.935 | 60.104 | 189.515 | 7,702.387 |
| Matched Phase 4 | 86.808 | 67.365 | 206.809 | 6,827.546 |

Investigation used a clean detached Phase 3 checkout with the same interpreter,
packages, canonical generation, offline models and output/workload fingerprints.
Runs were sequential **baseline → Phase 4 → Phase 4 → baseline** with no concurrent
model/test workloads. Warm means per run: **84.286 → 86.035 → 87.580 → 71.583 ms**.
The pooled Phase 4 warm mean is **11.39% higher**, median **12.08% higher** and P95
**9.13% higher**. This is unresolved. Large timing drift and exact normal-path AST
equivalence do not prove the cause or justify accepting it as noise. No further
implementation or repeated timing attempts were made after this result; the
owner's stop rule applies. Historical absolute timings did not reproduce.

The separate same-service direct/HTTP measurement reports **78.645 / 79.246 ms**
means, **64.450 / 64.971 ms** medians, **186.175 / 180.902 ms** P95. HTTP includes
authentication, serialization, transport and client JSON decoding. Startup with
local model preparation took **8,973.362 ms**; the first HTTP call after the direct
warm workload took **59.665 ms**, not a cold-model request. Four concurrent clients
completed 24 authoritative-prefix requests at **18.27 requests/s**, zero errors,
median **180.404 ms**, P95 **489.929 ms**. That prefix is a different throughput
workload from the full canonical pair; no scaling claim is made.

[All comparisons](benchmarks/phase47-comparison.json),
[HTTP raw measurements](benchmarks/phase47-http.json),
[before 1](benchmarks/phase47-control-before1.json),
[after 1](benchmarks/phase47-control-after1.json),
[after 2](benchmarks/phase47-control-after2.json),
[before 2](benchmarks/phase47-control-before2.json).
Initial final runs are retained rather than replaced or hidden.

## 8. Retrieval quality and parity

Default complete report **73/74**, **148/148 ordered outputs exactly equal**, all
existing mode/source controls exact. Fresh opt-in expansion **74/74**, two
intentional changed calls, no regressed cases. HTTP evidence equals the same
expected outputs after deliberate public serialization. Structural verification
finds identical retrieval AST after stripping only explicit model-preparation and
static fallback/event instrumentation. Prompt builder, loader, chunker, evaluation
dataset, metric definitions and both dependency files are unchanged from `cdbddcc`.
[Expansion](benchmarks/phase47-evidence.json),
[structural evidence](benchmarks/phase47-structural.json).

## 9. Automated tests and cleanup status

Final stable suite: **134/134**, **32.343 seconds**, explicit exit code zero. All
original **118 cases** remain; two original assertions now require sanitized
legacy errors, as documented above. Covered authorization, validation, limits,
timeouts/capacity, safe failures, lifecycle/refresh, upload quarantine, journal
replay/conflicts, metrics privacy/cardinality and original CLI/API behavior.
[Software evidence](benchmarks/phase47-software.json),
[full test log](benchmarks/phase47-tests.log).

Verified software checkpoint containing the passing tests: **`77e5f29`**. This is
not approval to delete tests: deployment/performance gates did not pass. `tests/`,
`scripts/run_tests.py` and the Windows test CI workflow remain. No tests were
relocated; the temporary baseline checkout was removed after measurement.
**No cleanup commit and no post-cleanup verification occurred.** Post-implementation
checks include real startup/readiness, independent HTTP clients, CLI compatibility,
frontend JavaScript syntax, .NET compilation and dependency compatibility.

No automated regression coverage has been removed. After any future approved
cleanup, deleting the suite would lose software regression protection; evaluation
and benchmarks cover retrieval quality/performance, not HTTP/security correctness.
Historical recovery: `git restore --source 77e5f29 -- tests scripts/run_tests.py .github/workflows/tests.yml`.
Keep `rag/evaluation_layer/`, production validation/integrity checks and benchmarks.

## 10. Data and index integrity

**53 canonical files**, **21 original local files**, **12 original source documents**,
inventories, seals and active pointer unchanged. Original active generation remains
`f0ef3fe89350476dbdccde1981269f8a`; **97 chunks / 12 documents**. Real migrations,
uploads, injected failures and rollback touched isolated copies only.
[Integrity evidence](benchmarks/phase47-integrity.json).

## 11. Docker evidence

Compose configuration validation passed. Docker client is 29.8.0. Starting Docker
Desktop did not produce an operational Linux engine; WSL is absent. The engine
version request failed, and Desktop was stopped afterward. No OS features were
installed. Clean image build, Linux lock compatibility, non-root runtime, mounted
storage, container health and SIGTERM shutdown are **unverified**. Source-level
deployment assets are not runtime evidence. [Evidence](benchmarks/phase46-deployment.json),
[deployment procedure](deployment-guide.md).

## 12. Dependencies

**None added, removed or upgraded.** Standard-library HTTP/client/concurrency,
JSON, logging and journal files suffice. Existing pypdf validates uploaded PDFs;
existing OpenAI and model/vector adapters remain. Both requirements files match
Phase 3 exactly; `pip check` reports no broken requirements. No test-only external
dependency was removed because cleanup was withheld.

## 13. Local history

The increment table records all implementation commits through `77e5f29`; this
report and raw acceptance artifacts are in the following local evidence commit.
No remote push. Two unrelated tracked deletions appeared during the task:
`plans/001-ui-craft-pass.md` and `plans/README.md`. They were neither made nor
staged by this implementation and remain outside its commits.

## 14. Remaining risks and limitations

- Unresolved matched performance increase; investigate on a controlled host before acceptance.
- Clean Docker/Linux deployment remains blocked and unverified.
- Live provider interoperability/availability and generated-answer quality were not paid-tested.
- Shared KB, one process/replica, serialized retrieval/refresh; no tenant isolation.
- Timed-out native/model work may finish later and retain capacity; a hung native call can delay shutdown.
- Standard-library HTTP requires a private backend and production reverse proxy with absolute header/body deadlines.
- Trusted publishers only: PDF validation is not a malware scanner or parser sandbox.
- Existing snapshot disk overhead, Chroma shutdown internals and unpinned model revision provenance remain.
- Journal maintenance/reconciliation is administrative; no silent replay-record expiry.
- Hosted CI was not executed; local Windows suite passed. Tests/CI remain pending conditional cleanup.

## 15. Artifact/reproduction index

Use the linked JSON/raw logs above, the original Phase 3 benchmark scripts and
the new `scripts/benchmark_api.py` / `scripts/report_phase4.py`. For internal runs,
use the sanitized `.env.example` environment and offline model flags documented
in Phase 3, an explicit preserved storage path and a NEW output filename. HTTP
benchmarking sets its rate limit to 100,000/minute to measure the unchanged full
workload, while retaining four operation slots and zero client retries; this is
recorded in the artifact and does not change deployment defaults.

```powershell
rtk proxy ./.venv/Scripts/python.exe scripts/run_tests.py
rtk proxy ./.venv/Scripts/python.exe scripts/benchmark_retrieval.py --storage .foundation/phase15-v2/storage --output docs/benchmarks/NEW-internal.json --warmups 1 --repetitions 3 --parity-capture .foundation/architecture-results.json
rtk proxy ./.venv/Scripts/python.exe scripts/benchmark_api.py --storage .foundation/phase15-v2/storage --output docs/benchmarks/NEW-http.json --parity-capture .foundation/architecture-results.json
rtk proxy ./.venv/Scripts/python.exe scripts/report_phase4.py --output docs/benchmarks/NEW-comparison.json
rtk proxy docker compose --env-file .env.example config --quiet
```

## 16. Production recommendation

**NO-GO.** Resolve the observed performance discrepancy and verify a clean
container deployment before Phase 4 acceptance. Only after those gates pass and
the evidence is committed may the requested test removal and post-cleanup checks
proceed. Phase 5 was not started.
