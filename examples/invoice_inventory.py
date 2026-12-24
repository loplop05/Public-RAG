"""External evidence tool for an Invoice-to-Inventory Assistant; no rag imports."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "clients" / "python"))
from public_rag_client import PublicRAGClient, RAGAPIError


def supplier_policy_tool(client, supplier, product):
    """Return evidence to the agent; inventory writes remain the agent app's job."""
    return client.retrieve(f"What product handling, supplier terms and receiving policies apply to {product} supplied by {supplier}?",
                           top_k=5, mode="hybrid")


if __name__ == "__main__":
    client = PublicRAGClient(os.environ["PUBLIC_RAG_URL"], os.environ["PUBLIC_RAG_API_KEY"], timeout=30)
    try:
        print(json.dumps(supplier_policy_tool(client, "Acme Supplies", "temperature-sensitive food"), indent=2))
    except RAGAPIError as error:
        print(json.dumps({"error": error.code, "status": error.status, "request_id": error.request_id}))
        raise SystemExit(1)
