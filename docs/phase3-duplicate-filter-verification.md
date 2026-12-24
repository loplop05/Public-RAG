# Phase 3.3 duplicate filtering verification

`_DuplicateIndex` stores identities and nonempty normalized texts of selected
chunks, plus token sets grouped by source/section. Identity and text duplicates
use set membership. Only same-source/same-section chunks can overlap, so other
groups need no range or similarity calculation. Each normalized representation
and token set is built at most once per considered chunk per filtering pass.

The original `_is_duplicate_chunk` and `_text_similarity` remain unchanged as
compatibility helpers and independent test references. Range overlap >=0.5,
Jaccard similarity >=0.35, empty-text handling, identity fields and exact-text
matching across sources are unchanged. Only selected chunks enter the index;
a rejected duplicate cannot suppress a later chunk. Filtering still scans the
whole ranked input before applying source caps and the requested limit.

Five focused tests compare original and optimized results, including exact/near
duplicates, different sources/sections, empty/missing ranges, reversed ranges,
the overlap boundary, rejected duplicate chains, ranking, source caps and 25
deterministically randomized 60-record corpora. Forty distinct-source chunks
require 40 normalizations and zero pairwise range comparisons.

Reproduce the work measurement with:

```powershell
rtk proxy ./.venv/Scripts/python.exe scripts/measure_duplicate_filter.py --capture .foundation/architecture-results.json --output docs/benchmarks/phase33-duplicate-work.json
```

The real checkpoint reuses the existing benchmark with one warm-up and three
repetitions, an independent canonical evaluation worker, complete suite and
retained-data integrity checker. All passed: 100/100 tests, exact complete
canonical report and 148 outputs against both the original and unchanged Phase
3.2 checkpoint, exact existing mode/source controls, unchanged original/canonical
files, source hashes, seals and pointer.

`phase33-duplicate-work.json`: 20 passes over the preserved 92-record union
produce exactly equal selection. Normalizations fall 85,600 → 1,840 and range
checks 83,720 → 20. Measured selection time including mock instrumentation is
1,161.061 → 27.966 ms. This establishes reduced repeated work, not a whole-system
speedup of that magnitude.

`phase33-run1.json`: canonical warm mean/median/p95 73.978 / 58.777 / 184.862 ms.
This is slower than Phase 3.2's 68.867 ms mean despite less duplicate work, within
observed host variability and dominated by other retrieval costs. No latency
improvement over the preceding checkpoint is claimed. All output fingerprints
remain identical. Local acceptance logs: `.foundation/phase33-*.log`.
