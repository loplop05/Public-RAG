import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from rag.core.retriever import Retriever
from rag.infrastructure.embeddings import SentenceTransformerEmbeddings
from rag.infrastructure.reranker import CrossEncoderReranker


class InfrastructureAdapterTests(unittest.TestCase):
    def test_core_retrieval_runs_entirely_with_injected_ports(self):
        collection = Mock()
        collection.count.return_value = 1
        collection.query.return_value = {
            "ids": [["chunk"]], "documents": [["fact evidence"]],
            "metadatas": [[{"source": "doc.txt", "chunk_index": 0}]], "distances": [[0.0]],
        }
        reader = Mock()
        reader.open.return_value = collection
        embeddings, reranker = Mock(), Mock()
        embeddings.encode.return_value.tolist.return_value = [1.0, 0.0]
        reranker.predict.return_value = [2.0]
        backend = Retriever(Path("unused"), reader_factory=Mock(return_value=reader),
                            embedding_factory=Mock(return_value=embeddings),
                            reranker_factory=Mock(return_value=reranker))
        try:
            backend.initialize()
            result = backend.retrieve("fact")
            self.assertEqual(result[0]["id"], "chunk")
            self.assertEqual(result[0]["source"], "doc.txt")
            embeddings.encode.assert_called_once_with("fact", normalize_embeddings=True)
            reranker.predict.assert_called_once_with([("fact", "fact evidence")], show_progress_bar=False)
        finally:
            backend.close()
        reader.close.assert_called_once()

    def test_embedding_adapter_is_lazy_and_preserves_encode_options(self):
        model = Mock()
        factory = Mock(return_value=model)
        module = types.ModuleType("sentence_transformers")
        module.SentenceTransformer = factory
        with patch.dict(sys.modules, {"sentence_transformers": module}):
            adapter = SentenceTransformerEmbeddings("test-model")
            factory.assert_not_called()
            self.assertIs(adapter.encode(["text"], normalize_embeddings=True), model.encode.return_value)
            adapter.encode("question", normalize_embeddings=True)
        factory.assert_called_once_with("test-model")
        self.assertEqual(model.encode.call_count, 2)
        model.encode.assert_any_call(["text"], normalize_embeddings=True)
        model.encode.assert_any_call("question", normalize_embeddings=True)

    def test_reranker_adapter_is_lazy_and_preserves_prediction_options(self):
        model = Mock()
        factory = Mock(return_value=model)
        module = types.ModuleType("sentence_transformers")
        module.CrossEncoder = factory
        pairs = [("question", "evidence")]
        with patch.dict(sys.modules, {"sentence_transformers": module}):
            adapter = CrossEncoderReranker("test-reranker")
            factory.assert_not_called()
            self.assertIs(adapter.predict(pairs, show_progress_bar=False), model.predict.return_value)
        factory.assert_called_once_with("test-reranker")
        model.predict.assert_called_once_with(pairs, show_progress_bar=False)
