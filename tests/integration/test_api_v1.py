import json
import threading
import unittest
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unittest.mock import Mock

from api.server import create_server
from api.settings import APISettings, Credential
from dataclasses import replace
from rag.services.upload_operations import UploadOperations


class APIV1Tests(unittest.TestCase):
    def setUp(self):
        self.service = Mock()
        self.service.index_version.return_value = "generation"
        self.service.readiness.return_value = {"status": "ready", "index_version": "generation"}
        self.service.retrieve.return_value = [{"id": "a", "source": "policy.md", "text": "policy", "score": .9,
                                                "internal_path": "secret"}]
        self.service.ask.return_value = {"answer": "Policy [S1]", "evidence": self.service.retrieve.return_value,
                                         "sources": [{"id": "S1", "source": "policy.md"}]}
        self.service.export_chunks.return_value = {"total_documents": 1, "total_chunks": 1,
                                                    "documents": [{"source": "policy.md", "chunk_count": 1}]}
        self.service.query_snapshot.side_effect = lambda request, generate=False: (
            self.service.ask(request) if generate else self.service.retrieve(request), self.service.index_version())
        self.service.documents_snapshot.side_effect = lambda: (self.service.export_chunks(), self.service.index_version())
        self.server = create_server("127.0.0.1", 0, rag_service=self.service, ingestion_service=Mock(),
                                    settings=APISettings(environment="development", auth_required=False))
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def request(self, path, body=None, raw=None):
        data = raw if raw is not None else json.dumps(body).encode() if body is not None else None
        request = Request(f"http://127.0.0.1:{self.server.server_port}{path}", data=data,
                          headers={"Content-Type": "application/json"})
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response), response.headers

    def test_contracts_and_sanitization(self):
        status, result, headers = self.request("/api/v1/retrieve", {"question": "policy", "mode": "keyword", "top_k": 2})
        self.assertEqual(status, 200)
        self.assertEqual(result["api_version"], "1")
        self.assertEqual(headers["X-Request-ID"], result["request_id"])
        self.assertNotIn("internal_path", result["evidence"][0])
        self.assertEqual(len(result["evidence"][0]["document_id"]), 64)
        self.assertEqual(self.request("/api/v1/ask", {"question": "policy"})[1]["answer"], "Policy [S1]")
        self.assertEqual(self.request("/api/v1/documents")[1]["total_documents"], 1)
        self.assertEqual(self.request("/health/live")[1]["status"], "live")
        self.assertEqual(self.request("/health/ready")[1]["status"], "ready")
        self.assertEqual(self.request("/api/v1/openapi.json")[1]["openapi"], "3.1.0")

    def test_strict_validation_and_safe_failures(self):
        for payload in ([], None, {"question": 5}, {"question": ""}, {"question": "q", "top_k": True},
                        {"question": "q", "mode": "unknown"}, {"question": "q", "source": "../secret"},
                        {"question": "q", "extra": "field"}):
            status, result, _ = self.request("/api/v1/retrieve", raw=json.dumps(payload).encode())
            self.assertEqual(status, 400, result)
        self.assertEqual(self.request("/api/v1/retrieve", raw=b"{")[1]["error"]["code"], "invalid_json")
        self.service.retrieve.side_effect = RuntimeError("private C:/secret credential")
        status, result, _ = self.request("/api/v1/retrieve", {"question": "q"})
        self.assertEqual(status, 503)
        self.assertNotIn("private", json.dumps(result))

    def test_independent_client_process_and_durable_ingestion_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            self.server.settings = replace(self.server.settings, environment="production", auth_required=True,
                credentials=(Credential("external", "e" * 40, frozenset({"retrieve", "generate", "ingest"})),))
            self.server.upload_operations = UploadOperations(directory)
            self.server.document_service = Mock()
            self.server.document_service.ingest.return_value = {"generation": "new-generation"}
            code = '''
import sys
from public_rag_client import PublicRAGClient
c = PublicRAGClient(sys.argv[1], "e" * 40, retries=0)
assert c.retrieve("supplier policy")["evidence"][0]["source"] == "policy.md"
assert c.ask("supplier policy")["answer"] == "Policy [S1]"
assert c.documents()["total_documents"] == 1
a = c.ingest({"new-policy.md": b"Supplier policy"}, idempotency_key="invoice-batch-0001")
b = c.ingest({"new-policy.md": b"Supplier policy"}, idempotency_key="invoice-batch-0001")
assert a["index_version"] == b["index_version"] == "new-generation"
assert not any(name == "rag" or name.startswith("rag.") for name in sys.modules)
print("Independent HTTP retrieve, ask, documents and idempotent ingest passed")
'''
            result = subprocess.run([sys.executable, "-c", code, f"http://127.0.0.1:{self.server.server_port}"],
                                    env=dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[2] / "clients/python")),
                                    capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.server.document_service.ingest.assert_called_once()
