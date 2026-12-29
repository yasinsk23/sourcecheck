"""Adapter registry.

Only the GitHub adapter exists in this milestone. Dataset, font, model and
media adapters are added in later milestones.
"""

from __future__ import annotations

import httpx

from app.adapters.base import SourceAdapter
from app.adapters.github import GitHubAdapter
from app.config import Settings, get_settings
from app.core.errors import UnsupportedSourceError
from app.domain.enums import SourceCategory

# Test hook: every new adapter client uses this transport when set.
_http_transport: httpx.AsyncBaseTransport | None = None


def set_http_transport(transport: httpx.AsyncBaseTransport | None) -> None:
    global _http_transport
    _http_transport = transport


def get_http_transport() -> httpx.AsyncBaseTransport | None:
    return _http_transport


def get_adapter(category: str, settings: Settings | None = None) -> SourceAdapter:
    settings = settings or get_settings()
    if category == SourceCategory.GITHUB_REPOSITORY.value:
        return GitHubAdapter(settings, transport=_http_transport)
    raise UnsupportedSourceError(
        f"Source category '{category}' is not supported yet. Supported: github_repository.",
        details={"category": category},
    )


def validate_supported_category(category: str) -> None:
    if category not in {SourceCategory.GITHUB_REPOSITORY.value}:
        raise UnsupportedSourceError(
            f"Source category '{category}' is not supported yet. Supported: github_repository.",
            details={"category": category},
        )
