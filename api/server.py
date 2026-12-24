"""HTTP transport and explicit service lifetime; web_server remains an alias."""
import json
from uuid import uuid4
from email import policy
from email.parser import BytesParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from rag.services import RAGService, IngestionService
from rag.services.document_service import DocumentService, quarantine, UPLOAD_LOCK
from rag.services.upload_operations import UploadOperations
from api.schemas import parse_ask_payload
from api.errors import APIError, error_body
from api.settings import APISettings
from api.v1 import dispatch
from api.openapi import specification
from rag.config import PROJECT_ROOT, RAW_DOCS, PROCESSED_DOCS, STORAGE_DIR

ROOT = PROJECT_ROOT
WEB_DIR = ROOT / "web"
RAW_DIR = RAW_DOCS
FAILED_DIR = ROOT / "data" / "failed"
ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf"}
INGEST_LOCK = UPLOAD_LOCK


def _quarantine_failed_files(paths, failed_dir=None):
    return quarantine(paths, failed_dir or FAILED_DIR)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    def parse_request(self):
        self.request_id = uuid4().hex
        return super().parse_request()

    def end_headers(self):
        self.send_header("X-Request-ID", getattr(self, "request_id", uuid4().hex))
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def raw_dir(self):
        return RAW_DIR

    def failed_dir(self):
        return FAILED_DIR

    def _body(self, *, json_required=True):
        if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1:
            raise APIError(400, "invalid_length", "Provide one Content-Length without Transfer-Encoding")
        try:
            length = int(self.headers["Content-Length"])
        except ValueError:
            raise APIError(400, "invalid_length", "Content-Length must be an integer") from None
        if length < 1:
            raise APIError(400, "empty_body", "Request body is required")
        if length > self.server.settings.max_payload:
            raise APIError(413, "payload_too_large", "Request exceeds the configured limit")
        if json_required and self.headers.get_content_type() != "application/json":
            raise APIError(415, "unsupported_media_type", "Use application/json")
        body = self.rfile.read(length)
        if len(body) != length:
            raise APIError(400, "incomplete_body", "Request body is incomplete")
        if not json_required:
            return body
        try:
            return json.loads(body)
        except (ValueError, UnicodeError):
            raise APIError(400, "invalid_json", "Request body must be valid JSON") from None

    def _versioned(self, path, *, post=False):
        try:
            expected = {"/api/v1/retrieve", "/api/v1/ask", "/api/v1/ingest"} if post else {
                "/api/v1/documents", "/api/v1/openapi.json", "/health/live", "/health/ready"}
            if path not in expected:
                raise APIError(405, "method_not_allowed", "Method is not supported for this endpoint")
            result = specification() if path.endswith("/openapi.json") else dispatch(self, path, self._body() if post else None)
            self._json(result)
        except APIError as error:
            self._json(error_body(error, self.request_id), status=error.status)
        except Exception:
            error = APIError(503, "dependency_unavailable", "Service dependency is unavailable")
            self._json(error_body(error, self.request_id), status=error.status)

    def do_POST(self):
        path = urlparse(self.path).path
        if path.startswith("/api/v1/") or path.startswith("/health/"):
            self._versioned(path, post=True)
            return
        if path == "/api/upload":
            self.handle_upload()
            return
        try:
            if path == "/api/evaluate/full":
                self._json(self.server.rag_service.evaluate(full=True))
            elif path == "/api/ask":
                payload = self._body(json_required=False)
                self._json(self.server.rag_service.ask(parse_ask_payload(json.loads(payload))))
            else:
                self.send_error(404)
        except Exception as error:
            self._json({"error": str(error)}, status=500)

    def handle_upload(self):
        try:
            if self.headers.get_content_type() != "multipart/form-data":
                raise ValueError("Upload must use multipart/form-data")
            body = self._body(json_required=False)
            content_type = self.headers.get("Content-Type", "")
            message = BytesParser(policy=policy.default).parsebytes(
                f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode() + body)
            documents = [(part.get_filename(), part.get_payload(decode=True) or b"")
                         for part in message.walk() if not part.is_multipart() and part.get_filename()]
            result = self.server.document_service.ingest(documents, raw=RAW_DIR, processed=PROCESSED_DOCS,
                                                         failed=FAILED_DIR, limit=self.server.settings.max_payload)
            self._json({"files": [name for name, _ in documents], "message": "Documents indexed successfully",
                        "log": result["log"][-12000:]})
        except Exception as error:
            self._json({"error": str(error)}, status=400)

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/api/v1/") or path.startswith("/health/"):
            self._versioned(path)
            return
        try:
            if path == "/api/chunks":
                download = parse_qs(urlparse(self.path).query).get("download") == ["1"]
                self._json(self.server.rag_service.export_chunks(), download_name="rag-chunks.json" if download else None)
            elif path == "/api/evaluate":
                self._json(self.server.rag_service.evaluate())
            else:
                super().do_GET()
        except Exception as error:
            self._json({"error": str(error)}, status=500)

    def _json(self, body, status=200, download_name=None):
        encoded = json.dumps(body, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        if download_name:
            self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
        self.end_headers()
        self.wfile.write(encoded)


class RAGHTTPServer(ThreadingHTTPServer):
    """One service owner; resources close after all HTTP threads finish."""
    daemon_threads = False
    block_on_close = True

    def server_close(self):
        try:
            super().server_close()
        finally:
            service = getattr(self, "rag_service", None)
            if service is not None and not getattr(self, "_resources_closed", False):
                self._resources_closed = True
                service.close()


def create_server(host="localhost", port=8000, *, rag_service=None, ingestion_service=None, settings=None):
    settings = settings or APISettings.from_env()
    service = rag_service if rag_service is not None else RAGService()
    service.initialize()
    try:
        server = RAGHTTPServer((host, port), Handler)
    except BaseException:
        service.close()
        raise
    server.settings = settings
    server.rag_service = service
    server.ingestion_service = ingestion_service if ingestion_service is not None else IngestionService()
    server.document_service = DocumentService(service, server.ingestion_service)
    server.upload_operations = UploadOperations(STORAGE_DIR / "api-operations")
    return server


def main():
    server = create_server()
    print("RAG web tester: http://localhost:8000")
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
