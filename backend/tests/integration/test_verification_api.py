import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.db import session_scope
from app.domain.enums import PermissionDimension, PermissionState
from app.models.evidence import Evidence
from app.models.governance import AuditEvent
from app.models.identity import Membership, User
from app.models.verification import PermissionDecision, VerificationReview
from app.services import audit
from tests.helpers import RepoSpec, auth_headers, register, register_github_source

ALL_DIMENSIONS = [dim.value for dim in PermissionDimension]


def _future(days: int = 30) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


def _mit_decisions() -> list[dict]:
    decisions = []
    for dim in ALL_DIMENSIONS:
        if dim == "attribution":
            decisions.append(
                {
                    "dimension": dim,
                    "state": "allowed_with_conditions",
                    "conditions": ["Keep the copyright notice and permission notice."],
                }
            )
        else:
            decisions.append({"dimension": dim, "state": "allowed"})
    return decisions


def _unknown_decisions() -> list[dict]:
    return [{"dimension": dim, "state": "unknown"} for dim in ALL_DIMENSIONS]


def _move_user(email: str, organization_id: str, role: str) -> None:
    with session_scope() as db:
        user = db.execute(select(User).where(User.email == email)).scalar_one()
        membership = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one()
        membership.organization_id = uuid.UUID(organization_id)
        membership.role = role


