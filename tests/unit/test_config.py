import ast
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dotenv import dotenv_values


ROOT = Path(__file__).resolve().parents[2]


def load_config(environment=None):
    """Evaluate settings independently of the developer's .env and imports."""
    spec = importlib.util.spec_from_file_location("isolated_config", ROOT / "rag/config.py")
    module = importlib.util.module_from_spec(spec)
    with patch.dict(os.environ, environment or {}, clear=True), patch("dotenv.load_dotenv"):
        spec.loader.exec_module(module)
    return module


class ConfigurationTests(unittest.TestCase):
    def test_original_defaults(self):
        config = load_config()
        expected = {
            "MODEL_NAME": "sentence-transformers/all-MiniLM-L6-v2",
            "CHUNK_SIZE": 180, "OVERLAP": 30,
            "COLLECTION_NAME": "rag_documents_v1",
            "RAG_TOP_K": 5, "RAG_MIN_SCORE": 0.3,
            "RAG_COMPREHENSIVE_MIN_SCORE": 0.2,
            "DEFAULT_SEARCH_MODE": "hybrid", "HYBRID_SEMANTIC_WEIGHT": 0.65,
            "RERANK_ENABLED": True,
            "RERANK_MODEL_NAME": "cross-encoder/ms-marco-MiniLM-L-6-v2",
            "RERANK_CANDIDATES": 10, "MAX_CHUNKS_PER_SOURCE": 3,
            "RERANK_MIN_SCORE": None, "RERANK_RELATIVE_CUTOFF": 2.0,
            "MODEL": "gpt-4o-mini", "MAX_OUTPUT_TOKENS": 512,
            "RETRY_MAX_OUTPUT_TOKENS": 2048, "TEMPERATURE": 0.2,
            "API_KEY": "", "BASE_URL": "",
            "FULL_EVAL_DELAY": 0.25, "FULL_EVAL_RETRIES": 2,
        }
        for name, value in expected.items():
            with self.subTest(setting=name):
                self.assertEqual(getattr(config, name), value)
        self.assertEqual(config.RAW_DOCS, ROOT / "data/raw")
        self.assertEqual(config.PROCESSED_DOCS, ROOT / "data/processed")
        self.assertEqual(config.STORAGE_DIR, ROOT / "storage")
        self.assertEqual(config.FULL_EVAL_CACHE_PATH, ROOT / "storage/answer_evaluation_cache.json")
        self.assertEqual(config.EVALUATION_HISTORY_PATH, ROOT / "storage/evaluation_history.jsonl")

    def test_overrides_and_original_clamps(self):
        config = load_config({
            "EMBEDDING_MODEL": "local-model", "RAG_COLLECTION": "other",
            "RAG_CHUNK_SIZE": "240", "RAG_CHUNK_OVERLAP": "40",
            "RAG_SEARCH_MODE": " SEMANTIC ", "RAG_RERANK_ENABLED": "off",
            "RAG_RERANK_CANDIDATES": "0", "RAG_MAX_CHUNKS_PER_SOURCE": "-1",
            "RAG_RERANK_MIN_SCORE": "-2.5", "RAG_RERANK_RELATIVE_CUTOFF": "-1",
            "OPENAI_MAX_OUTPUT_TOKENS": "3000", "OPENAI_RETRY_MAX_OUTPUT_TOKENS": "100",
            "RAG_FULL_EVAL_DELAY": "-1", "RAG_FULL_EVAL_RETRIES": "-1",
        })
        self.assertEqual((config.MODEL_NAME, config.COLLECTION_NAME), ("local-model", "other"))
        self.assertEqual((config.CHUNK_SIZE, config.OVERLAP), (240, 40))
        self.assertEqual(config.DEFAULT_SEARCH_MODE, "semantic")
        self.assertFalse(config.RERANK_ENABLED)
        self.assertEqual(config.RERANK_CANDIDATES, 1)
        self.assertEqual(config.MAX_CHUNKS_PER_SOURCE, 0)
        self.assertEqual(config.RERANK_MIN_SCORE, -2.5)
        self.assertEqual(config.RERANK_RELATIVE_CUTOFF, 0)
        self.assertEqual(config.RETRY_MAX_OUTPUT_TOKENS, 3000)
        self.assertEqual((config.FULL_EVAL_DELAY, config.FULL_EVAL_RETRIES), (0, 0))

    def test_paths_do_not_depend_on_working_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            config = load_config({"RAG_DOCS_DIR": "uploads", "RAG_PROCESSED_DIR": "", "RAG_STORAGE_DIR": directory})
            self.assertEqual(config.RAW_DOCS, ROOT / "uploads")
            self.assertEqual(config.PROCESSED_DOCS, ROOT / "data/processed")
            self.assertEqual(config.STORAGE_DIR, Path(directory))
            self.assertEqual(config.DB_PATH, str(Path(directory) / "chroma"))

    def test_invalid_retrieval_settings_keep_validation(self):
        for name, value in (
            ("RAG_TOP_K", "0"), ("RAG_TOP_K", "bad"),
            ("RAG_MIN_SCORE", "nan"), ("RAG_MIN_SCORE", "1.1"),
            ("RAG_COMPREHENSIVE_MIN_SCORE", "-0.1"),
            ("RAG_HYBRID_SEMANTIC_WEIGHT", "2"),
        ):
            with self.subTest(setting=name, value=value), self.assertRaisesRegex(ValueError, name):
                load_config({name: value})

    def test_dotenv_is_root_relative_and_does_not_override_environment(self):
        spec = importlib.util.spec_from_file_location("isolated_config", ROOT / "rag/config.py")
        config = importlib.util.module_from_spec(spec)
        from dotenv import load_dotenv
        with tempfile.TemporaryDirectory() as directory:
            env_file = Path(directory) / ".env"
            env_file.write_text("RAG_TOP_K=9\nRAG_CHUNK_SIZE=220\n", encoding="utf-8")
            def load_test_env(**kwargs):
                self.assertEqual(kwargs, {"dotenv_path": ROOT / ".env"})
                return load_dotenv(env_file)
            with patch.dict(os.environ, {"RAG_TOP_K": "7"}, clear=True), patch("dotenv.load_dotenv", side_effect=load_test_env):
                spec.loader.exec_module(config)
        self.assertEqual(config.RAG_TOP_K, 7)
        self.assertEqual(config.CHUNK_SIZE, 220)

    def test_example_covers_all_application_environment_variables(self):
        names = set()
        for path in [ROOT / "ingest.py", ROOT / "web_server.py", *(ROOT / "rag").rglob("*.py"), *(ROOT / "api").rglob("*.py")]:
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
                    function = node.func
                    if (isinstance(function, ast.Attribute) and function.attr == "getenv") or (isinstance(function, ast.Name) and function.id in {"_positive_int", "_bounded_float", "resolve_project_path"}):
                        names.add(node.args[0].value)
        example = dotenv_values(ROOT / ".env.example")
        self.assertEqual(set(example), names)
        self.assertEqual(example["OPENAI_API_KEY"], "your_openai_api_key_here")
        self.assertEqual(example["OPENAI_BASE_URL"], "")
