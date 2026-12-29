"""SQLAlchemy models. Importing this package registers all tables."""

from app.models.base import Base
from app.models.evidence import Evidence, EvidenceSnapshot
from app.models.governance import (
    AuditEvent,
    Notification,
    SigningKey,
    WebhookDelivery,
    WebhookEndpoint,
)
from app.models.identity import ApiKey, Membership, Organization, RefreshToken, User
from app.models.sources import (
    FreshnessCheck,
    QuarantineRecord,
    Source,
    SourceEvent,
    SourceVersion,
)
from app.models.verification import (
    PermissionDecision,
    Receipt,
    ReceiptVersion,
    VerificationReview,
)

__all__ = [
    "ApiKey",
    "AuditEvent",
    "Base",
    "Evidence",
    "EvidenceSnapshot",
    "FreshnessCheck",
    "Membership",
    "Notification",
    "Organization",
    "PermissionDecision",
    "QuarantineRecord",
    "Receipt",
    "ReceiptVersion",
    "RefreshToken",
    "SigningKey",
    "Source",
    "SourceEvent",
    "SourceVersion",
    "User",
    "VerificationReview",
    "WebhookDelivery",
    "WebhookEndpoint",
]
