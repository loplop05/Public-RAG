import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import chromadb


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class EmptyDocumentIngestTests(unittest.TestCase):
    def test_empty_replacement_removes_old_indexed_chunks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw_dir = root / "raw"
            processed_dir = root / "processed"
            storage_dir = root / "storage"
            raw_dir.mkdir(parents=True)
            processed_dir.mkdir(parents=True)
            document = processed_dir / "doc.txt"
            document.write_text("", encoding="utf-8")

            client = chromadb.PersistentClient(path=str(storage_dir / "chroma"))
            collection = client.get_or_create_collection(name="rag_documents_v1")
            collection.add(
                ids=["old-id"],
                documents=["old indexed content"],
                embeddings=[[1.0, 0.0]],
                metadatas=[{"source": "doc.txt"}],
            )
            client._system.stop()

            config = {
                "model": "sentence-transformers/all-MiniLM-L6-v2",
                "chunk_size": 180,
                "overlap": 30,
                "collection": "rag_documents_v1",
                "processed_dir": str(processed_dir),
                "text_cleanup": "pdf-cleanup-v1",
            }
            manifest = {
                "config": config,
                "files": {
                    "doc.txt": {
                        "hash": hashlib.sha256(b"old").hexdigest(),
                        "ids": ["old-id"],
                    }
                },
            }
            storage_dir.mkdir(parents=True, exist_ok=True)
            (storage_dir / "manifest.json").write_text(
                json.dumps(manifest),
                encoding="utf-8",
            )

            environment = os.environ.copy()
            environment.update({
                "RAG_DOCS_DIR": str(raw_dir),
                "RAG_PROCESSED_DIR": str(processed_dir),
                "RAG_STORAGE_DIR": str(storage_dir),
                "EMBEDDING_MODEL": "sentence-transformers/all-MiniLM-L6-v2",
                "RAG_CHUNK_SIZE": "180",
                "RAG_CHUNK_OVERLAP": "30",
                "RAG_COLLECTION": "rag_documents_v1",
            })
            result = subprocess.run(
                [sys.executable, str(PROJECT_ROOT / "ingest.py")],
                cwd=PROJECT_ROOT,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            verification = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    (
                        "import chromadb, sys; "
                        "client = chromadb.PersistentClient(path=sys.argv[1]); "
                        "collection = client.get_collection('rag_documents_v1'); "
                        "assert collection.get(ids=['old-id'])['ids'] == []"
                    ),
                    str(storage_dir / "chroma"),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(verification.returncode, 0, verification.stderr)
            saved = json.loads(
                (storage_dir / "manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(saved["files"]["doc.txt"]["ids"], [])


if __name__ == "__main__":
    unittest.main()
