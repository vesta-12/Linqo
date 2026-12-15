import pytest
from fastapi.testclient import TestClient
from app.config import Settings
from fakes import create_test_app as create_app
from fakes import MemoryLinks, RecordingPublisher

@pytest.fixture
def repository(): return MemoryLinks()
@pytest.fixture
def publisher(): return RecordingPublisher()
@pytest.fixture
def app(repository,publisher):
    return create_app(Settings(instance_id="api-test",environment="test"),repository=repository,publisher=publisher)
@pytest.fixture
def client(app):
    with TestClient(app) as active: yield active
@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch):
    for key in ["LINQO_INSTANCE_ID","LINQO_ENVIRONMENT","MONGODB_URI","RABBITMQ_URL","PUBLIC_BASE_URL","MONGODB_DATABASE","MONGODB_LINKS_COLLECTION","S3_ENDPOINT","S3_ACCESS_KEY_ID","S3_SECRET_ACCESS_KEY","S3_REGION","REPORT_BUCKET"]:
        monkeypatch.delenv(key,raising=False)
