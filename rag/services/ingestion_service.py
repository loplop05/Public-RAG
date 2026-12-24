"""Copy-on-write ingestion; only a short-lived worker opens candidate databases."""

import json
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
from time import time
import logging

from rag import config
from rag.models import IngestionResult
from rag.core.chunker import CHUNKER_VERSION, chunk_text_with_metadata
from rag.infrastructure.manifest import IndexStore, IndexVersionError, IndexBusyError, write_json
from rag.core.loader import PDF_CLEANUP_VERSION, load_documents
from rag.services.upload_operations import CURRENT_OPERATION, record_progress


class IngestionError(RuntimeError):
    def __init__(self, category, *, published=False):
        super().__init__("Ingestion requires administrative reconciliation" if published else "Ingestion failed")
        self.category, self.published = category, published


def save_operation(candidate, operation, **fields):
    operation.update(fields, updated_at=time())
    write_json(candidate / "operation.json", operation)
    record_progress(generation=operation["generation"], phase=operation["state"],
                    publication=operation.get("publication", "pending"),
                    documents_moved=operation.get("documents_moved", False),
                    moved_count=len(operation.get("moved", [])),
                    reader_refresh=operation.get("reader_refresh", "pending"))


def finish_movement(candidate, operation, raw, processed):
    """Resume only recorded moves; a missing source needs a matching destination."""
    job = json.loads((candidate / "job.json").read_text(encoding="utf-8"))
    if Path(job["config"]["processed_dir"]).resolve() != processed.resolve():
        raise IndexVersionError("Recovery requires the original document directories")
    moved = operation.setdefault("moved", [])
    for document in job["documents"] if not operation.get("migrate") else ():
        if not document["new"]:
            continue
        source = document["source"]
        origin, destination = raw / source, processed / source
        if (origin.resolve() != Path(document["path"]).resolve() or
                not origin.resolve().is_relative_to(raw.resolve()) or
                not destination.resolve().is_relative_to(processed.resolve())):
            raise IndexVersionError("Document movement escapes configured directories")
        expected = document["hash"]
        if origin.exists():
            if sha256(origin.read_bytes()).hexdigest() != expected or destination.exists():
                raise IndexVersionError("Document movement requires reconciliation")
            destination.parent.mkdir(parents=True, exist_ok=True)
            origin.replace(destination)
        elif not destination.is_file() or sha256(destination.read_bytes()).hexdigest() != expected:
            raise IndexVersionError("Published document is unavailable")
        if source not in moved:
            moved.append(source)
        save_operation(candidate, operation, state="moving")
    save_operation(candidate, operation, state="awaiting_refresh" if operation.get("api_operation") else "completed",
                   documents_moved=True)
    return moved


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
        current = store.path_for(store.state()["active"]) / "operation.json"
        if current.is_file():
            entry = json.loads(current.read_text(encoding="utf-8"))
            if entry.get("schema_version") == 2:
                unresolved = entry.get("state") != "completed"
                if entry.get("api_operation"):
                    reservation = json.loads(Path(entry["api_operation"]).read_text(encoding="utf-8"))
                    unresolved = unresolved or reservation.get("state") != "succeeded"
                if unresolved:
                    raise IndexBusyError("Active ingestion requires administrative reconciliation")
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
        reservation = CURRENT_OPERATION.get()
        operation = {"schema_version": 2, "generation": generation, "state": "building", "created_at": time(),
                     "migrate": migrate, "moved": [], "publication": "pending",
                     "reader_refresh": "pending" if reservation else "not_required",
                     "api_operation": str(reservation) if reservation else None}
        published = False
        try:
            save_operation(candidate, operation)
            documents = []
            for path, source, is_new in document_files(raw, processed):
                if is_new and not migrate and ((processed / source).exists() or (processed / source).is_symlink()):
                    raise IndexVersionError("Document replacement requires administrative reconciliation")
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
            save_operation(candidate, operation, state="validated")
            store.publish(generation)
            published = True
            save_operation(candidate, operation, state="published", publication="completed")
            moved = finish_movement(candidate, operation, raw, processed)
            report = json.loads((candidate / "result.json").read_text(encoding="utf-8"))
            return {**report, "generation": generation, "moved": moved, "log": result.stdout}
        except BaseException as error:
            # The pointer is authoritative even if publication's final journal write failed.
            try:
                state = store.state()
                published = published or generation in {state["active"], *state["history"]}
            except Exception:
                published = True  # Ambiguous publication must preserve originals.
            category = ("timeout" if isinstance(error, subprocess.TimeoutExpired) else
                        "storage" if isinstance(error, OSError) else
                        "index_validation" if isinstance(error, IndexVersionError) else "worker")
            try:
                save_operation(candidate, operation, state="reconciliation_required" if published else "failed",
                               publication="completed" if published else "pending", error_category=category)
            except Exception:
                pass  # Preserve the original failure when storage itself is unavailable.
            logging.getLogger("public_rag").warning(
                'ingestion_failed category=%s published=%s generation=%s', category, published, generation)
            if not isinstance(error, Exception):
                raise
            raise IngestionError(category, published=published) from None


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

    def reader_refreshed(self, generation):
        store = IndexStore(self.storage)
        with store.writer():
            candidate = store.path_for(generation)
            operation = json.loads((candidate / "operation.json").read_text(encoding="utf-8"))
            if not operation.get("documents_moved"):
                raise IndexVersionError("Document movement is incomplete")
            save_operation(candidate, operation, state="completed", reader_refresh="completed")

    def reader_refresh_started(self, generation):
        store = IndexStore(self.storage)
        with store.writer():
            candidate = store.path_for(generation)
            operation = json.loads((candidate / "operation.json").read_text(encoding="utf-8"))
            save_operation(candidate, operation, state="refreshing", reader_refresh="started")

    def recover(self, generation, *, acknowledge_refresh=False):
        """Reconcile an interrupted operation without ever publishing a candidate."""
        store = IndexStore(self.storage)
        candidate = store.path_for(generation)
        with store.writer(), IndexStore(store.root / ".worker-locks" / generation).writer():
            operation = json.loads((candidate / "operation.json").read_text(encoding="utf-8"))
            if operation.get("schema_version") != 2 or operation.get("generation") != generation:
                raise IndexVersionError("Legacy operation requires manual reconciliation")
            state = store.state()
            referenced = generation in {state["active"], *state["history"]}
            if not referenced:
                if operation.get("publication") == "completed" or operation.get("state") not in {
                        "building", "validated", "failed", "aborted"}:
                    raise IndexVersionError("Publication history requires manual reconciliation")
                save_operation(candidate, operation, state="aborted")
                return operation
            if state["active"] != generation:
                raise IndexVersionError("Recover the active generation before changing rollback history")
            store.verify(generation)
            if not operation.get("documents_moved"):
                save_operation(candidate, operation, state="published", publication="completed")
                finish_movement(candidate, operation, self.raw.resolve(), self.processed.resolve())
            if acknowledge_refresh and operation.get("api_operation"):
                # Operator has restarted/refreshed every serving reader before acknowledging.
                path = Path(operation["api_operation"])
                entry = json.loads(path.read_text(encoding="utf-8"))
                if entry.get("generation") != generation or not entry.get("files"):
                    raise IndexVersionError("API reservation requires manual reconciliation")
                save_operation(candidate, operation, state="completed", reader_refresh="completed")
                if entry.get("state") != "succeeded":
                    entry.update(state="succeeded", phase="completed", reader_refresh="completed",
                                 reconciliation_required=False, updated_at=time(),
                                 result={"files": entry["files"], "index_version": generation, "status": "indexed"})
                    write_json(path, entry)
            return operation


def worker_main():
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        candidate = Path(sys.argv[2]).resolve()
        with IndexStore(candidate.parent.parent / ".worker-locks" / candidate.name).writer():
            operation = json.loads((candidate / "operation.json").read_text(encoding="utf-8"))
            if operation.get("state") != "building":
                raise IndexVersionError("Candidate is no longer available for building")
            build_candidate(candidate)
    else:
        raise SystemExit("Use ingest.py for indexing")
