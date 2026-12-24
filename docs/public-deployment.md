# Restricted public deployment

Prepared configuration only. Obtain owner approval before creating a public service.
The cloud process runs independently of the developer PC; it never needs its files.

## Recommended platform and cost

Use a native Python Render Web Service with one instance and a persistent disk.
`render.yaml` selects Standard (1 CPU / 2 GB RAM), a 5 GB disk, manual deployments,
and a readiness check. This is a capacity starting point, not a measured cloud sizing.
The 512 MB Free/Starter plans are below the previously observed local model footprint.
Free services cannot attach a persistent disk and lose local state on restart;
they do not meet this deployment's persistence requirement. Review current
[pricing](https://render.com/pricing), [compute sizes](https://render.com/docs/compute-plans),
[free restrictions](https://render.com/docs/free), and [disk behavior](https://render.com/docs/disks)
before approval. A small Linux VPS with at least 2 GB RAM and persistent local disk
may cost less, but requires OS, firewall, proxy and backup maintenance.

## Deployment steps (after approval)

1. Push the reviewed code to a repository accessible to the host. Do not upload
   `.env`, original `data/`, `storage/`, or a local virtual environment. The service
   reads only the bundled synthetic `deploy/sample/public-demo.md`; if the repository
   contains private tracked documents, use a private repository or a sanitized release.
2. In Render, create a Blueprint from `render.yaml`. Review the paid compute and disk
   selection before creating it. Keep one instance. Do not add provider credentials.
3. Set secret `RAG_API_KEYS` to the JSON shape below. Generate each key locally with
   `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Share distinct keys
   privately with invited users; never embed one in the site or commit one.
4. Deploy. Build: `bash deploy/build.sh`. Start: `python -m deploy.start`.
   The entry point builds a new sample-only index on an empty deployment directory,
   then reuses it on restarts. The disk is available at runtime, not build time.
   First startup downloads embedding/reranker weights and may take several minutes.
5. Confirm `/health/ready` returns ready and open the HTTPS demo page. Enter an invited
   user's retrieve-only key and ask “When does Cedar Library open?”. Expect sample
   passages. No provider connectivity check or paid generation is needed.

Linux install uses the existing application dependency ranges and CPU-only PyTorch,
without a Windows virtualenv, activation script, GPU stack, new web framework or
Windows verification lock. `pip check` runs during build. Dependencies resolve within
ranges; capture the successful Linux `pip freeze` and model revisions for a reproducible
release. Linux installation has not been executed from this Windows workspace.

## Environment

| Variable | Value / purpose |
| --- | --- |
| `RAG_API_KEYS` | Required secret: `{"visitor":{"key":"REPLACE_WITH_RANDOM_32_PLUS_CHARACTER_KEY","permissions":["retrieve"]}}` |
| `RAG_DEPLOY_DATA_DIR` | Required absolute persistent path outside checkout; Blueprint uses `/var/data/public-rag-demo` |
| `PYTHON_VERSION` | Blueprint uses Python `3.11.11` (64-bit Linux) |
| `RAG_API_HOST` | Defaults to `0.0.0.0` in cloud entry point |
| `PORT` | Host-supplied port; fallback `8000`; explicit `RAG_API_PORT` takes precedence |
| `RAG_API_CORS_ORIGINS` | Optional exact HTTPS origins, comma separated; same-origin demo needs none |
| `HF_HOME` | Defaults to `<data-dir>/models`; any override must also be persistent |
| `HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE` | Optional `1` only after both models are cached |

The cloud entry point forces production authentication and `RAG_PUBLIC_DEMO=true`,
ignores repository `.env`, clears OpenAI key/base URL, and rejects non-retrieve credentials.
It owns `RAG_DOCS_DIR=<data-dir>/raw`, `RAG_PROCESSED_DIR=<data-dir>/processed`,
`RAG_STORAGE_DIR=<data-dir>/storage` and the operation journal beneath storage.
It defaults to 1,000 question characters, top-k 5, 8 KB bodies, 20 requests/minute/key,
8 connections and 1 concurrent operation. Existing `RAG_API_*` limit variables can
override those defaults. Existing model/retrieval settings remain supported.

Generation, ingestion, metrics, evaluation and all legacy API endpoints return 403
in demo mode regardless of credential scopes. Only versioned retrieval, document
listing and OpenAPI are available with authentication. Health and the restricted
demo assets are public. API shapes and retrieval algorithms are unchanged.
Setting `RAG_PUBLIC_DEMO=true` on the general server only restricts routes; use
`deploy.start` to enforce sample data isolation and the rest of the cloud policy.

## HTTPS and storage operations

Render provides [managed HTTPS and HTTP redirects](https://render.com/docs/tls).
Keep `Host` as the public hostname and forward `X-API-Key` and `Content-Type`.
On a VPS, terminate TLS at Caddy/nginx and bind the backend to loopback, or firewall
it to the proxy. Apply body, connection and IP request limits at the edge; proxy
timeouts should exceed the 30-second application deadline. Forwarded headers are
deliberately ignored for authentication and rate limiting, so clients cannot spoof
identities; failed requests behind a proxy share its transport-peer quota.
No public backend port should bypass the HTTPS edge. Do not log API key headers.

Back up the complete data directory while the process is stopped. Persist storage
(including versions/pointer/journal) and model caches; temporary reader snapshots
use OS temporary storage and require additional disk space. Startup validates the
existing index seal and sample/configuration hashes; it never auto-migrates an
existing index. A changed sample/model/chunk configuration requires a fresh deployment
directory and an explicit controlled rebuild. A failed first build is retained and
requires operator review or a new empty directory. Preserve old directories for rollback.

## Verification and limitations

Local Windows smoke passed with the existing virtual environment: readiness and
demo page returned 200, one hybrid query returned a sample passage, and generation,
ingestion and admin endpoints returned 403. Python syntax, Blueprint YAML and diff
whitespace checks passed. No automated suite, benchmark or paid LLM call was run;
original documents/indexes were not used or changed.

Minimal local smoke command: `python -m deploy.smoke`. It uses a temporary external
data directory and random temporary key, starts the real server on loopback, checks
readiness/demo page, retrieves one query and checks restricted endpoints, then closes
resources. It never opens original indexes or makes LLM calls. To reuse locally cached
weights, set `HF_HOME` to the existing cache; offline flags prevent downloads.

Only one process/replica is supported. Rate limits are in memory and reset on restart;
there is no distributed quota, edge WAF, uptime guarantee or automatic backup system.
Invited users can read all synthetic sample content. Keys must be rotated via secret
configuration and restart. This remains a bounded demo using the existing standard-library
HTTP server behind a managed edge, not a high-volume production service.
Cold-start duration, Linux dependency installation and real HTTPS ingress must be
verified on the selected host after approval. Existing retrieval quality/performance
limitations remain unchanged. No automated suite or benchmark is required here.
