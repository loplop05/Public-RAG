# Index reproducibility investigation

## Finding and canonical baseline

The 94-versus-97 discrepancy is a stale derived index, caused by a chunker change
that was not represented in the manifest's cache key. It is not caused by changed
document bytes or the Phase 1 configuration refactor. The **97-chunk fresh index
is the canonical expected output for the current source and corpus**. Its current
quality baseline is **73/74**, including one reproducible missing-literal
evidence-completeness failure.
Preserve the historical 94-chunk index as a legacy reference; its higher score
does not make it the correct output of today's chunker.

No application correction, database migration, document edit, expectation edit,
or Phase 2 work was performed. Investigation changes consist of this report,
[exact chunk evidence](index-chunk-differences.md), a snapshot-only
[comparison tool](../scripts/compare_indexes.py), and four
[comparison regression tests](../tests/unit/test_index_comparison.py).

## Root cause and provenance

Commit `5b1509e` changed `rag/chunker.py` from:

```python
if lines and lines[0].startswith("#") and index + 1 < len(raw_sections):
```

to the current rule:

```python
if len(lines) == 1 and lines[0].startswith("#") and index + 1 < len(raw_sections):
```

The old rule combined any Markdown section starting with a heading with the
following blank-line-delimited section, even when the first section already
contained body text. The current rule only combines a standalone heading with
the following section. The current behavior already has a regression test:
`test_markdown_heading_with_body_does_not_absorb_next_section`.

Executing the chunker from `5b1509e^` on today's loaded documents reproduces
**all 94 historical chunk texts, section titles, and word ranges exactly**.
Today's chunker reproduces all 97 fresh chunk records. The only text/metadata
differences occur in `python_cheatsheet.md`, which contains heading/body sections
followed by code blocks and other sections separated by blank lines.

In `ingest.py`, the manifest configuration records embedding model name,
chunk size, overlap, collection, processed path, and `PDF_CLEANUP_VERSION`.
It records **no chunker version**. The per-document skip test compares only
the file's byte hash with the previous manifest entry after the configuration
comparison. The source document hash remained unchanged, so current ingestion
continued to skip outdated chunks. The `pdf-cleanup-v1` value does not describe
the Markdown chunker change. The same commit also changed text decoding, but
the exact old-chunker reconstruction using today's loader rules that out as
the cause of this corpus's chunk-count difference.

## Exact documents, IDs, text, metadata, and embeddings

All 12 source byte hashes equal both manifest hashes and today's files. The
complete hashes and texts are in [the evidence appendix](index-chunk-differences.md).
The Python document's SHA-256 is:
`fe88242b2dc3266e63729841c14a9d18ee5c84587959e953cd41207a1b76f940`.

| Source | Historical | Fresh |
| --- | ---: | ---: |
| coffee-03-roasting.pdf | 7 | 7 |
| coffee-08-drinks.pdf | 6 | 6 |
| coffee_from_farm_to_cup.pdf | 6 | 6 |
| course.txt | 18 | 18 |
| healthy.txt | 7 | 7 |
| mechanical_clock_history.pdf | 8 | 8 |
| octopus_biology_and_intelligence.pdf | 8 | 8 |
| photovoltaic_solar_energy.pdf | 6 | 6 |
| **python_cheatsheet.md** | **6** | **9** |
| silk_road_history.pdf | 7 | 7 |
| solar_energy_basics.pdf | 6 | 6 |
| university_policy.txt | 9 | 9 |
| **Total** | **94** | **97** |

IDs are `sha256(f"{source}:{chunk_index}")`. All 94 historical IDs remain in
the fresh index; three IDs are added and none removed. Five reused IDs now
refer to different text. Four reused IDs also have changed metadata. In
particular, Python chunk 2 changes from CSV/JSON prose to the file-opening code
while retaining exactly the same metadata, including its 11-word range. Comparing
counts, IDs, or metadata alone would miss this content replacement.

| Python chunk index | Historical content | Fresh content | Word end, historical → fresh |
| --- | --- | --- | --- |
| 0 | Title and Overview | Identical | 30 → 30 |
| 1 | Reading Files explanation **and code** | Explanation only | 22 → 11 |
| 2 | CSV/JSON prose | File-opening code | 11 → 11 |
| 3 | Lists/Dictionaries **and Pandas table** | CSV/JSON prose | 85 → 11 |
| 4 | Error Handling **and Virtual Environments** | Lists/Dictionaries | 43 → 42 |
| 5 | Best Practices | Pandas table | 38 → 43 |
| 6 | Absent | Error Handling | absent → 15 |
| 7 | Absent | Virtual Environments | absent → 28 |
| 8 | Absent | Best Practices | absent → 38 |

