# Public RAG API v1

JSON requests and responses use UTF-8. V1 lives under `/api/v1`; existing
`/api/ask`, `/api/upload`, `/api/chunks`, `/api/evaluate` and
`/api/evaluate/full` retain successful response shapes. Machine-readable contract:
`GET /api/v1/openapi.json`. V1 additive fields may be introduced; incompatible
changes require a new major path. Clients should ignore unknown response fields.

| Method | Path | Input | Output |
| --- | --- | --- | --- |
| POST | `/api/v1/retrieve` | Query | Evidence and retrieval metadata |
| POST | `/api/v1/ask` | Query | Answer, sources, evidence, retrieval metadata |
| POST | `/api/v1/ingest` | Document batch | Files, status, index version |
| GET | `/api/v1/documents` | None | Document metadata and totals |
| GET | `/health/live` | None | Process liveness |
| GET | `/health/ready` | None | Reader readiness |
| GET | `/api/v1/metrics` | None | Bounded operational counters, admin only |

Query: `{"question":"supplier return policy","top_k":5,"mode":"hybrid","source":"policy.md"}`.
Only `question` is required. `mode` is keyword, semantic or hybrid. `source` is a
single indexed relative document name, or null. Defaults: 4,000 query characters,
top_k 1–1,000, 25 MiB HTTP body. Limits are configurable. Wrong types, unknown
fields, blank questions, unknown modes and invalid source paths are rejected.
Source filtering never expands access beyond the caller's shared knowledge base.

Ingest: `{"documents":[{"filename":"policy.md","content_base64":"UG9saWN5"}]}`.
One to 20 nonempty UTF-8 TXT/MD or valid unencrypted PDF documents. No directory
names or replacement of existing documents. Base64 counts toward the HTTP limit.
Document staging, ingestion and reader refresh are application service workflows.
`Idempotency-Key` is required for v1 ingestion; see the integration guide for
durable replay and pending-operation reconciliation rules.

V1 success envelopes include `api_version:"1"` and a server-generated
`request_id`, also returned in `X-Request-ID`. Evidence includes original stable
chunk IDs and public relative source names, stable document ID (SHA-256 of that
name), text and available scores/position metadata. IDs survive unchanged-content
reindexing; changing chunk boundaries may change what a chunk ID refers to.
Retrieval metadata includes requested mode, top_k, source, returned count and
the actual reader's index version. No raw database objects or local absolute
paths are serialized. Answers retain citation tags and source references.

Errors: `{"api_version":"1","request_id":"...","error":{"code":"invalid_query","message":"..."}}`.
400 validation, 401 missing/invalid credentials, 403 permissions, 404 route,
405 method, 409 ingestion conflict, 413 body limit, 415 content type, 429 rate
limit, 503 dependency/capacity, 504 operation deadline. Internal exception text
is excluded from v1 responses. No query or document text belongs in operational
logs. Health checks do not make paid generation calls. Readiness requires a
readable snapshot and prepared local embedding/reranker dependencies. Generation
is reported as configured/unconfigured; provider connectivity is not probed.

Metrics include fixed endpoint/status counts, stage counts, first/total/maximum
nanosecond durations, cold/warm service retrieval/generation durations, latest
reader generation and dependency state. Counters reset on process restart. Logs
are JSON with generated request IDs propagated into bounded operation threads.
No high-cardinality query/client/key labels or raw duration samples are retained.

Authentication defaults to required: use `X-API-Key`. Retrieve/documents require
`retrieve`, ask requires `retrieve` and `generate`, ingest requires `ingest`.
Legacy evaluation is administrative. See [security model](security-model.md).
The workbench accepts a key in its password field without browser persistence.
Legacy errors and upload logs now contain safe public messages, preserving their
field shapes while intentionally removing raw exception/worker text.

408 indicates an incomplete/timed-out body. Operation deadlines return 504 while
underlying work may still finish; capacity remains reserved. A retry of ingestion
must retain its key. Fixed per-client minute limits default to 120 requests;
the limiter resets on restart and is not shared between instances. Excess load
returns 503 without starting more work. Cross-origin requests require an exact
configured origin and normal API authorization.
