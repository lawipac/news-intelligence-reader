import os

import pytest
from fastapi.testclient import TestClient

os.environ.update(
    READER_TTS_ENABLED="false",
    READER_WRITE_MODE="disabled",
    READER_WRITE_TEST_ENTRY_ID="",
    READER_ENABLE_LIVE_READS="false",
    READER_SKIP_DOTENV="1",
    READER_MOCK_MODE="true",
    READER_ALLOW_LIVE_WRITES="false",
    READER_READ_ONLY_PREVIEW="false",
    READER_READ_ONLY="true",
)
from app import main as m
from app import mock_miniflux as mock

origin = "http://127.0.0.1:8080"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("READER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("READER_READ_ONLY", "true")
    m.writes.clear()
    mock.state.clear()
    m.attempts.clear()
    m.reads.clear()
    m.sessions.clear()
    monkeypatch.setenv("READER_PASSWORD_HASH", m.PasswordHasher().hash("fixture"))
    with TestClient(
        m.app, base_url=origin, headers={"origin": origin, "x-reader": "1"}
    ) as c:
        yield c


def login(c):
    assert c.post("/api/auth/login", json={"password": "fixture"}).status_code == 200
