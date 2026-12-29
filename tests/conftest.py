import os
import tempfile
import pytest

@pytest.fixture()
def client(monkeypatch):
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    monkeypatch.setenv("DATABASE_PATH", path)
    from app import database
    database.DB_PATH = path
    from app.main import app
    from fastapi.testclient import TestClient
    with TestClient(app) as test_client:
        yield test_client
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
