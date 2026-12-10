import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def app():
    return create_app(Settings(instance_id="api-test", environment="test"))


@pytest.fixture
def client(app):
    with TestClient(app) as active:
        yield active


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch):
    monkeypatch.delenv("LINQO_INSTANCE_ID", raising=False)
    monkeypatch.delenv("LINQO_ENVIRONMENT", raising=False)
