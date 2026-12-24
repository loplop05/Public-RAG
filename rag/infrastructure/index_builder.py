"""Candidate index worker: document conversion and vendor-specific writes."""
import json
from hashlib import sha256
from pathlib import Path
from rag.core.chunker import chunk_text_with_metadata
from rag.core.loader import load_documents
from rag.infrastructure.manifest import write_json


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
