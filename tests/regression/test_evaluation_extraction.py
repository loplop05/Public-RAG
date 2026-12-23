import importlib
import inspect
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from rag import evaluation as legacy
from rag.evaluation_layer import dataset, metrics, retrieval, answer, history, cache
from tests.regression.evaluation_scenarios import digest, synthetic_retriever, full_reports


GOLDEN = json.loads((Path(__file__).parent / "fixtures/evaluation-extraction.json").read_text(encoding="utf-8"))


class EvaluationExtractionTests(unittest.TestCase):
    def test_dataset_has_one_authoritative_identity_and_matches_pre_extraction_bytes(self):
        self.assertEqual(len(dataset.EVAL_CASES), 74)
        self.assertEqual(digest(dataset.EVAL_CASES), GOLDEN["dataset_sha256"])
        for module in (legacy, retrieval, answer):
            self.assertIs(module.EVAL_CASES, dataset.EVAL_CASES)

    def test_all_legacy_functions_keep_signatures_and_canonical_identity(self):
        for name, signature in GOLDEN["signatures"].items():
            with self.subTest(function=name):
                function = getattr(legacy, name)
                self.assertEqual(str(inspect.signature(function)), signature)
                owner = importlib.import_module(function.__module__)
                self.assertIs(getattr(owner, name), function)

    def test_deterministic_retrieval_report_matches_original_and_keeps_two_calls_per_case(self):
        retrieve, calls = synthetic_retriever(dataset.EVAL_CASES)
        report = retrieval.run_evaluation(retrieve)
        self.assertEqual(digest(report), GOLDEN["retrieval_report_sha256"])
        self.assertEqual(calls, [(case["question"], k) for case in dataset.EVAL_CASES for k in (5, 1000)])
        self.assertEqual(len(calls), 148)

    def test_full_answer_reports_cache_calls_retry_timing_and_metadata_match_original(self):
        with tempfile.TemporaryDirectory() as directory:
            result = full_reports(legacy, directory)
        self.assertEqual(digest(result), GOLDEN["full_reports_sha256"])
        first, second = result["reports"]
        self.assertFalse(first["results"][5]["valid_citations"])
        self.assertTrue(first["results"][3]["truncated"])
        self.assertEqual(first["results"][1]["generation_attempts"], 2)
        self.assertTrue(second["results"][1]["cached"])
        self.assertGreater(second["cache_hits"], 0)
        self.assertEqual(second["api_calls"], 0)
        self.assertIn(0.5, result["sleeps"])
        self.assertIn(0.125, result["sleeps"])

    def test_legacy_dataset_settings_and_paths_rebind_all_consumers_and_restore(self):
        original = dataset.EVAL_CASES
        cases = [{"question": "Q", "source": "doc.txt", "terms": ["fact"], "answer": "fact"}]
        retrieve = lambda question, k: [{"id": "one", "source": "doc.txt", "text": "fact"}]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "default-cache.json"
            with patch.multiple(legacy, EVAL_CASES=cases, RAG_TOP_K=7, FULL_EVAL_CACHE_PATH=path,
                                FULL_EVAL_DELAY=0, FULL_EVAL_RETRIES=0):
                self.assertIs(retrieval.EVAL_CASES, cases)
                self.assertIs(answer.EVAL_CASES, cases)
                self.assertIs(dataset.EVAL_CASES, cases)
                self.assertEqual(history.RAG_TOP_K, 7)
                self.assertEqual(retrieval.run_evaluation(retrieve)["k"], 7)
                report = answer.run_answer_evaluation(retrieve, lambda chunks: "context", lambda q, c: "fact [S1].", model="test")
                self.assertEqual((report["total"], report["passed"], report["k"]), (1, 1, 7))
                self.assertTrue(path.is_file())
        self.assertIs(dataset.EVAL_CASES, original)
        self.assertIs(answer.EVAL_CASES, original)
        self.assertIs(retrieval.EVAL_CASES, original)

    def test_legacy_metric_and_cache_helper_patches_reach_canonical_call_sites(self):
        cases = [{"question": "Q", "source": "doc.txt", "terms": ["fact"], "answer": "fact"}]
        retrieve = lambda question, k: [{"id": "one", "source": "doc.txt", "text": "fact"}]
        original = metrics.precision_at_k
        with patch.object(legacy, "EVAL_CASES", cases), patch.object(legacy, "precision_at_k", return_value=0.1234) as precision:
            self.assertIs(retrieval.precision_at_k, precision)
            self.assertEqual(legacy.run_evaluation(retrieve)["precision_percentage"], 12.34)
        self.assertIs(metrics.precision_at_k, original)
        with tempfile.TemporaryDirectory() as directory, patch.object(legacy, "EVAL_CASES", cases):
            with patch.object(legacy, "_call_with_backoff", return_value="fact [S1].") as generate:
                callback = Mock(side_effect=AssertionError("callback bypassed by patched helper"))
                result = answer.run_answer_evaluation(retrieve, lambda chunks: "context", callback,
                            cache_path=Path(directory) / "answers.json", model="test", delay=0, retries=2)
                self.assertEqual(result["passed"], 1)
                generate.assert_called_once_with(callback, "Q", "context", 2)
                callback.assert_not_called()

    def test_metric_edge_cases_preserve_duplicate_denominators_none_and_exceptions(self):
        self.assertEqual(metrics.precision_at_k(["x", "x"], ["x"], 5), 0.4)
        self.assertEqual(metrics.precision_at_k([], [], 5), 0)
        self.assertEqual(metrics.context_precision(["x", "x"], ["x"]), 0.5)
        self.assertEqual(metrics.recall_at_k(["x", "x"], ["x"], 5), 1)
        self.assertEqual(metrics.recall_at_k(["x", "y"], ["x", "y"], -1), 0.5)
        self.assertIsNone(metrics.recall_at_k([], [], 0))
        self.assertIsNone(metrics.context_precision([], ["x"]))
        self.assertIsNone(metrics.context_precision(["x"], []))
        self.assertIsNone(metrics.r_precision_at_k(["x"], [], 5))
        self.assertIsNone(metrics.r_precision_at_k(["x"], ["x"], 0))
        self.assertEqual(metrics.r_precision_at_k(["x"], ["x"], 5), 1)
        self.assertEqual(metrics.reciprocal_rank(["noise", "x"], ["x"]), 0.5)
        self.assertEqual(metrics.reciprocal_rank([], []), 0)
        for k in (0, -1):
            with self.assertRaisesRegex(ValueError, "k must be at least 1"):
                metrics.precision_at_k([], [], k)
        with self.assertRaises(TypeError):
            metrics.precision_at_k([], [], None)
        self.assertIsNone(metrics._f1_score(0, 0))
        self.assertIsNone(metrics._f1_score(None, 1))
        self.assertAlmostEqual(metrics._f1_score(0.2, 0.5), 2 / 7)
        self.assertIsNone(metrics._percentage(None))
        self.assertEqual(metrics._percentage(0.123456), 12.35)
        self.assertIsNone(metrics._percentage_from_count(1, 0))
        self.assertEqual(metrics._percentage_from_count(1, 3), 33.33)

    def test_cache_key_and_json_invalid_cache_and_atomic_replacement_are_unchanged(self):
        self.assertEqual(list(cache._answer_cache_key("test-model", "Question", "Context")), GOLDEN["cache_key_vector"])
        self.assertEqual(cache._answer_cache_key(None, "Q", "C"), cache._answer_cache_key("", "Q", "C"))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested/answers.json"
            self.assertEqual(cache._load_answer_cache(path), {})
            cache._save_answer_cache(path, {"key": {"answer": "value"}})
            self.assertFalse(path.with_suffix(".json.tmp").exists())
            self.assertEqual(cache._load_answer_cache(path), {"key": {"answer": "value"}})
            for value in ("invalid json", "[]", '"string"'):
                path.write_text(value, encoding="utf-8")
                self.assertEqual(cache._load_answer_cache(path), {})
        with patch.object(cache.Path, "read_text", side_effect=OSError("unreadable")):
            self.assertEqual(cache._load_answer_cache("unused"), {})

    def test_rate_limit_retries_and_non_retry_failures_keep_timing(self):
        provider = Mock(side_effect=[RuntimeError("429"), RuntimeError("429"), "answer"])
        with patch("rag.evaluation.time.sleep") as sleep:
            self.assertEqual(answer._call_with_backoff(provider, "Q", "C", 2), "answer")
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [0.5, 1.0])
        with patch("rag.evaluation.time.sleep") as sleep:
            with self.assertRaisesRegex(RuntimeError, "ordinary error"):
                answer._call_with_backoff(Mock(side_effect=RuntimeError("ordinary error")), "Q", "C", 2)
            sleep.assert_not_called()
        self.assertTrue(answer._is_rate_limit_error(SimpleNamespace(status_code=429)))
        self.assertTrue(answer._is_rate_limit_error(SimpleNamespace(response=SimpleNamespace(status_code=429))))

    def test_history_default_paths_clock_ids_jsonl_sorting_and_comparison(self):
        report = {"k": 5, "total": 1, "passed": 0, "precision_percentage": 20.0,
                  "quality_explanation": "not persisted", "results": [{"question": "Q", "expected_source": "doc.txt", "passed": False}]}
        clock = Mock()
        clock.now.return_value.isoformat.return_value = "2026-12-24T00:00:00+00:00"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested/history.jsonl"
            with patch.multiple(legacy, EVALUATION_HISTORY_PATH=path, datetime=clock,
                                uuid4=lambda: SimpleNamespace(hex="0123456789abcdef" * 2),
                                _runtime_evaluation_config=lambda k: {"k": k}):
                entry = legacy.record_evaluation_run(report)
                self.assertEqual(entry["run_id"], "0123456789ab")
                self.assertEqual(entry["timestamp"], "2026-12-24T00:00:00+00:00")
                self.assertEqual(entry["config"], {"k": 5})
                self.assertNotIn("quality_explanation", entry["metrics"])
                self.assertTrue(path.read_text().endswith("\n"))
                self.assertEqual(json.loads(path.read_text()), entry)
                with path.open("a", encoding="utf-8") as file:
                    file.write('invalid\n[]\n42\n')
                self.assertEqual(legacy.load_evaluation_history(), [entry])
            self.assertEqual(history.load_evaluation_history(Path(directory) / "missing"), [])
        other = {**entry, "run_id": "other", "metrics": {"precision_percentage": 40.0}}
        self.assertEqual(history._select_history_run([entry, other], "1"), (1, other))
        self.assertEqual(history._select_history_run([entry, other], "other"), (1, other))
        with self.assertRaisesRegex(ValueError, "Evaluation run not found"):
            history._select_history_run([], "missing")
        self.assertEqual(history.summarize_failures([entry, other])[0]["run_ids"], [entry["run_id"], "other"])
        delta = history.compare_evaluation_runs(entry, other)
        self.assertEqual(delta["precision_percentage"]["delta"], 20)
        self.assertIsNone(delta["recall_percentage"]["delta"])

    def test_generation_metadata_prefers_bound_instance_and_retains_module_fallback(self):
        generator = SimpleNamespace(get_last_generation_metadata=lambda: {"truncated": True})
        callback = SimpleNamespace(__self__=generator)
        self.assertEqual(answer._generation_metadata(callback), {"truncated": True})
        module = SimpleNamespace(LAST_GENERATION_METADATA={"attempts": 2})
        with patch.dict(legacy.sys.modules, {"evaluation_mock_provider": module}):
            callback = SimpleNamespace(__module__="evaluation_mock_provider")
            self.assertEqual(answer._generation_metadata(callback), {"attempts": 2})
            module.get_last_generation_metadata = lambda: {"attempts": 3}
            self.assertEqual(answer._generation_metadata(callback), {"attempts": 3})
        self.assertEqual(answer._generation_metadata(SimpleNamespace(__module__="missing-provider")), {})
