# Shared knowledge-base security

This is a single-instance, shared knowledge base. Every credential with retrieval
permission can read all indexed evidence and document metadata. There is no
tenant isolation, per-document ACL, user identity federation or row-level access
control. Use separate deployments and storage for unrelated trust domains.

Production startup requires `RAG_API_KEYS`, a JSON map of stable client IDs to
unique random URL-safe keys (32–256 characters) and explicit permissions. Supply
it through the deployment environment or an untracked environment file. Generate
keys using `python -c "import secrets; print(secrets.token_urlsafe(32))"` and rotate
by updating the environment and restarting gracefully. Do not put keys in URLs.

| Permission | Allows |
| --- | --- |
| retrieve | Retrieve, list documents, legacy chunk export |
| generate + retrieve | Ask and generate grounded answers |
| ingest | Upload new knowledge-base documents |
| admin + retrieve | Legacy retrieval evaluation |
| admin + generate + retrieve | Legacy full answer evaluation, which may incur provider charges |
| admin | Operational metrics |

Permissions do not imply one another. `X-API-Key` is checked using constant-time
comparison of fixed-length SHA-256 digests across configured credentials. All
legacy API routes use the same authentication and authorization. Liveness and
readiness expose minimal status without authentication. Static workbench assets
are public; the API key input stays in page memory and is sent in request headers,
never localStorage/cookies or rendered into HTML. Deploy the workbench only to
trusted operators. Production should be behind an HTTPS reverse proxy.

The only authentication bypass is explicit `RAG_ENV=development` together with
`RAG_API_AUTH=false`, bound to loopback with a loopback Host. This is for local
development, never deployment. Normal startup fails closed without credentials.
CORS defaults to no cross-origin access; configure exact origins, never `*`.
Same-origin workbench requests remain supported. CORS is not an authorization
boundary; keys and permissions remain required for API operations.

Request bodies, query lengths, top_k, document counts and upload bytes are bounded.
Rate state is bounded and keyed by configured identity, or peer for rejected
authentication; forwarded headers are not trusted. HTTP connections and running
operations have separate limits. Socket reads time out. Operations receive a
response deadline, and provider transports/ingestion subprocesses have their own
timeouts. Python model calls cannot be forcibly cancelled: after a 504 they may
finish, retaining their concurrency slot and resource ownership. Shutdown waits
for owned work. A hung native model can require operator termination; use process
supervision and a reverse-proxy header/body deadline. Never blindly retry ask.

Uploads accept only basename TXT/MD/PDF documents, reject traversal, reserved names,
symlinks at targets, empty/binary text and malformed/encrypted PDFs, and refuse
overwriting existing raw or processed files. Text must be UTF-8. All files are
validated before staging. Failed files are quarantined. The existing ingestion
service still validates, seals and atomically publishes complete generations;
failed candidates remain unpublished. Durable idempotency prevents automatic
re-execution after uncertain publication. Legacy uploads do not automatically
retry; v1 clients must use a persistent Idempotency-Key.

Host storage is trusted administrator-controlled state. This is not a document
malware scanner or a PDF parser sandbox; ingest only from authorized publishers,
keep dependencies current, and apply reverse-proxy upload limits. Uploaded and
retrieved content remains untrusted reference data. Existing prompts explicitly
say to ignore document instructions; they were not changed in Phase 4. Do not
grant ingestion credentials to an agent merely because it can retrieve evidence.

Errors expose selected public messages, never internal exceptions or worker logs.
Legacy error text and upload log contents intentionally changed for this security
requirement; their successful response field shapes remain compatible. Operational
logs exclude queries, documents, keys, request URLs and exception strings.
