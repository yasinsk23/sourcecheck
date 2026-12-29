"""Permission evaluation over explicit license rules."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.enums import PermissionDimension, PermissionState, Verdict
from app.policy_engine import explanations, rules, spdx

POLICY_VERSION = "2026-12-1"


@dataclass(frozen=True)
class DimensionAssessment:
    dimension: PermissionDimension
    state: PermissionState
    conditions: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "dimension": self.dimension.value,
            "state": self.state.value,
            "conditions": list(self.conditions),
        }


@dataclass(frozen=True)
class PermissionAssessment:
    spdx_id: str | None
    recognized: bool
    verdict: Verdict
    dimensions: dict[PermissionDimension, DimensionAssessment]
    conditions: list[str]
    explanation: str
    policy_version: str
    detection_confidence: float
    preliminary: bool = True

    def to_dict(self) -> dict:
        return {
            "spdx_id": self.spdx_id,
            "recognized": self.recognized,
            "verdict": self.verdict.value,
            "dimensions": [self.dimensions[dim].to_dict() for dim in PermissionDimension],
            "conditions": self.conditions,
            "explanation": self.explanation,
            "policy_version": self.policy_version,
            "detection_confidence": self.detection_confidence,
            "preliminary": self.preliminary,
        }


def _unknown_dimensions() -> dict[PermissionDimension, DimensionAssessment]:
    return {
        dim: DimensionAssessment(dim, PermissionState.UNKNOWN) for dim in PermissionDimension
    }


# Dimensions that describe use of the work itself. A prohibition here makes the
# overall verdict RESTRICTED. Prohibitions on sublicensing alone still allow the
# work to be used under conditions (for example GPL-family licenses).
PRIMARY_USE_DIMENSIONS: frozenset[PermissionDimension] = frozenset(
    {
        PermissionDimension.PERSONAL_USE,
        PermissionDimension.COMMERCIAL_USE,
        PermissionDimension.MODIFICATION,
        PermissionDimension.EMBEDDING,
        PermissionDimension.REDISTRIBUTION,
        PermissionDimension.DERIVATIVE_DISTRIBUTION,
    }
)


def derive_verdict(dimensions: dict[PermissionDimension, DimensionAssessment]) -> Verdict:
    states = {item.state for item in dimensions.values()}
    if any(
        item.state == PermissionState.PROHIBITED and dim in PRIMARY_USE_DIMENSIONS
        for dim, item in dimensions.items()
    ):
        return Verdict.RESTRICTED
    if PermissionState.UNKNOWN in states:
        return Verdict.UNKNOWN
    if PermissionState.PROHIBITED in states or PermissionState.ALLOWED_WITH_CONDITIONS in states:
        return Verdict.CONDITIONAL
    return Verdict.VERIFIED


def evaluate_license(spdx_id: str | None, *, detection_confidence: float = 0.0) -> PermissionAssessment:
    """Evaluate every permission dimension for a detected license.

    Returns UNKNOWN across all dimensions when the license is missing or not
    modeled. Never raises for unknown input.
    """
    normalized = spdx.normalize_spdx(spdx_id)
    rule_set = rules.lookup_rules(normalized)
    if rule_set is None:
        dimensions = _unknown_dimensions()
        recognized = False
    else:
        dimensions = {
            dim: DimensionAssessment(dim, rule.state, rule.conditions)
            for dim, rule in rule_set.items()
        }
        recognized = True

    verdict = derive_verdict(dimensions)
    explanation = explanations.summary_line(normalized, verdict, recognized)
    return PermissionAssessment(
        spdx_id=normalized,
        recognized=recognized,
        verdict=verdict,
        dimensions=dimensions,
        conditions=explanations.condition_summary(dimensions),
        explanation=explanation,
        policy_version=POLICY_VERSION,
        detection_confidence=detection_confidence,
        preliminary=True,
    )


def evaluate_dimensions_with_override(
    base: PermissionAssessment,
    overrides: dict[PermissionDimension, DimensionAssessment],
) -> PermissionAssessment:
    """Apply reviewer overrides on top of a base assessment (used by review flow)."""
    dimensions = dict(base.dimensions)
    dimensions.update(overrides)
    verdict = derive_verdict(dimensions)
    return PermissionAssessment(
        spdx_id=base.spdx_id,
        recognized=base.recognized,
        verdict=verdict,
        dimensions=dimensions,
        conditions=explanations.condition_summary(dimensions),
        explanation=base.explanation,
        policy_version=base.policy_version,
        detection_confidence=base.detection_confidence,
        preliminary=False,
    )
