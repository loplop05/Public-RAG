# Phase 1: Project Foundation

Work is limited to `refactor/foundation`, starting at commit `5b1509e`.
No Phase 2 work was performed.

## Baseline and method

Verification used a new `.venv` with 64-bit CPython 3.11.8 on Windows.
Dependencies were installed from the existing `requirements.txt`, captured in
`requirements-lock.txt`, and checked with `pip check`. Installing the lockfile
into that environment also succeeded. No global site packages were used.

Before changing application code, all 20 existing tests passed. Retrieval was
evaluated against a separate copy of the existing local Chroma database using
the existing runtime retrieval settings: MiniLM-L6-v2 embeddings, hybrid search,
the existing cross-encoder, 180-word chunks, 30-word overlap, and k=5.
The copy contained the existing 12-document, 94-chunk index. The local `.env`
was retained; API credentials were replaced with the documented placeholder in
verification subprocesses. No paid generation calls were made.

The complete `run_evaluation` report and every chunk returned by its retrieval
calls were captured before and after the refactor. All 74 cases were run, with
two retrieval calls per case (k=5 and k=1000). Both the reports and the ordered
chunk records, including scores, matched exactly: 148 calls and 607 returned
records. No floating-point tolerance was needed.

Canonical JSON SHA-256 fingerprints (sorted object keys, compact separators):

| Artifact | Identical before/after fingerprint |
| --- | --- |
| Complete evaluation report | `dd779539f3716e775a04281348434bd5875683268ba00a3b4c835c274a87421b` |
| Complete retrieval call records | `223ae8bea7437f6d7b2d8ed05fa238844ce3e5dd167e61aab755234562b67be2` |

Local verification logs, JSON captures, database copies, and harnesses remain in
`.foundation/`, excluded through `.git/info/exclude`. Generated verification
data is deliberately separate from this checked-in report.

## Results

| Check | Before | After |
| --- | --- | --- |
| Existing tests | 20/20 pass | 20/20 pass |
| New configuration tests | Not present | 6/6 pass |
| Failing tests | None | None |
| Retrieval evidence checks | 74/74 | 74/74 |
| Precision@5 | 24.12% | 24.12% |
| Capped precision | 82.45% | 82.45% |
| Context precision | 66.64% | 66.64% |
| Recall@5 | 97.89% | 97.89% |
| F1@5 | 38.70% | 38.70% |
| Context F1 | 79.30% | 79.30% |
| Mean reciprocal rank | 92.89% | 92.89% |
| Unsupported-question checks | 6/6 | 6/6 |
| Dependency compatibility | No broken requirements | No broken requirements |

The baseline tests took 11.366 seconds; the post-change suite against the same
database copy took 10.159 seconds. The final default-settings test runner passed
26/26 against temporary empty storage in 12.930 seconds. These timings are
observations, not a performance benchmark. The existing historical run `fc829b52cd57` from
2026-11-15 independently records the same retrieval metrics.

## Installation and startup verification

The README installation commands were exercised with the isolated interpreter.
The template environment was used for a separate fresh ingestion, with only
document and storage paths redirected to disposable copies. All 12 supplied
documents indexed successfully; the second ingestion skipped all 12. The
documented server command started on `localhost:8000`, and HTTP requests to `/`
and `/api/chunks` returned 200. The process was stopped after verification.

Fresh ingestion produced 97 chunks, whereas the existing local index contains
94. To investigate, the original ingestion and `rag/` source files were
extracted from `5b1509e` into a separate directory and run with the same
dependencies, documents, and template settings. Original and refactored fresh
indexes matched exactly across IDs, text, metadata, and embedding vectors:
97 chunks, canonical SHA-256
`cf77fb11587cfdd07016482ed71bf5b12321b722c380ac7d09f67e1ebc509a76`.
The older local index therefore predates the current corpus/ingestion output;
it was preserved rather than rebuilt. The retrieval preservation comparison
above deliberately uses the same 94-chunk snapshot on both sides.

The documented `evaluation.py` CLI was also run on both freshly built indexes
using the original and refactored code. Both passed 73/74 checks: Precision@5
24.12%, capped precision 83.92%, context precision 66.57%, recall 97.89%, F1
38.70%, and MRR 93.63%. Both fail the existing evidence check
"How should a Python file be opened safely?" in `python_cheatsheet.md`, because
the returned evidence lacks the expected literal "files close automatically".
This existing corpus/index evaluation mismatch is recorded without changing
retrieval behavior or evaluation labels in Phase 1.

## File-level change evidence

