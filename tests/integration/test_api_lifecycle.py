import unittest
from unittest.mock import Mock

from api.server import create_server
from api.settings import APISettings
from rag.models import AskRequest
from rag.services import RAGService


class APILifecycleTests(unittest.TestCase):
    def test_server_owns_initialization_and_closes_once(self):
        service = Mock()
        server = create_server(port=0, rag_service=service, ingestion_service=Mock(),
                               settings=APISettings(environment="development", auth_required=False))
        service.initialize.assert_called_once_with()
        server.server_close()
        server.server_close()
        service.close.assert_called_once_with()

    def test_retrieve_reuses_owned_backend_and_never_initializes_generator(self):
        backend = Mock()
        backend.retrieve.return_value = [{"id": "chunk"}]
        with RAGService(retriever=backend) as service:
            service.initialize()
            self.assertEqual(service.retrieve(AskRequest("supplier policy", 3, "policy.md", "keyword")), [{"id": "chunk"}])
            backend.initialize.assert_called_once_with()
            backend.retrieve.assert_called_once_with("supplier policy", k=3, source="policy.md", method="keyword")
            self.assertIsNone(service.generator)
        with self.assertRaises(RuntimeError):
            service.retrieve(AskRequest("after shutdown"))
