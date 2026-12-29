"""Shared pytest fixtures for unit and integration tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


@pytest.fixture(scope="session", autouse=True)
def test_environment(tmp_path_factory):
    db_dir = tmp_path_factory.mktemp("sourcecheck-db")
    db_file = db_dir / "test.db"
    os.environ["SOURCECHECK_DATABASE_URL"] = f"sqlite+pysqlite:///{db_file.as_posix()}"
    os.environ["SOURCECHECK_JWT_SECRET"] = "test-secret-that-is-long-enough-for-tests-0123456789"
    os.environ["SOURCECHECK_ENVIRONMENT"] = "test"
    os.environ.pop("SOURCECHECK_GITHUB_TOKEN", None)

    from app.config import get_settings
    from app.db import get_engine, reset_engine

    get_settings.cache_clear()
    reset_engine()

    from app.models import Base

    Base.metadata.create_all(get_engine())
    yield
    reset_engine()
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def clean_database(test_environment):
    from app.db import get_engine
    from app.models import Base

    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    from app.adapters import registry

    registry.set_http_transport(None)


@pytest.fixture
def settings():
    from app.config import get_settings

    return get_settings()


@pytest.fixture
def app(test_environment):
    from app.main import create_app

    return create_app(settings=None)


@pytest.fixture
def client(app):
    from fastapi.testclient import TestClient

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def github():
    """Install a MockTransport for GitHub API calls. Returns the helper object."""
    from app.adapters import registry
    from tests.helpers import FakeGitHub

    fake = FakeGitHub()
    registry.set_http_transport(fake.transport)
    yield fake
    registry.set_http_transport(None)
