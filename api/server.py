"""HTTP transport and explicit service lifetime; web_server remains an alias."""
import json
import ipaddress
import socket
import os
import signal
from threading import Thread
from time import perf_counter_ns
from uuid import uuid4
from email import policy
from email.parser import BytesParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from threading import BoundedSemaphore

from rag.services import RAGService, IngestionService
from rag.services.document_service import DocumentService, UPLOAD_LOCK
from rag.services.upload_operations import UploadOperations
from api.schemas import parse_ask_payload, decode_json
from api.errors import APIError, error_body
from api.settings import APISettings
from api.v1 import dispatch
from api.openapi import specification
from api.security import authorize, RateLimiter
from api.execution import Operations
from api.observability import Metrics, REQUEST_ID
from rag.config import PROJECT_ROOT, RAW_DOCS, PROCESSED_DOCS, STORAGE_DIR, RAG_TOP_K

ROOT = PROJECT_ROOT
WEB_DIR = ROOT / "web"
RAW_DIR = RAW_DOCS
FAILED_DIR = RAW_DOCS.parent / "failed"
ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf"}
INGEST_LOCK = UPLOAD_LOCK


class Handler(SimpleHTTPRequestHandler):
    server_version = "PublicRAG"
    sys_version = ""

    def __init__(self, *args, **kwargs):
        server = args[2] if len(args) > 2 else kwargs["server"]
        directory = ROOT / "deploy" / "web" if server.settings.public_demo else WEB_DIR
        super().__init__(*args, directory=str(directory), **kwargs)

    def handle_one_request(self):
        started = perf_counter_ns()
        self.request_id = uuid4().hex
        self.response_status = 500
        token = REQUEST_ID.set(self.request_id)
        try:
            super().handle_one_request()
        finally:
            self.server.metrics.request(getattr(self, "command", "OTHER"),
                urlparse(getattr(self, "path", "")).path, self.response_status, perf_counter_ns() - started)
            REQUEST_ID.reset(token)

    def send_response(self, code, message=None):
        self.response_status = code
        super().send_response(code, message)

    def parse_request(self):
        if not super().parse_request():
            return False
        try:
            origin = self.headers.get("Origin")
            host = self.headers.get("Host", "")
            if origin and origin not in self.server.settings.origins and urlparse(origin).netloc != host:
                raise APIError(403, "origin_forbidden", "Request origin is not allowed")
            if not self.server.settings.auth_required:
                hostname = urlparse("//" + host).hostname
                try:
                    local = hostname == "localhost" or ipaddress.ip_address(hostname).is_loopback
                except (ValueError, TypeError):
                    local = False
                if not local:
                    raise APIError(403, "host_forbidden", "Development requests require a loopback Host")
            path = urlparse(self.path).path
            if self.command == "OPTIONS":
                self.server.rate_limiter.check("preflight:" + self.client_address[0])
            else:
                self.principal = authorize(self.headers, path, self.server.settings,
                                           self.server.rate_limiter, self.client_address[0])
            return True
        except APIError as error:
            self._error(error)
            return False

    def log_message(self, *args):
        # Request lines can contain queries or credentials; structured events are
        # emitted by the operational instrumentation instead.
        pass

    def _error(self, error):
        body = error_body(error, self.request_id) if urlparse(getattr(self, "path", "")).path.startswith(("/api/v1/", "/health/")) else {"error": error.message}
        self._json(body, error.status)

    def send_error(self, code, message=None, explain=None):
        self._error(APIError(code, "http_error", "HTTP request could not be handled"))

    def end_headers(self):
        self.send_header("X-Request-ID", getattr(self, "request_id", uuid4().hex))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        if getattr(self, "headers", None) and self.headers.get("Origin") in self.server.settings.origins:
            self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
            self.send_header("Vary", "Origin")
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
            return decode_json(body)
        except (ValueError, UnicodeError, RecursionError):
            raise APIError(400, "invalid_json", "Request body must be valid JSON") from None

    def _versioned(self, path, *, post=False):
        try:
            expected = {"/api/v1/retrieve", "/api/v1/ask", "/api/v1/ingest"} if post else {
                "/api/v1/documents", "/api/v1/openapi.json", "/api/v1/metrics", "/health/live", "/health/ready"}
            if path not in expected:
                known = {"/api/v1/retrieve", "/api/v1/ask", "/api/v1/ingest", "/api/v1/documents", "/api/v1/openapi.json",
                         "/api/v1/metrics", "/health/live", "/health/ready"}
                raise APIError(405 if path in known else 404, "method_not_allowed" if path in known else "not_found",
                               "Method or endpoint is not supported")
            payload = self._body() if post else None
            if path.endswith("/openapi.json"):
                result = specification()
            elif path == "/api/v1/metrics":
                result = {"api_version": "1", "request_id": self.request_id, **self.server.metrics.snapshot()}
            elif path == "/health/live":
                result = dispatch(self, path)
            else:
                result = self.server.operations.run(dispatch, self, path, payload)
            self._json(result)
        except APIError as error:
            self._error(error)
        except (socket.timeout, TimeoutError):
            self._error(APIError(408, "body_timeout", "Request body timed out"))
        except Exception as error:
            from api.errors import operational_category
            self.server.metrics._log("operation_failed", category=operational_category(error))
            self._error(APIError(503, "dependency_unavailable", "Service dependency is unavailable"))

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
                if self.headers.get("Content-Length") not in {None, "0"} or self.headers.get("Transfer-Encoding"):
                    self._body(json_required=False)
                self._json(self.server.operations.run(self.server.rag_service.evaluate, full=True))
            elif path == "/api/ask":
                payload = self._body(json_required=False)
                try:
                    request = parse_ask_payload(decode_json(payload))
                    if len(request.question) > self.server.settings.max_query:
                        raise ValueError()
                except (ValueError, AttributeError, TypeError):
                    raise APIError(400, "invalid_query", "Provide a nonempty question within the query limit") from None
                self._json(self.server.operations.run(self.server.rag_service.ask, request))
            else:
                self.send_error(404)
        except APIError as error:
            self._error(error)
        except Exception:
            self._error(APIError(500, "operation_failed", "Service operation failed"))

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
            result = self.server.operations.run(self.server.document_service.ingest, documents, raw=RAW_DIR, processed=PROCESSED_DOCS,
                                               failed=FAILED_DIR, limit=self.server.settings.max_payload,
                                               timeout=self.server.settings.ingestion_timeout)
            self._json({"files": [name for name, _ in documents], "message": "Documents indexed successfully",
                        "log": "Documents indexed successfully"})
        except APIError as error:
            self._error(error)
        except Exception:
            self._error(APIError(400, "upload_failed", "Document upload failed"))

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/api/v1/") or path.startswith("/health/"):
            self._versioned(path)
            return
        try:
            if path == "/api/chunks":
                download = parse_qs(urlparse(self.path).query).get("download") == ["1"]
                self._json(self.server.operations.run(self.server.rag_service.export_chunks), download_name="rag-chunks.json" if download else None)
            elif path == "/api/evaluate":
                self._json(self.server.operations.run(self.server.rag_service.evaluate))
            elif path in {"/", "/index.html"} and not self.server.settings.public_demo:
                # Preserve the workbench's configured retrieval depth on v1.
                html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
                html = html.replace('data-top-k="5"', f'data-top-k="{RAG_TOP_K}"')
                if RAG_TOP_K > self.server.settings.max_top_k:
                    html = html.replace('action="/api/v1/ask"', 'action="/api/ask"')
                encoded = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(encoded)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(encoded)
            else:
                if path not in {"/", "/index.html", "/app.js", "/style.css"}:
                    raise APIError(404, "not_found", "Resource not found")
                super().do_GET()
        except APIError as error:
            self._error(error)
        except Exception:
            self._error(APIError(500, "operation_failed", "Service operation failed"))

    def do_HEAD(self):
        self._error(APIError(405, "method_not_allowed", "Use the documented GET or POST method"))

    def do_OPTIONS(self):
        if urlparse(self.path).path not in {"/api/v1/retrieve", "/api/v1/ask", "/api/v1/ingest", "/api/v1/documents"}:
            self._error(APIError(404, "not_found", "Endpoint not found"))
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-API-Key, Idempotency-Key")
        self.send_header("Access-Control-Expose-Headers", "X-Request-ID, Retry-After")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _json(self, body, status=200, download_name=None):
        encoded = json.dumps(body, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        if status in {429, 503}:
            self.send_header("Retry-After", "1")
        if download_name:
            self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(encoded)
            except (BrokenPipeError, ConnectionResetError):
                pass


class RAGHTTPServer(ThreadingHTTPServer):
    """One service owner; resources close after all HTTP threads finish."""
    daemon_threads = False
    block_on_close = True

    def handle_error(self, request, address):
        self.metrics._log("transport_error")

    def get_request(self):
        request, address = super().get_request()
        request.settimeout(self.settings.socket_timeout)
        return request, address

    def process_request(self, request, address):
        if not self.connection_slots.acquire(blocking=False):
            try:
                request.sendall(b'HTTP/1.0 503 Service Unavailable\r\nContent-Type: application/json\r\nContent-Length: 24\r\nConnection: close\r\n\r\n{"error":"server busy"}\n')
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.connection_slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.connection_slots.release()

    def server_close(self):
        try:
            super().server_close()
        finally:
            operations = getattr(self, "operations", None)
            if operations is not None:
                operations.close()
            service = getattr(self, "rag_service", None)
            if service is not None and not getattr(self, "_resources_closed", False):
                self._resources_closed = True
                service.close()


def create_server(host="localhost", port=8000, *, rag_service=None, ingestion_service=None, settings=None):
    settings = settings or APISettings.from_env()
    settings.validate(host)
    metrics = Metrics()
    service = rag_service if rag_service is not None else RAGService(generator_timeout=settings.provider_timeout, observer=metrics.event)
    if isinstance(service, RAGService):
        service.observer = metrics.event
    try:
        service.initialize()
        service.prepare()
        server = RAGHTTPServer((host, port), Handler)
    except BaseException:
        service.close()
        raise
    server.settings = settings
    server.metrics = metrics
    server.connection_slots = BoundedSemaphore(settings.max_connections)
    server.operations = Operations(settings.concurrency, settings.request_timeout)
    server.rate_limiter = RateLimiter(settings.rate_limit)
    server.rag_service = service
    server.ingestion_service = ingestion_service if ingestion_service is not None else IngestionService()
    server.document_service = DocumentService(service, server.ingestion_service)
    server.document_service.observer = metrics.event
    server.upload_operations = UploadOperations(settings.state_dir or STORAGE_DIR / "api-operations", settings.journal_capacity)
    return server


def main():
    try:
        host = os.getenv("RAG_API_HOST", "127.0.0.1")
        port = int(os.getenv("RAG_API_PORT") or os.getenv("PORT", "8000"))
        if not 1 <= port <= 65535:
            raise ValueError("Port must be between 1 and 65535")
        server = create_server(host, port)
    except Exception:
        Metrics()._log("startup_failed", code="configuration_or_dependency_unavailable")
        raise SystemExit(1) from None
    def stop(signum, frame):
        Thread(target=server.shutdown, name="rag-shutdown", daemon=True).start()
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)
    server.metrics._log("server_started", host=host, port=port)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        server.metrics._log("server_stopped")


if __name__ == "__main__":
    main()
