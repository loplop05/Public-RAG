# Public RAG

## Project layout

- `rag/` — reusable RAG code: loading, chunking, retrieval, prompting, generation, and evaluation.
- `ingest.py` — command-line entry point for indexing documents.
- `web_server.py` — local web application entry point.
- `evaluation.py` — compatibility entry point for the retrieval quality report.
- `web/` — browser interface.
- `data/raw/` — temporary upload queue.
- `data/processed/` — indexed source documents.
- `storage/` — local Chroma database and manifest; generated locally and ignored by Git.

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

The runner uses default settings and a temporary empty collection, then runs
`python -m unittest discover -s tests -v`. No API calls or model downloads are
needed for this suite. The GitHub Actions workflow runs the same command on
Windows with Python 3.11. Direct unittest discovery requires an existing collection
and uses your current runtime settings.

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

## Environment variables

For the normal OpenAI setup, `OPENAI_API_KEY` is the only required value. Set it in `.env`; never put it in frontend code or commit it. `OPENAI_MODEL` defaults to `gpt-4o-mini` if omitted.

The complete supported configuration, including defaults for the local embedding model, paths, retrieval, reranking, chunking, and evaluation, is in `.env.example`. `OPENAI_BASE_URL` is optional and should only be set when using an OpenAI-compatible proxy; it is not needed for the official OpenAI API.

The project uses a local Sentence Transformers model for document embeddings and reranking, so those models are downloaded locally on first use and do not require an OpenAI embedding key.

Settings are loaded once by `rag/config.py` from the repository-root `.env`;
existing process environment variables take precedence. Restart processes after
changing settings. Relative document and database paths resolve from the repository
root. To preserve existing behavior, evaluation history and answer cache defaults
remain under the repository's `storage/` even when `RAG_STORAGE_DIR` is customized;
use `evaluation.py --history-path <path>` to override CLI history output.

Keep `.env`, `storage/chroma/`, `storage/manifest.json`,
`storage/evaluation_history.jsonl`, and `storage/answer_evaluation_cache.json`
local. They are ignored by Git; existing local data is retained. `.env.example`
contains placeholders and is safe to commit.
