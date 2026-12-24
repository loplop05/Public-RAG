import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from api.execution import Operations
from api.observability import Metrics, REQUEST_ID
from rag.models import AskRequest
from rag.services import RAGService


class ObservabilityTests(unittest.TestCase):
    def test_request_context_and_bounded_metrics(self):
        metrics = Metrics()
        operations = Operations(1, 1)
        token = REQUEST_ID.set("trace-001")
        try:
            with self.assertLogs("public_rag", level="INFO") as logs:
                operations.run(metrics.event, "retrieval", elapsed_ns=100, success=True, cold=True,
                               query="sensitive text", api_key="secret")
                for index in range(100):
                    metrics.request("GET", f"/unknown/{index}?secret", 404, 20)
            serialized = "\n".join(logs.output)
            self.assertNotIn("sensitive", serialized)
            self.assertNotIn("secret", serialized)
            self.assertIn('"request_id":"trace-001"', serialized)
            snapshot = metrics.snapshot()
            self.assertEqual(snapshot["requests"], {"GET other": 100})
            self.assertEqual(snapshot["events"]["retrieval"], 1)
            self.assertEqual(snapshot["durations"]["retrieval_cold"]["first_ns"], 100)
        finally:
            REQUEST_ID.reset(token)
            operations.close()

    def test_readiness_requires_prepared_dependencies_and_no_paid_client(self):
        backend = Mock()
        backend._reader = SimpleNamespace(generation="test-generation")
        backend.retrieve.return_value = []
        events = []
        with RAGService(retriever=backend, observer=lambda name, **fields: events.append((name, fields))) as service:
            with self.assertRaises(RuntimeError):
                service.readiness()
            service.prepare()
            service.prepare()
            backend.prepare.assert_called_once_with()
            self.assertEqual(service.readiness()["dependencies"]["embedding"], "prepared")
            self.assertIsNone(service.generator)
            service.retrieve(AskRequest("private query"))
            service.retrieve(AskRequest("private query"))
        retrievals = [fields for name, fields in events if name == "retrieval"]
        self.assertEqual([fields["cold"] for fields in retrievals], [True, False])
        self.assertNotIn("private query", str(events))
