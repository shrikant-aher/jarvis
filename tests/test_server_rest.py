import os
os.environ.setdefault("JARVIS_DB_PATH", ":memory:")
os.environ.setdefault("ANTHROPIC_API_KEY", "test")
os.environ.setdefault("GROQ_API_KEY", "test")
os.environ.setdefault("ELEVENLABS_API_KEY", "test")

from fastapi.testclient import TestClient
import server


def get_client():
    return TestClient(server.app)


def test_health():
    client = get_client()
    r = client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "online"
    assert data["name"] == "JARVIS"
    assert "version" in data


from unittest.mock import patch, AsyncMock


def test_transcribe_endpoint_returns_text():
    client = get_client()
    mock_result = "open chrome please"
    with patch("server.transcribe_audio", new_callable=AsyncMock, return_value=mock_result):
        r = client.post(
            "/api/transcribe",
            content=b"RIFF" + b"\x00" * 40,
            headers={"Content-Type": "application/octet-stream"},
        )
    assert r.status_code == 200
    assert r.json()["text"] == mock_result


def test_usage_endpoint():
    client = get_client()
    r = client.get("/api/usage")
    assert r.status_code == 200
    data = r.json()
    assert "session" in data
    assert "today" in data
