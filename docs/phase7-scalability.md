# Phase 7 scalability

Changes are based on code inspection; no benchmarks, automated tests,
evaluations, model calls, index writes or dataset writes were performed.

- Answer generation now releases the service lifecycle lock after retrieval and
  version capture. Retrieval, document reads and refresh can proceed during an
  LLM call. Generation stays serialized per service to protect lazy client
  creation and generation metadata. Shutdown waits for generation before closing
  resources. Evaluation acquires the same locks in generation/lifecycle order.
- Retrieval still holds the service and retriever locks throughout reader use.
  Generation uses materialized evidence, so refresh can safely retire the old
  reader while the response retains the version that supplied its evidence.
- Removed the unconditional collection count before retrieval: semantic/hybrid
  already count in `_load_records`; keyword retrieval handles an empty result.
  No cross-refresh count cache was added.
- `RAG_GENERATION_CONTEXT_TOKENS` defaults to `0` (existing complete context).
  A positive value bounds reference context using UTF-8 byte length as a
  conservative token upper bound for byte-level tokenizers. This can retain
  substantially less text than an exact tokenizer. Other endpoint tokenizers
  require separate validation. Labels and separators count toward the budget;
  system instructions, question and output do not. Whole chunks are retained in
  existing context order until the next chunk would exceed the budget. An
  oversized first chunk produces an unsupported answer without a model call.
  Sources describe only included context; returned retrieval evidence stays
  complete. A positive budget can reduce answer completeness and needs local
  quality validation before deployment. Output token settings remain separate.

Remaining limits:

- Exhaustive retrieval remains the default (`RAG_SEMANTIC_CANDIDATE_LIMIT=0`).
  The existing opt-in candidate limit bypasses comprehensive queries and requests
  larger than its budget; reranking can raise the candidate count. In hybrid
  mode it limits the lexical corpus too, so it is a quality tradeoff, not a
  quality-neutral optimization. No default, threshold or ranking change was made.
- Retrieval/model inference remains serialized per service. Exhaustive queries
  still transfer and score the corpus; document export/readiness can still scan
  it. Refresh still copies a disposable index snapshot. BM25 caches and reader
  storage scale with corpus size.
- Reranking already operates on at most `max(k, RERANK_CANDIDATES)` candidates.
  No measured reranker bottleneck was established, so it was left unchanged.
- HTTP worker/connection limits, admission control and provider timeouts remain
  in force. Waiting generations occupy worker slots; a response deadline does
  not cancel underlying work or release its slot early. Direct Python callers
  must bound their own concurrency. Shutdown waits for in-flight work, and
  evaluation still holds the lifecycle lock for its run.
- No performance or retrieval-quality improvement was measured. The historical
  11.39% regression has not been demonstrated fixed.
