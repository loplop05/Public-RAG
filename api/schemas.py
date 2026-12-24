"""HTTP request conversion; application request contracts live in rag.models."""

from typing import Any
from rag.models import AskRequest
from api.errors import APIError
from pathlib import PurePosixPath, PureWindowsPath
import base64
import binascii
import hashlib
import json


def decode_json(body):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result
    def constant(value):
        raise ValueError("nonfinite number")
    return json.loads(body.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)


def parse_ask_payload(payload: dict[str, Any]) -> AskRequest:
    """Preserve the existing question coercion and validation contract."""
    question = str(payload.get("question", "")).strip()
    if not question:
        raise ValueError("Question cannot be empty")
    return AskRequest(question)


def object_payload(payload, allowed):
    if not isinstance(payload, dict) or set(payload) - set(allowed):
        raise APIError(400, "invalid_input", "Expected a JSON object with documented fields")


def parse_query(payload, settings):
    object_payload(payload, {"question", "top_k", "mode", "source"})
    question = payload.get("question")
    if not isinstance(question, str) or not question.strip() or len(question) > settings.max_query:
        raise APIError(400, "invalid_query", "Question must be nonempty and within the query limit")
    top_k = payload.get("top_k", 5)
    if type(top_k) is not int or not 1 <= top_k <= settings.max_top_k:
        raise APIError(400, "invalid_top_k", "top_k must be an integer within the configured limit")
    mode = payload.get("mode", "hybrid")
    if not isinstance(mode, str) or mode not in {"keyword", "semantic", "hybrid"}:
        raise APIError(400, "invalid_mode", "mode must be keyword, semantic or hybrid")
    source = payload.get("source")
    if source is not None and (not isinstance(source, str) or not source or len(source) > 255
                               or "\\" in source or PurePosixPath(source).is_absolute()
                               or ":" in source or ".." in PurePosixPath(source).parts):
        raise APIError(400, "invalid_source", "source must be an indexed relative document name")
    return AskRequest(question.strip(), top_k, source, mode)


def parse_documents(payload, settings):
    object_payload(payload, {"documents"})
    documents = payload.get("documents")
    if not isinstance(documents, list) or not 1 <= len(documents) <= 20:
        raise APIError(400, "invalid_documents", "Provide between 1 and 20 documents")
    result = []
    for document in documents:
        object_payload(document, {"filename", "content_base64"})
        name, content = document.get("filename"), document.get("content_base64")
        if not isinstance(name, str) or not isinstance(content, str):
            raise APIError(400, "invalid_document", "filename and content_base64 must be strings")
        try:
            data = base64.b64decode(content, validate=True)
        except (ValueError, binascii.Error):
            raise APIError(400, "invalid_document", "content_base64 must be valid base64") from None
        result.append((name, data))
    if sum(len(data) for _, data in result) > settings.max_payload:
        raise APIError(413, "payload_too_large", "Upload exceeds the configured limit")
    return result


def public_source(value):
    value = str(value or "unknown")
    if PureWindowsPath(value).is_absolute() or PurePosixPath(value).is_absolute():
        return PureWindowsPath(value).name
    return value.replace("\\", "/")


def document_id(source):
    return hashlib.sha256(public_source(source).encode("utf-8")).hexdigest()


EVIDENCE_FIELDS = {"id", "text", "file_type", "chunk_index", "section_title", "word_start", "word_end",
                   "distance", "score", "semantic_score", "keyword_score", "bm25_score", "rerank_score",
                   "search_mode", "evidence_role", "supports_chunk_id"}


def public_evidence(chunks):
    return [dict({k: v for k, v in chunk.items() if k in EVIDENCE_FIELDS},
                 source=public_source(chunk.get("source")),
                 document_id=document_id(chunk.get("source"))) for chunk in chunks]
