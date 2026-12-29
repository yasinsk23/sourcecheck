from sqlalchemy import select

from app.db import session_scope
from app.models.evidence import Evidence
from app.models.governance import AuditEvent
from app.models.sources import SourceVersion
from tests.helpers import RepoSpec, auth_headers, register, register_github_source


def test_github_registration_reaches_pending_review_queue(client, github):
    github.add(RepoSpec())
    session = register(client)
    token = session["access_token"]
    headers = auth_headers(token)

    response = register_github_source(client, token)
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["source"]["analysis_status"] == "pending"
    assert body["job"]["type"] == "source_analysis"
    source_id = body["source"]["id"]

    detail = client.get(f"/v1/sources/{source_id}", headers=headers).json()
    assert detail["analysis_status"] == "analyzed"
    assert detail["verification_state"] == "pending_review"
    assert detail["verdict"] is None  # automated detection never sets a verdict
    assert detail["license_detected"] == "MIT"
    assert detail["license_detection_confidence"] == 0.99
    assert detail["operational_status"] == "active"
    assert detail["name"] == "acme/demo"
    assert detail["description"] == "Demo repository"
    assert detail["intended_use"] == "commercial web application"
    assert detail["current_version_id"]

    versions = client.get(f"/v1/sources/{source_id}/versions", headers=headers).json()
    assert len(versions) == 1
    version = versions[0]
    assert version["license_spdx"] == "MIT"
    assert version["license_file_path"] == "LICENSE"
    assert version["commit_sha"] == "a" * 40
    assert len(version["fingerprint"]) == 64
    assert version["is_current"] is True
    preliminary = version["metadata"]["preliminary"]
    assert preliminary["detection"]["spdx_id"] == "MIT"
    assert preliminary["detection"]["method"] == "metadata+file"
    assert preliminary["conflicts"] == []
    permission = preliminary["preliminary_permission"]
    assert permission["preliminary"] is True
    assert permission["verdict"] == "conditional"
    assert len(permission["dimensions"]) == 8

    evidence = client.get(f"/v1/sources/{source_id}/evidence", headers=headers).json()
    assert {item["evidence_type"] for item in evidence} == {
        "source_metadata",
        "repository_license_file",
    }
    for item in evidence:
        assert len(item["content_hash"]) == 64
        assert item["status"] == "unreviewed"
        assert item["snapshot_ref"].startswith("snapshot:")
        assert item["is_private"] is False

    queue = client.get("/v1/verification/queue", headers=headers).json()
    assert [item["id"] for item in queue["items"]] == [source_id]

    with session_scope() as db:
        actions = [event.action for event in db.execute(select(AuditEvent)).scalars()]
        assert "source.registered" in actions
        assert "source.analyzed" in actions
        assert "evidence.added" in actions


def test_duplicate_source_registration_conflicts(client, github):
    github.add(RepoSpec())
    token = register(client)["access_token"]
    first = register_github_source(client, token)
    assert first.status_code == 202
    duplicate = register_github_source(client, token, url="https://github.com/Acme/Demo.git")
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["details"]["source_id"] == first.json()["source"]["id"]


