"""Paired in-process retrieval / independent-process HTTP measurement.

Uses the unchanged Phase 3 workload. Never generates answers or ingests files.
HTTP security limits used for measurement are explicitly recorded in the output.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]


def client_worker(args):
    # This branch imports the standalone client only, never application modules.
    sys.path.insert(0, str(ROOT / "clients/python"))
    from public_rag_client import PublicRAGClient
    from concurrent.futures import ThreadPoolExecutor
    workload = json.loads(args.workload.read_text(encoding="utf-8"))
    client = PublicRAGClient(args.url, os.environ["PUBLIC_RAG_API_KEY"], timeout=60, retries=0)
    def call(item):
        started = perf_counter_ns()
        result = client.retrieve(item["question"], top_k=item["k"], mode=item["mode"] or "hybrid", source=item["source"])
        return {"elapsed_ns": perf_counter_ns() - started, "evidence": result["evidence"],
                "request_id": result["request_id"], "index_version": result["retrieval"]["index_version"]}
    first = call(workload[0])
    for _ in range(args.warmups):
        for item in workload:
            call(item)
    measured = [[call(item) for item in workload] for _ in range(args.repetitions)]
    # The same first 24 authoritative requests, bounded at four concurrent clients.
    started = perf_counter_ns()
    with ThreadPoolExecutor(max_workers=4) as pool:
        concurrent = list(pool.map(call, workload[:24]))
    elapsed = perf_counter_ns() - started
    assert not any(name == "rag" or name.startswith("rag.") for name in sys.modules)
    args.output.write_text(json.dumps({"first": first, "measured": measured, "concurrent": concurrent,
                                     "concurrent_elapsed_ns": elapsed, "client_imports_application": False}), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--storage", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--parity-capture", type=Path)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--url")
    parser.add_argument("--workload", type=Path)
    args = parser.parse_args()
    if args.worker:
        client_worker(args)
        return
    if not args.storage or not args.parity_capture or args.warmups < 1 or args.repetitions < 1:
        parser.error("Provide storage, parity capture and positive warmups/repetitions")
    if args.output.exists():
        parser.error("Output already exists; retain previous measurements")
    sys.path.insert(0, str(ROOT))
    from dotenv import dotenv_values
    for key in list(os.environ):
        if key.startswith(("RAG_", "OPENAI_")) or key == "EMBEDDING_MODEL":
            del os.environ[key]
    os.environ.update(dotenv_values(ROOT / ".env.example"))
    os.environ.update(PYTHON_DOTENV_DISABLED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    from api.server import create_server
    from api.settings import APISettings, Credential
    from api.schemas import public_evidence
    from rag.services import RAGService
    from rag.models import AskRequest
    from rag.evaluation_layer.dataset import EVAL_CASES
    from scripts.benchmark_retrieval import build_workload, summarize, fingerprint, validate_paths, manifest_document_directory
    from rag import config
    from threading import Thread
    import secrets
    args.storage, args.output = validate_paths(args.storage, args.output,
        (ROOT / "data", ROOT / "storage", config.RAW_DOCS, config.PROCESSED_DOCS, config.STORAGE_DIR,
         *manifest_document_directory(args.storage)))
    workload = build_workload(EVAL_CASES)
    key = secrets.token_urlsafe(32)
    settings = APISettings(rate_limit=100000, credentials=(Credential("benchmark", key, frozenset({"retrieve"})),))
    service = RAGService(args.storage)
    started = perf_counter_ns()
    server = create_server("127.0.0.1", 0, rag_service=service, settings=settings)
    startup_ns = perf_counter_ns() - started
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        direct_samples, direct_outputs = [], []
        for _ in range(args.warmups):
            for item in workload:
                service.retrieve(AskRequest(item["question"], item["k"], item["source"], item["mode"] or "hybrid"))
        for repetition in range(args.repetitions):
            outputs = []
            for item in workload:
                started = perf_counter_ns()
                chunks = service.retrieve(AskRequest(item["question"], item["k"], item["source"], item["mode"] or "hybrid"))
                direct_samples.append({"request_index": item["request_index"], "scenario": item["scenario"],
                                       "repetition": repetition, "elapsed_ns": perf_counter_ns() - started})
                outputs.append(public_evidence(chunks))
            if direct_outputs:
                assert outputs == direct_outputs
            direct_outputs = outputs
        accepted = json.loads(args.parity_capture.read_text(encoding="utf-8"))
        assert direct_outputs[:148] == [public_evidence(call["chunks"]) for call in accepted["calls"]]
        with tempfile.TemporaryDirectory(prefix="public-rag-http-benchmark-") as directory:
            workload_path, results_path = Path(directory) / "workload.json", Path(directory) / "results.json"
            workload_path.write_text(json.dumps(workload), encoding="utf-8")
            command = [sys.executable, str(Path(__file__).resolve()), "--worker", "--url", f"http://127.0.0.1:{server.server_port}",
                       "--workload", str(workload_path), "--output", str(results_path),
                       "--warmups", str(args.warmups), "--repetitions", str(args.repetitions)]
            subprocess.run(command, env=dict(os.environ, PUBLIC_RAG_API_KEY=key), check=True, timeout=600)
            http = json.loads(results_path.read_text(encoding="utf-8"))
        for repetition in http["measured"]:
            assert [item["evidence"] for item in repetition] == direct_outputs
        assert [item["evidence"] for item in http["concurrent"]] == direct_outputs[:24]
        metrics = server.metrics.snapshot()
        assert metrics["events"].get("reranker_fallback", 0) == 0
        artifact = {"status": "passed", "workload_fingerprint": fingerprint(workload),
            "ordered_public_output_fingerprint": fingerprint(direct_outputs), "canonical_parity": "148/148 exact after public serialization",
            "settings": {"rate_limit": settings.rate_limit, "concurrency": settings.concurrency, "max_top_k": settings.max_top_k,
                         "warmups": args.warmups, "repetitions": args.repetitions, "retries": 0},
            "boundaries": {"startup": "initialize reader and prepare local models; no generation",
                "direct": "RAGService.retrieve only; warmed models; before HTTP workload",
                "http": "independent-process request, authentication, retrieval, serialization, transfer and JSON decode",
                "cold": "HTTP first request uses startup-prepared models; not comparable to lazy-model first retrieval"},
            "startup_ns": startup_ns, "first_http_ns": http["first"]["elapsed_ns"],
            "direct_canonical": summarize([s["elapsed_ns"] for s in direct_samples if s["scenario"] == "canonical"]),
            "http_canonical": summarize([s["elapsed_ns"] for group in http["measured"] for s, item in zip(group, workload) if item["scenario"] == "canonical"]),
            "concurrent": {"clients": 4, "requests": 24, "errors": 0, "elapsed_ns": http["concurrent_elapsed_ns"],
                           "requests_per_second": 24e9 / http["concurrent_elapsed_ns"],
                           "latency": summarize([s["elapsed_ns"] for s in http["concurrent"]])},
            "errors": [], "metrics": metrics, "direct_samples": direct_samples, "http": http}
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(artifact, handle, indent=2)
    print(json.dumps({"status": artifact["status"], "output": str(args.output), "concurrent": artifact["concurrent"]}))


if __name__ == "__main__":
    main()