def _token_for(client, email: str, password: str = "correct-horse-battery") -> str:
    response = client.post("/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _review_body(outcome: str, decisions: list[dict], **extra) -> dict:
    body = {
        "outcome": outcome,
        "rationale": "Reviewed the license file and repository metadata.",
        "decisions": decisions,
    }
    body.update(extra)
    return body


def _setup_source(client, github, spec: RepoSpec | None = None) -> tuple[str, str, dict]:
    github.add(spec or RepoSpec())
    session = register(client, email=f"owner-{uuid.uuid4().hex[:6]}@example.com")
    token = session["access_token"]
    response = register_github_source(client, token)
    assert response.status_code == 202, response.text
    return token, response.json()["source"]["id"], session


def test_verification_detail_before_review_is_pending(client, github):
    token, source_id, _ = _setup_source(client, github)
    headers = auth_headers(token)

    response = client.get(f"/v1/verification/{source_id}", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["verification_state"] == "pending_review"
    assert body["verdict"] is None
    assert body["latest_review"] is None
    assert body["decisions"] == []
    assert body["decision_expired"] is False
    assert body["source"]["id"] == source_id

    history = client.get(f"/v1/verification/{source_id}/history", headers=headers).json()
    assert history == {"source_id": source_id, "reviews": [], "decisions": []}


def test_owner_review_records_decision_and_changes_state(client, github):
    token, source_id, session = _setup_source(client, github)
    headers = auth_headers(token)
    expires = _future()

    response = client.post(
        f"/v1/verification/{source_id}/review",
        json=_review_body("conditional_approval", _mit_decisions(), expires_at=expires),
        headers=headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["verification_state"] == "decided"
    assert body["verdict"] == "conditional"
    assert body["decision_expired"] is False
    assert body["latest_review"]["status"] == "completed"
    assert body["latest_review"]["outcome"] == "conditional_approval"
    assert body["latest_review"]["reviewer_id"] == session["user"]["id"]
    assert body["latest_review"]["reason"].startswith("Reviewed the license")
    assert len(body["decisions"]) == 8

    decisions = {item["dimension"]: item for item in body["decisions"]}
    assert decisions["attribution"]["state"] == "allowed_with_conditions"
    assert decisions["attribution"]["conditions"] == [
        "Keep the copyright notice and permission notice."
    ]
    assert decisions["commercial_use"]["state"] == "allowed"
    assert decisions["commercial_use"]["conditions"] == []
    for item in body["decisions"]:
        assert item["expires_at"] is not None
        assert item["rationale"].startswith("Reviewed the license")
        assert item["reviewer_id"] == session["user"]["id"]
        assert item["source_version_id"] == body["source"]["current_version_id"]
        assert item["policy_version"] == "2026-12-1"
        assert item["intended_use"] == "commercial web application"

    # Source detail reflects the human decision; queue no longer lists it.
    source = client.get(f"/v1/sources/{source_id}", headers=headers).json()
    assert source["verification_state"] == "decided"
    assert source["verdict"] == "conditional"
    queue = client.get("/v1/verification/queue", headers=headers).json()
    assert queue["items"] == []

    history = client.get(f"/v1/verification/{source_id}/history", headers=headers).json()
    assert len(history["reviews"]) == 1
    assert len(history["decisions"]) == 8

    with session_scope() as db:
        assert len(db.execute(select(VerificationReview)).scalars().all()) == 1
        stored = db.execute(select(PermissionDecision)).scalars().all()
        assert len(stored) == 8
        actions = [event.action for event in db.execute(select(AuditEvent)).scalars()]
        assert actions.count("review.completed") == 1
        assert actions.count("source.verification_updated") == 1
        valid, bad_index = audit.verify_audit_chain(db)
        assert valid is True, f"bad index {bad_index}"


def test_member_and_api_key_cannot_submit_review(client, github):
    token, source_id, session = _setup_source(client, github)
    owner_headers = auth_headers(token)

    member_email = "member-review@example.com"
    register(client, email=member_email)
    _move_user(member_email, session["organization"]["id"], "member")
    member_headers = auth_headers(_token_for(client, member_email))

    body = _review_body("conditional_approval", _mit_decisions(), expires_at=_future())
    denied = client.post(f"/v1/verification/{source_id}/review", json=body, headers=member_headers)
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "permission_denied"

    # Members can still read the verification view.
    assert client.get(f"/v1/verification/{source_id}", headers=member_headers).status_code == 200

    key = client.post(
        "/v1/api-keys",
        json={"name": "review-key", "scopes": ["verification:read", "sources:read"]},
        headers=owner_headers,
    )
    assert key.status_code == 201
    key_headers = {"X-API-Key": key.json()["api_key"]}
    assert client.get(f"/v1/verification/{source_id}", headers=key_headers).status_code == 200
    key_denied = client.post(f"/v1/verification/{source_id}/review", json=body, headers=key_headers)
    assert key_denied.status_code == 403
    assert key_denied.json()["error"]["code"] == "permission_denied"

    assert client.post(f"/v1/verification/{source_id}/review", json=body).status_code == 401


def test_reviewer_role_can_submit_review(client, github):
    _, source_id, session = _setup_source(client, github)
    reviewer_email = "reviewer-role@example.com"
    register(client, email=reviewer_email)
    _move_user(reviewer_email, session["organization"]["id"], "reviewer")
    headers = auth_headers(_token_for(client, reviewer_email))

    response = client.post(
        f"/v1/verification/{source_id}/review",
        json=_review_body("conditional_approval", _mit_decisions(), expires_at=_future()),
        headers=headers,
    )
    assert response.status_code == 201, response.text
    assert response.json()["verdict"] == "conditional"


def test_review_requires_reason_and_future_expiry(client, github):
    token, source_id, _ = _setup_source(client, github)
    headers = auth_headers(token)
    url = f"/v1/verification/{source_id}/review"

    missing_expiry = client.post(
        url, json=_review_body("conditional_approval", _mit_decisions()), headers=headers
    )
    assert missing_expiry.status_code == 422
    assert missing_expiry.json()["error"]["code"] == "validation_error"

    past = client.post(
        url,
        json=_review_body("conditional_approval", _mit_decisions(), expires_at=_future(-1)),
        headers=headers,
    )
    assert past.status_code == 422

    short_reason = client.post(
        url,
        json=_review_body(
            "conditional_approval", _mit_decisions(), expires_at=_future(), rationale="no"
        ),
        headers=headers,
    )
    assert short_reason.status_code == 422

    blank_reason = client.post(
        url,
        json=_review_body(
            "conditional_approval", _mit_decisions(), expires_at=_future(), rationale="     "
        ),
        headers=headers,
    )
    assert blank_reason.status_code == 422

    assert client.get(f"/v1/verification/{source_id}", headers=headers).json()["latest_review"] is None


def test_review_must_cover_all_dimensions_and_match_outcome(client, github):
    token, source_id, _ = _setup_source(client, github)
    headers = auth_headers(token)
    url = f"/v1/verification/{source_id}/review"

    incomplete = _mit_decisions()[:7]
    response = client.post(
        url, json=_review_body("conditional_approval", incomplete, expires_at=_future()), headers=headers
    )
    assert response.status_code == 422
    assert response.json()["error"]["details"]["missing_dimensions"] == ["sublicensing"]

    duplicate = _mit_decisions()
    duplicate.append({"dimension": "attribution", "state": "allowed"})
    response = client.post(
        url, json=_review_body("conditional_approval", duplicate, expires_at=_future()), headers=headers
    )
    assert response.status_code == 422

    mismatch = client.post(
        url, json=_review_body("approved", _mit_decisions(), expires_at=_future()), headers=headers
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["details"]["expected_outcome"] == "conditional_approval"


def test_conditions_are_required_and_scoped(client, github):
    token, source_id, _ = _setup_source(client, github)
    headers = auth_headers(token)
    url = f"/v1/verification/{source_id}/review"

    no_conditions = _mit_decisions()
    for item in no_conditions:
        if item["dimension"] == "attribution":
            item["conditions"] = []
    response = client.post(
        url, json=_review_body("conditional_approval", no_conditions, expires_at=_future()), headers=headers
    )
    assert response.status_code == 422

    extra_conditions = _mit_decisions()
    for item in extra_conditions:
        if item["dimension"] == "modification":
            item["conditions"] = ["Not allowed for this state."]
    response = client.post(
        url,
        json=_review_body("conditional_approval", extra_conditions, expires_at=_future()),
        headers=headers,
    )
    assert response.status_code == 422


def test_unknown_license_review_uses_unknown_outcome(client, github):
    spec = RepoSpec(
        license_key=None, license_spdx=None, license_name=None, license_file_name=None
    )
    token, source_id, _ = _setup_source(client, github, spec=spec)
    headers = auth_headers(token)
    url = f"/v1/verification/{source_id}/review"

    mismatch = client.post(
        url, json=_review_body("approved", _unknown_decisions(), expires_at=_future()), headers=headers
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["details"]["expected_outcome"] == "unknown"

    response = client.post(
        url, json=_review_body("unknown", _unknown_decisions(), expires_at=_future()), headers=headers
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["verdict"] == "unknown"
    assert body["verification_state"] == "decided"


def test_evidence_references_must_belong_to_source(client, github):
    github.add(RepoSpec())
    github.add(RepoSpec(name="other"))
    session = register(client, email="refs-owner@example.com")
    token = session["access_token"]
    headers = auth_headers(token)
    source_id = register_github_source(client, token).json()["source"]["id"]
    other_id = register_github_source(client, token, url="https://github.com/acme/other").json()["source"]["id"]
    other_evidence = client.get(f"/v1/sources/{other_id}/evidence", headers=headers).json()[0]
    own_evidence = client.get(f"/v1/sources/{source_id}/evidence", headers=headers).json()
    own_ids = [item["id"] for item in own_evidence]

    bad = client.post(
        f"/v1/verification/{source_id}/review",
        json=_review_body(
            "conditional_approval",
            _mit_decisions(),
            expires_at=_future(),
            evidence_refs=[other_evidence["id"]],
        ),
        headers=headers,
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["details"]["missing_evidence_ids"] == [other_evidence["id"]]

    good = client.post(
        f"/v1/verification/{source_id}/review",
        json=_review_body(
            "conditional_approval",
            _mit_decisions(),
            expires_at=_future(),
            evidence_refs=own_ids,
        ),
        headers=headers,
    )
    assert good.status_code == 201, good.text
    for item in good.json()["decisions"]:
        assert set(item["evidence_refs"]) == set(own_ids)


def test_evidence_review_updates_status_and_audits(client, github):
    token, source_id, session = _setup_source(client, github)
    owner_headers = auth_headers(token)
    evidence = client.get(f"/v1/sources/{source_id}/evidence", headers=owner_headers).json()
    license_evidence = next(item for item in evidence if item["evidence_type"] == "repository_license_file")

    reviewer_email = "evidence-reviewer@example.com"
    register(client, email=reviewer_email)
    _move_user(reviewer_email, session["organization"]["id"], "reviewer")
    reviewer_headers = auth_headers(_token_for(client, reviewer_email))

    member_email = "evidence-member@example.com"
    register(client, email=member_email)
    _move_user(member_email, session["organization"]["id"], "member")
    member_headers = auth_headers(_token_for(client, member_email))

    url = f"/v1/evidence/{license_evidence['id']}/review"
    body = {"status": "accepted", "notes": "License text matches the MIT template."}

    assert client.post(url, json=body, headers=member_headers).status_code == 403
    assert client.post(url, json=body).status_code == 401

    response = client.post(url, json=body, headers=reviewer_headers)
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["status"] == "accepted"
    assert updated["review_notes"] == body["notes"]
    assert updated["reviewed_by"] is not None
    assert updated["reviewed_at"] is not None
    assert "content" not in updated  # snapshot content is never exposed

    bad_status = client.post(
        url, json={"status": "unreviewed", "notes": "No decision yet."}, headers=reviewer_headers
    )
    assert bad_status.status_code == 422
    bad_notes = client.post(url, json={"status": "rejected", "notes": "x"}, headers=reviewer_headers)
    assert bad_notes.status_code == 422

    disputed = client.post(
        url,
        json={"status": "disputed", "notes": "Metadata license differs from file."},
        headers=reviewer_headers,
    )
    assert disputed.status_code == 200
    assert disputed.json()["status"] == "disputed"

    with session_scope() as db:
        actions = [event.action for event in db.execute(select(AuditEvent)).scalars()]
        assert actions.count("evidence.reviewed") == 2
        valid, bad_index = audit.verify_audit_chain(db)
        assert valid is True, f"bad index {bad_index}"


def test_cross_organization_review_is_denied(client, github):
    github.add(RepoSpec())
    owner_token, source_id, _ = _setup_source(client, github)
    owner_headers = auth_headers(owner_token)
    evidence = client.get(f"/v1/sources/{source_id}/evidence", headers=owner_headers).json()[0]

    other = register(client, email="other-org-review@example.com")
    other_headers = auth_headers(other["access_token"])
    body = _review_body("conditional_approval", _mit_decisions(), expires_at=_future())

    assert client.get(f"/v1/verification/{source_id}", headers=other_headers).status_code == 404
    assert client.get(f"/v1/verification/{source_id}/history", headers=other_headers).status_code == 404
    assert (
        client.post(f"/v1/verification/{source_id}/review", json=body, headers=other_headers).status_code
        == 404
    )
    assert (
        client.post(
            f"/v1/evidence/{evidence['id']}/review",
            json={"status": "accepted", "notes": "Cross-org attempt."},
            headers=other_headers,
        ).status_code
        == 404
    )
    # The owner can still review after the denied attempts.
    assert client.get(f"/v1/verification/{source_id}", headers=owner_headers).status_code == 200


def test_evidence_requested_and_rejected_outcomes(client, github):
    token, source_id, _ = _setup_source(client, github)
    headers = auth_headers(token)
    url = f"/v1/verification/{source_id}/review"

    decisions = client.post(
        url,
        json=_review_body("evidence_requested", _mit_decisions(), expires_at=_future()),
        headers=headers,
    )
    assert decisions.status_code == 422

    requested = client.post(
        url,
        json={"outcome": "evidence_requested", "rationale": "Please add written permission from the author."},
        headers=headers,
    )
    assert requested.status_code == 201, requested.text
    body = requested.json()
    assert body["verification_state"] == "pending_review"
    assert body["verdict"] is None
    assert body["decisions"] == []
    assert body["latest_review"]["outcome"] == "evidence_requested"
    # Source stays in the review queue.
    queue = client.get("/v1/verification/queue", headers=headers).json()
    assert [item["id"] for item in queue["items"]] == [source_id]

    rejected = client.post(
        url,
        json={"outcome": "rejected", "rationale": "Terms prohibit the intended commercial use."},
        headers=headers,
    )
    assert rejected.status_code == 201, rejected.text
    assert rejected.json()["verification_state"] == "decided"
    assert rejected.json()["verdict"] is None
    assert rejected.json()["latest_review"]["outcome"] == "rejected"

    history = client.get(f"/v1/verification/{source_id}/history", headers=headers).json()
    assert [review["outcome"] for review in history["reviews"]] == ["rejected", "evidence_requested"]
    assert history["decisions"] == []


def test_re_review_keeps_previous_decisions_in_history(client, github):
    token, source_id, _ = _setup_source(client, github)
    headers = auth_headers(token)
    url = f"/v1/verification/{source_id}/review"

    first = client.post(
        url,
        json=_review_body("conditional_approval", _mit_decisions(), expires_at=_future()),
        headers=headers,
    )
    assert first.status_code == 201
    first_policy = first.json()["decisions"][0]["policy_version"]

    restricted_decisions = []
    for dim in ALL_DIMENSIONS:
        if dim == "commercial_use":
            restricted_decisions.append({"dimension": dim, "state": "prohibited"})
        elif dim == "attribution":
            restricted_decisions.append(
                {
                    "dimension": dim,
                    "state": "allowed_with_conditions",
                    "conditions": ["Keep the copyright notice."],
                }
            )
        else:
            restricted_decisions.append({"dimension": dim, "state": "allowed"})

    second = client.post(
        url,
        json=_review_body("restricted", restricted_decisions, expires_at=_future(60)),
        headers=headers,
    )
    assert second.status_code == 201, second.text
    body = second.json()
    assert body["verdict"] == "restricted"
    assert {item["state"] for item in body["decisions"] if item["dimension"] == "commercial_use"} == {
        "prohibited"
    }
    assert len(body["decisions"]) == 8
    assert first_policy == "2026-12-1"

    history = client.get(f"/v1/verification/{source_id}/history", headers=headers).json()
    assert len(history["reviews"]) == 2
    assert len(history["decisions"]) == 16
    assert {review["outcome"] for review in history["reviews"]} == {
        "conditional_approval",
        "restricted",
    }
    # Decisions stay grouped per review: newest review first, dimensions in policy order.
    reviews = history["reviews"]
    assert [review["outcome"] for review in reviews] == ["restricted", "conditional_approval"]
    second_review_id, first_review_id = reviews[0]["id"], reviews[1]["id"]
    newest_group = history["decisions"][:8]
    older_group = history["decisions"][8:]
    assert all(item["review_id"] == second_review_id for item in newest_group)
    assert all(item["review_id"] == first_review_id for item in older_group)
    assert [item["dimension"] for item in newest_group] == ALL_DIMENSIONS
    assert [item["dimension"] for item in older_group] == ALL_DIMENSIONS
    assert any(
        item["dimension"] == "commercial_use" and item["state"] == "prohibited"
        for item in newest_group
    )
    assert all(
        item["state"] != "prohibited" for item in older_group
    )

    with session_scope() as db:
        assert len(db.execute(select(VerificationReview)).scalars().all()) == 2
        assert len(db.execute(select(PermissionDecision)).scalars().all()) == 16
        valid, bad_index = audit.verify_audit_chain(db)
        assert valid is True, f"bad index {bad_index}"


def test_review_requires_analyzed_source(client, github):
    token = register(client, email="unready@example.com")["access_token"]
    headers = auth_headers(token)
    response = register_github_source(client, token, url="https://github.com/acme/missing")
    assert response.status_code == 202
    source_id = response.json()["source"]["id"]

    review = client.post(
        f"/v1/verification/{source_id}/review",
        json=_review_body("conditional_approval", _mit_decisions(), expires_at=_future()),
        headers=headers,
    )
    assert review.status_code == 422

    detail = client.get(f"/v1/verification/{source_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["verification_state"] == "unverified"
