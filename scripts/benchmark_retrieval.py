"""Reproducible sequential retrieval measurements, outside production code.

Run in a fresh process: python scripts/benchmark_retrieval.py --storage PATH
--output PATH [--warmups 1] [--repetitions 3] [--parity-capture PATH].
See docs/phase3-benchmark-verification.md for workload and acceptance boundaries.
Imports are inert; no database, model, configuration or environment is loaded here.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
from importlib.metadata import PackageNotFoundError, version
import json
import math
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
from time import perf_counter_ns


ROOT = Path(__file__).resolve().parent.parent


def fingerprint(value):
    """SHA-256 of UTF-8, sorted-key JSON, preserving list order and all floats."""
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")).hexdigest()


def build_workload(cases):
    """All cases in order, k=5 then 1000; controls use first source-bearing case.

    Identities are zero-based authoritative dataset positions (no case IDs exist).
    Mode controls use k=5, keyword/semantic/hybrid order, unfiltered then filtered.
    The selected source must exist in the snapshot (checked outside timing).
    """
    workload = []
    for index, case in enumerate(cases):
        for k in (5, 1000):
            workload.append(dict(scenario="canonical", case_index=index,
                                 question=case["question"], source=None, k=k, mode=None))
    index, case = next((i, c) for i, c in enumerate(cases) if c.get("source"))
    for mode in ("keyword", "semantic", "hybrid"):
        for source in (None, case["source"]):
            workload.append(dict(scenario=f"{mode}/{'filtered' if source else 'unfiltered'}",
                                 case_index=index, question=case["question"],
                                 source=source, k=5, mode=mode))
    return [dict(request_index=i, **item) for i, item in enumerate(workload)]


def summarize(samples):
    """Nearest-rank p95 = sorted[ceil(.95*n)-1]; throughput = n/sum(seconds).

    Throughput describes sequential retrieval time, excluding inter-call overhead.
    """
    if not samples:
        return dict(sample_count=0, unit="ns", mean=None, median=None, p95=None,
                    minimum=None, maximum=None, sequential_requests_per_second=None)
    ordered = sorted(samples)
    return dict(sample_count=len(samples), unit="ns", mean=statistics.mean(samples),
                median=statistics.median(samples), p95=ordered[math.ceil(.95*len(samples))-1],
                minimum=ordered[0], maximum=ordered[-1],
                sequential_requests_per_second=(len(samples)*1e9/sum(samples)
                                                if sum(samples) else None))


def process_memory():
    """Process memory after the workload, outside timing; no optional dependency."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in ("peak", "working", "peak_paged", "paged", "peak_nonpaged", "nonpaged", "pagefile", "peak_pagefile")]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        query = ctypes.windll.psapi.GetProcessMemoryInfo
        query.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        query.restype = wintypes.BOOL
        if query(wintypes.HANDLE(-1), ctypes.byref(counters), counters.cb):
            return dict(status="available", unit="bytes", working_set=counters.working, peak_working_set=counters.peak,
                        boundary="whole process after workload, before cleanup; includes Python/models/cache")
    return dict(status="unavailable", reason="Windows process counters unavailable; no memory comparison claimed")


