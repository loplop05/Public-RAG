"""One local startup/retrieval check; no provider calls or original index access."""
import json
import os
import secrets
import tempfile
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def main():
    key = secrets.token_urlsafe(32)
    os.environ["RAG_API_KEYS"] = json.dumps({"smoke": {"key": key, "permissions": ["retrieve"]}})
    os.environ["RAG_API_HOST"] = "127.0.0.1"
    with tempfile.TemporaryDirectory(prefix="public-rag-demo-") as directory:
        os.environ["RAG_DEPLOY_DATA_DIR"] = directory
        from deploy.start import prepare_demo
        prepare_demo()
        from api.server import create_server
        server = create_server("127.0.0.1", 0)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with urlopen(base + "/health/ready", timeout=30) as response:
                assert json.load(response)["status"] == "ready"
            with urlopen(base + "/", timeout=30) as response:
                assert b"Public-RAG sample demo" in response.read()
            request = Request(base + "/api/v1/retrieve",
                data=json.dumps({"question": "When does Cedar Library open?", "top_k": 3}).encode(),
                headers={"Content-Type": "application/json", "X-API-Key": key})
            with urlopen(request, timeout=30) as response:
                result = json.load(response)
                assert result["evidence"] and all(item["source"] == "public-demo.md" for item in result["evidence"])
            for path in ("/api/v1/ask", "/api/v1/ingest", "/api/v1/metrics"):
                try:
                    urlopen(Request(base + path, headers={"X-API-Key": key}), timeout=30)
                except HTTPError as error:
                    assert error.code == 403
                else:
                    raise AssertionError("Restricted endpoint accepted")
            print(f"Smoke passed: ready, demo page, {len(result['evidence'])} sample passages; generation/ingestion/admin blocked.")
        finally:
            server.shutdown()
            thread.join()
            server.server_close()


if __name__ == "__main__":
    main()
