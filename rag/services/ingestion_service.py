"""Copy-on-write ingestion; only a short-lived worker opens candidate databases."""

import json
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from rag import config
from rag.models import IngestionResult
from rag.core.chunker import CHUNKER_VERSION, chunk_text_with_metadata
from rag.infrastructure.manifest import IndexStore, IndexVersionError, write_json
from rag.core.loader import PDF_CLEANUP_VERSION, load_documents


def index_config(processed: Path) -> dict:
    return {
        "model": config.MODEL_NAME, "chunk_size": config.CHUNK_SIZE,
        "overlap": config.OVERLAP, "collection": config.COLLECTION_NAME,
        "processed_dir": str(processed), "text_cleanup": PDF_CLEANUP_VERSION,
        "chunker_version": CHUNKER_VERSION,
    }


def document_files(raw: Path, processed: Path):
    seen = set()
    for directory, is_new in ((raw, True), (processed, False)):
        for path in sorted(directory.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in {".txt", ".md", ".pdf"}:
                continue
            source = path.relative_to(directory).as_posix()
            if source not in seen:
                seen.add(source)
                yield path, source, is_new


def ingest(*, storage=None, raw=None, processed=None, migrate=False, timeout=None) -> IngestionResult:
    storage = Path(storage or config.STORAGE_DIR).resolve()
    raw = Path(raw or config.RAW_DOCS).resolve()
    processed = Path(processed or config.PROCESSED_DOCS).resolve()
    if not raw.is_dir():
        raise FileNotFoundError(f"Missing documents directory: {raw}")
    store = IndexStore(storage)
    with store.writer():
        # An explicit rebuild need not open or trust the previous database or
        # manifest. Keep that generation in history even if it is damaged.
        active = store.path_for(store.state()["active"]) if migrate else store.active_path()
        manifest_path = active / "manifest.json"
        previous = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() and not migrate else None
        expected = index_config(processed)
        exists = manifest_path.exists() or (active / "chroma").exists()
        if exists and (previous is None or previous.get("config") != expected) and not migrate:
            raise IndexVersionError(
                "Index configuration is missing or outdated. Run ingest.py --migrate "
                "to build a separate version; the existing database is retained."
            )
        generation = uuid4().hex
        candidate = store.path_for(generation)
        candidate.mkdir(parents=True)
        operation = {"generation": generation, "state": "building"}
        write_json(candidate / "operation.json", operation)
        try:
            documents = []
            for path, source, is_new in document_files(raw, processed):
                snapshot = candidate / "sources" / source
                snapshot.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, snapshot)
                documents.append({"path": str(path), "snapshot": str(snapshot), "source": source,
                                  "new": is_new, "hash": sha256(snapshot.read_bytes()).hexdigest()})
            if previous is not None and not migrate:
                shutil.copytree(active / "chroma", candidate / "chroma")
            write_json(candidate / "job.json", {"config": expected, "documents": documents,
                                                "previous": previous if not migrate else None})
            result = subprocess.run(
                [sys.executable, "-m", "rag.indexing", "--worker", str(candidate)],
                cwd=config.PROJECT_ROOT, capture_output=True, text=True, encoding="utf-8", timeout=timeout,
            )
            if result.returncode:
                raise RuntimeError(result.stderr or result.stdout or "Index worker failed")
            for document in documents:
                if sha256(Path(document["path"]).read_bytes()).hexdigest() != document["hash"]:
                    raise RuntimeError("Source changed during indexing; active index was retained")
            store.seal(generation)
            operation["state"] = "validated"
            write_json(candidate / "operation.json", operation)
            store.publish(generation)
        except BaseException:
            operation["state"] = "failed"
            write_json(candidate / "operation.json", operation)
            raise
        operation["state"] = "published"
        write_json(candidate / "operation.json", operation)
        # Migration only reads originals. Normal uploads move after publication.
        moved = []
        if not migrate:
            for document in documents:
                if document["new"]:
                    destination = processed / document["source"]
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    Path(document["path"]).replace(destination)
                    moved.append(document["source"])
        report = json.loads((candidate / "result.json").read_text(encoding="utf-8"))
        return {**report, "generation": generation, "moved": moved, "log": result.stdout}


