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

From the project root:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }

py ingest.py
py web_server.py
```

Then open `http://localhost:8000`.

Run the retrieval metrics report with:

```powershell
py evaluation.py
```

## Environment variables

For the normal OpenAI setup, `OPENAI_API_KEY` is the only required value. Set it in `.env`; never put it in frontend code or commit it. `OPENAI_MODEL` defaults to `gpt-4o-mini` if omitted.

The complete supported configuration, including defaults for the local embedding model, paths, retrieval, reranking, chunking, and evaluation, is in `.env.example`. `OPENAI_BASE_URL` is optional and should only be set when using an OpenAI-compatible proxy; it is not needed for the official OpenAI API.

The project uses a local Sentence Transformers model for document embeddings and reranking, so those models are downloaded locally on first use and do not require an OpenAI embedding key.

Keep the local `.env` file out of Git. If an API key was ever exposed, revoke it and create a new one before running the app.
