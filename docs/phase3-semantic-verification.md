# Phase 3.2 semantic candidate verification

Previously every semantic/hybrid query passed the collection's total count to
Chroma, including top-five requests. `RAG_SEMANTIC_CANDIDATE_LIMIT` (also an
instance constructor option) now supports a positive candidate budget; zero
retains exhaustive retrieval. Requests above that budget and comprehensive
questions use the original strategy. Keyword retrieval is unchanged. The pool
is at least k and the configured rerank pool, capped by collection count. Source
filters are passed to Chroma before candidate selection. Empty collections do
not issue a vector query.

Bounded pools intentionally compute BM25/normalization on their candidate
corpus, just as the original scorer did on its input. Candidate exclusion can
therefore affect hybrid scores, ties, reranking, diversity, and recall. This is
an explicit opt-in tradeoff, not a behaviorally equivalent replacement.
The safe fallback is budget zero. No reduced default is assumed.

Five focused tests cover validation, both vector modes, filters, exhaustive
bypass, rerank pools, small/empty collections, and the unaffected keyword path.
The original configuration test caught a missing `.env.example` declaration;
the declaration was added before rerunning acceptance.

The experiment CLI `scripts/phase3_candidate_experiment.py` uses disposable
reader snapshots and offline models. Budgets are 0, 10, 20, 40, derived from
the existing rerank pool (1x/2x/4x), evaluated for both hybrid and semantic modes
against each mode's exhaustive control. It records all 148 requested/returned
candidate counts, timing summaries, complete metric summaries, changed call
indices, regressed case indices, output fingerprints, and repeated source
controls. Its first retrieval loads models outside measurement. Configuration
order is fixed, without a statistical claim about latency differences.

## Results and default decision

`benchmarks/phase32-candidates.json` contains all eight configurations. All
hybrid budgets retain 73/74, precision 24.12%, recall 97.89%, MRR 93.63%, and
unsupported accuracy 100%. Semantic's independent exhaustive baseline is 71/74,
precision 24.18%, recall 94.63%, MRR 93.53%; every budget retains those values
and 100% unsupported accuracy. No previously passing case regresses in either
mode. F1/context metrics are also recorded and unchanged. Every k=1000 output
is exactly equal within its mode; bounded top-k outputs change in 40 hybrid or
39 semantic calls (including candidate-dependent score metadata). Repeated
source controls are deterministic and honor absent/present sources.

| Budget | Returned candidates / 148 calls | Hybrid top-k mean ms | Semantic top-k mean ms |
| --- | ---: | ---: | ---: |
| Exhaustive | 14,356 | 65.57 | 72.78 |
| 10 | 10,615 | 64.03 | 70.67 |
| 20 | 11,045 | 64.48 | 70.88 |
| 40 | 11,905 | 63.90 | 72.17 |

Budget 10 reduces returned candidates by 26.06% across this workload, with only
a small latency difference. **Default remains zero**: 97 chunks and these labels
do not establish safe truncation for a growing corpus, unseen questions, or every
source/tie combination. Users may opt in after evaluating their corpus. No
candidate-related changes are enabled by default; there are no intentional
default-output differences. This is the requested safe-original-default outcome,
not a claim that bounded retrieval is universally quality preserving.

Acceptance: 95/95 tests, complete canonical report and all 148 outputs exact,
six existing mode/source controls exact, integrity unchanged. Checkpoint benchmark
`phase32-run1.json`: warm mean/median/p95 68.867 / 52.314 / 159.748 ms.
The experiment's PowerShell stderr redirect wrapper reported exit 1 despite
all eight configurations completing and JSON being written, with no traceback;
the resulting JSON was independently checked for eight runs, all candidate counts,
all comprehensive parity and no regressions. Model progress bars wrote stderr.
