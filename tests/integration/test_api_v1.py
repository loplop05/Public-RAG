import json
import threading
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unittest.mock import Mock

from api.server import create_server


class APIV1Tests(unittest.TestCase):
    def setUp(self):
        self.service = Mock()
        self.service.index_version.return_value = "generation"
        self.service.retrieve.return_value = [{"id": "a", "source": "policy.md", "text": "policy", "score": .9,
                                                "internal_path": "secret"}]
        self.service.ask.return_value = {"answer": "Policy [S1]", "evidence": self.service.retrieve.return_value,
                                         "sources": [{"id": "S1", "source": "policy.md"}]}
        self.service.export_chunks.return_value = {"total_documents": 1, "total_chunks": 1,
                                                    "documents": [{"source": "policy.md", "chunk_count": 1}]}
        self.server = create_server("127.0.0.1", 0, rag_service=self.service, ingestion_service=Mock())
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
