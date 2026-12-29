"""Shared domain enumerations (stored as strings in the database)."""

from __future__ import annotations

from enum import StrEnum


class MembershipRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    REVIEWER = "reviewer"
    MEMBER = "member"


# Higher number = more authority.
ROLE_RANK: dict[str, int] = {
    MembershipRole.MEMBER: 1,
    MembershipRole.REVIEWER: 2,
    MembershipRole.ADMIN: 3,
    MembershipRole.OWNER: 4,
}


class SourceCategory(StrEnum):
    GITHUB_REPOSITORY = "github_repository"
    DATASET = "dataset"
    FONT = "font"
    MODEL_WEIGHTS = "model_weights"
    MEDIA_STREAM = "media_stream"


class AnalysisStatus(StrEnum):
    PENDING = "pending"
    ANALYZING = "analyzing"
    ANALYZED = "analyzed"
    FAILED = "failed"


class VerificationState(StrEnum):
    """Lifecycle of the human verification process (separate from verdict)."""

    UNVERIFIED = "unverified"
    PENDING_REVIEW = "pending_review"
    IN_REVIEW = "in_review"
    DECIDED = "decided"
    REVALIDATION_REQUIRED = "revalidation_required"


class Verdict(StrEnum):
    VERIFIED = "verified"
    CONDITIONAL = "conditional"
    RESTRICTED = "restricted"
    UNKNOWN = "unknown"
    STALE = "stale"


class OperationalStatus(StrEnum):
    ACTIVE = "active"
    EXPIRED = "expired"
    QUARANTINED = "quarantined"
    REVOKED = "revoked"
    SUPERSEDED = "superseded"


class PermissionDimension(StrEnum):
    PERSONAL_USE = "personal_use"
    COMMERCIAL_USE = "commercial_use"
    MODIFICATION = "modification"
    EMBEDDING = "embedding"
    REDISTRIBUTION = "redistribution"
    DERIVATIVE_DISTRIBUTION = "derivative_distribution"
    ATTRIBUTION = "attribution"
    SUBLICENSING = "sublicensing"


class PermissionState(StrEnum):
    ALLOWED = "allowed"
    ALLOWED_WITH_CONDITIONS = "allowed_with_conditions"
    PROHIBITED = "prohibited"
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"


class EvidenceType(StrEnum):
    OFFICIAL_LICENSE = "official_license"
    TERMS_OF_SERVICE = "terms_of_service"
    REPOSITORY_LICENSE_FILE = "repository_license_file"
    OFFICIAL_DOCUMENTATION = "official_documentation"
    PUBLISHER_AUTHORIZATION = "publisher_authorization"
    WRITTEN_PERMISSION = "written_permission"
    SOURCE_METADATA = "source_metadata"
    REVIEWER_NOTES = "reviewer_notes"


class EvidenceStatus(StrEnum):
    UNREVIEWED = "unreviewed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    DISPUTED = "disputed"


class ReviewStatus(StrEnum):
    PENDING = "pending"
    IN_REVIEW = "in_review"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ReviewOutcome(StrEnum):
    APPROVED = "approved"
    CONDITIONAL_APPROVAL = "conditional_approval"
    RESTRICTED = "restricted"
    UNKNOWN = "unknown"
    REJECTED = "rejected"
    EVIDENCE_REQUESTED = "evidence_requested"


class ChangeClass(StrEnum):
    NONE = "none"
    COSMETIC = "cosmetic"
    MATERIAL = "material"
    UNKNOWN = "unknown"


class FreshnessCheckStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


class QuarantineStatus(StrEnum):
    ACTIVE = "active"
    REINSTATED = "reinstated"


class SigningKeyStatus(StrEnum):
    ACTIVE = "active"
    RETIRED = "retired"
    REVOKED = "revoked"


class NotificationStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


class WebhookDeliveryStatus(StrEnum):
    PENDING = "pending"
    DELIVERED = "delivered"
    FAILED = "failed"
