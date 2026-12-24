"""Versioned transport adapter; workflows live in application services."""
from api.errors import APIError
from api.schemas import parse_query, parse_documents, public_evidence, public_source, document_id
from rag.services.document_service import DocumentError, validate_documents
from rag.services.upload_operations import OperationConflict, OperationCapacity
from rag.config import PROCESSED_DOCS


def dispatch(handler, path, payload=None):
    server, request_id = handler.server, handler.request_id
    service, settings = server.rag_service, server.settings
    envelope = {"api_version": "1", "request_id": request_id}
    if path in {"/api/v1/retrieve", "/api/v1/ask"}:
        request = parse_query(payload, settings)
        if path.endswith("retrieve"):
            chunks, version = service.query_snapshot(request)
            result = {"evidence": public_evidence(chunks)}
        else:
            answer, version = service.query_snapshot(request, generate=True)
            result = {"answer": answer["answer"], "evidence": public_evidence(answer["evidence"]),
                      "sources": [{**{key: value for key, value in source.items() if key in {"id", "chunk_index", "section_title"}},
                                   "source": public_source(source["source"])} for source in answer["sources"]]}
            chunks = answer["evidence"]
        result["retrieval"] = {"mode": request.method, "top_k": request.k, "source": request.source,
                               "returned": len(chunks), "index_version": version}
    elif path == "/api/v1/documents":
        export, version = service.documents_snapshot()
        result = {"documents": [{"id": document_id(doc["source"]), "source": public_source(doc["source"]),
                                  "file_type": doc.get("file_type", ""), "chunk_count": doc["chunk_count"]}
                                 for doc in export["documents"]],
                  "total_documents": export["total_documents"], "total_chunks": export["total_chunks"],
                  "index_version": version}
    elif path == "/api/v1/ingest":
        documents = parse_documents(payload, settings)
        def ingest():
            outcome = server.document_service.ingest(documents, raw=handler.raw_dir(), processed=PROCESSED_DOCS,
                                                       failed=handler.failed_dir(), limit=settings.max_payload,
                                                       timeout=settings.ingestion_timeout)
            return {"files": [name for name, _ in documents], "index_version": outcome.get("generation"),
                    "status": "indexed"}
        try:
            validate_documents(documents, settings.max_payload)
            result = server.upload_operations.execute(handler.headers.get("Idempotency-Key"), documents, ingest,
                                                       principal=getattr(handler, "principal", "shared"))
        except DocumentError as error:
            raise APIError(400, "invalid_document", str(error)) from None
        except OperationConflict as error:
            raise APIError(409, "ingestion_conflict", str(error)) from None
        except OperationCapacity:
            raise APIError(503, "operation_capacity", "Operation journal requires maintenance") from None
    elif path == "/health/live":
        result = {"status": "live"}
    elif path == "/health/ready":
        result = service.readiness()
    else:
        raise APIError(404, "not_found", "Endpoint not found")
    return {**envelope, **result}
