"""Container readiness probe; no configuration/model imports or credentials."""
import json
import os
from urllib.request import urlopen


def main():
    try:
        port = int(os.getenv("RAG_API_PORT", "8000"))
        with urlopen(f"http://127.0.0.1:{port}/health/ready", timeout=4) as response:
            return 0 if response.status == 200 and json.load(response).get("status") == "ready" else 1
    except Exception:
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
