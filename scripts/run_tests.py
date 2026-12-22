"""Run the existing suite against a temporary, empty Chroma collection."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def main():
    with tempfile.TemporaryDirectory(prefix="public-rag-tests-") as directory:
        environment = {
            name: value for name, value in os.environ.items()
            if not name.startswith(("RAG_", "OPENAI_")) and name != "EMBEDDING_MODEL"
        }
        environment.update({
            "PYTHON_DOTENV_DISABLED": "1",
            "RAG_STORAGE_DIR": directory,
            "OPENAI_API_KEY": "your_openai_api_key_here",
        })
        # Separate processes release Chroma's file handles before cleanup on Windows.
        subprocess.run(
            [sys.executable, "-c", (
                "import chromadb; "
                "from rag.config import STORAGE_DIR, COLLECTION_NAME; "
                "client = chromadb.PersistentClient(path=str(STORAGE_DIR / 'chroma')); "
                "client.get_or_create_collection(name=COLLECTION_NAME)"
            )],
            cwd=ROOT, env=environment, check=True,
        )
        return subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
            cwd=ROOT, env=environment, check=False,
        ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
