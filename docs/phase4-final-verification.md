# Phase 4 verification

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

Phase 4.0–4.5 passed; 4.6 deployment verification is blocked. Final acceptance is pending. Tests must
remain until all acceptance gates pass and passing evidence is committed.
