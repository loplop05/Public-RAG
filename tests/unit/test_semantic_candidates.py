import unittest
from unittest.mock import Mock, patch
from rag.core import retriever as module
from tests.unit.test_config import load_config


class SemanticCandidateTests(unittest.TestCase):
    def backend(self, count=97, limit=20):
        backend = module.Retriever(semantic_candidate_limit=limit)
        backend.collection = Mock()
        backend.collection.count.return_value = count
        backend.collection.query.return_value = {"ids": [[]]}
        backend._model = Mock()
        backend._model.encode.return_value.tolist.return_value = [1.0]
        return backend

    def test_safe_default_and_invalid_configuration(self):
        self.assertEqual(load_config().SEMANTIC_CANDIDATE_LIMIT, 0)
        for value in (-1, True, 1.5, "20"):
            with self.assertRaises(ValueError):
                module.Retriever(semantic_candidate_limit=value)
        for value in ("-1", "bad"):
            with self.assertRaises(ValueError):
                load_config({"RAG_SEMANTIC_CANDIDATE_LIMIT": value})

    def test_semantic_and_hybrid_budget_preserves_source_filter(self):
        backend = self.backend()
        for mode in ("semantic", "hybrid"):
            backend._load_records("fact question", mode, "a.txt", 5)
            options = backend.collection.query.call_args.kwargs
            self.assertEqual(options["n_results"], 20)
            self.assertEqual(options["where"], {"source": "a.txt"})

    def test_exhaustive_fallback_for_comprehensive_large_k_or_zero_limit(self):
        for question, k, limit in (("list all facts", 5, 20), ("fact", 1000, 20), ("fact", 5, 0), ("fact", 21, 20)):
            backend = self.backend(limit=limit)
            backend._load_records(question, "hybrid", None, k)
            self.assertEqual(backend.collection.query.call_args.kwargs["n_results"], 97)

    def test_rerank_pool_small_and_empty_collections(self):
        backend = self.backend(count=3, limit=1)
        backend._load_records("fact", "semantic", None, 1)
        self.assertEqual(backend.collection.query.call_args.kwargs["n_results"], 3)
        backend.collection.count.return_value = 0
        backend.collection.query.reset_mock()
        self.assertEqual(backend._load_records("fact", "semantic", None), [])
        backend.collection.query.assert_not_called()

    def test_keyword_path_does_not_use_candidate_limit(self):
        backend = self.backend()
        backend.collection.get.return_value = {"ids": []}
        backend._load_records("fact", "keyword", "a", 5)
        backend.collection.get.assert_called_once_with(include=["documents", "metadatas"], where={"source": "a"})
        backend.collection.query.assert_not_called()
