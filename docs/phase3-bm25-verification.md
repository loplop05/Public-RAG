# Phase 3.1 BM25 cache verification

The retriever owns reusable document term counts/lengths and corpus document
frequencies/average length. Membership identifies a corpus independently of
Chroma query order; scoring follows that query's original record order. Each
source filter has its own statistics and shares prepared document tokens.
The original `_bm25_scores` remains the independent reference implementation.

An instance reentrant lock covers retrieval, export, initialization, replacement
and closure. A successful replacement invalidates both cache layers, including
refresh after migration or rollback. A failed open preserves the previous reader
and its cache. Instances never share cache state. Model options, BM25 arithmetic,
normalization, ranking and output dictionaries are unchanged.

Focused tests cover exact scores, source subsets, order changes, repeated reuse,
generation and instance isolation, failed refresh and concurrent scoring. The
full suite passes 90 tests, retaining the original 84.

Reproduce the preparation measurement with:

```powershell
rtk proxy ./.venv/Scripts/python.exe scripts/measure_bm25_preparation.py --capture .foundation/architecture-results.json --output docs/benchmarks/phase31-preparation.json
```

Real checkpoint workload uses the unchanged benchmark CLI with canonical storage
`.foundation/phase15-v2/storage`, `--warmups 1 --repetitions 3`, and
`--parity-capture .foundation/architecture-results.json`. Reader snapshots protect
the retained database. No generation API is used. Timing artifacts and acceptance
results: `phase31-run1.json` completed with exact report/148-call parity; the
independent canonical worker also matched all six pre-existing controls. Warm
canonical mean/median/p95: 70.091 / 52.899 / 165.546 ms (baseline means
85.287 / 80.490 ms). This single run is subject to the baseline's timing variance.

`phase31-preparation.json` measures 148 queries over the 92 distinct evidence
records present in the preserved capture (not the full 97-record index).
Tokenization calls fall from 13,764 to 240: 92 corpus preparations plus 148
queries, instead of preparing each document per query. Scores are exactly equal.
Measured BM25-only time is 562.395 versus 12.530 ms, including mock counting
overhead in both paths; this is separate from production latency measurements.
All original/canonical inventories, seals, pointer and 12 source hashes passed
the independent integrity checker. Local logs: `.foundation/phase31-*.log`.