def measure(retriever_factory, workload, *, warmups=1, repetitions=3,
            clock=perf_counter_ns, issues=None, inspect=None):
    """Inject resources/clock for tests. Always close, even after partial startup.

    Only initialize(), retrieve(), and close() fall between clock pairs. Results,
    fingerprints, summaries, metadata and replayed evaluation are untimed.
    A factory must not open resources; the real Retriever has that contract.
    """
    if warmups < 1 or repetitions < 1:
        raise ValueError("warmups and repetitions must be at least 1")
    issues = issues if issues is not None else []
    result = dict(status="incomplete", errors=issues, lifecycle_ns={}, samples=[],
                  warm_output_fingerprints=[], first_outputs=None)
    retriever = None
    stage = "construction"

    def timed_call(request, phase, repetition):
        sample = dict(phase=phase, repetition=repetition,
                      request_index=request["request_index"], scenario=request["scenario"])
        started = clock()
        try:
            chunks = retriever.retrieve(request["question"], k=request["k"],
                                        source=request["source"], mode=request["mode"])
        except Exception:
            sample["failed"] = True
            raise
        finally:
            sample["elapsed_ns"] = clock() - started
            result["samples"].append(sample)
        if issues:
            sample["degraded"] = True
            raise RuntimeError("Reranker fallback detected; normal-path baseline refused")
        return chunks

    try:
        retriever = retriever_factory()
        stage = "initialization"
        started = clock()
        try:
            retriever.initialize()
        finally:
            result["lifecycle_ns"]["reader_initialization"] = clock()-started
        stage = "first_retrieval"
        first = timed_call(workload[0], "first_process", 0)
        result["first_output_fingerprint"] = fingerprint(first)
        stage = "warmup"
        for _ in range(warmups):
            for request in workload:
                retriever.retrieve(request["question"], k=request["k"],
                                   source=request["source"], mode=request["mode"])
                if issues:
                    raise RuntimeError("Reranker fallback during warmup")
        stage = "warm_retrieval"
        for repetition in range(repetitions):
            outputs = [timed_call(request, "warm", repetition) for request in workload]
            digest = fingerprint(outputs)
            result["warm_output_fingerprints"].append(digest)
            if result["first_outputs"] is None:
                result["first_outputs"] = outputs
                if fingerprint(outputs[0]) != result["first_output_fingerprint"]:
                    raise RuntimeError("First-process and warm outputs differ")
            elif digest != result["warm_output_fingerprints"][0]:
                raise RuntimeError("Ordered retrieval outputs vary between repetitions")
        stage = "untimed_inspection"
        if inspect is not None:
            result["provenance"] = inspect(retriever)
        result["status"] = "complete"
    except Exception as error:
        issues.append(dict(stage=stage, type=type(error).__name__, message=str(error)))
    finally:
        if retriever is not None:
            started = clock()
            try:
                retriever.close()
            except Exception as error:
                result["status"] = "incomplete"
                issues.append(dict(stage="cleanup", type=type(error).__name__, message=str(error)))
            finally:
                result["lifecycle_ns"]["cleanup"] = clock()-started
    grouped = defaultdict(list)
    for sample in result["samples"]:
        if not sample.get("failed") and not sample.get("degraded"):
            grouped[f"{sample['phase']}/{sample['scenario']}"].append(sample["elapsed_ns"])
    result["summaries"] = {key: summarize(values) for key, values in grouped.items()}
    return result


def validate_paths(storage, output, protected):
    storage, output = Path(storage).resolve(), Path(output).resolve()
    if not storage.is_dir():
        raise ValueError("--storage must be an existing index storage directory")
    for directory in (storage, *protected):
        directory = Path(directory).resolve()
        if output == directory or output.is_relative_to(directory):
            raise ValueError(f"--output cannot be inside protected documents/index: {directory}")
    if output.exists():
        raise ValueError("--output must be a new file; existing artifacts are preserved")
    return storage, output


def manifest_document_directory(storage):
    """Read path provenance only; never open Chroma or verify parity before timing."""
    from rag.infrastructure.manifest import IndexStore
    store = IndexStore(storage)
    active = store.path_for(store.state()["active"])
    manifest = active/"manifest.json"
    if not manifest.is_file():
        return []  # Initialization records the missing-index failure in the artifact.
    directory = json.loads(manifest.read_text(encoding="utf-8")).get("config", {}).get("processed_dir")
    return [Path(directory)] if directory else []


def parser():
    command = argparse.ArgumentParser(description=__doc__)
    command.add_argument("--storage", required=True, type=Path)
    command.add_argument("--output", required=True, type=Path)
    command.add_argument("--warmups", type=int, default=1, help="full untimed workload passes (>=1)")
    command.add_argument("--repetitions", type=int, default=3, help="measured warm passes (>=1)")
    command.add_argument("--parity-capture", type=Path,
                         help="accepted complete report/calls JSON; compared after all timing")
    return command


