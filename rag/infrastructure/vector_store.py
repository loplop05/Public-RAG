"""Chroma connections, disposable reader snapshots and build collections."""

import atexit
from collections import defaultdict
import shutil
import tempfile
from pathlib import Path

from rag.infrastructure.manifest import IndexStore, IndexVersionError

class IndexReader:
    """Own a disposable read snapshot; Chroma can mutate even on client startup."""

    def __init__(self, root: Path, collection_name: str):
        self.store = IndexStore(root)
        self.collection_name = collection_name
        self.client = None
        self.generation = None
        self.temporary = None

    def open(self):
        import chromadb

        active = self.store.active_path()
        self.generation = active.name if active.parent.name == "versions" else "legacy"
        if not (active / "chroma").is_dir():
            raise IndexVersionError("No index exists. Run ingest.py before startup.")
        self.temporary = tempfile.TemporaryDirectory(prefix="public-rag-reader-")
        atexit.register(self.close)
        path = Path(self.temporary.name) / "chroma"
        try:
            shutil.copytree(active / "chroma", path)
            self.client = chromadb.PersistentClient(path=str(path))
            return self.client.get_collection(self.collection_name)
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.client is not None:
            # Each reader owns a unique path/system; stopping it cannot affect
            # another service. Chroma 1.5 has no public PersistentClient.close().
            self.client._system.stop()
            self.client = None
        if self.temporary is not None:
            self.temporary.cleanup()
            self.temporary = None
        atexit.unregister(self.close)

    def check_dependencies(self):
        """Bounded metadata/connection checks; no index scan or snapshot copy."""
        if self.client is None or self.temporary is None:
            raise IndexVersionError("Index reader is closed")
        state = self.store.state()
        expected = state["active"] or "legacy"
        if self.generation != expected:
            raise IndexVersionError("Index reader requires refresh")
        active = self.store.path_for(state["active"])
        if not (active / "chroma").is_dir() or (state["active"] and not (active / "ready.json").is_file()):
            raise IndexVersionError("Active index is unavailable")
        if not (Path(self.temporary.name) / "chroma").is_dir():
            raise IndexVersionError("Index reader snapshot is unavailable")
        self.client.heartbeat()


def create_build_collection(path: Path, collection_name: str):
    """Open only an unpublished candidate; the worker process owns its lifetime."""
    import chromadb
    return chromadb.PersistentClient(path=str(path)).get_or_create_collection(collection_name)


def records_from_chroma(result: dict, nested: bool = False) -> list[dict]:
    ids = result.get("ids", [])
    documents = result.get("documents", []) or []
    metadatas = result.get("metadatas", []) or []
    distances = result.get("distances", []) or []

    if nested:
        ids = ids[0] if ids else []
        documents = documents[0] if documents else []
        metadatas = metadatas[0] if metadatas else []
        distances = distances[0] if distances else []

    records = []
    for index, chunk_id in enumerate(ids):
        metadata = metadatas[index] if index < len(metadatas) else {}
        records.append({
            "id": chunk_id,
            "text": documents[index] if index < len(documents) else "",
            "source": (metadata or {}).get("source", "unknown"),
            "file_name": (metadata or {}).get("file_name", ""),
            "file_type": (metadata or {}).get("file_type", ""),
            "section_title": (metadata or {}).get("section_title", ""),
            "distance": distances[index] if index < len(distances) else None,
            "chunk_index": (metadata or {}).get("chunk_index", index),
            "word_start": (metadata or {}).get("word_start"),
            "word_end": (metadata or {}).get("word_end"),
        })
    return records


def semantic_score(distance: float | None) -> float:
    if distance is None:
        return 0.0
    # The collection uses Chroma's default squared-L2 distance and embeddings
    # are normalized, so cosine similarity is 1 - (distance / 2).
    return max(0.0, min(1.0, 1.0 - float(distance) / 2.0))


def read_records(collection, source=None):
    options = {"include": ["documents", "metadatas"]}
    if source is not None:
        options["where"] = {"source": source}
    return records_from_chroma(collection.get(**options))


def query_records(collection, vector, count, source=None):
    options = {"query_embeddings": [vector], "n_results": count,
               "include": ["documents", "metadatas", "distances"]}
    if source is not None:
        options["where"] = {"source": source}
    return records_from_chroma(collection.query(**options), nested=True)


def evidence_positions(collection, source):
    """Return unique explicit positions, or None when the source read fails."""
    try:
        raw = collection.get(where={"source": source}, include=["documents", "metadatas"])
    except Exception:
        return None
    records = records_from_chroma(raw)
    positions = defaultdict(list)
    for record, metadata in zip(records, raw.get('metadatas') or []):
        index = (metadata or {}).get('chunk_index')
        if type(index) is int and index >= 0 and record['source'] == source:
            positions[index].append(record)
    return {index: values[0] for index, values in positions.items() if len(values) == 1}
