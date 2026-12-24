# Index operations

Ingestion builds a separate generation, validates it, and atomically replaces
`active-index.json`. Documents move only after publication. Retrieval, ranking,
and public response shapes are unchanged. No startup, upload, readiness probe,
or recovery command automatically deletes an index or a document.

## Retention and cleanup

`RAG_INDEX_RETENTION_COUNT=3` retains the newest three terminal, unreferenced
generations. `RAG_INDEX_RETENTION_DAYS=7` additionally retains any such generation
younger than seven days. Both settings require positive integers.

Preview with `python ingest.py --cleanup`. Inspect the generation IDs, then
explicitly delete eligible generations with `python ingest.py --cleanup --apply`.
This command uses the ingestion writer lock and checks worker locks. It never
removes the active generation, any generation in rollback history, legacy storage,
unknown or malformed journals, or unresolved operations. API-linked generations
also require a matching succeeded idempotency reservation. Protected generations
can exceed the retention count; cleanup does not shorten rollback history.
It never cleans document directories or API reservations. Keep durable backups.

## Interrupted ingestion

Generation `operation.json` journals record timestamps, publication, completed
document moves and reader-refresh progress. API reservations reference their
generation and phase without storing document contents or credentials. The
active pointer and its history establish whether publication occurred, including
a crash between replacing the pointer and updating the journal.

Pause uploads and lifecycle commands while recovering. Inspect the affected
generation journal and linked API reservation locally, then run:

```
python ingest.py --recover GENERATION
```

Use the same storage, raw and processed directory settings as the original
ingestion. Recovery never publishes an unfinished candidate. It marks an
unpublished operation aborted and retains its files. For an active, published
generation it verifies the seal and resumes recorded document moves. If a move
already happened, the destination must match the recorded hash. Changed sources,
destination conflicts, missing files, historical unresolved publications and
legacy journals require manual reconciliation; originals are preserved.
An orphan build worker prevents recovery until it exits.

For API uploads, refresh or restart **all serving readers**, confirm readiness,
then attest that this step is complete:

```
python ingest.py --recover GENERATION --ack-reader-refresh
```

This finishes the linked reservation with the original indexed response, so
retrying the same principal, idempotency key and document batch returns that
response without reindexing. Never acknowledge readers before refreshing them.
An unresolved active operation blocks subsequent ingestion. Prepublication API
failures keep their reservation unresolved, even when the candidate is aborted;
do not clear or reuse that reservation without manual reconciliation. Recovery
requires exclusive operator coordination with the API process, not just the
writer lock. No background recovery or reservation expiration runs.

## Readiness and errors

Readiness checks initialized/prepared state, the active pointer, reader snapshot
availability and a local database heartbeat. It performs no chunk export,
embedding, reranking, checksum scan or paid provider call. A stale reader fails
readiness until refreshed. Deep integrity verification still occurs when opening
or publishing generations. Readiness retains the existing dependency response;
generation configuration remains explicitly unprobed.

Operational logs classify index contention, validation, timeouts, storage and
worker/dependency failures using fixed labels. Public dependency errors retain
their existing envelope. Worker stderr, provider bodies, document contents,
filenames, secrets and filesystem paths are excluded from failure logs and
public error messages. Internal journals contain paths and source metadata;
restrict access to the storage volume.
