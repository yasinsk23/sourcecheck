"""Common source adapter interface.

Every adapter implements the same five operations so the rest of the system
does not depend on provider details:

- validate_url
- fetch_metadata
- collect_evidence
- calculate_fingerprint
- detect_changes

Adapters must not download complete datasets, model weights or streams.
"""

from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.domain.enums import ChangeClass, EvidenceType, SourceCategory


def canonical_json_bytes(value: object) -> bytes:
    """Deterministic JSON encoding used for fingerprints and hashes."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class NormalizedSource:
    provider: str
    category: str
    canonical_id: str
    url: str  # canonical human URL
    owner: str | None = None
    name: str | None = None
    reference: str | None = None


@dataclass(frozen=True)
class SourceMetadata:
    provider: str
    canonical_id: str
    url: str
    name: str
    description: str | None = None
    default_branch: str | None = None
    revision: str | None = None
    license_spdx: str | None = None
    license_name: str | None = None
    license_declared: bool = False
    license_file_path: str | None = None
    files: dict[str, str] = field(default_factory=dict)  # path -> sha256
    raw: dict = field(default_factory=dict)


@dataclass(frozen=True)
class EvidenceDraft:
    evidence_type: EvidenceType
    title: str
    url: str | None
    content: str | None
    content_type: str = "text/plain"
    extracted: dict = field(default_factory=dict)
    is_private: bool = False

    @property
    def content_bytes(self) -> bytes:
        return (self.content or "").encode("utf-8")

    @property
    def content_hash(self) -> str:
        return sha256_hex(self.content_bytes)


@dataclass(frozen=True)
class Fingerprint:
    primary: str
    components: dict


@dataclass(frozen=True)
class Change:
    field: str
    classification: ChangeClass
    description: str
    before: object = None
    after: object = None

    def to_dict(self) -> dict:
        return {
            "field": self.field,
            "classification": self.classification.value,
            "description": self.description,
            "before": self.before,
            "after": self.after,
        }


@dataclass(frozen=True)
class ChangeReport:
    classification: ChangeClass
    changes: list[Change]

    def to_dict(self) -> dict:
        return {
            "classification": self.classification.value,
            "changes": [change.to_dict() for change in self.changes],
        }


class SourceAdapter(ABC):
    provider: str
    category: str

    @abstractmethod
    def validate_url(self, url: str) -> NormalizedSource:
        """Validate and normalize a source URL. Raises UnsafeUrlError/ValidationError."""

    @abstractmethod
    async def fetch_metadata(self, source: NormalizedSource) -> SourceMetadata:
        """Retrieve public metadata for the source."""

    @abstractmethod
    async def collect_evidence(
        self, source: NormalizedSource, metadata: SourceMetadata
    ) -> list[EvidenceDraft]:
        """Collect evidence drafts. Must not download large payloads."""

    @abstractmethod
    def calculate_fingerprint(self, metadata: SourceMetadata) -> Fingerprint:
        """Compute a stable fingerprint from license-relevant metadata."""

    @abstractmethod
    def detect_changes(self, previous: dict, current: dict) -> ChangeReport:
        """Compare two fingerprint component sets and classify the changes."""

    @staticmethod
    def change_severity(report: ChangeReport) -> str:
        return report.classification.value


CHANGE_RANK: dict[ChangeClass, int] = {
    ChangeClass.NONE: 0,
    ChangeClass.COSMETIC: 1,
    ChangeClass.UNKNOWN: 2,
    ChangeClass.MATERIAL: 3,
}


def worst_change_class(changes: list[Change]) -> ChangeClass:
    if not changes:
        return ChangeClass.NONE
    return max((change.classification for change in changes), key=lambda c: CHANGE_RANK[c])


class UnsupportedCategoryError(Exception):
    pass


SUPPORTED_CATEGORIES = {SourceCategory.GITHUB_REPOSITORY.value}
