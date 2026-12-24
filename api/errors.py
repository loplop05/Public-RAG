"""Public errors contain only deliberately selected messages."""


class APIError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def error_body(error, request_id):
    return {"api_version": "1", "request_id": request_id,
            "error": {"code": error.code, "message": error.message}}
