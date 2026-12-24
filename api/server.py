import json
from uuid import uuid4
from email import policy
from email.parser import BytesParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qs, urlparse

from rag.services import RAGService, IngestionService
from api.schemas import parse_ask_payload
from rag.config import PROJECT_ROOT, RAW_DOCS

ROOT = PROJECT_ROOT
WEB_DIR = ROOT / "web"
RAW_DIR = RAW_DOCS
FAILED_DIR = ROOT / "data" / "failed"
ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf"}
INGEST_LOCK = Lock()


def _quarantine_failed_files(paths, failed_dir=None):
    destination_dir = Path(failed_dir or FAILED_DIR)
    moved = []
    existing_names = set()
    for path in paths:
        path = Path(path)
        if not path.exists():
            continue
        destination_dir.mkdir(parents=True, exist_ok=True)
        destination = destination_dir / path.name
        if destination.name in existing_names or destination.exists():
            destination = destination_dir / (
                f"{path.stem}-{uuid4().hex}{path.suffix}"
            )
        path.replace(destination)
        existing_names.add(destination.name)
        moved.append(destination)
    return moved


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/upload":
            self.handle_upload()
            return
        if path == "/api/evaluate/full":
            try:
                report = self.server.rag_service.evaluate(full=True)
                self._json(report)
            except Exception as error:
                self._json({"error": str(error)}, status=500)
            return
        if path != "/api/ask":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(length))
            request = parse_ask_payload(payload)
            self._json(self.server.rag_service.ask(request))
        except Exception as error:
            self._json({"error": str(error)}, status=500)

    def handle_upload(self):
        written_paths = []
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            if content_length <= 0:
                raise ValueError("No files were uploaded")
            if content_length > 25 * 1024 * 1024:
                raise ValueError("Upload is limited to 25 MB")

            content_type = self.headers.get("Content-Type", "")
            if not content_type.startswith("multipart/form-data"):
                raise ValueError("Upload must use multipart/form-data")

            body = self.rfile.read(content_length)
            message = BytesParser(policy=policy.default).parsebytes(
                f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode()
                + body
            )

            uploaded = []
            with INGEST_LOCK:
                RAW_DIR.mkdir(parents=True, exist_ok=True)
                names = set()
                # Multipart form fields use Content-Disposition: form-data,
                # which is not always returned by iter_attachments(). Walk
                # leaf parts so browser uploads are detected consistently.
                for part in message.walk():
                    if part.is_multipart():
                        continue
                    filename = part.get_filename()
                    if not filename:
                        continue
                    safe_name = Path(filename).name
                    extension = Path(safe_name).suffix.lower()
                    if extension not in ALLOWED_EXTENSIONS:
                        raise ValueError(
                            f"Unsupported file type: {extension or '<none>'}. "
                            "Use TXT, MD, or PDF."
                        )
                    if safe_name in names:
                        raise ValueError(
                            f"Duplicate filename in upload: {safe_name}"
                        )
                    destination = RAW_DIR / safe_name
                    if destination.exists():
                        raise ValueError(
                            f"File is already queued for indexing: {safe_name}"
                        )
                    destination.write_bytes(
                        part.get_payload(decode=True) or b""
                    )
                    written_paths.append(destination)
                    names.add(safe_name)
                    uploaded.append(safe_name)

                if not uploaded:
                    raise ValueError("No supported documents were uploaded")

                result = self.server.ingestion_service.ingest(timeout=300)
            output = result["log"][-12000:]
            self.server.rag_service.refresh()

            self._json({"files": uploaded, "message": "Documents indexed successfully", "log": output})
        except Exception as error:
            quarantined = _quarantine_failed_files(written_paths)
            if quarantined:
                error = RuntimeError(
                    f"{error} Failed files were moved to {FAILED_DIR}."
                )
            self._json({"error": str(error)}, status=400)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/chunks":
            try:
                export = self.server.rag_service.export_chunks()
                wants_download = parse_qs(urlparse(self.path).query).get("download") == ["1"]
                self._json(
                    export,
                    download_name="rag-chunks.json" if wants_download else None,
                )
            except Exception as error:
                self._json({"error": str(error)}, status=500)
            return
        if path == "/api/evaluate":
            try:
                report = self.server.rag_service.evaluate()
                self._json(report)
            except Exception as error:
                self._json({"error": str(error)}, status=500)
            return
        super().do_GET()

    def _json(self, body, status=200, download_name=None):
        encoded = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        if download_name:
            self.send_header(
                "Content-Disposition",
                f'attachment; filename="{download_name}"',
            )
        self.end_headers()
        self.wfile.write(encoded)


class RAGHTTPServer(ThreadingHTTPServer):
    """One service owner, with resources closed after all HTTP threads finish."""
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


def create_server(host="localhost", port=8000, *, rag_service=None, ingestion_service=None):
    service = rag_service if rag_service is not None else RAGService()
    service.initialize()
    try:
        server = RAGHTTPServer((host, port), Handler)
    except BaseException:
        service.close()
        raise
    server.rag_service = service
    server.ingestion_service = ingestion_service if ingestion_service is not None else IngestionService()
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
