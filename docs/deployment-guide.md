# Single-instance deployment

Verified host baseline is Windows x64 / CPython 3.11 with `requirements-lock.txt`.
Docker assets target Linux Python 3.11; a clean Linux build/run must pass before
production approval. See the final verification report for actual deployment
evidence and limitations. Do not infer container success from configuration files.
Use one process, one worker and one replica. OS writer locks alone do not establish
multi-replica reader refresh, shared rate limits or memory safety.

Install the locked dependencies, run `python -m pip check`, and supply environment
values using `.env.example` as the reference. Never overwrite a working `.env`
without reviewing it. Required for the HTTP service: a readable index and
`RAG_API_KEYS`. Generation additionally needs a provider key/model; retrieval does
not. Startup fails safely for absent credentials, invalid limits, unreadable index
or unavailable local models. Default binding is `127.0.0.1:8000`; configure
`RAG_API_HOST` and `RAG_API_PORT`. Start with `python -m api.server` or the retained
`python web_server.py`. SIGINT/SIGTERM trigger graceful draining and resource
closure. Python/native work can outlive response deadlines; allow shutdown time.

For explicit local development only, use `RAG_ENV=development` and
`RAG_API_AUTH=false` with loopback binding. Production requires real API keys and
the [permission model](security-model.md). `.env` is ignored by Git, excluded from
the image, and read by Compose at runtime. No secret belongs in a Docker build arg.

## Container storage and startup

`Dockerfile` runs as UID/GID 10001, installs the existing exact package lock, copies
only runtime code/assets and uses exec-form startup and readiness probing. It
excludes tests, local data/indexes, `.foundation`, source control, docs, caches and
development scripts. `compose.yaml` defines one service with read-only root FS,
bounded temporary snapshot space, dropped capabilities, no privilege escalation,
localhost-only published port and persistent data/model volumes.

Create an untracked `.env` with real scoped credentials, then:

```powershell
docker compose build
# For a NEW ISOLATED deployment volume only: initialize an empty index explicitly.
docker compose run --rm --entrypoint python rag ingest.py --migrate
docker compose up -d
docker compose ps
```

Then ingest approved documents via the API with a persistent Idempotency-Key. For
an existing knowledge base, stop writers and restore a verified backup to the
deployment data volume instead of initializing it. Preserve the entire directory
tree, generations, seals and active pointer. Bind mounts require UID 10001 write
access to data/model caches; application code does not need to be writable.
Compose never rebuilds or migrates indexes automatically.

The ingestion manifest includes the absolute processed-document path. Moving
Windows storage to Linux or changing mounted paths requires **an explicit migration
on a deployment copy** before ingestion; retain the original generation and hashes.
Never edit manifests/seals or rewrite the original pointer to make paths match.
Reader-only access to a restored snapshot and ingestion configuration compatibility
are separate checks. Validate migration and rollback on disposable copies first.

## Models and networking

Embedding and reranker adapters reuse the existing configured models. HTTP startup
loads them once; first startup may download weights from Hugging Face. Mount
`HF_HOME` persistently and provision sufficient memory/disk (the Phase 3 local CPU
process used roughly 750–815 MB, excluding container/package/cache overhead).
For offline deployment, prepopulate the cache with the exact configured models,
then set `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`. Missing weights fail
startup. Record model revisions and image digest for the release; existing model
names/lockfile alone do not pin downloaded weight revisions. Linux dependency
compatibility and platform-specific transitive packages still require validation.

Liveness: `/health/live`. Readiness: `/health/ready`, requiring prepared local
models and a readable active reader. Generation connectivity is not probed and
requires a separately authorized provider check. Metrics: `/api/v1/metrics`,
admin credential required. Container health uses readiness. Investigate 503/504,
fallbacks, cold-start time and queue pressure; no monitoring frontend is included.

Terminate HTTPS at a maintained reverse proxy. Keep the backend port private,
forward only trusted Host/Origin values, bound header/body read times and body
size, set upstream response deadlines above service deadlines, and apply your
certificate/rotation policy. The application does not trust forwarded IP headers.
Use exact CORS origins when cross-origin browser access is required. Do not expose
the standard-library transport directly to the public internet.

## Backup, recovery and rollback

Drain and stop the service/writers; archive the complete data volume, including
raw/processed/failed documents, `storage/versions`, manifests, ready seals,
`active-index.json`, and `storage/api-operations`. Back up credential configuration
separately in a secret store. Record hashes and verify restore on isolated storage.
Model caches may be rebuilt from recorded revisions; retain them for offline use.
Never copy a live database while a writer is publishing.

To roll back, stop the service, run `ingest.py --rollback` against the restored or
deployment storage, then restart so readers use the selected generation. Rollback
changes the pointer and retains generations; it does not delete document files.
Restore a consistent document backup before subsequent ingestion if necessary.
Use existing migration/rollback scripts; never edit the pointer manually.

An idempotency record left pending after failure/disconnect/startup crash requires
manual reconciliation of retained operation/candidate/generation records. Confirm
whether publication succeeded before archiving any reservation or retrying under
a new key. Archive journals deliberately to maintain the configured capacity;
retiring a replay record also retires the promise to suppress that key's replay.
Do not automatically expire records or restore indexes without their journals.
