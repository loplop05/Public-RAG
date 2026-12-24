"""Standalone standard-library client. Copy this file into an external project."""
import base64
import json
import random
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from http.client import HTTPException


class RAGAPIError(RuntimeError):
    def __init__(self, status, code, message, request_id=None):
        super().__init__(message)
        self.status, self.code, self.request_id = status, code, request_id


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class PublicRAGClient:
    def __init__(self, base_url, api_key, *, timeout=30, retries=2):
        parsed = urlsplit(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("Use an HTTP(S) service URL without credentials, query or fragment")
        if timeout <= 0 or not 0 <= retries <= 5:
            raise ValueError("Use a positive timeout and 0 to 5 retries")
        self.base_url, self.api_key = base_url.rstrip("/"), api_key
        self.timeout, self.retries = timeout, retries
        self.opener = build_opener(NoRedirects())

    def _request(self, path, payload=None, *, retry_safe=False, headers=None):
        data = json.dumps(payload, allow_nan=False).encode() if payload is not None else None
        request_headers = {"Accept": "application/json", "X-API-Key": self.api_key}
        if data is not None:
            request_headers["Content-Type"] = "application/json"
        request_headers.update(headers or {})
        attempts = self.retries + 1 if retry_safe else 1
        for attempt in range(attempts):
            try:
                request = Request(self.base_url + path, data=data, headers=request_headers)
                with self.opener.open(request, timeout=self.timeout) as response:
                    if response.headers.get_content_type() != "application/json":
                        raise RAGAPIError(response.status, "invalid_response", "Expected a JSON response")
                    return json.load(response)
            except HTTPError as error:
                status = error.code
                request_id = error.headers.get("X-Request-ID")
                try:
                    result = json.load(error)
                    details = result.get("error", {})
                    code, message = details.get("code", "http_error"), details.get("message", "RAG request failed")
                except (ValueError, AttributeError):
                    code, message = "http_error", "RAG request failed"
                finally:
                    error.close()
                failure = RAGAPIError(status, code, message, request_id)
                if status not in {429, 503, 504} or attempt + 1 == attempts:
                    raise failure from None
            except (URLError, TimeoutError, ConnectionError, HTTPException):
                if attempt + 1 == attempts:
                    raise RAGAPIError(None, "network_error", "RAG service could not be reached") from None
            except (ValueError, UnicodeError):
                raise RAGAPIError(None, "invalid_response", "RAG service returned invalid JSON") from None
            time.sleep(min(.25 * 2**attempt + random.uniform(0, .1), 5))

    def retrieve(self, question, *, top_k=5, mode="hybrid", source=None):
        return self._request("/api/v1/retrieve", {"question": question, "top_k": top_k, "mode": mode, "source": source}, retry_safe=True)

    def ask(self, question, *, top_k=5, mode="hybrid", source=None):
        # Generation may incur cost: never automatically retry.
        return self._request("/api/v1/ask", {"question": question, "top_k": top_k, "mode": mode, "source": source})

    def documents(self):
        return self._request("/api/v1/documents", retry_safe=True)

    def ingest(self, documents, *, idempotency_key):
        payload = {"documents": [{"filename": name, "content_base64": base64.b64encode(data).decode("ascii")}
                                  for name, data in documents.items()]}
        return self._request("/api/v1/ingest", payload, retry_safe=True, headers={"Idempotency-Key": idempotency_key})
