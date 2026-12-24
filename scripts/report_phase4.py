"""Summarize preserved Phase 4 measurements without rerunning or changing workloads."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.benchmark_retrieval import summarize


def pooled(names):
    runs = [json.loads((ROOT / "docs/benchmarks" / f"{name}.json").read_text(encoding="utf-8")) for name in names]
    for run in runs:
        assert run["status"] == "complete" and not run["errors"]
        assert run["parity"]["status"] == "exact_match"
    samples = [sample["elapsed_ns"] for run in runs for sample in run["samples"]
               if sample["phase"] == "warm" and sample["scenario"] == "canonical"]
    result = summarize(samples)
    return {"files": names, "sample_count": len(samples), "mean_ms": result["mean"] / 1e6,
            "median_ms": result["median"] / 1e6, "p95_ms": result["p95"] / 1e6,
            "first_retrieval_mean_ms": sum(run["summaries"]["first_process/canonical"]["mean"] for run in runs) / len(runs) / 1e6,
            "sequential_requests_per_second": result["sequential_requests_per_second"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    before = ["phase47-control-before1", "phase47-control-before2"]
    after = ["phase47-control-after1", "phase47-control-after2"]
    controls = [json.loads((ROOT / "docs/benchmarks" / f"{name}.json").read_text(encoding="utf-8")) for name in before + after]
    for field in ("workload_fingerprint", "ordered_output_fingerprint", "canonical_output_fingerprint", "dataset_fingerprint", "retrieval_configuration", "settings"):
        assert all(run[field] == controls[0][field] for run in controls), field
    http = json.loads((ROOT / "docs/benchmarks/phase47-http.json").read_text(encoding="utf-8"))
    result = {"status": "measurements_complete", "method": "sequential ABBA, baseline cdbddcc / Phase 4; no overlapping model/test workloads; same venv/offline models and canonical generation",
              "workload_configuration_outputs_equal": True,
              "historical_phase3": pooled(["phase35-run1", "phase35-run2"]),
              "preflight": pooled(["phase40-run1", "phase40-run2"]),
              "initial_final_pair": pooled(["phase47-run1", "phase47-run2"]),
              "matched_before": pooled(before), "matched_after": pooled(after),
              "http": {"startup_ms": http["startup_ns"] / 1e6, "first_prepared_request_ms": http["first_http_ns"] / 1e6,
                       "direct": {key: http["direct_canonical"][key] / 1e6 for key in ("mean", "median", "p95")},
                       "end_to_end": {key: http["http_canonical"][key] / 1e6 for key in ("mean", "median", "p95")},
                       "concurrent": http["concurrent"], "errors": http["errors"]},
              "limits": "Local sequential CPU observations; historical absolute timings did not reproduce; no significance or cold-OS-cache claim. Concurrent workload is the first 24 authoritative requests, not the whole 154-call workload."}
    result["matched_mean_change_percent"] = 100 * (result["matched_after"]["mean_ms"] / result["matched_before"]["mean_ms"] - 1)
    result["performance_acceptance"] = "unresolved; measurements do not constitute performance acceptance"
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
