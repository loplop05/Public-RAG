# Graph Report - RAG-PROJECT  (2026-11-17)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 274 nodes · 492 edges · 13 communities (11 shown, 2 thin omitted)
- Extraction: 98% EXTRACTED · 2% INFERRED · 0% AMBIGUOUS · INFERRED: 8 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `b7f8dcb1`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- rag/evaluation.py
- files
- app.js
- retriever.py
- ingest.py
- re
- web_server.py
- generator.py
- renderEvaluation
- addFiles
- loadChunks
- updateUploadProgress

## God Nodes (most connected - your core abstractions)
1. `run_answer_evaluation()` - 19 edges
2. `run_evaluation()` - 17 edges
3. `retrieve()` - 16 edges
4. `files` - 13 edges
5. `main()` - 12 edges
6. `record_evaluation_run()` - 11 edges
7. `chunk_text_with_metadata()` - 10 edges
8. `generate_answer()` - 9 edges
9. `renderEvaluation()` - 8 edges
10. `Handler` - 7 edges

## Surprising Connections (you probably didn't know these)
- `main()` --indirect_call--> `generate_answer()`  [INFERRED]
  evaluation.py → rag/generator.py
- `main()` --indirect_call--> `build_context()`  [INFERRED]
  evaluation.py → rag/prompt_builder.py
- `main()` --indirect_call--> `retrieve()`  [INFERRED]
  evaluation.py → rag/retriever.py
- `main()` --calls--> `compare_evaluation_runs()`  [EXTRACTED]
  evaluation.py → rag/evaluation.py
- `main()` --calls--> `load_evaluation_history()`  [EXTRACTED]
  evaluation.py → rag/evaluation.py

## Import Cycles
- None detected.

## Communities (13 total, 2 thin omitted)

### Community 0 - "rag/evaluation.py"
Cohesion: 0.09
Nodes (28): main(), _answer_cache_key(), _call_with_backoff(), _case_explanation(), compare_evaluation_runs(), context_precision(), _f1_score(), _is_list_question() (+20 more)

### Community 1 - "files"
Cohesion: 0.04
Nodes (44): hash, ids, hash, ids, hash, ids, config, chunk_size (+36 more)

### Community 2 - "app.js"
Cohesion: 0.06
Nodes (32): ALLOWED_EXTENSIONS, answerQuestion, answerState, button, chunksCard, chunkSearch, chunksJson, chunkSource (+24 more)

### Community 3 - "retriever.py"
Cohesion: 0.12
Nodes (20): _bm25_scores(), _canonical_search_mode(), _eligible_chunks(), _get_model(), _get_reranker(), _is_comprehensive(), _is_duplicate_chunk(), _keep_token() (+12 more)

### Community 4 - "ingest.py"
Cohesion: 0.10
Nodes (9): document_files(), project_path(), _bounded_float(), _positive_int(), _runtime_evaluation_config(), Document, load_documents(), _read_pdf() (+1 more)

### Community 5 - "re"
Cohesion: 0.11
Nodes (9): chunk_text(), chunk_text_with_metadata(), _looks_like_pdf_heading(), _section_title(), _has_direct_support(), _question_terms(), ChunkerTests, FakeCompletions (+1 more)

### Community 6 - "web_server.py"
Cohesion: 0.13
Nodes (4): build_context(), get_chunk_export(), refresh_collection(), Handler

### Community 7 - "generator.py"
Cohesion: 0.25
Nodes (7): _generation_metadata(), _clean_answer(), _context_source_ids(), _enforce_grounding(), generate_answer(), get_last_generation_metadata(), _request_completion()

### Community 8 - "renderEvaluation"
Cohesion: 0.27
Nodes (11): addReviewHandlers(), escapeHtml(), evaluationRow(), formatPercentage(), formatScore(), metricCard(), render(), renderEvaluation() (+3 more)

### Community 9 - "addFiles"
Cohesion: 0.40
Nodes (5): addFiles(), formatFileSize(), renderFileQueue(), setUploadStatus(), syncInputFiles()

### Community 10 - "loadChunks"
Cohesion: 0.67
Nodes (3): loadChunks(), populateChunkSources(), renderFilteredChunks()

## Knowledge Gaps
- **2 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `run_answer_evaluation()` connect `rag/evaluation.py` to `ingest.py`, `re`, `web_server.py`, `generator.py`?**
  _High betweenness centrality (0.033) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `retrieve()` (e.g. with `main()` and `.do_GET()`) actually correct?**
  _`retrieve()` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Should `rag/evaluation.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09013605442176871 - nodes in this community are weakly interconnected._
- **Why does `retrieve()` connect `retriever.py` to `rag/evaluation.py`, `web_server.py`?**
  _High betweenness centrality (0.027) - this node is a cross-community bridge._
- **Should `files` be split into smaller, more focused modules?**
  _Cohesion score 0.044444444444444446 - nodes in this community are weakly interconnected._
- **Should `app.js` be split into smaller, more focused modules?**
  _Cohesion score 0.05555555555555555 - nodes in this community are weakly interconnected._
- **Should `retriever.py` be split into smaller, more focused modules?**
  _Cohesion score 0.12473118279569892 - nodes in this community are weakly interconnected._