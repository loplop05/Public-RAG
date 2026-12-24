from dataclasses import replace
import io
import json
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from api.server import create_server
from api.settings import APISettings, Credential
from api.execution import Operations
from api.errors import APIError
from rag.services.document_service import validate_documents, DocumentService, DocumentError


KEY = "r" * 40
ADMIN = "a" * 40


class APISecurityTests(unittest.TestCase):
    def setUp(self):
        self.service = Mock()
        self.service.index_version.return_value = "generation"
        self.service.retrieve.return_value = []
        self.service.export_chunks.return_value = {"total_documents": 0, "total_chunks": 0, "documents": []}
        self.service.query_snapshot.side_effect = lambda request, generate=False: (
            self.service.ask(request) if generate else self.service.retrieve(request), self.service.index_version())
        self.service.documents_snapshot.side_effect = lambda: (self.service.export_chunks(), self.service.index_version())
        self.settings = APISettings(credentials=(Credential("reader", KEY, frozenset({"retrieve"})),
                                                Credential("admin", ADMIN, frozenset({"retrieve", "generate", "ingest", "admin"}))))
        self.server = create_server("127.0.0.1", 0, rag_service=self.service, ingestion_service=Mock(), settings=self.settings)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def request(self, path, data=None, key=None, headers=None, method=None):
        merged = {"Content-Type": "application/json"}
        if key:
            merged["X-API-Key"] = key
        merged.update(headers or {})
        request = Request(f"http://127.0.0.1:{self.server.server_port}" + path, data=data, headers=merged, method=method)
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            body = response.read()
            return response.status, json.loads(body) if body else None

    def test_auth_permissions_and_all_legacy_routes(self):
        for path, data in (("/api/v1/retrieve", b'{"question":"q"}'), ("/api/v1/documents", None),
                           ("/api/ask", b'{"question":"q"}'), ("/api/upload", b"x"),
                           ("/api/chunks", None), ("/api/evaluate", None), ("/api/evaluate/full", b"{}")):
            self.assertEqual(self.request(path, data)[0], 401, path)
        self.assertEqual(self.request("/api/v1/retrieve", b'{"question":"q"}', KEY)[0], 200)
        self.assertEqual(self.request("/api/v1/ask", b'{"question":"q"}', KEY)[0], 403)
        self.assertEqual(self.request("/api/v1/ingest", b"{}", KEY)[0], 403)
        self.assertEqual(self.request("/api/evaluate", key=KEY)[0], 403)
        self.assertEqual(self.request("/health/live")[0], 200)
        self.assertEqual(self.request("/api/chunks", method="HEAD")[0], 401)
        self.assertEqual(self.request("/../.env", key=ADMIN)[0], 404)

    def test_limits_cors_validation_and_safe_failure(self):
        self.server.settings = replace(self.settings, max_payload=64, max_query=5)
        self.assertEqual(self.request("/api/v1/retrieve", b"x" * 65, KEY)[0], 413)
        self.assertEqual(self.request("/api/v1/retrieve", b"{", KEY)[0], 400)
        self.assertEqual(self.request("/api/v1/retrieve", b'{"question":"abcdef"}', KEY)[0], 400)
        self.assertEqual(self.request("/api/v1/retrieve", b'{"question":"q"}', KEY, {"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.request("/api/v1/retrieve", b'{"question":"q"}', KEY, {"Origin": "https://evil.example"})[0], 403)
        self.assertEqual(self.request("/api/v1/retrieve", b'{"question":"q","question":"b"}', KEY)[0], 400)
        self.service.retrieve.side_effect = RuntimeError("secret /private/key")
        status, body = self.request("/api/v1/retrieve", b'{"question":"q"}', KEY)
        self.assertEqual(status, 503)
        self.assertNotIn("secret", json.dumps(body))

    def test_rate_limit(self):
        self.server.rate_limiter.limit = 1
        self.assertEqual(self.request("/api/v1/documents", key=KEY)[0], 200)
        self.assertEqual(self.request("/api/v1/documents", key=KEY)[0], 429)

    def test_metrics_are_administrative_and_do_not_include_contents(self):
        self.assertEqual(self.request("/api/v1/metrics", key=KEY)[0], 403)
        self.request("/api/v1/retrieve", b'{"question":"private query"}', KEY)
        status, result = self.request("/api/v1/metrics", key=ADMIN)
        self.assertEqual(status, 200)
        self.assertIn("POST /api/v1/retrieve", result["requests"])
        self.assertNotIn("private query", json.dumps(result))
        self.assertNotIn(KEY, json.dumps(result))

    def test_deadline_does_not_release_capacity_until_work_finishes(self):
        release, entered = threading.Event(), threading.Event()
        def blocked():
            entered.set()
            release.wait(2)
        operations = Operations(1, .02)
        try:
            with self.assertRaises(APIError) as error:
                operations.run(blocked)
            self.assertEqual(error.exception.status, 504)
            self.assertTrue(entered.is_set())
            with self.assertRaises(APIError) as error:
                operations.run(lambda: None)
            self.assertEqual(error.exception.status, 503)
        finally:
            release.set()
            operations.close()


class ConfigurationAndUploadTests(unittest.TestCase):
    def test_secure_defaults_and_development_bind_restriction(self):
        with self.assertRaises(ValueError):
            APISettings().validate("127.0.0.1")
        with self.assertRaises(ValueError):
            APISettings(auth_required=False).validate("127.0.0.1")
        with self.assertRaises(ValueError):
            APISettings(auth_required=False, environment="development").validate("0.0.0.0")
        with patch.dict("os.environ", {"RAG_API_KEYS": '{"client":{"key":"secret","permissions":["retrieve"]}}'}):
            with self.assertRaises(ValueError) as error:
                APISettings.from_env()
            self.assertNotIn('"secret"', str(error.exception))

    def test_file_validation_and_failure_quarantine(self):
        for name, data in (("../a.md", b"text"), ("a\\b.md", b"text"), ("CON.txt", b"text"),
                           ("a.exe", b"text"), ("a.pdf", b"fake pdf"), ("a.md", b"\x00"), ("a.txt", b"")):
            with self.assertRaises(DocumentError, msg=name):
                validate_documents([(name, data)], 1024)
        with tempfile.TemporaryDirectory() as directory:
            from pathlib import Path
            root = Path(directory)
            rag, ingestion = Mock(), Mock()
            ingestion.ingest.side_effect = RuntimeError("worker failed")
            with self.assertRaises(RuntimeError):
                DocumentService(rag, ingestion).ingest([("a.md", b"text")], raw=root / "raw", processed=root / "processed",
                                                       failed=root / "failed", limit=1024)
            self.assertFalse((root / "raw/a.md").exists())
            self.assertEqual((root / "failed/a.md").read_bytes(), b"text")
            rag.refresh.assert_not_called()
