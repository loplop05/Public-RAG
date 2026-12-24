# Public RAG

Public RAG exposes evidence retrieval and grounded answers through a versioned
HTTP API, alongside the existing CLI and workbench. It uses one shared knowledge
base and one service instance. Start with the [API reference](docs/api-reference.md),
[integration examples](docs/integration-guide.md), [security model](docs/security-model.md)
and [deployment guide](docs/deployment-guide.md). Actual acceptance results and
deployment limitations are in [Phase 4 verification](docs/phase4-final-verification.md).
Current recommendation: **NO-GO** pending the unresolved performance comparison
and clean Docker deployment. All 134 software tests pass and remain in the repository;
the requested conditional test cleanup has not been performed.

## Project layout

- `rag/core/` — loading, chunking, retrieval algorithms and prompt construction.
- `rag/services/` — RAG and ingestion application workflows.
- `rag/infrastructure/` — vector storage, local models, LLM clients and manifest persistence.
- `rag/models.py`, `rag/config.py` — typed contracts and centralized settings.
- `rag/evaluation_layer/` — dataset, metrics, retrieval/answer checks, history and cache.
- `rag/evaluation.py` — compatible evaluation imports and module entry point.
- `api/` — HTTP handling and request conversion.
- `clients/python/` — standalone standard-library API client.
- `examples/` — Invoice-to-Inventory Python and .NET integrations.
- `ingest.py` — command-line entry point for indexing documents.
- `web_server.py` — compatibility entry point for the existing local web application.
- `evaluation.py` — compatibility entry point for the retrieval quality report.
- `web/` — browser interface.
- `data/raw/` — temporary upload queue.
- `data/processed/` — indexed source documents.
- `storage/` — local Chroma database and manifest; generated locally and ignored by Git.
- `tests/unit/`, `tests/integration/`, `tests/regression/` — organized test suite.

Legacy `rag.loader`, `rag.chunker`, `rag.retriever`, `rag.prompt_builder`,
`rag.generator`, `rag.contracts`, `rag.indexing`, and `rag.index_store` imports
remain supported. See [architecture and actual layout](docs/architecture.md).

## Run the project

Supported baseline: **64-bit CPython 3.11 on Windows** (verified with 3.11.8).
Other Python versions and operating systems have not been verified. The local
embedding and reranking models download on first use, so initial setup needs
internet access and enough disk space for PyTorch and the model cache.

From the project root in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -m pip check
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit `.env` locally and replace `OPENAI_API_KEY` to enable generated answers.
Configure `RAG_API_KEYS` with scoped random credentials before starting HTTP;
authentication defaults to required. For explicit loopback-only development,
set `RAG_ENV=development` and `RAG_API_AUTH=false`. The workbench's API key field
keeps its value only in page memory. `RAG_API_HOST`/`RAG_API_PORT` configure binding.
Ingestion, retrieval evaluation, and tests do not require an OpenAI key.
The commands use the virtual environment's interpreter explicitly; activation is
optional. `requirements-lock.txt` pins the verified Windows dependency set;
`requirements.txt` retains the supported dependency ranges for deliberate upgrades.
After upgrading dependencies, rerun tests and retrieval evaluation before updating
the lockfile.

Index the included documents, then start the existing local server:

```powershell
.\.venv\Scripts\python.exe ingest.py
.\.venv\Scripts\python.exe web_server.py
```

Existing indexes created before chunker versioning require an explicit migration:

```powershell
.\.venv\Scripts\python.exe ingest.py --migrate
# Return to the preceding version if necessary:
.\.venv\Scripts\python.exe ingest.py --rollback
```

Index builds use new `storage/versions/<generation>/` directories. Only a validated
build is selected by an atomic `storage/active-index.json` pointer. Outdated
manifests are refused rather than silently reused or rebuilt in place. Migration
retains the original database and documents; rollback changes only the pointer.
Readers use disposable snapshots because opening Chroma can write database bytes.
Retained versions and incomplete builds are not automatically deleted.

Open `http://localhost:8000`. Stop the server with Ctrl+C. Ingestion must run before
startup on a fresh checkout because retrieval opens an existing Chroma collection.
Additional `.txt`, `.md`, and `.pdf` files can be placed in `data/raw/`; ingestion
moves them to `data/processed/`. Unchanged files are skipped on subsequent runs.
Changing index configuration requires an explicit migration to a new version.

