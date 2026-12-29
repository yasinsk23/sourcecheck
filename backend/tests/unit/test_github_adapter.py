import asyncio

import pytest

from app.adapters.github import GitHubAdapter
from app.core.errors import SourceUnavailableError, UnsafeUrlError, ValidationError
from app.domain.enums import ChangeClass, EvidenceType
from app.policy_engine import evaluator
from tests.helpers import APACHE_LICENSE_TEXT, MIT_LICENSE_TEXT, RepoSpec


def make_adapter(github, settings):
    return GitHubAdapter(settings, transport=github.transport)


def test_validate_url_variants(settings):
    adapter = GitHubAdapter(settings)
    first = adapter.validate_url("https://github.com/Acme/Demo.git")
    second = adapter.validate_url("https://github.com/acme/demo/tree/main")
    assert first.canonical_id == "github:acme/demo"
    assert second.canonical_id == "github:acme/demo"
    assert first.url == "https://github.com/Acme/Demo"


@pytest.mark.parametrize(
    "url",
    [
        "https://gitlab.com/acme/demo",
        "https://github.com/acme",
        "https://github.com/",
        "https://github.com/acme/bad repo",
        "http://github.com/acme/demo",
        "https://github.com.evil.com/acme/demo",
        "https://127.0.0.1/acme/demo",
        "https://github.com/../etc",
    ],
)
def test_validate_url_rejects_bad_input(settings, url):
    adapter = GitHubAdapter(settings)
    with pytest.raises((UnsafeUrlError, ValidationError)):
        adapter.validate_url(url)


def test_fetch_metadata_and_evidence(settings, github):
    spec = github.add(RepoSpec())
    adapter = make_adapter(github, settings)
    source = adapter.validate_url("https://github.com/acme/demo")
    metadata = asyncio.run(adapter.fetch_metadata(source))
    assert metadata.name == "acme/demo"
    assert metadata.default_branch == "main"
    assert metadata.revision == spec.commit_sha
    assert metadata.license_spdx == "MIT"
    assert metadata.license_file_path == "LICENSE"
    assert set(metadata.files) == {"LICENSE"}

    drafts = asyncio.run(adapter.collect_evidence(source, metadata))
    types = {draft.evidence_type for draft in drafts}
    assert types == {EvidenceType.SOURCE_METADATA, EvidenceType.REPOSITORY_LICENSE_FILE}
    license_draft = next(d for d in drafts if d.evidence_type == EvidenceType.REPOSITORY_LICENSE_FILE)
    assert license_draft.content == MIT_LICENSE_TEXT
    assert license_draft.extracted["detected_spdx"] == "MIT"
    assert license_draft.url.endswith("/blob/main/LICENSE")
    assert len(license_draft.content_hash) == 64


def test_fetch_metadata_handles_missing_license(settings, github):
    github.add(RepoSpec(license_key=None, license_spdx=None, license_name=None, license_file_name=None))
    adapter = make_adapter(github, settings)
    source = adapter.validate_url("https://github.com/acme/demo")
    metadata = asyncio.run(adapter.fetch_metadata(source))
    assert metadata.license_spdx is None
    assert metadata.license_declared is False
    assert metadata.license_file_path is None
    drafts = asyncio.run(adapter.collect_evidence(source, metadata))
    assert [d.evidence_type for d in drafts] == [EvidenceType.SOURCE_METADATA]


def test_private_or_missing_repo_raises_unavailable(settings, github):
    adapter = make_adapter(github, settings)
    source = adapter.validate_url("https://github.com/acme/missing")
    with pytest.raises(SourceUnavailableError):
        asyncio.run(adapter.fetch_metadata(source))


def test_fingerprint_is_stable_and_sensitive_to_license(settings, github):
    github.add(RepoSpec())
    adapter = make_adapter(github, settings)
    source = adapter.validate_url("https://github.com/acme/demo")
    metadata = asyncio.run(adapter.fetch_metadata(source))
    first = adapter.calculate_fingerprint(metadata)
    second = adapter.calculate_fingerprint(metadata)
    assert first.primary == second.primary

    changed = RepoSpec(license_file_text=APACHE_LICENSE_TEXT, license_spdx="Apache-2.0")
    github.add(changed)
    metadata_changed = asyncio.run(adapter.fetch_metadata(source))
    assert adapter.calculate_fingerprint(metadata_changed).primary != first.primary


def test_detect_changes_readme_commit_is_cosmetic(settings, github):
    github.add(RepoSpec())
    adapter = make_adapter(github, settings)
    source = adapter.validate_url("https://github.com/acme/demo")
    before = adapter.calculate_fingerprint(asyncio.run(adapter.fetch_metadata(source))).components

    github.add(RepoSpec(commit_sha="d" * 40))
    after = adapter.calculate_fingerprint(asyncio.run(adapter.fetch_metadata(source))).components

    report = adapter.detect_changes(before, after)
    assert report.classification == ChangeClass.COSMETIC
    assert [change.field for change in report.changes] == ["commit_sha"]


def test_detect_changes_license_file_change_is_material(settings, github):
    github.add(RepoSpec())
    adapter = make_adapter(github, settings)
    source = adapter.validate_url("https://github.com/acme/demo")
    before = adapter.calculate_fingerprint(asyncio.run(adapter.fetch_metadata(source))).components

    github.add(RepoSpec(commit_sha="e" * 40))
    github.repos["acme/demo"].license_file_text = APACHE_LICENSE_TEXT
    github.repos["acme/demo"].license_spdx = "Apache-2.0"
    after = adapter.calculate_fingerprint(asyncio.run(adapter.fetch_metadata(source))).components

    report = adapter.detect_changes(before, after)
    assert report.classification == ChangeClass.MATERIAL
    fields = {change.field for change in report.changes}
    assert {"license_file", "license_spdx"} <= fields


def test_detect_changes_license_removed_is_material(settings, github):
    github.add(RepoSpec())
    adapter = make_adapter(github, settings)
    source = adapter.validate_url("https://github.com/acme/demo")
    before = adapter.calculate_fingerprint(asyncio.run(adapter.fetch_metadata(source))).components

    github.add(RepoSpec(license_key=None, license_spdx=None, license_name=None, license_file_name=None))
    after = adapter.calculate_fingerprint(asyncio.run(adapter.fetch_metadata(source))).components
    report = adapter.detect_changes(before, after)
    assert report.classification == ChangeClass.MATERIAL


def test_detect_changes_no_change(settings, github):
    github.add(RepoSpec())
    adapter = make_adapter(github, settings)
    source = adapter.validate_url("https://github.com/acme/demo")
    components = adapter.calculate_fingerprint(asyncio.run(adapter.fetch_metadata(source))).components
    report = adapter.detect_changes(components, components)
    assert report.classification == ChangeClass.NONE
    assert report.changes == []


def test_detect_changes_default_branch_switch_is_material(settings, github):
    github.add(RepoSpec())
    adapter = make_adapter(github, settings)
    source = adapter.validate_url("https://github.com/acme/demo")
    before = adapter.calculate_fingerprint(asyncio.run(adapter.fetch_metadata(source))).components
    github.add(RepoSpec(default_branch="release"))
    after = adapter.calculate_fingerprint(asyncio.run(adapter.fetch_metadata(source))).components
    report = adapter.detect_changes(before, after)
    assert report.classification == ChangeClass.MATERIAL


def test_license_evaluation_of_detected_license():
    # Sanity check across modules: a detected Apache-2.0 needs attribution conditions.
    assessment = evaluator.evaluate_license("Apache-2.0")
    assert assessment.verdict.value == "conditional"
