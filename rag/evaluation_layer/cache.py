"""Existing answer-cache fingerprints and atomic JSON cache persistence."""

import hashlib
import json
from pathlib import Path


def _answer_cache_key(model, question, context):
    context_hash = hashlib.sha256(context.encode("utf-8")).hexdigest()
    payload = json.dumps(
        {"model": model or "", "question": question, "context_hash": context_hash},
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest(), context_hash


def _load_answer_cache(cache_path):
    try:
        payload = json.loads(Path(cache_path).read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _save_answer_cache(cache_path, cache):
    path = Path(cache_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    temp_path.replace(path)
