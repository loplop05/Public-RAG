import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from rag.index_store import IndexStore, IndexVersionError, IndexBusyError, write_json
from rag.indexing import ingest, index_config


class IndexVersionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.store = IndexStore(self.root / "storage")
        self.raw = self.root / "raw"
        self.processed = self.root / "processed"
        self.raw.mkdir()
        self.processed.mkdir()

    def ready(self, identifier):
        directory = self.store.path_for(identifier)
        (directory / "chroma").mkdir(parents=True)
        (directory / "chroma/example").write_bytes(b"database")
        write_json(directory / "manifest.json", {"config": {}, "files": {}})
        self.store.seal(identifier)
        return directory

    def test_publish_and_rollback_do_not_change_databases(self):
        first, second = "1" * 32, "2" * 32
        original = self.ready(first)
        replacement = self.ready(second)
        self.store.publish(first)
        self.store.publish(second)
        self.assertEqual(self.store.rollback(), first)
        self.assertEqual(self.store.active_path(), original)
        self.assertEqual((replacement / "chroma/example").read_bytes(), b"database")

    def test_unvalidated_or_modified_generation_cannot_activate(self):
        with self.assertRaises(IndexVersionError):
            self.store.publish("a" * 32)
        directory = self.ready("b" * 32)
        (directory / "chroma/example").write_bytes(b"corrupted")
        with self.assertRaises(IndexVersionError):
            self.store.publish("b" * 32)
        self.assertIsNone(self.store.state()["active"])

    def test_path_traversal_is_rejected(self):
        with self.assertRaises(IndexVersionError):
            self.store.path_for("../../elsewhere")

    def test_lock_rejects_simultaneous_writer_and_releases(self):
        with self.store.writer():
            with self.assertRaises(IndexBusyError):
                with self.store.writer():
                    self.fail("Second writer acquired the lock")
        with self.store.writer():
            pass

    def test_old_chunker_is_rejected_before_database_or_worker_access(self):
        self.store.root.mkdir()
        manifest = {"config": {**index_config(self.processed), "chunker_version": "old"}, "files": {}}
        write_json(self.store.root / "manifest.json", manifest)
        with patch("rag.indexing.subprocess.run") as worker, self.assertRaises(IndexVersionError):
            ingest(storage=self.store.root, raw=self.raw, processed=self.processed)
        worker.assert_not_called()
        self.assertEqual(json.loads((self.store.root / "manifest.json").read_text()), manifest)

    def test_failed_migration_leaves_active_pointer_and_legacy_untouched(self):
        (self.store.root / "chroma").mkdir(parents=True)
        legacy = self.store.root / "chroma/example"
        legacy.write_bytes(b"legacy")
        with patch("rag.indexing.subprocess.run", side_effect=RuntimeError("interrupted")):
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                ingest(storage=self.store.root, raw=self.raw, processed=self.processed, migrate=True)
        self.assertIsNone(self.store.state()["active"])
        self.assertEqual(legacy.read_bytes(), b"legacy")
        operation = next((self.store.root / "versions").glob("*/operation.json"))
        self.assertEqual(json.loads(operation.read_text())["state"], "failed")

    def test_explicit_migration_does_not_trust_a_damaged_previous_generation(self):
        generation = "c" * 32
        old = self.ready(generation)
        self.store.publish(generation)
        (old / "manifest.json").write_text("damaged")

        def worker(arguments, **unused):
            candidate = Path(arguments[-1])
            (candidate / "chroma").mkdir()
            (candidate / "chroma/example").write_bytes(b"new candidate")
            write_json(candidate / "manifest.json", {"config": index_config(self.processed), "files": {}})
            write_json(candidate / "result.json", {"chunks": 0, "indexed": [], "skipped": []})
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        with patch("rag.indexing.subprocess.run", side_effect=worker):
            result = ingest(storage=self.store.root, raw=self.raw, processed=self.processed, migrate=True)
        self.assertEqual(self.store.state()["active"], result["generation"])
        self.assertEqual((old / "manifest.json").read_text(), "damaged")
        self.assertEqual(self.store.state()["history"][-1], generation)
