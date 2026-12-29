import uuid

import pytest

from app.core import security
from app.core.errors import AuthenticationError


def test_password_hash_and_verify(settings):
    hashed = security.hash_password("correct-horse-battery")
    assert hashed.startswith("$argon2id$")
    assert security.verify_password(hashed, "correct-horse-battery") is True
    assert security.verify_password(hashed, "wrong-password") is False
    assert security.verify_password("not-a-hash", "correct-horse-battery") is False


def test_access_token_round_trip(settings):
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    token, expires_in = security.create_access_token(
        settings, user_id=user_id, organization_id=org_id, role="owner"
    )
    assert expires_in == settings.access_token_minutes * 60
    payload = security.decode_access_token(settings, token)
    assert payload["sub"] == str(user_id)
    assert payload["org"] == str(org_id)
    assert payload["role"] == "owner"
    assert payload["type"] == "access"


def test_tampered_token_is_rejected(settings):
    token, _ = security.create_access_token(
        settings, user_id=uuid.uuid4(), organization_id=uuid.uuid4(), role="member"
    )
    tampered = token[:-4] + ("aaaa" if not token.endswith("aaaa") else "bbbb")
    with pytest.raises(AuthenticationError):
        security.decode_access_token(settings, tampered)


def test_token_signed_with_other_secret_is_rejected(settings):
    other = settings.model_copy(update={"jwt_secret": "another-secret-value-for-testing-1234567890"})
    token, _ = security.create_access_token(
        other, user_id=uuid.uuid4(), organization_id=uuid.uuid4(), role="member"
    )
    with pytest.raises(AuthenticationError):
        security.decode_access_token(settings, token)


def test_api_key_format_and_prefix():
    full_key, prefix = security.generate_api_key()
    assert full_key.startswith("sc_")
    assert security.parse_api_key_prefix(full_key) == prefix
    assert security.parse_api_key_prefix("nope") is None
    assert security.parse_api_key_prefix("sc_short_x") is None
    assert security.hash_token(full_key) != full_key
    assert len(security.hash_token(full_key)) == 64


def test_password_length_constant():
    assert security.MIN_PASSWORD_LENGTH >= 10
