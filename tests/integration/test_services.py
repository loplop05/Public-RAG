import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from rag.contracts import AskRequest
from rag.evaluation import _generation_metadata
from rag.generator import AnswerGenerator
from rag.retriever import Retriever
from rag.services import RAGService, IngestionService


class ServiceTests(unittest.TestCase):
    def backend(self, chunks=None):
        backend = Mock()
        backend.retrieve.return_value = chunks or []
        return backend

    def test_imports_and_construction_do_not_open_database_or_create_model_clients(self):
        with tempfile.TemporaryDirectory() as directory:
            script = """
import sys
from pathlib import Path
from unittest.mock import patch
with patch('rag.index_store.IndexReader.open', side_effect=AssertionError('database opened')):
    import web_server, ingest, evaluation
    from rag.services import RAGService, IngestionService
    from rag.retriever import Retriever
    root = Path(sys.argv[1]) / 'does-not-exist'
    RAGService(root); IngestionService(root); Retriever(root)
    assert not root.exists()
assert 'sentence_transformers' not in sys.modules
"""
            result = subprocess.run([sys.executable, "-c", script, directory], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_explicit_initialization_and_close_lifecycle(self):
        backend = self.backend()
        service = RAGService(retriever=backend)
        with self.assertRaisesRegex(RuntimeError, "Initialize"):
            service.ask(AskRequest("question"))
        service.initialize().initialize()
        backend.initialize.assert_called_once()
        service.close()
        backend.close.assert_called_once()
        with self.assertRaises(RuntimeError):
            service.export_chunks()

    def test_ask_preserves_payload_context_citations_and_source_filter(self):
        chunks = [{"id": "c1", "text": "Evidence", "source": "doc.txt", "chunk_index": 2, "search_mode": "hybrid"}]
        backend = self.backend(chunks)
        generator = Mock()
        generator.generate_answer.return_value = "Answer [S1]."
        with RAGService(retriever=backend, generator=generator) as service:
            result = service.ask(AskRequest(" Question ", k=3, source="doc.txt"))
        self.assertEqual(set(result), {"answer", "sources", "evidence", "search_mode"})
        self.assertEqual(result["answer"], "Answer [S1].")
        self.assertEqual(result["sources"][0]["id"], "S1")
        self.assertEqual(result["sources"][0]["source"], "doc.txt")
        self.assertIn("[S1]", generator.generate_answer.call_args.args[1])
        backend.retrieve.assert_called_once_with("Question", k=3, source="doc.txt", method="hybrid")
        json.dumps(result)

    def test_empty_evidence_does_not_construct_generator_or_call_api(self):
        with RAGService(retriever=self.backend()) as service:
            result = service.ask(AskRequest("question"))
            self.assertIsNone(service.generator)
        self.assertEqual(result["sources"], [])
        self.assertIn("don't have enough information", result["answer"])

    def test_blank_question_is_rejected_before_retrieval(self):
        backend = self.backend()
        with RAGService(retriever=backend) as service:
            with self.assertRaises(ValueError):
                service.ask(AskRequest(" "))
        backend.retrieve.assert_not_called()

    def test_independent_generation_clients_and_metadata(self):
        completion = SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="Answer [S1]."))])
        client = Mock()
        client.chat.completions.create.return_value = completion
        first = AnswerGenerator(api_key="test-key", client=client)
        second = AnswerGenerator(api_key="another-test-key")
        first.generate_answer("Question", "[S1]\nSource: doc\nContent:\nEvidence")
        self.assertEqual(first.get_last_generation_metadata()["attempts"], 1)
        self.assertEqual(second.get_last_generation_metadata()["attempts"], 0)
        self.assertIsNone(second.client)
        self.assertEqual(_generation_metadata(first.generate_answer)["attempts"], 1)

    def test_ingestion_service_passes_paths_and_migration_intent(self):
        service = IngestionService(Path("index"), Path("raw"), Path("processed"))
        with patch("rag.indexing.ingest", return_value={"chunks": 97}) as backend:
            self.assertEqual(service.ingest(migrate=True), {"chunks": 97})
        backend.assert_called_once_with(storage=Path("index"), raw=Path("raw"), processed=Path("processed"), migrate=True, timeout=None)

    def test_failed_refresh_retains_current_collection(self):
        backend = Retriever(Path("unused"))
        original = object()
        backend.collection = original
        with patch("rag.retriever.IndexReader.open", side_effect=RuntimeError("bad index")):
            with self.assertRaises(RuntimeError):
                backend.refresh_collection()
        self.assertIs(backend.collection, original)