def environment_metadata():
    packages = {}
    for name in ("chromadb", "sentence-transformers", "transformers", "torch",
                 "numpy", "tokenizers", "huggingface-hub", "onnxruntime"):
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = "unknown (not installed)"
    def git(*args):
        return subprocess.check_output(["rtk", "git", *args], cwd=ROOT, text=True).strip()
    try:
        commit, dirty = git("rev-parse", "HEAD"), bool(git("status", "--porcelain"))
    except (OSError, subprocess.CalledProcessError):
        commit, dirty = "unknown", "unknown"
    return dict(git_commit=commit, git_dirty=dirty, python=sys.version,
                os=platform.platform(), cpu=platform.processor() or "unknown",
                logical_cpus=os.cpu_count(), packages=packages,
                model_loading_flags={name: os.environ.get(name, "unset") for name in
                                     ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")})


def model_provenance(adapter, embedding=False):
    from huggingface_hub import try_to_load_from_cache

    loaded = getattr(adapter, "_model", None)
    identity = getattr(adapter, "model_name", "unknown")
    config = None
    if loaded is not None:
        if embedding:
            config = getattr(getattr(loaded._first_module(), "auto_model", None), "config", None)
        else:
            config = getattr(getattr(loaded, "model", None), "config", None)
    cached_main = try_to_load_from_cache(identity, "config.json", revision="main")
    cached_path = Path(cached_main) if isinstance(cached_main, str) else None
    return dict(identity=identity,
                revision=getattr(config, "_commit_hash", None) or "unknown",
                revision_source="loaded model config._commit_hash (not an explicit revision pin)",
                cached_main_revision=(cached_path.parent.name if cached_path else "unknown"),
                cached_main_config_sha256=(hashlib.sha256(cached_path.read_bytes()).hexdigest()
                                           if cached_path else "unknown"),
                cached_revision_source="local HF cache main/config.json resolution after timing; not proof of loaded revision",
                device=str(getattr(loaded, "device", "unknown")))


def run(args):
    # Delayed imports keep importing this script safe and preserve first model use.
    from rag import config
    from rag.core.retriever import Retriever
    from rag.infrastructure.vector_store import IndexReader
    from rag.infrastructure.reranker import CrossEncoderReranker
    from rag.evaluation_layer.dataset import EVAL_CASES
    from rag.evaluation_layer.retrieval import run_evaluation
    from rag.evaluation_layer.history import _runtime_evaluation_config

    if args.warmups < 1 or args.repetitions < 1:
        raise ValueError("--warmups and --repetitions must be at least 1")
    storage, output = validate_paths(args.storage, args.output, (
        ROOT/"data", ROOT/"storage", config.RAW_DOCS, config.PROCESSED_DOCS, config.STORAGE_DIR,
        *manifest_document_directory(args.storage)))
    if args.parity_capture and output == args.parity_capture.resolve():
        raise ValueError("--output cannot overwrite the parity capture")
    workload = build_workload(EVAL_CASES)
    issues = []

    class ObservedReranker(CrossEncoderReranker):
        def predict(self, *a, **kw):
            try:
                return super().predict(*a, **kw)
            except Exception as error:
                issues.append(dict(stage="reranker_fallback", type=type(error).__name__,
                                   message=str(error)))
                raise

    # Track the reader independently: Retriever does not retain it if open fails.
    readers = []
    def reader_factory(*a):
        reader = IndexReader(*a)
        readers.append(reader)
        return reader

    candidate_counts = []
    class ObservedCollection:
        def __init__(self, collection):
            self.collection = collection
        def __getattr__(self, name):
            return getattr(self.collection, name)
        def query(self, **kwargs):
            result = self.collection.query(**kwargs)
            candidate_counts.append(dict(requested=kwargs['n_results'], returned=len(result['ids'][0])))
            return result

    class BenchmarkRetriever(Retriever):
        def initialize(self):
            super().initialize()
            if not isinstance(self.collection, ObservedCollection):
                self.collection = ObservedCollection(self.collection)
            return self

        def close(self):
            try:
                super().close()
            finally:
                for reader in readers:
                    if reader.client is not None or reader.temporary is not None:
                        reader.close()

    def inspect(retriever):
        export = retriever.get_chunk_export()
        sources = {document["source"] for document in export["documents"]}
        if any(request["source"] and request["source"] not in sources for request in workload):
            raise ValueError("Selected explicit source filter is absent from snapshot")
        store = retriever._reader.store
        active = store.active_path()
        manifest = active/"manifest.json"
        seal = active/"ready.json"
        return dict(generation=store.state()["active"],
                    manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
                    seal_sha256=hashlib.sha256(seal.read_bytes()).hexdigest() if seal.exists() else "unknown",
                    chunks=export["total_chunks"], documents=export["total_documents"],
                    process_memory=process_memory(),
                    models=dict(embedding=model_provenance(retriever._model, True),
                                reranker=model_provenance(retriever._reranker)),
                    historical_index_model_revision="unknown (not recorded in manifest)")

    artifact = dict(schema_version="1.0", created_at=datetime.now(timezone.utc).isoformat(),
                    storage=str(storage), environment=environment_metadata(), workload=workload,
                    workload_fingerprint=fingerprint(workload), dataset_fingerprint=fingerprint(EVAL_CASES),
                    settings=dict(warmups=args.warmups, repetitions=args.repetitions),
                    retrieval_configuration=dict(_runtime_evaluation_config(5),
                                                 embedding_model=config.MODEL_NAME,
                                                 semantic_candidate_limit=config.SEMANTIC_CANDIDATE_LIMIT,
                                                 evidence_expansion=config.EVIDENCE_EXPANSION,
                                                 collection=config.COLLECTION_NAME),
                    boundaries=dict(clock="perf_counter_ns", units="ns",
                        initialization="Retriever.initialize including sealed-generation validation, snapshot copy and Chroma open; excludes imports/construction",
                        first_process="first canonical request after initialization, including lazy model loading; OS/model file caches may be warm; one CLI process per artifact",
                        warmup="full workload passes, unmeasured, after first-process request",
                        warm="retrieve only; excludes setup, warmup, fingerprinting, serialization, inspection and parity",
                        cleanup="Retriever.close including disposable reader snapshot removal",
                        candidate_counts="one requested/returned count record per actual vector query, including first/warmup/measured; observation append inside query timing",
                        p95="nearest rank: sorted[ceil(0.95*n)-1]",
                        throughput="successful sequential requests * 1e9 / sum(elapsed_ns); excludes inter-call bookkeeping"))
    artifact.update(measure(lambda: BenchmarkRetriever(storage, reader_factory=reader_factory,
                                                       reranker_factory=ObservedReranker),
                            workload, warmups=args.warmups, repetitions=args.repetitions,
                            issues=issues, inspect=inspect))
    outputs = artifact.pop("first_outputs")
    artifact['database_candidate_counts'] = candidate_counts
    artifact["ordered_output_fingerprint"] = fingerprint(outputs) if outputs is not None else None
    artifact["parity"] = dict(status="not_checked")
    if artifact["status"] == "complete":
        try:
            # Replay saved canonical outputs into the independent evaluator. No retrieval,
            # persistence, answer evaluation or generation is involved in this comparison.
            canonical = workload[:len(EVAL_CASES)*2]
            calls = [dict(question=r["question"], k=r["k"], chunks=chunks)
                     for r, chunks in zip(canonical, outputs)]
            iterator = iter(calls)
            def replay(question, k):
                call = next(iterator)
                if (call["question"], call["k"]) != (question, k):
                    raise ValueError("Canonical call ordering differs from evaluator")
                return call["chunks"]
            report = run_evaluation(replay, k=5)
            artifact["evaluation_report"] = report
            artifact["canonical_output_fingerprint"] = fingerprint(calls)
            if args.parity_capture:
                expected = json.loads(args.parity_capture.read_text(encoding="utf-8"))
                if dict(report=report, calls=calls) != expected:
                    raise ValueError("Complete report / ordered canonical outputs differ from accepted capture")
                artifact["parity"] = dict(status="exact_match", capture=str(args.parity_capture.resolve()),
                                           capture_fingerprint=fingerprint(expected))
        except Exception as error:
            artifact["status"] = "incomplete"
            issues.append(dict(stage="untimed_parity", type=type(error).__name__, message=str(error)))
    artifact["normal_path_baseline_candidate"] = (
        artifact["status"] == "complete" and artifact["parity"]["status"] == "exact_match")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as handle:
        json.dump(artifact, handle, indent=2, ensure_ascii=False, allow_nan=False)
        handle.write("\n")
    print(f"{artifact['status']}: {output}")
    return 0 if artifact["status"] == "complete" else 1


def main(argv=None):
    command = parser()
    args = command.parse_args(argv)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    try:
        return run(args)
    except ValueError as error:
        command.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
