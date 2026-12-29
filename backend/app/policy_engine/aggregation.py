"""Aggregation of component-level permission assessments.

A repository can contain components under different licenses. The aggregate
permission for a dimension is the most restrictive component result, so a
permissive root license never hides a restricted component.
"""

from __future__ import annotations

from app.domain.enums import PermissionDimension, PermissionState, Verdict
from app.policy_engine.evaluator import DimensionAssessment, PermissionAssessment

# Lower rank = more restrictive.
_STATE_RANK: dict[PermissionState, int] = {
    PermissionState.PROHIBITED: 0,
    PermissionState.UNKNOWN: 1,
    PermissionState.ALLOWED_WITH_CONDITIONS: 2,
    PermissionState.ALLOWED: 3,
    PermissionState.NOT_APPLICABLE: 4,
}


def aggregate_components(components: list[PermissionAssessment]) -> dict[PermissionDimension, DimensionAssessment]:
    """Return the most restrictive state per dimension across components."""
    if not components:
        return {
            dim: DimensionAssessment(dim, PermissionState.UNKNOWN) for dim in PermissionDimension
        }
    result: dict[PermissionDimension, DimensionAssessment] = {}
    for dim in PermissionDimension:
        items = [component.dimensions[dim] for component in components]
        worst_rank = min(_STATE_RANK[item.state] for item in items)
        worst_items = [item for item in items if _STATE_RANK[item.state] == worst_rank]
        conditions: list[str] = []
        for item in worst_items:
            for condition in item.conditions:
                if condition not in conditions:
                    conditions.append(condition)
        result[dim] = DimensionAssessment(dim, worst_items[0].state, tuple(conditions))
    return result


def aggregate_verdict(dimensions: dict[PermissionDimension, DimensionAssessment]) -> Verdict:
    from app.policy_engine.evaluator import PRIMARY_USE_DIMENSIONS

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
