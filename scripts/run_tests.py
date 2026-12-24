"""Run the suite with isolated settings and storage, without a prebuilt index."""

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
            "RAG_ENV": "development",
            "RAG_API_AUTH": "false",
        })
        return subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-v"],
            cwd=ROOT, env=environment, check=False,
        ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
