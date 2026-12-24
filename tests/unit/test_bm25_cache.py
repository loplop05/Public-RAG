import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

from rag.core import retriever as module


RECORDS = [
    {"id": "a", "text": "AI-101 python python 3.11", "source": "a"},
    {"id": "b", "text": "python file open safely", "source": "b"},
    {"id": "c", "text": "the and", "source": "a"},
    {"id": "d", "text": "", "source": "b"},
]


class BM25CacheTests(unittest.TestCase):
    def test_exact_scores_for_queries_orders_and_source_subsets(self):
        backend = module.Retriever()
        for records in (RECORDS, RECORDS[::-1], RECORDS[::2], [], RECORDS[2:]):
            for question in ("python AI 101 3.11", "file open", "the and", "", "unknown"):
                self.assertEqual(backend._keyword_scores(question, records), module._bm25_scores(question, records))

    def test_reuses_document_tokens_and_corpus_when_semantic_order_changes(self):
        backend = module.Retriever()
        with patch.object(module, "_tokenize", wraps=module._tokenize) as tokenize:
            backend._keyword_scores("python", RECORDS)
            corpus = backend._bm25_corpora[None][1]
            for _ in range(10):
                backend._keyword_scores("python", RECORDS[::-1])
            self.assertIs(corpus, backend._bm25_corpora[None][1])
            self.assertEqual(tokenize.call_count, len(RECORDS) + 11)

    def test_source_views_use_local_statistics_and_share_document_tokens(self):
        backend = module.Retriever()
        backend._keyword_scores("python", RECORDS)
        with patch.object(module, "_tokenize", wraps=module._tokenize) as tokenize:
            subset = RECORDS[::2]
            actual = backend._keyword_scores("python", subset, "a")
            self.assertEqual(tokenize.call_count, 1)
        self.assertEqual(actual, module._bm25_scores("python", subset))
        self.assertNotEqual(actual[0], backend._keyword_scores("python", RECORDS)[0])

    def test_instance_generation_and_close_isolation(self):
        first, second = module.Retriever(), module.Retriever()
        first._keyword_scores("python", RECORDS)
        self.assertFalse(second._bm25_documents)
        reader = Mock()
        first._reader_factory = Mock(return_value=reader)
        first.refresh_collection()
        self.assertFalse(first._bm25_documents)
        first._keyword_scores("python", [dict(RECORDS[0], text="changed generation")])
        first.close()
        self.assertFalse(first._bm25_corpora)
        self.assertFalse(first._bm25_documents)
        reader.close.assert_called_once()

    def test_failed_refresh_retains_previous_cache(self):
        backend = module.Retriever()
        backend._keyword_scores("python", RECORDS)
        corpus = backend._bm25_corpora[None]
        backend._reader_factory = Mock(return_value=Mock(open=Mock(side_effect=RuntimeError("failed"))))
        with self.assertRaises(RuntimeError):
            backend.refresh_collection()
        self.assertIs(corpus, backend._bm25_corpora[None])

    def test_concurrent_scoring_builds_one_corpus(self):
        backend = module.Retriever()
        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(lambda _: backend._keyword_scores("python", RECORDS), range(32)))
        self.assertTrue(all(result == module._bm25_scores("python", RECORDS) for result in results))
        self.assertEqual(len(backend._bm25_corpora), 1)
        self.assertEqual(len(backend._bm25_documents), 4)
