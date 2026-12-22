"""Compare Chroma indexes using disposable snapshots; never open originals.

Example: python scripts/compare_indexes.py --historical storage --fresh other/storage
    --documents data/processed --output index-comparison.json
"""

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path


def _fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _vector_difference(before, after):
    if len(before) != len(after):
        return {"before_dimensions": len(before), "after_dimensions": len(after)}
    before_norm = math.sqrt(sum(value * value for value in before))
    after_norm = math.sqrt(sum(value * value for value in after))
    return {
        "dimensions": len(before),
        "exact_match": before == after,
        "max_absolute_delta": max((abs(x - y) for x, y in zip(before, after)), default=0),
        "cosine_similarity": (
            sum(x * y for x, y in zip(before, after)) / (before_norm * after_norm)
            if before_norm and after_norm else None
        ),
        "before_sha256": _fingerprint(before),
        "after_sha256": _fingerprint(after),
    }


def compare_exports(before, after, documents=None):
    """Keep ID collisions visible even when chunk counts or metadata match."""
    old, new = before["records"], after["records"]
    shared = old.keys() & new.keys()
    changed = []
    for id_ in sorted(old.keys() | new.keys()):
        left, right = old.get(id_), new.get(id_)
        if left == right:
            continue
        item = {"id": id_}
        for label, record in (("before", left), ("after", right)):
            item[label] = (
                {"text": record["text"], "metadata": record["metadata"], "embedding_sha256": _fingerprint(record["embedding"])}
                if record else None
            )
        if left and right:
            item.update({
                "text_changed": left["text"] != right["text"],
                "metadata_changed": left["metadata"] != right["metadata"],
                "embedding_difference": _vector_difference(left["embedding"], right["embedding"]),
            })
        changed.append(item)
    manifests = {}
    for source in sorted(before["manifest"]["files"].keys() | after["manifest"]["files"].keys()):
        left = before["manifest"]["files"].get(source)
        right = after["manifest"]["files"].get(source)
        item = {"before": left, "after": right}
        if documents is not None:
            base = Path(documents).resolve()
            path = (base / source).resolve()
            if not path.is_relative_to(base):
                raise ValueError("Manifest source escapes the document directory")
            item["current_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        manifests[source] = item
    config_keys = before["manifest"]["config"].keys() | after["manifest"]["config"].keys()
    return {
        "summary": {
            "before_chunks": len(old), "after_chunks": len(new),
            "added_ids": sorted(new.keys() - old.keys()),
            "removed_ids": sorted(old.keys() - new.keys()),
            "shared_ids": len(shared),
            "same_id_text_changes": sum(old[id_]["text"] != new[id_]["text"] for id_ in shared),
            "same_id_metadata_changes": sum(old[id_]["metadata"] != new[id_]["metadata"] for id_ in shared),
            "same_id_embedding_changes": sum(old[id_]["embedding"] != new[id_]["embedding"] for id_ in shared),
            "before_sources": dict(sorted(Counter(record["metadata"]["source"] for record in old.values()).items())),
            "after_sources": dict(sorted(Counter(record["metadata"]["source"] for record in new.values()).items())),
        },
        "configuration_differences": {
            key: {"before": before["manifest"]["config"].get(key), "after": after["manifest"]["config"].get(key)}
            for key in sorted(config_keys)
            if before["manifest"]["config"].get(key) != after["manifest"]["config"].get(key)
        },
        "manifests": manifests,
        "chunks": changed,
    }


def _export_snapshot(storage, collection):
    import chromadb

    data = chromadb.PersistentClient(path=str(storage / "chroma")).get_collection(collection).get(
        include=["documents", "metadatas", "embeddings"],
    )
    return {
        "manifest": json.loads((storage / "manifest.json").read_text(encoding="utf-8")),
        "records": {
            id_: {"text": data["documents"][i], "metadata": data["metadatas"][i], "embedding": data["embeddings"][i].tolist()}
            for i, id_ in enumerate(data["ids"])
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--historical", type=Path)
    parser.add_argument("--fresh", type=Path)
    parser.add_argument("--documents", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--collection", default="rag_documents_v1")
    parser.add_argument("--export-snapshot", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.export_snapshot:
        print(json.dumps(_export_snapshot(args.export_snapshot, args.collection)))
        return
    if not args.historical or not args.fresh or not args.output:
        parser.error("--historical, --fresh and --output are required")
    exports = []
    # Stop writers before comparing: filesystem copying is not an online SQLite backup.
    with tempfile.TemporaryDirectory(prefix="rag-index-compare-") as directory:
        for index, origin in enumerate((args.historical, args.fresh)):
            snapshot = Path(directory) / str(index)
            shutil.copytree(origin, snapshot)
            result = subprocess.run(
                [sys.executable, str(Path(__file__).resolve()), "--export-snapshot", str(snapshot), "--collection", args.collection],
                capture_output=True, text=True, encoding="utf-8", check=True,
            )
            exports.append(json.loads(result.stdout))
        # Export subprocesses have exited, releasing native file handles on Windows.
    report = compare_exports(*exports, documents=args.documents)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
