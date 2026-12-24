"""Machine-readable v1 contract, served without importing model providers."""


def specification():
    query = {"type": "object", "additionalProperties": False, "required": ["question"], "properties": {
        "question": {"type": "string", "minLength": 1, "maxLength": 4000},
        "top_k": {"type": "integer", "minimum": 1, "maximum": 1000, "default": 5},
        "mode": {"type": "string", "enum": ["keyword", "semantic", "hybrid"], "default": "hybrid"},
        "source": {"type": ["string", "null"], "maxLength": 255}}}
    upload = {"type": "object", "additionalProperties": False, "required": ["documents"], "properties": {
        "documents": {"type": "array", "minItems": 1, "maxItems": 20, "items": {
            "type": "object", "additionalProperties": False, "required": ["filename", "content_base64"],
            "properties": {"filename": {"type": "string", "maxLength": 160},
                           "content_base64": {"type": "string", "contentEncoding": "base64"}}}}}}
    schemas = {"Query": query, "Ingest": upload,
               "Error": {"type": "object", "required": ["api_version", "request_id", "error"], "properties": {
                   "api_version": {"const": "1"}, "request_id": {"type": "string"},
                   "error": {"type": "object", "required": ["code", "message"], "properties": {
                       "code": {"type": "string"}, "message": {"type": "string"}}}}},
               "Evidence": {"type": "object", "properties": {
                   "id": {"type": "string"}, "document_id": {"type": "string"}, "source": {"type": "string"},
                   "text": {"type": "string"}, "score": {"type": "number"}, "chunk_index": {"type": "integer"}}},
               "Result": {"type": "object", "required": ["api_version", "request_id"], "properties": {
                   "api_version": {"const": "1"}, "request_id": {"type": "string"},
                   "evidence": {"type": "array", "items": {"$ref": "#/components/schemas/Evidence"}},
                   "answer": {"type": "string"}, "sources": {"type": "array", "items": {"type": "object"}},
                   "retrieval": {"type": "object"}, "documents": {"type": "array", "items": {"type": "object"}},
                   "index_version": {"type": ["string", "null"]}, "status": {"type": "string"}}}}
    paths = {}
    for method, path, body, permission in (
            ("post", "/api/v1/retrieve", "Query", "retrieve"),
            ("post", "/api/v1/ask", "Query", "generate and retrieve"),
            ("post", "/api/v1/ingest", "Ingest", "ingest"),
            ("get", "/api/v1/documents", None, "retrieve"),
            ("get", "/api/v1/metrics", None, "admin"),
            ("get", "/health/live", None, "public"),
            ("get", "/health/ready", None, "public")):
        operation = {"operationId": path.rsplit("/", 1)[-1], "description": f"Required permission: {permission}.",
                     "responses": {"200": {"description": "Success", "content": {"application/json": {
                         "schema": {"$ref": "#/components/schemas/Result"}}}}}}
        for status in (400, 401, 403, 404, 405, 409, 413, 415, 429, 503, 504):
            operation["responses"][str(status)] = {"description": "Safe error", "content": {"application/json": {
                "schema": {"$ref": "#/components/schemas/Error"}}}}
        if permission == "public":
            operation["security"] = []
        if body:
            operation["requestBody"] = {"required": True, "content": {"application/json": {
                "schema": {"$ref": f"#/components/schemas/{body}"}}}}
        if body == "Ingest":
            operation["parameters"] = [{"in": "header", "name": "Idempotency-Key", "required": True,
                                        "schema": {"type": "string", "minLength": 8, "maxLength": 128}}]
        paths[path] = {method: operation}
    return {"openapi": "3.1.0", "info": {"title": "Public RAG", "version": "1.0.0",
             "description": "Shared knowledge base. Limits shown are defaults; deployments may configure stricter values."},
            "security": [{"APIKey": []}], "paths": paths,
            "components": {"securitySchemes": {"APIKey": {"type": "apiKey", "in": "header", "name": "X-API-Key"}},
                           "schemas": schemas}}
