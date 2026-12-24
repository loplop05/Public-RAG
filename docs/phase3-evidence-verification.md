# Phase 3.4 structural evidence expansion

## Diagnosis and bounded rule

The failed Python file-opening case retrieves code chunk 2 containing `encoding`.
The immediately preceding chunk 1 contains a heading and the explanation that
files close automatically. That explanation is below primary relevance admission;
reranking cannot recover evidence that was never admitted. The chunker assigns
the code block an empty section title, so a same-section rule cannot recover it.
No index, document, chunking rule, evaluation case or threshold was changed.

Opt-in `RAG_EVIDENCE_EXPANSION=true` / `evidence_expansion=True` adds structural
support only for an already selected unheaded fenced-code chunk. The immediately
preceding same-source chunk must have a heading, end in a colon introducing code,
and fit the existing CHUNK_SIZE word bound. Raw metadata must explicitly contain
unique nonnegative integer chunk positions for both chunks; fallback enumeration
does not qualify. The neighbor must also occur in the current scored candidate
pool with unchanged text. Expansion never creates a new primary hit, substitutes
primary evidence, crosses a source, exceeds k, or bypasses source diversity caps.
Original IDs/text/scores remain intact; support receives `evidence_role=supporting`
and `supports_chunk_id`. Citation construction continues using original source and
chunk metadata. Primary relevance thresholds remain unchanged. Empty/unsupported
retrieval cannot initiate expansion.

Source neighbor metadata is instance/generation scoped and invalidated with the
lexical caches. The baseline remains supported and is the default (flag false).
The structural rule intentionally applies only to explicit introductory prose/code
relationships, not arbitrary neighboring text or particular evaluation questions.
Only the highest-ranked selected primary chunk can initiate expansion;
this keeps long-tail evidence from comprehensive requests from initiating extra
context. The first exploratory experiment exposed an unnecessary pandas k=1000
addition from a lower-ranked code block. That version was narrowed and its
captures retained locally as `.foundation/exploratory*-phase34-*`; they are not
the final expanded acceptance artifacts.

Seven tests use an unrelated generic resource-processing example and cover IDs,
scores, citations, k/source caps, empty/noncode evidence, existing support,
missing/ambiguous/noninteger positions, heading boundaries, absent bounded
candidates, cache reuse/invalidation and constructor validation.
The additional long-tail regression requires a code chunk outside the normal
first position to produce no expansion or metadata lookup. A second experiment
showed the same irrelevant addition with a top-five anchor window, which is why
the accepted rule is restricted to the single best primary hit.

`scripts/phase3_evidence_experiment.py` measures the unchanged authoritative
evaluation with expansion, records every intentional difference and complete
capture, and reports unlabeled out-of-dataset paraphrase/unsupported probes.
These observations are not substituted for scored evaluation cases.

## Accepted results

107/107 tests pass, retaining all 84 originals. Default complete canonical
report, 148 ordered outputs and six existing controls remain exact. All original
and canonical file inventories, document hashes, seals and active pointer match.
`phase34b-run1.json` is the final default checkpoint after both restrictions;
earlier `phase34-run1.json`/`phase34a-run1.json` record unchanged default behavior
during investigation.

With expansion enabled, `phase34-evidence.json` and
`phase34-expanded-capture.json` record **74/74**, with no passing-case regressions.
Only calls 100/101 (zero-based) differ: the file-opening case's k=5/k=1000 results
append the real `Reading Files` introduction. All other 146 outputs are exact.
Original hit ordering and scores are unchanged. No pandas or other evidence is
added by the accepted best-hit-only rule.

| Metric | Baseline/default | Opt-in expansion |
| --- | ---: | ---: |
| Precision at 5 | 24.12% | 24.41% |
| Recall at 5 | 97.89% | 97.89% |
| F1 | 38.70% | 39.08% |
| MRR | 93.63% | 93.63% |
| Context precision | 66.57% | 66.57% |
| Unsupported checks | 6/6 | 6/6 |
| Warm canonical mean / median / p95 ms | 68.414 / 51.994 / 164.247 | 68.548 / 51.915 / 163.137 |

`phase34-expanded-run1.json` ran the existing full benchmark with flag true,
one warm-up/three repetitions and exact parity to the expanded capture. It
completed without reranker fallback and with stable outputs. The 0.134 ms mean
difference is not a statistically established expansion cost.

Unlabeled paraphrase and two unsupported probes have exactly equal before/after
outputs and false direct-support checks. One unsupported fusion/Python probe
still retrieves related material in both versions; empty retrieval or generated
abstention is not claimed for it. No paid answer evaluation was performed.
Synthetic resource-example tests establish that the rule is independent of
Python/question wording, but the labeled quality gain is one case on this small
corpus. Default remains false pending broader corpus validation. The narrow rule
cannot recover absent candidates under a bounded budget or neighbors without
reliable explicit positions. These are intentional safety limits.