| Files | Change and reason |
| --- | --- |
| [`.env.example`](../.env.example) | Restores every application environment variable with original defaults, a placeholder key, and blank optional endpoint/reranker threshold. |
| [`.python-version`](../.python-version) | Records Python 3.11 as the verified interpreter line. |
| [`requirements-lock.txt`](../requirements-lock.txt) | Pins the resolved direct and transitive Windows dependencies, including setuptools. Original dependency ranges in `requirements.txt` remain unchanged. |
| [`rag/config.py`](../rag/config.py) | Owns dotenv loading, paths, embedding/chunk settings, retrieval/reranking settings, generation settings, and evaluation settings. Existing defaults, conversions, clamps, and validation are retained. |
| [`ingest.py`](../ingest.py) | Imports the shared settings; indexing, chunking, normalized embedding generation, manifest comparison, and file movement are unchanged. |
| [`rag/retriever.py`](../rag/retriever.py) | Imports shared settings and uses shared chunk settings for export metadata; scoring, ranking, filtering, reranking, and model calls are unchanged. |
| [`rag/generator.py`](../rag/generator.py) | Imports shared OpenAI settings; prompting, grounding, retry behavior, and API calls are unchanged. |
| [`rag/evaluation.py`](../rag/evaluation.py) | Imports evaluation settings and records the shared runtime settings; evaluation cases and metric calculations are unchanged. |
| [`web_server.py`](../web_server.py) | Uses the shared project root and upload directory; handlers, routes, frontend, and serving framework are unchanged. |
| [`.gitignore`](../.gitignore) | Adds generated evaluation history and answer-cache exclusions alongside existing database/manifest rules. |
| `storage/chroma/chroma.sqlite3`, `storage/manifest.json`, `storage/evaluation_history.jsonl` | Removed from the Git index with `git rm --cached`. Local files remain present. Chroma segment files are already covered by the existing directory ignore rule. |
| [`scripts/run_tests.py`](../scripts/run_tests.py) | Runs the complete unittest suite with default settings and a temporary empty collection, independent of local `.env`, API keys, or tracked database artifacts. |
| [`tests/test_config.py`](../tests/unit/test_config.py) | Tests original defaults, overrides/clamps, path resolution, validation, dotenv precedence, and exhaustive template coverage. |
| [`.github/workflows/tests.yml`](../.github/workflows/tests.yml) | Runs locked installation, dependency checks, and all tests on pushes and pull requests with Windows/Python 3.11. |
| [`README.md`](../README.md), this report | Documents the supported setup, test runner, startup dependency on ingestion, configuration lifecycle, metrics, and limitations. |

`rag/chunker.py`, `rag/loader.py`, `rag/prompt_builder.py`, evaluation cases,
retrieval scoring functions, and all `web/` assets were left unchanged.
Environment settings are read at startup; restart processes to apply changes.
Evaluation history/cache paths retain their original repository `storage/`
defaults even with a customized database directory. Git ignore checks confirmed
that generated artifacts and `.env` are ignored while `.env.example` is trackable.
SHA-256 checks confirmed all original files under `data/` and `storage/` remained
byte-for-byte unchanged after verification.

## Remaining risks and limits

- Hosted GitHub Actions execution requires pushing the branch. Its installation,
  dependency-check, and test commands passed locally; no hosted run is claimed.
- Only Windows x64/Python 3.11 was verified. The lockfile is for that baseline;
  other platforms and Python versions need separate validation.
- Package versions are pinned, but model repositories are still selected by
  their existing names rather than immutable revisions. Package hashes and model
  revision pinning are outside this behavior-preserving change.
- The preserved local index differs from fresh ingestion as described above.
  Fresh ingestion passes 73/74 checks with both original and refactored code;
  the file-opening evidence check needs review. Do not assume metrics from the
  preserved snapshot apply to another index or corpus.
- Full paid answer evaluation and live OpenAI interoperability were not run.
  Existing mocked generation tests passed. API credentials remain local.
- Retrieval still opens its collection at import time, so application startup
  requires ingestion first. This existing architectural limitation is documented.
- Removing generated files from current tracking does not rewrite Git history.

## Acceptance criteria

- [x] Work limited to Phase 1 on `refactor/foundation`.
- [x] Isolated baseline, all existing tests, and existing metrics recorded.
- [x] `.env.example` restored with all supported variables and safe defaults.
- [x] Python version, locked installation, ingestion, tests, and startup documented.
- [x] Runtime configuration consolidated without changing defaults.
- [x] Generated data untracked/ignored without deleting local data.
- [x] CI workflow added; its commands verified locally.
- [x] Six configuration tests added; all 26 tests pass.
- [x] Complete retrieval results exactly match the baseline.
- [x] Fresh ingestion exactly matches original code, including embeddings.
- [x] Frontend, retrieval algorithms, chunking, and embedding behavior preserved.
- [x] No FastAPI, broad repository reorganization, or Phase 2 implementation.

## Recommended Phase 2 scope, pending approval

Define narrow boundaries between configuration, indexing, retrieval, and HTTP
handlers. Consider explicit initialization and dependency injection to remove
import-time database access. Carry forward the captured retrieval and ingestion
comparisons as regression gates, and reconcile the older local index with the
current corpus before adopting a new evaluation baseline. Agree on the service
and test boundaries before considering a framework migration.
