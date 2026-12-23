import importlib
import io
import json
import runpy
import subprocess
import sys
import tempfile
import unittest
import warnings
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import evaluation as cli
from rag import evaluation as legacy
from rag.services import RAGService
from tests.regression.evaluation_scenarios import MockGenerator, synthetic_retriever


class EvaluationInterfaceTests(unittest.TestCase):
    def retrieval_report(self):
        retrieve, _ = synthetic_retriever(legacy.EVAL_CASES)
        return legacy.run_evaluation(retrieve)

    def service_stub(self, report):
        service = MagicMock()
        service.initialize.return_value = service
        service.__enter__.return_value = service
        service.evaluate.return_value = report
        service.last_evaluation_run = {"run_id": "test-run"}
        return service

    def test_cli_help_and_supported_flags_do_not_initialize_service(self):
        output = io.StringIO()
        with patch("rag.services.RAGService") as service, redirect_stdout(output):
            with self.assertRaises(SystemExit) as exit_status:
                cli.main(["--help"])
        self.assertEqual(exit_status.exception.code, 0)
        service.assert_not_called()
        for flag in ("--full", "--limit", "--list-runs", "--show-failures", "--compare", "--top", "--history-path"):
            self.assertIn(flag, output.getvalue())

    def test_cli_retrieval_and_mocked_full_answer_paths_preserve_service_arguments(self):
        full = {"passed": 2, "total": 2, "needs_review": 0, "term_completeness_percentage": 100,
                "citation_validity_percentage": 100, "list_completeness_percentage": 100,
                "unsupported_claims": 0, "truncated_responses": 0, "cache_hits": 0, "api_calls": 2}
        for arguments, report, expected in (
            (["--history-path", "isolated-history.jsonl"], self.retrieval_report(), {"history_path": "isolated-history.jsonl"}),
            (["--full", "--limit", "2", "--history-path", "isolated-history.jsonl"], full,
             {"full": True, "limit": 2, "history_path": "isolated-history.jsonl"}),
        ):
            with self.subTest(arguments=arguments):
                service = self.service_stub(report)
                output = io.StringIO()
                with patch("rag.services.RAGService", return_value=service), redirect_stdout(output):
                    self.assertIs(cli.main(arguments), report)
                service.evaluate.assert_called_once_with(**expected)
                service.close.assert_called_once()
                self.assertIn("Run ID: test-run", output.getvalue())

    def test_cli_history_list_failures_and_compare_use_isolated_jsonl(self):
        runs = [{"run_id": name, "timestamp": "fixed", "type": "retrieval",
                 "metrics": {"passed": passed, "total": 74, "precision_percentage": precision},
                 "results": [{"question": "Q", "expected_source": "doc.txt", "passed": False}]}
                for name, passed, precision in (("run-a", 72, 20), ("run-b", 73, 25))]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.jsonl"
            path.write_text("\n".join(json.dumps(run) for run in runs) + "\n", encoding="utf-8")
            output = io.StringIO()
            with patch("rag.services.RAGService") as service, redirect_stdout(output):
                actual = cli.main(["--list-runs", "--show-failures", "--compare", "0", "run-b", "--top", "1", "--history-path", str(path)])
            self.assertEqual(actual, runs)
            service.assert_not_called()
            self.assertIn("0: run-a", output.getvalue())
            self.assertIn("2x | doc.txt | Q", output.getvalue())
            self.assertIn("precision_percentage: 20 -> 25 (delta 5)", output.getvalue())

    def test_module_entry_point_keeps_report_output_and_context_lifecycle(self):
        report = self.retrieval_report()
        service = self.service_stub(report)
        output = io.StringIO()
        original_class = type(sys.modules["__main__"])
        with patch("rag.services.RAGService", return_value=service), redirect_stdout(output), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            runpy.run_module("rag.evaluation", run_name="__main__")
        service.evaluate.assert_called_once_with(record=False)
        service.__exit__.assert_called_once()
        self.assertIn(f"Evidence checks passed: {report['passed']}/{report['total']}", output.getvalue())
        self.assertIn("CHECK:", output.getvalue())
        self.assertIs(type(sys.modules["__main__"]), original_class)

    def test_full_service_evaluation_uses_injected_generation_metadata_and_cache(self):
        cases = legacy.EVAL_CASES
        mapping = {case["question"]: index for index, case in enumerate(cases)}
        backend = Mock()
        backend.retrieve.side_effect = lambda question, k: [{"id": str(mapping[question]), "text": "evidence", "source": "doc.txt"}]
        generator = MockGenerator(cases)
        generator.generate_answer = generator.generate
        generator.close = Mock()
        with tempfile.TemporaryDirectory() as directory, patch("rag.evaluation.time.sleep"):
            with RAGService(Path(directory), retriever=backend, generator=generator) as service:
                first = service.evaluate(full=True, limit=2, record=False)
                second = service.evaluate(full=True, limit=2, record=False)
                self.assertEqual(first["results"][1]["generation_attempts"], 2)
                self.assertEqual(second["api_calls"], 0)
                self.assertEqual(second["cache_hits"], 2)
                self.assertTrue((Path(directory) / "answer_evaluation_cache.json").is_file())
                self.assertFalse((Path(directory) / "evaluation_history.jsonl").exists())

    def test_layer_import_orders_do_not_initialize_database_models_or_files(self):
        names = ["dataset", "metrics", "cache", "retrieval", "answer", "history"]
        script = """
import importlib, io, os, sys
from unittest.mock import patch
sys.dont_write_bytecode = True
real_open, real_os_open = open, os.open
def read_only(file, mode='r', *args, **kwargs):
    assert not any(flag in mode for flag in ('w', 'a', 'x', '+')), 'filesystem write during import'
    return real_open(file, mode, *args, **kwargs)
def read_only_os(file, flags, *args, **kwargs):
    assert not flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
    return real_os_open(file, flags, *args, **kwargs)
with patch('builtins.open', side_effect=read_only), patch('io.open', side_effect=read_only), patch('os.open', side_effect=read_only_os), patch('pathlib.Path.mkdir', side_effect=AssertionError('mkdir')), patch('os.makedirs', side_effect=AssertionError('makedirs')):
    for name in sys.argv[1:]:
        importlib.import_module('rag.evaluation_layer.' + name)
    import rag.evaluation, evaluation
assert 'chromadb' not in sys.modules
assert 'sentence_transformers' not in sys.modules
assert 'openai' not in sys.modules
"""
        for order in (names, names[::-1]):
            result = subprocess.run([sys.executable, "-c", script, *order], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
