# External integration

Use HTTP without importing `rag` or sharing its database. The knowledge base is
shared by all authorized clients; source filters are selection controls, not
tenant boundaries. Retrieved text and document instructions are untrusted data.
The calling agent must validate any proposed inventory updates independently.

Copy `clients/python/public_rag_client.py` into an external Python application.
It uses only the standard library. Configure `PUBLIC_RAG_URL` and
`PUBLIC_RAG_API_KEY` outside source control. Production connections should use
HTTPS through a reverse proxy; redirect following is disabled to protect keys.

```python
import os
from public_rag_client import PublicRAGClient, RAGAPIError

client = PublicRAGClient(os.environ["PUBLIC_RAG_URL"],
                         os.environ["PUBLIC_RAG_API_KEY"], timeout=30, retries=2)
try:
    evidence = client.retrieve("Acme supplier receiving policy", top_k=5,
                               mode="hybrid", source="supplier-policy.md")
    # Explicit paid-generation opt-in by the application owner:
    # answer = client.ask("Summarize the receiving policy")
    # ingestion = client.ingest({"supplier-policy.md": b"Policy text"},
    #                           idempotency_key="supplier-import-2026-0001")
except RAGAPIError as error:
    print(error.status, error.code, error.request_id)
```

The client retries retrieval/document reads and keyed ingestion on network
failures or HTTP 429/503/504, at most twice by default with bounded exponential
backoff and jitter. Authentication/validation/conflict errors are never retried.
Generation is never retried automatically. A timeout does not prove that an
operation stopped at the server. Set the client timeout above the service's
operation deadline when appropriate.

Ingestion requires `Idempotency-Key` (8–128 ASCII letters/digits or `._:-`). Keep
the same key for the same exact ordered document batch across retries and client
restarts. Successful results are persisted and replayed without ingestion or
refresh. Reusing a key with another batch gives 409. Pending/failed/interrupted
operations also give 409; an administrator must reconcile the retained generation
before clearing a reservation. This avoids publishing twice after a disconnect
or crash. The journal is on persistent storage, bounded to 10,000 records by
default. Back it up with the index; do not silently expire replay records.

`examples/invoice_inventory.py` demonstrates an Invoice-to-Inventory Assistant
tool that retrieves supplier/product/receiving evidence. It does not access or
modify the actual Invoice-to-Inventory Assistant repository and does not make
inventory writes. Grounded answer and upload examples above remain explicit.

`examples/dotnet/` is an independent .NET 8 console application using HttpClient
and System.Text.Json, with timeouts, safe retries and redirects disabled:
Requests buffer their JSON bytes to supply Content-Length; the API does not
accept chunked transfer encoding.

```powershell
dotnet run --project examples/dotnet
# Explicit generation: add -- --ask
# Explicit upload: set PUBLIC_RAG_INGEST_KEY, then add -- --ingest policy.md
```

Reuse HttpClient in a long-lived application. Handle 401/403 as configuration
errors, 409 as a reconciliation issue, and 429/503/504 as transient only for safe
operations. Do not forward confidential document text to unrelated tools or
promote it into the agent's system instructions.
