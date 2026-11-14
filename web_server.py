import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from prompt_builder import build_context
from retriever import retrieve
from generator import generate_answer
from evaluation import run_answer_evaluation, run_evaluation

ROOT = Path(__file__).parent
WEB_DIR = ROOT / "web"


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/evaluate/full":
            try:
                report = run_answer_evaluation(
                    retrieve, build_context, generate_answer
                )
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
            chunks = retrieve(question, k=5)
            if not chunks:
                answer = "I don't have enough information to answer this question."
                sources = []
            else:
                context, sources = build_context(chunks)
                answer = generate_answer(question, context)
            self._json({"answer": answer, "sources": sources, "evidence": chunks})
        except Exception as error:
            self._json({"error": str(error)}, status=500)

    def do_GET(self):
        if urlparse(self.path).path == "/api/evaluate":
            try:
                self._json(run_evaluation(retrieve))
            except Exception as error:
                self._json({"error": str(error)}, status=500)
            return
        super().do_GET()

    def _json(self, body, status=200):
        encoded = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


if __name__ == "__main__":
    print("RAG web tester: http://localhost:8000")
    ThreadingHTTPServer(("localhost", 8000), Handler).serve_forever()
