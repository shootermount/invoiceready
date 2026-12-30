import pytest
from fastapi.testclient import TestClient

from backend import config
from backend.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "LLM_MODE", "off")
    with TestClient(app) as c:
        yield c


@pytest.fixture
def demo(client):
    assert client.post("/api/demo").status_code == 200
    return client
