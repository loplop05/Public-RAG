"""Immutable index generations with an atomic active pointer.

Legacy databases are never modified by migrations. A failed build is retained
as an unpublished generation, and process death releases the OS writer lock.
"""

import atexit
import json
import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path


class IndexVersionError(RuntimeError):
    pass


class IndexBusyError(RuntimeError):
    pass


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


def write_json(path: Path, value: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


class IndexStore:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()

    def state(self) -> dict:
        path = self.root / "active-index.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"active": None, "history": []}

    def path_for(self, generation: str | None) -> Path:
        if generation is None:
            return self.root
        if not re.fullmatch(r"[0-9a-f]{32}", generation):
            raise IndexVersionError("Invalid index generation identifier")
        path = self.root / "versions" / generation
        if not path.resolve().is_relative_to(self.root):
            raise IndexVersionError("Index generation escapes storage")
        return path

    def active_path(self) -> Path:
        state = self.state()
        path = self.path_for(state["active"])
        if state["active"] is not None:
            self.verify(state["active"])
        return path

    @contextmanager
    def writer(self):
        self.root.mkdir(parents=True, exist_ok=True)
        # The file persists; the kernel lock, not its existence, owns the writer.
        with (self.root / ".index.lock").open("a+b") as handle:
            handle.seek(0, 2)
            if handle.tell() == 0:
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as error:
                raise IndexBusyError("Another indexing operation is running") from error
            try:
                yield
            finally:
                handle.seek(0)
                if os.name == "nt":
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def seal(self, generation: str) -> None:
        path = self.path_for(generation)
        files = [path / "manifest.json", *(path / "chroma").rglob("*")]
        hashes = {file.relative_to(path).as_posix(): sha256(file.read_bytes()).hexdigest() for file in files if file.is_file()}
        write_json(path / "ready.json", {"files": hashes})

    def verify(self, generation: str) -> None:
        path = self.path_for(generation)
        ready = path / "ready.json"
        if not ready.is_file():
            raise IndexVersionError("Index generation has not completed validation")
        for name, expected in json.loads(ready.read_text(encoding="utf-8"))["files"].items():
            file = (path / name).resolve()
            if not file.is_relative_to(path.resolve()) or not file.is_file():
                raise IndexVersionError("Index generation is incomplete")
            if sha256(file.read_bytes()).hexdigest() != expected:
                raise IndexVersionError("Index generation changed after validation")

    def publish(self, generation: str) -> None:
        self.verify(generation)
        previous = self.state()
        write_json(self.root / "active-index.json", {
            "active": generation, "history": [*previous["history"], previous["active"]],
        })

    def rollback(self) -> str | None:
        with self.writer():
            state = self.state()
            if not state["history"]:
                raise IndexVersionError("No previous index to roll back to")
            previous = state["history"][-1]
            if previous is not None:
                self.verify(previous)
            elif not (self.root / "chroma").is_dir():
                raise IndexVersionError("Legacy index is unavailable")
            write_json(self.root / "active-index.json", {"active": previous, "history": state["history"][:-1]})
            return previous