## Tests and retrieval evaluation

Run all tests without using or modifying your local index or `.env`:

```powershell
.\.venv\Scripts\python.exe scripts/run_tests.py
```

The runner uses default settings and temporary storage, then runs
`python -m unittest discover -s tests -t . -v`. A prebuilt index is no longer required:
imports and service construction do not open databases. No API calls or model
downloads are needed for this suite. The GitHub Actions workflow runs the same
command on Windows with Python 3.11. Direct discovery uses your current settings.

After indexing, run the complete retrieval metrics report:

```powershell
.\.venv\Scripts\python.exe evaluation.py
```

The report uses local embedding/reranking models and appends local evaluation
history. `--full` is a separate, opt-in answer evaluation that can make paid API
calls. The Phase 1 baseline passed 20/20 existing tests; the final suite passed
26/26. Retrieval remained at 74/74 checks, Precision@5 24.12%, recall 97.89%, and
context precision 66.64% on the preserved index. A fresh index has 97 chunks
instead of the older index's 94 and currently passes 73/74 checks; the report
documents this existing baseline difference. See [Phase 1 verification](docs/foundation-baseline.md)
for the comparison method, full metrics, file evidence, and remaining limitations.
The [index reproducibility investigation](docs/index-reproducibility-investigation.md)
traces the 94-versus-97 difference to unversioned historical chunking and explains
why 97 chunks with the existing 73/74 result is the current canonical baseline.
Phase 1.5 and Phase 2 verification are recorded in
[refactor progress](docs/refactor-progress.md) and the
[service-layer verification summary](docs/phase2-verification.md).
Architecture restructuring retains all 47 prior tests and adds eight checks:
55/55 pass; the 97-chunk/73-of-74 baseline and retrieval outputs remain unchanged.

## Service API

HTTP routes and JSON response shapes are unchanged. The CLI and HTTP entry points
initialize services explicitly; importing them no longer opens Chroma or loads
embedding/reranking models. For Python callers:

```python
from rag.models import AskRequest
from rag.services import RAGService, IngestionService

# Indexing is explicit. Use migrate=True only to create a replacement version.
indexing = IngestionService()
indexing.ingest()

with RAGService() as rag:
    response = rag.ask(AskRequest("What does pandas read_csv return?"))
    print(response["answer"])
```

`RAGService` supports `ask`, `export_chunks`, `evaluate`, `refresh`, and `close`.
`IngestionService` supports `ingest(migrate=...)` and `rollback`. Storage and
document paths can be supplied to constructors for isolated use. Services accept
injected retrieval/generation backends through typed protocols for testing.
Restart the server or call `refresh()` after CLI ingestion or rollback to select
the new active version. The compatibility `rag.retriever.retrieve` function now
requires an explicit `rag.retriever.initialize()` call first.

`scripts/migrate_index.py` delegates to the same migration CLI: running it without
arguments selects explicit migration; `--rollback` selects rollback. No index is
modified merely by importing an entry point or service package.

## Environment variables

For normal OpenAI answer generation, `OPENAI_API_KEY` is required. HTTP access also requires scoped `RAG_API_KEYS` unless explicitly using local development. Keep keys in `.env` or the process environment, outside source control. `OPENAI_MODEL` defaults to `gpt-4o-mini` if omitted.

The complete supported configuration, including defaults for the local embedding model, paths, retrieval, reranking, chunking, and evaluation, is in `.env.example`. `OPENAI_BASE_URL` is optional and should only be set when using an OpenAI-compatible proxy; it is not needed for the official OpenAI API.

The project uses a local Sentence Transformers model for document embeddings and reranking, so those models are downloaded locally on first use and do not require an OpenAI embedding key.

Settings are loaded once by `rag/config.py` from the repository-root `.env`;
existing process environment variables take precedence. Restart processes after
changing settings. Relative document and database paths resolve from the repository
root. Service/CLI evaluation history and answer caches follow `RAG_STORAGE_DIR`,
so isolated services keep their output with their own indexes. Use
`evaluation.py --history-path <path>` to override CLI history output. Low-level
evaluation functions retain their legacy repository-storage defaults.

Keep `.env`, `storage/chroma/`, `storage/manifest.json`,
`storage/evaluation_history.jsonl`, and `storage/answer_evaluation_cache.json`
local. They are ignored by Git; existing local data is retained. `.env.example`
contains placeholders and is safe to commit.