def build_candidate(candidate: Path) -> None:
    from rag.infrastructure.vector_store import create_build_collection
    from rag.infrastructure.embeddings import SentenceTransformerEmbeddings

    job = json.loads((candidate / "job.json").read_text(encoding="utf-8"))
    settings = job["config"]
    manifest = job["previous"] or {"config": settings, "files": {}}
    collection = create_build_collection(candidate / "chroma", settings["collection"])
    model = None
    indexed, skipped = [], []
    current_files = set()
    for document in job["documents"]:
        source, path = document["source"], Path(document["snapshot"])
        current_files.add(source)
        old = manifest["files"].get(source)
        if old and old["hash"] == document["hash"]:
            skipped.append(source)
            print("SKIPPED:", source)
            continue
        loaded = load_documents(path)
        records = chunk_text_with_metadata(
            loaded[0].text, settings["chunk_size"], settings["overlap"],
            plain_pdf=path.suffix.lower() == ".pdf",
        ) if loaded else []
        ids = [sha256(f"{source}:{i}".encode()).hexdigest() for i in range(len(records))]
        if records:
            if model is None:
                model = SentenceTransformerEmbeddings(settings["model"])
            vectors = model.encode([record["text"] for record in records], normalize_embeddings=True).tolist()
            collection.upsert(
                ids=ids, documents=[record["text"] for record in records], embeddings=vectors,
                metadatas=[{
                    "source": source, "file_name": path.name,
                    "file_type": path.suffix.lower().lstrip("."), "chunk_index": i,
                    "section_title": record["section_title"],
                    "word_start": record["word_start"], "word_end": record["word_end"],
                } for i, record in enumerate(records)],
            )
        stale = set(old["ids"] if old else []) - set(ids)
        if stale:
            collection.delete(ids=sorted(stale))
        manifest["files"][source] = {"hash": document["hash"], "ids": ids}
        indexed.append(source)
        print("INDEXED:", source, len(records), "chunks")
    for source in set(manifest["files"]) - current_files:
        removed = manifest["files"].pop(source)
        if removed["ids"]:
            collection.delete(ids=removed["ids"])
    result = collection.get(include=["documents", "metadatas", "embeddings"])
    expected = {id_: source for source, entry in manifest["files"].items() for id_ in entry["ids"]}
    if set(result["ids"]) != set(expected):
        raise RuntimeError("Index/manifest chunk IDs are inconsistent")
    dimensions = set()
    for i, id_ in enumerate(result["ids"]):
        if result["metadatas"][i]["source"] != expected[id_]:
            raise RuntimeError("Index/manifest source metadata is inconsistent")
        vector = result["embeddings"][i]
        dimensions.add(len(vector))
        if not result["documents"][i] or not len(vector):
            raise RuntimeError("Index contains missing text or embeddings")
    if len(dimensions) > 1:
        raise RuntimeError("Index embedding dimensions are inconsistent")
    write_json(candidate / "manifest.json", manifest)
    write_json(candidate / "result.json", {"chunks": collection.count(), "indexed": indexed, "skipped": skipped})
    print("Total stored chunks:", collection.count())



class IngestionService:
    def __init__(self, storage: Path | None = None, raw: Path | None = None,
                 processed: Path | None = None):
        self.storage = Path(storage) if storage is not None else config.STORAGE_DIR
        self.raw = Path(raw) if raw is not None else config.RAW_DOCS
        self.processed = Path(processed) if processed is not None else config.PROCESSED_DOCS

    def ingest(self, *, migrate: bool = False, timeout: float | None = None) -> IngestionResult:
        return ingest(storage=self.storage, raw=self.raw, processed=self.processed, migrate=migrate, timeout=timeout)

    def rollback(self) -> str | None:
        return IndexStore(self.storage).rollback()


def worker_main():
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        build_candidate(Path(sys.argv[2]))
    else:
        raise SystemExit("Use ingest.py for indexing")
