# Refactor progress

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

## Phase 2 — service layer

Pending branch creation from the verified Phase 1.5 commit. Planned scope:
explicit retrieval initialization, instance-owned runtime resources, `RAGService`,
`IngestionService`, typed service contracts, thin CLI/HTTP adapters, and parity
verification. No frontend or API framework changes. Stop before Phase 3.
