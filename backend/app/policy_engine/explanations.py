"""Plain-English explanations for permission assessments."""

from __future__ import annotations

from app.domain.enums import PermissionDimension, PermissionState, Verdict
from app.policy_engine import spdx


def summary_line(spdx_id: str | None, verdict: Verdict, recognized: bool) -> str:
    name = spdx.display_name(spdx_id)
    if not recognized:
        if spdx_id:
            return (
                f"{name} has no rule in this policy version. Permission is UNKNOWN and needs "
                "human review. This is a preliminary finding, not a verified permission."
            )
        return (
            "No usable license evidence was found. Permission is UNKNOWN. Public availability is "
            "not permission. This is a preliminary finding, not a verified permission."
        )
    if verdict == Verdict.RESTRICTED:
        return (
            f"The detected license {name} prohibits at least one requested use. "
            "Human review is required before any use. This is a preliminary finding."
        )
    if verdict == Verdict.CONDITIONAL:
        return (
            f"The detected license {name} allows use when the listed conditions are met. "
            "This is a preliminary finding and needs verification by an authorized reviewer."
        )
    return (
        f"The detected license {name} allows the listed uses without stated conditions. "
        "This is a preliminary finding and needs verification by an authorized reviewer."
    )


def condition_summary(dimensions: dict[PermissionDimension, object]) -> list[str]:
    seen: list[str] = []
    for rule in dimensions.values():
        for condition in getattr(rule, "conditions", ()):
            if condition not in seen:
                seen.append(condition)
    return seen


def state_label(state: PermissionState) -> str:
    return {
        PermissionState.ALLOWED: "Allowed",
        PermissionState.ALLOWED_WITH_CONDITIONS: "Allowed with conditions",
        PermissionState.PROHIBITED: "Prohibited",
        PermissionState.UNKNOWN: "Unknown",
        PermissionState.NOT_APPLICABLE: "Not applicable",
    }[state]
