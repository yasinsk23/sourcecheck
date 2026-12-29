"""Explicit license rules for each permission dimension.

Each rule maps an SPDX identifier to one state per permission dimension and
optional conditions. The rules are deterministic and reviewed in code. They
are preliminary findings for operators, not legal advice.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.enums import PermissionDimension as D
from app.domain.enums import PermissionState as S
from app.policy_engine import conditions as C

ALL_DIMENSIONS: tuple[D, ...] = tuple(D)


@dataclass(frozen=True)
class DimensionRule:
    state: S
    conditions: tuple[str, ...] = ()


RuleSet = dict[D, DimensionRule]


def _base(**overrides: DimensionRule | PermissionState) -> RuleSet:
    """Start from a permissive rule and override specific dimensions."""
    rules: RuleSet = {dim: DimensionRule(S.ALLOWED) for dim in ALL_DIMENSIONS}
    for key, value in overrides.items():
        dim = D(key.lower())
        rules[dim] = value if isinstance(value, DimensionRule) else DimensionRule(value)
    return rules


def _d(state: S, *conditions: str) -> DimensionRule:
    return DimensionRule(state, tuple(conditions))


_ATTRIBUTION_MIT = _d(S.ALLOWED_WITH_CONDITIONS, C.KEEP_COPYRIGHT)

RULES: dict[str, RuleSet] = {
    "MIT": _base(attribution=_ATTRIBUTION_MIT),
    "BSD-2-Clause": _base(attribution=_ATTRIBUTION_MIT),
    "BSD-3-Clause": _base(
        attribution=_d(S.ALLOWED_WITH_CONDITIONS, C.KEEP_COPYRIGHT, C.NO_ENDORSEMENT)
    ),
    "ISC": _base(attribution=_ATTRIBUTION_MIT),
    "Zlib": _base(
        attribution=_d(S.ALLOWED_WITH_CONDITIONS, C.KEEP_COPYRIGHT, C.ALTERED_SOURCE_MARK)
    ),
    "Apache-2.0": _base(
        attribution=_d(S.ALLOWED_WITH_CONDITIONS, C.KEEP_COPYRIGHT, C.KEEP_NOTICE, C.STATE_CHANGES)
    ),
    "MPL-2.0": _base(
        modification=_d(S.ALLOWED_WITH_CONDITIONS, C.MPL_SOURCE_DISCLOSURE),
        redistribution=_d(S.ALLOWED_WITH_CONDITIONS, C.MPL_FILE_COPLEFT),
        derivative_distribution=_d(S.ALLOWED_WITH_CONDITIONS, C.MPL_SOURCE_DISCLOSURE, C.MPL_FILE_COPLEFT),
        attribution=_d(S.ALLOWED_WITH_CONDITIONS, C.KEEP_COPYRIGHT),
        sublicensing=_d(S.ALLOWED_WITH_CONDITIONS, C.MPL_FILE_COPLEFT),
    ),
    "LGPL-2.1-only": _base(
        commercial_use=_d(S.ALLOWED_WITH_CONDITIONS, C.LGPL_LINKING_NOTICE),
        modification=_d(S.ALLOWED_WITH_CONDITIONS, C.LGPL_SOURCE_DISCLOSURE),
        embedding=_d(S.ALLOWED_WITH_CONDITIONS, C.LGPL_LINKING_NOTICE),
        redistribution=_d(S.ALLOWED_WITH_CONDITIONS, C.LGPL_SOURCE_DISCLOSURE, C.SAME_LICENSE),
        derivative_distribution=_d(S.ALLOWED_WITH_CONDITIONS, C.SAME_LICENSE),
        attribution=_d(S.ALLOWED_WITH_CONDITIONS, C.KEEP_COPYRIGHT),
        sublicensing=_d(S.PROHIBITED),
    ),
    "LGPL-3.0-only": None,
    "GPL-2.0-only": None,
    "GPL-3.0-only": None,
    "AGPL-3.0-only": None,
    "Unlicense": _base(attribution=_d(S.NOT_APPLICABLE)),
    "CC0-1.0": _base(attribution=_d(S.NOT_APPLICABLE)),
    "CC-BY-4.0": _base(
        attribution=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
    ),
    "CC-BY-SA-4.0": _base(
        commercial_use=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        modification=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION, C.SHARE_ALIKE),
        embedding=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        redistribution=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION, C.SHARE_ALIKE),
        derivative_distribution=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION, C.SHARE_ALIKE),
        attribution=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        sublicensing=_d(S.PROHIBITED),
    ),
    "CC-BY-NC-4.0": _base(
        commercial_use=_d(S.PROHIBITED),
        attribution=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        modification=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        embedding=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        redistribution=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        derivative_distribution=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        sublicensing=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
    ),
    "CC-BY-NC-SA-4.0": _base(
        commercial_use=_d(S.PROHIBITED),
        attribution=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        modification=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION, C.SHARE_ALIKE),
        embedding=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        redistribution=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION, C.SHARE_ALIKE),
        derivative_distribution=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION, C.SHARE_ALIKE),
        sublicensing=_d(S.PROHIBITED),
    ),
    "CC-BY-ND-4.0": _base(
        commercial_use=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        modification=_d(S.PROHIBITED),
        embedding=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        redistribution=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        derivative_distribution=_d(S.PROHIBITED),
        attribution=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        sublicensing=_d(S.PROHIBITED),
    ),
    "CC-BY-NC-ND-4.0": _base(
        commercial_use=_d(S.PROHIBITED),
        modification=_d(S.PROHIBITED),
        embedding=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        redistribution=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        derivative_distribution=_d(S.PROHIBITED),
        attribution=_d(S.ALLOWED_WITH_CONDITIONS, C.CC_ATTRIBUTION),
        sublicensing=_d(S.PROHIBITED),
    ),
}


def _copyleft_rules(*, network: bool = False) -> RuleSet:
    obligations = (C.COPYLEFT_SOURCE, C.NETWORK_COPYLEFT) if network else (C.COPYLEFT_SOURCE,)
    return _base(
        personal_use=_d(S.ALLOWED),
        commercial_use=_d(S.ALLOWED_WITH_CONDITIONS, *obligations),
        modification=_d(S.ALLOWED_WITH_CONDITIONS, *obligations),
        embedding=_d(S.ALLOWED_WITH_CONDITIONS, *obligations),
        redistribution=_d(S.ALLOWED_WITH_CONDITIONS, *obligations, C.SAME_LICENSE),
        derivative_distribution=_d(S.ALLOWED_WITH_CONDITIONS, *obligations, C.SAME_LICENSE),
        attribution=_d(S.ALLOWED_WITH_CONDITIONS, C.KEEP_COPYRIGHT),
        sublicensing=_d(S.PROHIBITED),
    )


RULES.update(
    {
        "LGPL-3.0-only": RULES["LGPL-2.1-only"],
        "GPL-2.0-only": _copyleft_rules(),
        "GPL-3.0-only": _copyleft_rules(),
        "AGPL-3.0-only": _copyleft_rules(network=True),
    }
)


def lookup_rules(spdx_id: str | None) -> RuleSet | None:
    """Return the rule set for a normalized SPDX id, or None if not modeled."""
    if not spdx_id:
        return None
    if spdx_id in RULES:
        return RULES[spdx_id]
    if spdx_id.endswith("-or-later"):
        base = spdx_id[: -len("-or-later")] + "-only"
        return RULES.get(base)
    return None
