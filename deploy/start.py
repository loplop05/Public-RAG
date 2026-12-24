"""Seed an isolated sample index once, then run the existing HTTP service."""
import json
import os
from hashlib import sha256
from pathlib import Path
import shutil


def prepare_demo():
    project = Path(__file__).resolve().parents[1]
    root = Path(os.environ["RAG_DEPLOY_DATA_DIR"]).resolve()
    if root == project or root.is_relative_to(project) or project.is_relative_to(root):
        raise ValueError("Deployment data must be outside the checkout")
    # These paths and restrictions are owned by this entry point, not .env.
    os.environ.update({
        "RAG_LOAD_DOTENV": "false", "RAG_PUBLIC_DEMO": "true",
        "RAG_ENV": "production", "RAG_API_AUTH": "true",
        "RAG_DOCS_DIR": str(root / "raw"),
        "RAG_PROCESSED_DIR": str(root / "processed"),
        "RAG_STORAGE_DIR": str(root / "storage"),
        "RAG_API_STATE_DIR": str(root / "storage" / "api-operations"),
        "OPENAI_API_KEY": "", "OPENAI_BASE_URL": "",
    })
    os.environ.setdefault("HF_HOME", str(root / "models"))
    os.environ.setdefault("RAG_API_HOST", "0.0.0.0")
    for name, value in {
        "RAG_API_MAX_QUERY": "1000", "RAG_API_MAX_TOP_K": "5",
        "RAG_API_MAX_PAYLOAD": "8192", "RAG_API_RATE_LIMIT": "20",
        "RAG_API_MAX_CONNECTIONS": "8", "RAG_API_CONCURRENCY": "1",
        "TOKENIZERS_PARALLELISM": "false", "OMP_NUM_THREADS": "1",
    }.items():
        os.environ.setdefault(name, value)

    from api.settings import APISettings
    from rag import config
    from rag.infrastructure.manifest import IndexStore
    from rag.services.ingestion_service import IngestionService, index_config

    settings = APISettings.from_env()
    settings.validate(os.environ["RAG_API_HOST"])
    if any(credential.permissions != frozenset({"retrieve"}) for credential in settings.credentials):
        raise ValueError("Demo credentials must have only the retrieve permission")
    sample = project / "deploy" / "sample" / "public-demo.md"
    expected_hash = sha256(sample.read_bytes()).hexdigest()
    store = IndexStore(config.STORAGE_DIR)
    if not (config.STORAGE_DIR / "active-index.json").exists():
        # Do not adopt or overwrite existing data, including an incomplete build.
        for directory in (config.RAW_DOCS, config.PROCESSED_DOCS, config.STORAGE_DIR):
            if directory.exists() and any(directory.iterdir()):
                raise ValueError("Initial demo setup requires empty data directories")
        config.RAW_DOCS.mkdir(parents=True, exist_ok=True)
        config.PROCESSED_DOCS.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(sample, config.PROCESSED_DOCS / sample.name)
        IngestionService().ingest(migrate=True, timeout=300)
    manifest = json.loads((store.active_path() / "manifest.json").read_text(encoding="utf-8"))
    files = manifest["files"]
    if (set(files) != {sample.name} or files[sample.name]["hash"] != expected_hash
            or manifest["config"] != index_config(config.PROCESSED_DOCS)):
        raise ValueError("Demo index does not match the bundled sample/configuration; use a fresh deployment directory")


def main():
    prepare_demo()
    from api.server import main as serve
    serve()


if __name__ == "__main__":
    main()
