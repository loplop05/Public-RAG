import json
import subprocess
import sys
from uuid import uuid4
from email import policy
from email.parser import BytesParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qs, urlparse

from rag.prompt_builder import build_context
from rag.retriever import get_chunk_export, refresh_collection, retrieve
from rag.generator import generate_answer
from rag.evaluation import record_evaluation_run, run_answer_evaluation, run_evaluation
from rag.config import RAG_TOP_K, resolve_project_path

ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
RAW_DIR = resolve_project_path("RAG_DOCS_DIR", "data/raw")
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
                report = run_answer_evaluation(
                    retrieve, build_context, generate_answer
                )
                record_evaluation_run(report, run_type="full")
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
            question = str(payload.get("question", "")).strip()
            if not question:
                raise ValueError("Question cannot be empty")
            # The application chooses the best retrieval strategy internally.
            # Hybrid search combines semantic similarity and BM25 without
            # asking users to understand or select a retrieval mode.
            # Keep the application context window aligned with evaluation.
            chunks = retrieve(question, k=RAG_TOP_K, method="hybrid")
            if not chunks:
                answer = "I don't have enough information to answer this question."
                sources = []
            else:
                context, sources = build_context(chunks, question=question)
                answer = generate_answer(question, context)
            self._json({
                "answer": answer,
                "sources": sources,
                "evidence": chunks,
                "search_mode": "hybrid",
            })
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

                process = subprocess.run(
                    [sys.executable, "ingest.py"],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    timeout=300,
                )
            output = (process.stdout + process.stderr)[-12000:]
            if process.returncode != 0:
                raise RuntimeError(output or "Document ingestion failed")

            # Ingestion runs in a child process. Reload the collection so the
            # long-running web server sees newly added or replaced documents.
            refresh_collection()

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
                export = get_chunk_export()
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
                report = run_evaluation(retrieve)
                record_evaluation_run(report)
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


if __name__ == "__main__":
    print("RAG web tester: http://localhost:8000")
    ThreadingHTTPServer(("localhost", 8000), Handler).serve_forever()
