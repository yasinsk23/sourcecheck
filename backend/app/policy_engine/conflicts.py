"""Conflict detection between license evidence sources."""

from __future__ import annotations

from dataclasses import dataclass

from app.policy_engine.parser import DetectionResult


@dataclass(frozen=True)
class Conflict:
    code: str
    severity: str  # "info" | "warning" | "material"
    message: str

    def to_dict(self) -> dict:
        return {"code": self.code, "severity": self.severity, "message": self.message}


def detect_license_conflicts(detection: DetectionResult, *, metadata_license_declared: bool) -> list[Conflict]:
    """List conflicts and gaps between provider metadata and license file."""
    conflicts: list[Conflict] = []

    if detection.conflict:
        conflicts.append(
            Conflict(
                "metadata_file_mismatch",
                "material",
                (
                    f"Provider metadata declares {detection.metadata_spdx}, but the license file "
                    f"text matches {detection.file_spdx}. A human reviewer must resolve this."
                ),
            )
        )
    elif metadata_license_declared and detection.metadata_spdx and not detection.file_spdx:
        conflicts.append(
            Conflict(
                "metadata_without_file",
                "warning",
                (
                    f"Provider metadata declares {detection.metadata_spdx}, but no matching license "
                    "file was found. The declaration is unconfirmed."
                ),
            )
        )
    elif not metadata_license_declared and detection.file_spdx:
        conflicts.append(
            Conflict(
                "file_without_metadata",
                "warning",
                (
                    f"A license file matching {detection.file_spdx} exists, but provider metadata "
                    "declares no license."
                ),
            )
        )

    if not detection.spdx_id and not detection.conflict:
        conflicts.append(
            Conflict(
                "no_license_detected",
                "warning",
                "No license was detected. Public availability is not permission.",
            )
        )
    return conflicts