The old explanations and code remain in the fresh index, but in different
retrieval units. The old combined list/table and error/virtual-environment units
are also separated. The full IDs and exact texts, including all changed titles,
are recorded in the appendix.

All 94 shared-ID embedding arrays differ bit-for-bit. For the 89 shared IDs
whose text is identical, the largest component delta is only
`1.043081283569336e-07`; the smallest cosine similarity is
`0.9999999999998261`. Changed-text IDs have substantive embedding changes as
expected. Historical runtime/model revision provenance is insufficient to
attribute the tiny same-text numerical drift. The control experiment below
rules it out as the cause of the failed evidence check.

Manifest settings match except for the intentionally relocated `processed_dir`
in isolated copies. The relocation was explicitly normalized in the stale-index
experiment; otherwise the existing path comparison would trigger a rebuild and
conceal the missing chunker invalidation. Model, collection, chunk size, overlap,
cleanup version, and retrieval settings were held constant.
Collection metadata is null in both copies, and their HNSW settings match:
L2 distance, `ef_construction=100`, `ef_search=100`, `max_neighbors=16`,
`resize_factor=1.2`, and `sync_threshold=1000`. Both use the same Chroma
default embedding-function descriptor; the application supplies its own
Sentence Transformers vectors explicitly.

## Single failing evaluation case and score trace

Question: **How should a Python file be opened safely?**

Expected source: `python_cheatsheet.md`. Expected evidence literals:
`files close automatically` and `encoding`. Both literals are present in the
unchanged document. In the historical index they appear in the same chunk.
In the fresh index they are separated into chunks 1 and 2.

The query is not classified as comprehensive, so the existing score threshold
is 0.3. Read-only wrappers captured the existing eligibility and postprocessing
inputs/outputs without modifying scores or ordering.

| Evidence unit | Semantic | BM25 raw | Keyword normalized | Hybrid | Reranker | Outcome |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Historical chunk 1: explanation + code | 0.529090 | 3.321544 | 0.525091 | 0.527690 | -0.611733 | Returned; both literals present |
| Fresh chunk 1: explanation | 0.300565 | 0 | 0 | **0.195367** | Not run | Rejected before reranking: below 0.3 |
| Fresh chunk 2: code | 0.480861 | 3.597121 | 0.568096 | 0.511393 | -2.813751 | Returned; contains `encoding` only |

The explanation's missing BM25 matches are specific to the unchanged tokenizer
and query: the retained query terms are `be`, `file`, `opened`, `python`,
`safely`, and `should`. The short explanation has no token intersection;
the code matches `python` from its code-fence language marker. The tokenizer
does not stem `opened` to `open` or `files` to `file`. Splitting
also changes collection-wide BM25 statistics; those score changes are expected
effects of different retrieval units, not scoring algorithm changes.

This is **not primarily a reranker failure**: the explanatory chunk never
reaches the reranker. It is also not a stale-metadata filtering issue: the score
threshold already excludes it. The fresh returned context is one code chunk,
so the evaluator correctly marks the explanation literal as missing. There is
no evidence supporting removal of that expectation merely to restore 74/74.
The returned `with open(...)` code can communicate the correct mechanism to a
Python reader, so a failed literal check is not proof of a semantically wrong
generated answer. What is demonstrably missing is the explicit explanatory
phrase required by the current evidence-completeness test. No live generated
answer was evaluated in this investigation.

There is a separate evaluation measurement limitation: `_relevant_chunk_ids`
discovers relevance from the retriever's k=1000 output, which has already passed
score filtering, and accepts chunks containing **any** expected literal. The
filtered-out explanation therefore disappears from the relevance denominator.
For this case, recall/context precision remain 100% and the generated explanation
says all labeled chunks were retrieved, even while evidence completeness fails.
That metric explanation does not establish that the answer has complete evidence.
No metric code or expectations were changed during this investigation.

## Isolated reproduction and before/after comparison

Original documents and `storage/` were never opened with Chroma during this
investigation. Chroma clients used copied databases only. SHA-256 validation
against the Phase 1 inventory confirmed every original document and storage
file remained byte-for-byte unchanged after these experiments.

| Experiment | Chunks | Evidence checks | Interpretation |
| --- | ---: | ---: | --- |
| Copy historical storage, relocate manifest path only, run current ingestion | 94 | 74/74 | All 12 documents skipped; stale boundaries survive |
| Empty isolated storage, copies of same documents, current ingestion | 97 | 73/74 | Current canonical output; same failing file-opening case |
| Clone fresh storage; replace **only** Python chunks with historical boundaries, embed those six texts with today's model | 94 | 74/74 | Boundary/content unit is causal; historical embedding drift is unnecessary |

