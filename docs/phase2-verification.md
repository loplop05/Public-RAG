# Phase 2 verification summary

## Branch and scope

Phase 1.5 was completed and verified on `refactor/foundation`, committed as
`b34e4c0`. `refactor/service-layer` was created from that exact state. Work covers
explicit initialization, `RAGService`, `IngestionService`, typed contracts, and
thin transport adapters. No frontend, API framework, retrieval algorithm,
chunking rule, embedding method, or evaluation expectation was changed.
The service implementation is committed as `16085be`.

## Baselines and results

The accepted current-code baseline is the 97-chunk index from unchanged source
documents. The preserved local 94-chunk index remains byte-for-byte untouched.
Migrations and parity checks used isolated storage under `.foundation/` rather
than changing the user's default active index.

| Check | Before service extraction | After service extraction |
| --- | ---: | ---: |
| Complete test suite | 36 passing | 47 passing |
| Chunks / documents | 97 / 12 | 97 / 12 |
| Evidence checks | 73/74 | 73/74 |
| Precision@5 | 24.12% | 24.12% |
| Capped precision | 83.92% | 83.92% |
| Context precision | 66.57% | 66.57% |
| Recall@5 | 97.89% | 97.89% |
| F1@5 | 38.70% | 38.70% |
| MRR | 93.63% | 93.63% |

The full evaluation object and all 148 ordered retrieval calls (k=5 and k=1000
for each case), including chunk IDs, content, metadata and scores, are exactly
equal to the original fresh-index baseline from `d592d03` and the verified
Phase 1.5 implementation. Separate keyword, semantic and hybrid queries with and
without a source filter also matched the original implementation exactly.
Empty-query and invalid-k behavior were checked.

An AST comparison against `b34e4c0` also confirmed that retrieval/scoring helper
bodies and extracted generation bodies are unchanged after normalizing instance
attributes, explicit initialization guards, and deferred imports.

The known failure remains **How should a Python file be opened safely?** The
fresh explanation chunk still falls below the existing 0.3 threshold. Nothing
was tuned to obtain 74/74. See the [root cause report](index-reproducibility-investigation.md).

## Initialization and ownership

- Importing the CLI, server, retrieval module and service module does not open
  a database, create an API client, or load an embedding/reranking model.
- Constructing a service or `Retriever` is also free of database initialization.
  `RAGService.initialize()` or its context manager explicitly opens a reader.
- Each retriever owns its reader snapshot, embedding model and reranker.
  Refresh opens the replacement successfully before closing the old snapshot.
- Each generator owns its OpenAI client and generation metadata. Evaluation
  reads metadata from the injected generator instead of another service's globals.
- `RAGService` serializes its own query/evaluation/refresh/close operations.
  Ingestion uses the Phase 1.5 cross-process writer lock independently.
- `close()` releases the uniquely owned snapshot system and temporary files;
  native index-build resources are released when the short-lived worker exits.
- Evaluations through services and CLI store history/cache with that service's
  configured storage. Default paths remain `storage/`; low-level evaluation
  function defaults remain compatible. CLI `--history-path` is still supported.

## Tests and evidence

Existing tests were retained. The empty-document indexing test now verifies
removal from the newly active generation while the original database is retained;
it also checks that a snapshot reader does not invalidate generation fingerprints.

Added tests cover:

- Version mismatch rejection before worker/database access, unpublished failed
  migration, rollback, corruption rejection, path traversal, writer exclusion,
  and explicit migration past a damaged previous manifest without modifying it.
- Import/construction without database access or ML imports in a fresh process.
- Explicit initialization, repeated initialization, close, and failed refresh.
- Typed ask-result JSON shape, context source IDs, source filtering, empty evidence,
  blank requests, and injected ingestion configuration.
- Independent generation client/metadata ownership and instance-aware evaluation.
- Real HTTP requests against the existing server with injected backends: static
  page, ask, chunk download, retrieval/full evaluation, error status/payloads,
  upload success/refresh, and failed-upload quarantine.

An additional parity harness compared the original and extracted generator with
mocked completions. Initial and retry requests, full system/user prompt strings,
token/temperature parameters, output grounding, and metadata matched exactly.
No paid API calls were made.

Commands used:

```powershell
.\.venv\Scripts\python.exe scripts/run_tests.py
.\.venv\Scripts\python.exe -m pip check
```

Local detailed captures (generated and excluded from Git):

- `.foundation/phase15-v2/before-results.json` and `phase15-results.json`:
  original and migrated reports/retrieval records.
- `.foundation/phase2-results.json`: final service report/retrieval records.
- `.foundation/before-controls.json` and `phase2-controls.json`: retrieval-mode
  and source-filter comparisons.
- `.foundation/phase2-generation-parity.json`: mocked API parameter/prompt evidence.
- `.foundation/phase15-tests.log` and `phase2-final-tests.log`: complete test logs.
- `.foundation/phase15_verify.py` and `phase2_verify.py`: local parity harnesses.

Generation files were fingerprinted after validation; read/refresh/rollback
checks preserved those fingerprints. The Phase 1 inventory comparison also
confirmed all original `data/` and `storage/` files remain unchanged.

## Limits and Phase 3 handoff

- Only Windows x64/Python 3.11 and the pinned dependency set were verified.
  Hosted GitHub Actions and live OpenAI interoperability were not exercised.
- Retained versions and reader/source snapshots consume disk space. There is
  no automatic generation deletion; cleanup requires an explicit retention policy.
- Snapshot cleanup uses Chroma 1.5's internal system stop method because the
  pinned client lacks a public close operation. Each reader has a unique database
  path, avoiding interference with other service instances. Revalidate on upgrades.
- Builds interrupted before publication leave an unreferenced candidate. The old
  active index stays usable; resuming work inside incomplete builds is not implemented.
- Upload source movement occurs after index publication. If a filesystem move
  fails, the index is published but queued documents may still require processing.
- Historical model/runtime provenance is incomplete; model revisions are still
  selected by name. The legacy rollback target predates versioned validation.
- Phase 3 remains unimplemented: bounded semantic candidates, lexical caching,
  duplicate-filter optimization, evidence expansion, performance benchmarks,
  and richer operation recovery need separate work and measured acceptance gates.
