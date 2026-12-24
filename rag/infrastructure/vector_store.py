"""Chroma connections, disposable reader snapshots and build collections."""

import atexit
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