The last row is a diagnostic counterfactual in disposable storage, **not** a
proposed production rollback. It leaves the other 11 fresh document indexes
untouched and uses the current embedding method with normalization enabled.

| Metric | Historical copy | Fresh rebuild | Boundary control |
| --- | ---: | ---: | ---: |
| Evidence checks | 74/74 | 73/74 | 74/74 |
| Precision@5 | 24.12% | 24.12% | 24.12% |
| Capped precision | 82.45% | 83.92% | 82.45% |
| Context precision | 66.64% | 66.57% | 66.64% |
| Recall@5 | 97.89% | 97.89% | 97.89% |
| F1@5 | 38.70% | 38.70% | 38.70% |
| MRR | 92.89% | 93.63% | 92.89% |

The test suite increased from 26/26 to **30/30 passing**. The four new tests
protect the comparison tool against silent same-ID content replacement,
confusing numerical vector drift with boundary changes, missing ID/configuration
changes, and false differences for identical exports. They do not bless the
historical chunker bug or alter application behavior.

Local detailed evidence is retained under `.foundation/investigation/`:

- `historical.json`, `fresh.json`: full exported records and manifests.
- `comparison.json`: per-ID text/metadata changes, vector deltas/fingerprints,
  document hashes, manifest entries, and configuration differences.
- `reconstruction.json`: old/current chunker reconstruction and same-text drift.
- `reproduction.json`: complete evaluations, returned contexts, and scoring-stage
  traces for all three isolated experiments.
- `stale-copy/`, `fresh-rebuild/`, `boundary-control/`: isolated databases;
  the first two also retain copied documents, manifests, and ingestion logs.

The local reproduction harness is `.foundation/reproduce_investigation.py`;
it records experiments against copies only. The reusable comparison command is:

```powershell
.\.venv\Scripts\python.exe scripts/compare_indexes.py `
  --historical storage `
  --fresh .foundation/investigation/fresh-rebuild/storage `
  --documents data/processed `
  --output .foundation/investigation/comparison.json
.\.venv\Scripts\python.exe scripts/run_tests.py
```

Stop any writers before snapshot comparisons: filesystem copying is not an
online transactional SQLite backup. The comparison tool copies inputs before
opening Chroma, and uses child export processes to release native file handles
before temporary directory cleanup on Windows. It does not load `.env` or print
API keys. Diagnostic output contains source document text and should be handled
with the same access controls as that corpus.

## Smallest recommended correction, pending explicit approval

Add an explicit chunking provenance/version field to the index manifest's
configuration, for example `CHUNKER_VERSION = "markdown-sections-v2"` and
`CONFIG["chunker_version"] = CHUNKER_VERSION`. An index produced without that
version must no longer be treated as current solely because its file hashes
match. This corrects the cache invalidation cause without changing chunking,
embedding, retrieval, ranking, or evaluation expectations.

The current mismatch handler rebuilds automatically, so simply adding that key
would make the next ingestion invalidate an old index. **Do not apply it and run
ingestion against the user's historical `storage/` implicitly.** An approved
implementation should first target a separate canonical storage directory and
retain the historical database and manifest. Add an integration test that an
unchanged source plus a changed chunker version invalidates cached chunks in
temporary storage, alongside an unchanged-version skip test.

Record the 97-chunk index, the current corpus hashes, and 73/74 as the accepted
current-code baseline. Treat missing explanatory evidence as a tracked retrieval
quality issue; do not revert the section-boundary fix or lower thresholds solely
to regain 74/74. Separately, consider corpus-derived relevance labels and an
evidence-completeness explanation for evaluation, with approval and evidence.

## Remaining risks and limits

- Historical model revision, device, and dependency provenance are absent;
  identical model names cannot promise bitwise historical embedding reproduction.
- Positional chunk IDs are reused after boundary changes. They are insufficient
  as content identities for external caches or relevance labels.
- Any unversioned loader/chunker change can repeat this skip-cache problem;
  `PDF_CLEANUP_VERSION` covers only part of text processing.
- The automatic configuration-mismatch rebuild remains an existing risk until
  an approved migration/invalidation correction is implemented.
- Current evaluation relevance is conditioned on retrieval output; reported
  recall can conceal evidence filtered out before relevance discovery.
- Findings are for the verified Windows/Python 3.11 dependency set and current
  corpus. No live answer-generation API calls or Phase 2 changes were made.
