import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import Mock, patch

from web_server import create_server


class HTTPServiceTests(unittest.TestCase):
    def test_upload_delegates_refreshes_and_quarantines_failures(self):
        service, ingestion = Mock(), Mock()
        ingestion.ingest.return_value = {"log": "Indexed successfully"}
        server = create_server(port=0, rag_service=service, ingestion_service=ingestion)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                raw, failed = Path(directory) / "raw", Path(directory) / "failed"
                def request(name):
                    body = (f'--boundary\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\n'
                            'Content-Type: text/plain\r\n\r\nEvidence\r\n--boundary--\r\n').encode()
                    return urllib.request.Request(f"http://localhost:{server.server_port}/api/upload", data=body,
                                                  headers={"Content-Type": "multipart/form-data; boundary=boundary"})
                with patch("web_server.RAW_DIR", raw), patch("web_server.FAILED_DIR", failed):
                    with urllib.request.urlopen(request("good.txt")) as response:
                        self.assertEqual(json.load(response)["files"], ["good.txt"])
                    ingestion.ingest.assert_called_once_with(timeout=300)
                    service.refresh.assert_called_once()
                    ingestion.ingest.side_effect = RuntimeError("worker failed")
                    with self.assertRaises(urllib.error.HTTPError) as error:
                        urllib.request.urlopen(request("bad.txt"))
                    self.assertEqual(error.exception.code, 400)
                    self.assertEqual(json.load(error.exception)["error"], "Document upload failed")
                    self.assertFalse((raw / "bad.txt").exists())
                    self.assertEqual((failed / "bad.txt").read_text(), "Evidence")
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()

    def test_existing_routes_delegate_and_keep_json_shapes(self):
        service = Mock()
        service.ask.return_value = {"answer": "Answer [S1].", "sources": [], "evidence": [], "search_mode": "hybrid"}
        service.export_chunks.return_value = {"schema_version": "1.0", "total_chunks": 97, "documents": []}
        service.evaluate.return_value = {"total": 74, "passed": 73}
        server = create_server(port=0, rag_service=service, ingestion_service=Mock())
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f"http://localhost:{server.server_port}"
        try:
            with urllib.request.urlopen(url) as response:
                self.assertEqual(response.status, 200)
            request = urllib.request.Request(url + "/api/ask", data=json.dumps({"question": "Question"}).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request) as response:
                self.assertEqual(json.load(response), service.ask.return_value)
            with urllib.request.urlopen(url + "/api/chunks?download=1") as response:
                self.assertIn("attachment", response.headers["Content-Disposition"])
                self.assertEqual(json.load(response)["total_chunks"], 97)
            with urllib.request.urlopen(url + "/api/evaluate") as response:
                self.assertEqual(json.load(response)["passed"], 73)
            request = urllib.request.Request(url + "/api/evaluate/full", data=b"{}")
            with urllib.request.urlopen(request) as response:
                self.assertEqual(response.status, 200)
            service.evaluate.assert_any_call(full=True)
            service.ask.side_effect = ValueError("provider failed")
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(urllib.request.Request(url + "/api/ask", data=b'{"question":"Q"}'))
            self.assertEqual(error.exception.code, 500)
            self.assertEqual(json.load(error.exception), {"error": "Service operation failed"})
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()
