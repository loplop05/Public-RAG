import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import benchmark_retrieval as benchmark
from rag.evaluation_layer.dataset import EVAL_CASES


class FakeRetriever:
    def __init__(self, *args, fail=None, **kwargs):
        self.fail = fail
        self.calls = []
        self.closed = False

    def initialize(self):
        if self.fail == "initialize":
            raise RuntimeError("initialization failed")

    def retrieve(self, question, **kwargs):
        self.calls.append((question, kwargs))
        if self.fail == "retrieve":
            raise RuntimeError("retrieval failed")
        return [{"id": question, "score": 0.5, "metadata": kwargs}]

    def close(self):
        self.closed = True
        if self.fail == "close":
            raise RuntimeError("cleanup failed")


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.workload = benchmark.build_workload([EVAL_CASES[0]])

    def measure(self, retriever, **kwargs):
        ticks = iter(range(0, 10000, 10))
        return benchmark.measure(lambda: retriever, self.workload,
                                 clock=lambda: next(ticks), **kwargs)

    def test_authoritative_order_and_controls(self):
        workload = benchmark.build_workload(EVAL_CASES)
        self.assertEqual(len(workload), 154)
        for index, case in enumerate(EVAL_CASES):
            pair = workload[2*index:2*index+2]
            self.assertEqual([request["k"] for request in pair], [5, 1000])
            for request in pair:
                self.assertEqual(request["case_index"], index)
                self.assertEqual(request["question"], case["question"])
                self.assertIsNone(request["source"])
                self.assertIsNone(request["mode"])
        controls = workload[148:]
        self.assertEqual([r["mode"] for r in controls],
                         ["keyword", "keyword", "semantic", "semantic", "hybrid", "hybrid"])
        self.assertEqual([r["source"] for r in controls], [None, EVAL_CASES[0]["source"]]*3)
        self.assertEqual([r["request_index"] for r in workload], list(range(154)))
        self.assertEqual(workload, benchmark.build_workload(EVAL_CASES))

    def test_summary_nearest_rank_and_throughput(self):
        summary = benchmark.summarize(list(range(1, 21)))
        self.assertEqual(summary["sample_count"], 20)
        self.assertEqual(summary["mean"], 10.5)
        self.assertEqual(summary["median"], 10.5)
        self.assertEqual(summary["p95"], 19)
        self.assertEqual((summary["minimum"], summary["maximum"]), (1, 20))
        self.assertEqual(summary["sequential_requests_per_second"], 20*1e9/210)
        self.assertIsNone(benchmark.summarize([])["mean"])
        self.assertIsNone(benchmark.summarize([0])["sequential_requests_per_second"])

    def test_timing_boundaries_and_warmup_order(self):
        retriever = FakeRetriever()
        def inspect(resource):
            self.assertFalse(resource.closed)
            self.assertEqual(len(resource.calls), 1+len(self.workload)*5)
            return {"checked": True}
        result = self.measure(retriever, warmups=2, repetitions=3, inspect=inspect)
        self.assertEqual(result["status"], "complete")
        self.assertTrue(retriever.closed)
        self.assertEqual(result["lifecycle_ns"], {"reader_initialization": 10, "cleanup": 10})
        self.assertEqual(len(result["samples"]), 1+len(self.workload)*3)
        self.assertTrue(all(s["elapsed_ns"] == 10 for s in result["samples"]))
        self.assertEqual(result["samples"][0]["phase"], "first_process")
        self.assertEqual(len(set(result["warm_output_fingerprints"])), 1)
        self.assertEqual(result["summaries"]["warm/canonical"]["sample_count"], 6)

    def test_cleanup_after_initialization_retrieval_inspection_and_cleanup_failures(self):
        for stage in ("initialize", "retrieve", "inspect", "close"):
            with self.subTest(stage=stage):
                retriever = FakeRetriever(fail=stage)
                def inspect(_):
                    if stage == "inspect":
                        raise RuntimeError("inspection failed")
                result = self.measure(retriever, inspect=inspect)
                self.assertEqual(result["status"], "incomplete")
                self.assertTrue(retriever.closed)
                self.assertTrue(result["errors"])
                self.assertIn("cleanup", result["lifecycle_ns"])
                if stage == "retrieve":
                    self.assertTrue(result["samples"][0]["failed"])
                    self.assertEqual(result["summaries"], {})

    def test_partial_warm_failure_retains_samples(self):
        retriever = FakeRetriever()
        original = retriever.retrieve
        def retrieve(*args, **kwargs):
            if len(retriever.calls) == 1+len(self.workload)+2:
                raise RuntimeError("warm failure")
            return original(*args, **kwargs)
        retriever.retrieve = retrieve
        result = self.measure(retriever)
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(len(result["samples"]), 4)
        self.assertTrue(result["samples"][-1]["failed"])
        self.assertTrue(retriever.closed)

    def test_fallback_is_incomplete_even_when_retrieval_returns(self):
        issues = []
        retriever = FakeRetriever()
        original = retriever.retrieve
        def retrieve(*a, **kw):
            issues.append({"stage": "reranker_fallback", "message": "model missing"})
            return original(*a, **kw)
        retriever.retrieve = retrieve
        result = self.measure(retriever, issues=issues)
        self.assertEqual(result["status"], "incomplete")
        self.assertTrue(result["samples"][0]["degraded"])
        self.assertEqual(result["summaries"], {})
        self.assertTrue(retriever.closed)

    def test_output_drift_is_reported(self):
        retriever = FakeRetriever()
        original = retriever.retrieve
        def retrieve(*a, **kw):
            chunks = original(*a, **kw)
            if len(retriever.calls) > 1+2*len(self.workload):
                chunks[0]["score"] = .6
            return chunks
        retriever.retrieve = retrieve
        result = self.measure(retriever)
        self.assertEqual(result["status"], "incomplete")
        self.assertIn("vary", result["errors"][-1]["message"])

    def test_path_validation_preserves_protected_and_existing_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            storage, docs = root/"index", root/"docs"
            storage.mkdir()
            docs.mkdir()
            for output in (storage/"results.json", docs/"results.json"):
                with self.assertRaisesRegex(ValueError, "protected"):
                    benchmark.validate_paths(storage, output, [docs])
            output = root/"result.json"
            self.assertEqual(benchmark.validate_paths(storage, output, [docs]), (storage, output))
            output.write_text("preserved")
            with self.assertRaisesRegex(ValueError, "new file"):
                benchmark.validate_paths(storage, output, [])
            self.assertEqual(output.read_text(), "preserved")
            with self.assertRaisesRegex(ValueError, "existing"):
                benchmark.validate_paths(root/"absent", root/"new.json", [])

    def test_manifest_document_path_is_protected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/"manifest.json").write_text(json.dumps({"config": {"processed_dir": str(root/"docs")}}))
            self.assertEqual(benchmark.manifest_document_directory(root), [root/"docs"])

    def test_cli_requires_paths_and_positive_counts(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for args in ([], ["--storage", "index"], ["--output", "out.json"]):
                with self.assertRaises(SystemExit):
                    benchmark.parser().parse_args(args)
        args = benchmark.parser().parse_args(["--storage", "index", "--output", "out.json"])
        self.assertEqual((args.warmups, args.repetitions), (1, 3))
        for warmups, repetitions in ((0, 3), (1, 0), (-1, 3)):
            with self.assertRaises(ValueError):
                self.measure(FakeRetriever(), warmups=warmups, repetitions=repetitions)

    def test_failure_artifact_and_nonzero_exit_without_models(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            storage = root/"index"
            storage.mkdir()
            output = root/"failure.json"
            args = benchmark.parser().parse_args(["--storage", str(storage), "--output", str(output)])
            with patch.object(benchmark, "environment_metadata", return_value={}), \
                 contextlib.redirect_stdout(io.StringIO()):
                # A class is required by the benchmark's resource-owning subclass.
                class FailingRetriever(FakeRetriever):
                    def initialize(self):
                        raise RuntimeError("model unavailable")
                with patch("rag.core.retriever.Retriever", FailingRetriever):
                    self.assertEqual(benchmark.run(args), 1)
            artifact = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(artifact["schema_version"], "1.0")
            self.assertEqual(artifact["status"], "incomplete")
            self.assertFalse(artifact["normal_path_baseline_candidate"])
            self.assertEqual(artifact["errors"][0]["stage"], "initialization")
            self.assertIsNone(artifact["ordered_output_fingerprint"])

    def test_import_is_inert(self):
        script = """
import sys
from unittest.mock import patch
sys.dont_write_bytecode = True
with patch('pathlib.Path.mkdir', side_effect=AssertionError('write')):
    import scripts.benchmark_retrieval
assert 'rag.config' not in sys.modules
assert 'chromadb' not in sys.modules
assert 'sentence_transformers' not in sys.modules
"""
        result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
