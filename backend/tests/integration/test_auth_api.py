from app.db import session_scope
from app.services import audit
from tests.helpers import auth_headers, register, register_github_source


def test_register_login_and_me(client):
    session = register(client, email="owner@example.com")
    assert session["token_type"] == "bearer"
    assert session["organization"]["name"] == "Acme"
    assert session["user"]["email"] == "owner@example.com"
    assert "password" not in str(session["user"]).lower()

    me = client.get("/v1/auth/me", headers=auth_headers(session["access_token"]))
    assert me.status_code == 200
    body = me.json()
    assert body["user"]["email"] == "owner@example.com"
    assert body["memberships"][0]["role"] == "owner"

    login = client.post(
        "/v1/auth/login", json={"email": "owner@example.com", "password": "correct-horse-battery"}
    )
    assert login.status_code == 200
    assert login.json()["access_token"]


def test_duplicate_registration_conflicts(client):
    register(client, email="dup@example.com")
    response = client.post(
        "/v1/auth/register",
        json={"email": "DUP@example.com", "password": "correct-horse-battery", "display_name": "Dup"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_short_password_is_rejected(client):
    response = client.post(
        "/v1/auth/register",
        json={"email": "short@example.com", "password": "short", "display_name": "Short"},
    )
    assert response.status_code == 422


def test_invalid_email_is_rejected(client):
    response = client.post(
        "/v1/auth/register",
        json={"email": "not-an-email", "password": "correct-horse-battery", "display_name": "X"},
    )
    assert response.status_code == 422


def test_wrong_password_fails(client):
    register(client, email="wrong@example.com")
    response = client.post(
        "/v1/auth/login", json={"email": "wrong@example.com", "password": "incorrect-password"}
    )
    assert response.status_code == 401


def test_refresh_rotation_invalidates_old_token(client):
    session = register(client, email="rotate@example.com")
    old_refresh = session["refresh_token"]

    first = client.post("/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert first.status_code == 200
    new_tokens = first.json()
    assert new_tokens["refresh_token"] != old_refresh

    reuse = client.post("/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert reuse.status_code == 401

    second = client.post("/v1/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]})
    assert second.status_code == 200


def test_logout_revokes_refresh_token(client):
    session = register(client, email="logout@example.com")
    out = client.post("/v1/auth/logout", json={"refresh_token": session["refresh_token"]})
    assert out.status_code == 204
    reuse = client.post("/v1/auth/refresh", json={"refresh_token": session["refresh_token"]})
    assert reuse.status_code == 401


def test_unauthenticated_requests_are_rejected(client):
    assert client.get("/v1/sources").status_code == 401
    assert client.get("/v1/sources", headers=auth_headers("garbage")).status_code == 401
    assert client.get("/v1/sources", headers={"X-API-Key": "sc_00000000_nope"}).status_code == 401


def test_api_key_scopes_and_revocation(client):
    session = register(client, email="keys@example.com")
    token = session["access_token"]
    headers = auth_headers(token)

    created = client.post(
        "/v1/api-keys", json={"name": "ci", "scopes": ["sources:read"]}, headers=headers
    )
    assert created.status_code == 201
    key_body = created.json()
    full_key = key_body["api_key"]
    key_id = key_body["record"]["id"]
    assert full_key.startswith("sc_")
    assert "key_hash" not in key_body["record"]

    # Read with the API key works.
    listed = client.get("/v1/sources", headers={"X-API-Key": full_key})
    assert listed.status_code == 200

    # Write is denied: the key has no sources:write scope.
    denied = client.post(
        "/v1/sources",
        json={"url": "https://github.com/acme/demo", "category": "github_repository"},
        headers={"X-API-Key": full_key},
    )
    assert denied.status_code == 403

    # API keys cannot manage API keys.
    admin = client.get("/v1/api-keys", headers={"X-API-Key": full_key})
    assert admin.status_code == 403

    assert client.get("/v1/api-keys", headers=headers).json()[0]["name"] == "ci"

    revoked = client.delete(f"/v1/api-keys/{key_id}", headers=headers)
    assert revoked.status_code == 200
    assert revoked.json()["is_active"] is False

    after_revoke = client.get("/v1/sources", headers={"X-API-Key": full_key})
    assert after_revoke.status_code == 401


def test_unknown_api_key_scope_is_rejected(client):
    session = register(client, email="badscope@example.com")
    response = client.post(
        "/v1/api-keys",
        json={"name": "bad", "scopes": ["admin:all"]},
        headers=auth_headers(session["access_token"]),
    )
    assert response.status_code == 422


def test_member_cannot_create_api_keys(client):
    owner = register(client, email="owner2@example.com", password="correct-horse-battery")
    member = register(client, email="member2@example.com", password="correct-horse-battery")
    _move_user_to_org(member["user"]["email"], owner["organization"]["id"], "member")
    token = _relogin(client, "member2@example.com")
    response = client.post(
        "/v1/api-keys", json={"name": "x", "scopes": ["sources:read"]}, headers=auth_headers(token)
    )
    assert response.status_code == 403


def _move_user_to_org(email: str, organization_id: str, role: str) -> None:
    import uuid

    from sqlalchemy import select

    from app.models.identity import Membership, User

    with session_scope() as db:
        user = db.execute(select(User).where(User.email == email)).scalar_one()
        membership = db.execute(select(Membership).where(Membership.user_id == user.id)).scalar_one()
        membership.organization_id = uuid.UUID(organization_id)
        membership.role = role


def _relogin(client, email: str, password: str = "correct-horse-battery") -> str:
    response = client.post("/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_audit_log_chain_is_valid_after_api_activity(client, github):
    from tests.helpers import RepoSpec

    github.add(RepoSpec())
    session = register(client, email="audit@example.com")
    register_github_source(client, session["access_token"])
    with session_scope() as db:
        valid, bad_index = audit.verify_audit_chain(db)
        assert valid is True, f"bad index {bad_index}"
