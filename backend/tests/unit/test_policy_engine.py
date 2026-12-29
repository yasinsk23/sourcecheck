from app.domain.enums import PermissionDimension as D
from app.domain.enums import PermissionState as S
from app.domain.enums import Verdict
from app.policy_engine import aggregation, conflicts, evaluator, parser, rules


def test_mit_assessment_is_conditional_due_to_attribution():
    result = evaluator.evaluate_license("MIT", detection_confidence=0.99)
    assert result.recognized is True
    assert result.verdict == Verdict.CONDITIONAL
    assert result.dimensions[D.COMMERCIAL_USE].state == S.ALLOWED
    assert result.dimensions[D.REDISTRIBUTION].state == S.ALLOWED
    assert result.dimensions[D.ATTRIBUTION].state == S.ALLOWED_WITH_CONDITIONS
    assert result.dimensions[D.ATTRIBUTION].conditions
    assert result.preliminary is True
    assert result.policy_version == evaluator.POLICY_VERSION


def test_gpl_prohibits_sublicensing_and_requires_source():
    result = evaluator.evaluate_license("GPL-3.0-only")
    assert result.verdict == Verdict.CONDITIONAL
    assert result.dimensions[D.SUBLICENSING].state == S.PROHIBITED
    assert result.dimensions[D.REDISTRIBUTION].state == S.ALLOWED_WITH_CONDITIONS
    assert any("source code" in c for c in result.conditions)


def test_agpl_adds_network_condition():
    gpl = evaluator.evaluate_license("GPL-3.0-only")
    agpl = evaluator.evaluate_license("AGPL-3.0-only")
    assert len(agpl.conditions) > len(gpl.conditions)
    assert any("network" in c for c in agpl.conditions)


def test_cc_by_nc_prohibits_commercial_use():
    result = evaluator.evaluate_license("CC-BY-NC-4.0")
    assert result.verdict == Verdict.RESTRICTED
    assert result.dimensions[D.COMMERCIAL_USE].state == S.PROHIBITED


def test_cc_by_nd_prohibits_modification():
    result = evaluator.evaluate_license("CC-BY-ND-4.0")
    assert result.dimensions[D.MODIFICATION].state == S.PROHIBITED
    assert result.dimensions[D.DERIVATIVE_DISTRIBUTION].state == S.PROHIBITED


def test_unlicense_allows_everything():
    result = evaluator.evaluate_license("Unlicense")
    assert result.verdict == Verdict.VERIFIED
    assert result.dimensions[D.ATTRIBUTION].state == S.NOT_APPLICABLE


def test_missing_license_is_unknown_everywhere():
    result = evaluator.evaluate_license(None)
    assert result.recognized is False
    assert result.verdict == Verdict.UNKNOWN
    assert all(item.state == S.UNKNOWN for item in result.dimensions.values())
    assert "public availability" in result.explanation.lower()


def test_unmodeled_license_is_unknown():
    result = evaluator.evaluate_license("Custom-Proprietary-1.0")
    assert result.recognized is False
    assert result.verdict == Verdict.UNKNOWN


def test_or_later_uses_only_rules():
    result = evaluator.evaluate_license("GPL-3.0-or-later")
    assert result.recognized is True
    assert result.spdx_id == "GPL-3.0-or-later"
    assert result.dimensions[D.SUBLICENSING].state == S.PROHIBITED


def test_all_catalog_rules_cover_all_dimensions():
    for spdx_id in rules.RULES:
        rule_set = rules.RULES[spdx_id]
        assert set(rule_set) == set(D), spdx_id


def test_override_marks_result_non_preliminary():
    base = evaluator.evaluate_license("MIT")
    override = {
        D.COMMERCIAL_USE: evaluator.DimensionAssessment(D.COMMERCIAL_USE, S.PROHIBITED, ("Contract clause 4.",))
    }
    updated = evaluator.evaluate_dimensions_with_override(base, override)
    assert updated.preliminary is False
    assert updated.verdict == Verdict.RESTRICTED
    assert "Contract clause 4." in updated.conditions


def test_assessment_to_dict_has_all_dimensions():
    payload = evaluator.evaluate_license("Apache-2.0").to_dict()
    assert payload["verdict"] == "conditional"
    assert len(payload["dimensions"]) == len(D)
    assert payload["preliminary"] is True


def test_conflict_detection():
    mismatch = parser.DetectionResult(
        None, 0.0, "metadata+file", metadata_spdx="Apache-2.0", file_spdx="MIT", conflict=True
    )
    found = conflicts.detect_license_conflicts(mismatch, metadata_license_declared=True)
    assert [c.code for c in found] == ["metadata_file_mismatch"]
    assert found[0].severity == "material"

    metadata_only = parser.DetectionResult("MIT", 0.85, "metadata", metadata_spdx="MIT")
    found = conflicts.detect_license_conflicts(metadata_only, metadata_license_declared=True)
    assert [c.code for c in found] == ["metadata_without_file"]

    file_only = parser.DetectionResult("MIT", 0.9, "file_text", file_spdx="MIT")
    found = conflicts.detect_license_conflicts(file_only, metadata_license_declared=False)
    assert [c.code for c in found] == ["file_without_metadata"]

    nothing = parser.DetectionResult(None, 0.0, "none")
    found = conflicts.detect_license_conflicts(nothing, metadata_license_declared=False)
    assert [c.code for c in found] == ["no_license_detected"]


def test_aggregation_uses_most_restrictive_component():
    permissive = evaluator.evaluate_license("MIT")
    restrictive = evaluator.evaluate_license("GPL-3.0-only")
    aggregated = aggregation.aggregate_components([permissive, restrictive])
    assert aggregated[D.SUBLICENSING].state == S.PROHIBITED
    assert aggregation.aggregate_verdict(aggregated) in {Verdict.CONDITIONAL, Verdict.RESTRICTED}


def test_aggregation_with_unknown_component_yields_unknown():
    known = evaluator.evaluate_license("Unlicense")
    unknown = evaluator.evaluate_license(None)
    aggregated = aggregation.aggregate_components([known, unknown])
    assert aggregated[D.COMMERCIAL_USE].state == S.UNKNOWN
    assert aggregation.aggregate_verdict(aggregated) == Verdict.UNKNOWN


def test_aggregation_empty_list_is_unknown():
    aggregated = aggregation.aggregate_components([])
    assert aggregation.aggregate_verdict(aggregated) == Verdict.UNKNOWN