def test_unsupported_category_is_rejected(client):
    token = register(client)["access_token"]
    response = register_github_source(
        client, token, url="https://example.com/dataset", category="dataset"
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unsupported_source"


def test_unsafe_url_is_rejected(client):
    token = register(client)["access_token"]
    response = register_github_source(client, token, url="https://127.0.0.1/acme/demo")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unsafe_url"


def test_non_github_host_is_rejected(client):
    token = register(client)["access_token"]
    response = register_github_source(client, token, url="https://gitlab.com/acme/demo")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unsafe_url"


def test_missing_or_private_repository_records_failed_analysis(client, github):
    token = register(client)["access_token"]
    headers = auth_headers(token)
    response = register_github_source(client, token, url="https://github.com/acme/missing")
    assert response.status_code == 202
    source_id = response.json()["source"]["id"]

    detail = client.get(f"/v1/sources/{source_id}", headers=headers).json()
    assert detail["analysis_status"] == "failed"
    assert "not found" in detail["analysis_error"].lower()
    assert detail["verification_state"] == "unverified"
    assert detail["verdict"] is None
    assert detail["license_detected"] is None

    queue = client.get("/v1/verification/queue", headers=headers).json()
    assert queue["items"] == []

    versions = client.get(f"/v1/sources/{source_id}/versions", headers=headers).json()
    assert versions == []


def test_missing_license_results_in_unknown_preliminary_finding(client, github):
    github.add(RepoSpec(license_key=None, license_spdx=None, license_name=None, license_file_name=None))
    token = register(client)["access_token"]
    headers = auth_headers(token)
    source_id = register_github_source(client, token).json()["source"]["id"]

    detail = client.get(f"/v1/sources/{source_id}", headers=headers).json()
    assert detail["analysis_status"] == "analyzed"
    assert detail["license_detected"] is None
    assert detail["license_detection_confidence"] == 0.0
    assert detail["verdict"] is None

    version = client.get(f"/v1/sources/{source_id}/versions", headers=headers).json()[0]
    preliminary = version["metadata"]["preliminary"]
    assert preliminary["preliminary_permission"]["verdict"] == "unknown"
    assert [c["code"] for c in preliminary["conflicts"]] == ["no_license_detected"]
    assert version["license_spdx"] is None


def test_conflicting_license_metadata_and_file_is_flagged_unknown(client, github):
    from tests.helpers import MIT_LICENSE_TEXT

    github.add(RepoSpec(license_spdx="Apache-2.0", license_key="apache-2.0", license_name="Apache License 2.0", license_file_text=MIT_LICENSE_TEXT))
    token = register(client)["access_token"]
    headers = auth_headers(token)
    source_id = register_github_source(client, token).json()["source"]["id"]

    detail = client.get(f"/v1/sources/{source_id}", headers=headers).json()
    assert detail["analysis_status"] == "analyzed"
    assert detail["license_detected"] is None

    version = client.get(f"/v1/sources/{source_id}/versions", headers=headers).json()[0]
    preliminary = version["metadata"]["preliminary"]
    assert preliminary["detection"]["conflict"] is True
    assert preliminary["preliminary_permission"]["verdict"] == "unknown"
    assert [c["code"] for c in preliminary["conflicts"]] == ["metadata_file_mismatch"]


def test_license_detected_from_file_when_metadata_missing(client, github):
    github.add(RepoSpec(license_key=None, license_spdx=None, license_name=None, license_file_name="LICENSE"))
    token = register(client)["access_token"]
    headers = auth_headers(token)
    source_id = register_github_source(client, token).json()["source"]["id"]

    detail = client.get(f"/v1/sources/{source_id}", headers=headers).json()
    assert detail["license_detected"] == "MIT"
    assert detail["license_detection_confidence"] == 0.9

    version = client.get(f"/v1/sources/{source_id}/versions", headers=headers).json()[0]
    preliminary = version["metadata"]["preliminary"]
    assert preliminary["detection"]["method"] == "file_text"
    assert [c["code"] for c in preliminary["conflicts"]] == ["file_without_metadata"]


def test_reanalysis_creates_new_version_and_is_idempotent(client, github):
    github.add(RepoSpec())
    token = register(client)["access_token"]
    headers = auth_headers(token)
    source_id = register_github_source(client, token).json()["source"]["id"]

    # Same repository state -> same version, no duplicate evidence.
    again = client.post(f"/v1/sources/{source_id}/analyze", headers=headers)
    assert again.status_code == 202
    versions = client.get(f"/v1/sources/{source_id}/versions", headers=headers).json()
    assert len(versions) == 1
    evidence = client.get(f"/v1/sources/{source_id}/evidence", headers=headers).json()
    assert len(evidence) == 2

    # License changes -> a new version is stored, old version is kept.
    github.repos["acme/demo"].commit_sha = "f" * 40
    github.repos["acme/demo"].license_file_text = "GNU GENERAL PUBLIC LICENSE\nVersion 3, 29 June 2007\n"
    github.repos["acme/demo"].license_spdx = "GPL-3.0"
    github.repos["acme/demo"].license_key = "gpl-3.0"
    github.repos["acme/demo"].license_name = "GNU General Public License v3.0"
    client.post(f"/v1/sources/{source_id}/analyze", headers=headers)

    versions = client.get(f"/v1/sources/{source_id}/versions", headers=headers).json()
    assert len(versions) == 2
    current = [v for v in versions if v["is_current"]]
    assert len(current) == 1
    assert current[0]["commit_sha"] == "f" * 40
    assert current[0]["license_spdx"] == "GPL-3.0-only"

    detail = client.get(f"/v1/sources/{source_id}", headers=headers).json()
    assert detail["license_detected"] == "GPL-3.0-only"
    assert detail["verdict"] is None
    assert detail["verification_state"] == "pending_review"

    with session_scope() as db:
        stored = db.execute(select(SourceVersion)).scalars().all()
        assert len(stored) == 2
        evidence_count = len(db.execute(select(Evidence)).scalars().all())
        assert evidence_count == 4  # metadata + license for both states


def test_source_listing_filters_sorting_and_pagination(client, github):
    github.add(RepoSpec(name="alpha", license_spdx="MIT"))
    from tests.helpers import APACHE_LICENSE_TEXT

    github.add(
        RepoSpec(
            name="beta",
            license_spdx="Apache-2.0",
            license_key="apache-2.0",
            license_name="Apache License 2.0",
            license_file_text=APACHE_LICENSE_TEXT,
        )
    )
    github.add(RepoSpec(name="gamma", license_key=None, license_spdx=None, license_name=None, license_file_name=None))
    token = register(client)["access_token"]
    headers = auth_headers(token)
    for name in ("alpha", "beta", "gamma"):
        assert register_github_source(client, token, url=f"https://github.com/acme/{name}").status_code == 202

    all_items = client.get("/v1/sources", headers=headers).json()
    assert len(all_items["items"]) == 3
    assert all_items["next_cursor"] is None

    page1 = client.get("/v1/sources?limit=2", headers=headers).json()
    assert len(page1["items"]) == 2
    assert page1["next_cursor"]
    page2 = client.get(f"/v1/sources?limit=2&cursor={page1['next_cursor']}", headers=headers).json()
    assert len(page2["items"]) == 1
    ids = [item["id"] for item in page1["items"] + page2["items"]]
    assert len(set(ids)) == 3

    by_name = client.get("/v1/sources?sort=name_asc", headers=headers).json()["items"]
    assert [item["name"] for item in by_name] == ["acme/alpha", "acme/beta", "acme/gamma"]

    search = client.get("/v1/sources?q=bet", headers=headers).json()["items"]
    assert [item["name"] for item in search] == ["acme/beta"]

    by_license = client.get("/v1/sources?license=MIT", headers=headers).json()["items"]
    assert [item["name"] for item in by_license] == ["acme/alpha"]

    queued = client.get("/v1/sources?verification_state=pending_review", headers=headers).json()["items"]
    assert len(queued) == 3

    bad_sort = client.get("/v1/sources?sort=bogus", headers=headers)
    assert bad_sort.status_code == 422

    bad_cursor = client.get("/v1/sources?cursor=not-a-cursor", headers=headers)
    assert bad_cursor.status_code == 422


def test_update_and_delete_source(client, github):
    github.add(RepoSpec())
    token = register(client)["access_token"]
    headers = auth_headers(token)
    source_id = register_github_source(client, token).json()["source"]["id"]

    patched = client.patch(
        f"/v1/sources/{source_id}", json={"intended_use": "internal tooling"}, headers=headers
    )
    assert patched.status_code == 200
    assert patched.json()["intended_use"] == "internal tooling"

    deleted = client.delete(f"/v1/sources/{source_id}", headers=headers)
    assert deleted.status_code == 204
    assert client.get(f"/v1/sources/{source_id}", headers=headers).status_code == 404

    # The canonical id stays reserved after soft delete.
    again = register_github_source(client, token)
    assert again.status_code == 409


def test_cross_organization_access_is_denied(client, github):
    github.add(RepoSpec())
    owner_token = register(client, email="org-a@example.com")["access_token"]
    source_id = register_github_source(client, owner_token).json()["source"]["id"]

    other_token = register(client, email="org-b@example.com")["access_token"]
    other_headers = auth_headers(other_token)

    assert client.get(f"/v1/sources/{source_id}", headers=other_headers).status_code == 404
    assert client.get(f"/v1/sources/{source_id}/versions", headers=other_headers).status_code == 404
    assert client.get(f"/v1/sources/{source_id}/evidence", headers=other_headers).status_code == 404
    assert client.patch(f"/v1/sources/{source_id}", json={"intended_use": "x"}, headers=other_headers).status_code == 404
    assert client.delete(f"/v1/sources/{source_id}", headers=other_headers).status_code == 404
    assert client.post(f"/v1/sources/{source_id}/analyze", headers=other_headers).status_code == 404
    assert client.get("/v1/sources", headers=other_headers).json()["items"] == []
    assert client.get("/v1/verification/queue", headers=other_headers).json()["items"] == []


def test_member_cannot_delete_source(client, github):
    import uuid

    from app.models.identity import Membership, User

    github.add(RepoSpec())
    owner = register(client, email="owner3@example.com")
    source_id = register_github_source(client, owner["access_token"]).json()["source"]["id"]

    member = register(client, email="member3@example.com")
    with session_scope() as db:
        user = db.execute(select(User).where(User.email == "member3@example.com")).scalar_one()
        membership = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one()
        membership.organization_id = uuid.UUID(owner["organization"]["id"])
        membership.role = "member"
    token = client.post(
        "/v1/auth/login", json={"email": "member3@example.com", "password": "correct-horse-battery"}
    ).json()["access_token"]
    headers = auth_headers(token)

    # Members can read and register sources.
    assert client.get(f"/v1/sources/{source_id}", headers=headers).status_code == 200
    assert client.delete(f"/v1/sources/{source_id}", headers=headers).status_code == 403
    # Members cannot delete; owners can.
    assert client.delete(f"/v1/sources/{source_id}", headers=auth_headers(owner["access_token"])).status_code == 204
    assert member["user"]["id"]


def test_correlation_id_is_echoed_or_generated(client):
    response = client.get("/healthz", headers={"X-Correlation-ID": "my-trace-123"})
    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == "my-trace-123"

    generated = client.get("/healthz")
    assert generated.headers["X-Correlation-ID"]

    bad = client.get("/healthz", headers={"X-Correlation-ID": "bad value with spaces!"})
    assert bad.headers["X-Correlation-ID"] != "bad value with spaces!"


def test_error_response_shape(client):
    response = client.post(
        "/v1/auth/register",
        json={"email": "x@example.com", "password": "short", "display_name": "X"},
    )
    body = response.json()
    assert set(body["error"]) == {"code", "message", "details", "correlation_id"}
    assert body["error"]["code"] == "validation_error"
