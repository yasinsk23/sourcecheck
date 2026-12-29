"""Domain errors.

These exceptions are raised by services and adapters and carry no FastAPI
dependency. The API layer maps them to HTTP responses (see ``app.main``).
"""

from __future__ import annotations

from typing import Any


class SourceCheckError(Exception):
    """Base class for all expected application errors."""

    code = "internal_error"
    status_code = 500
    message = "Unexpected error."

    def __init__(self, message: str | None = None, *, details: Any = None) -> None:
        self.message = message or self.message
        self.details = details
        super().__init__(self.message)


class ValidationError(SourceCheckError):
    code = "validation_error"
    status_code = 422
    message = "The request is not valid."


class AuthenticationError(SourceCheckError):
    code = "authentication_required"
    status_code = 401
    message = "Valid credentials are required."


class PermissionDeniedError(SourceCheckError):
    code = "permission_denied"
    status_code = 403
    message = "You do not have permission to perform this action."


class NotFoundError(SourceCheckError):
    code = "not_found"
    status_code = 404
    message = "The requested resource does not exist."


class ConflictError(SourceCheckError):
    code = "conflict"
    status_code = 409
    message = "The resource already exists."


class UnsupportedSourceError(SourceCheckError):
    code = "unsupported_source"
    status_code = 422
    message = "This source category or URL is not supported yet."


class UnsafeUrlError(SourceCheckError):
    code = "unsafe_url"
    status_code = 422
    message = "The URL is not allowed."


class AdapterError(SourceCheckError):
    """An external provider failed or returned unusable data."""

    code = "source_fetch_failed"
    status_code = 502
    message = "Could not retrieve source metadata."


class SourceUnavailableError(AdapterError):
    """The repository or resource does not exist or is not public."""

    code = "source_unavailable"
    status_code = 404
    message = "The source was not found or is not public."


class RateLimitedError(AdapterError):
    code = "upstream_rate_limited"
    status_code = 429
    message = "The source provider rate limit was reached. Try again later."
