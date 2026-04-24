import os
os.environ.setdefault("JARVIS_DB_PATH", ":memory:")
os.environ.setdefault("ANTHROPIC_API_KEY", "test")
os.environ.setdefault("GROQ_API_KEY", "test")
os.environ.setdefault("ELEVENLABS_API_KEY", "test")

import server


# ── SCREEN fast detection ─────────────────────────────────────────────────────

def test_fast_detect_screen_look():
    result = server.detect_action_fast("look at my screen")
    assert result is not None
    assert result["action"] == "SCREEN_QUERY"


def test_fast_detect_screen_whats_on():
    result = server.detect_action_fast("what's on my screen")
    assert result is not None
    assert result["action"] == "SCREEN_QUERY"


def test_fast_detect_screen_what_do_you_see():
    result = server.detect_action_fast("what do you see")
    assert result is not None
    assert result["action"] == "SCREEN_QUERY"


def test_fast_detect_no_match_unchanged():
    # Existing tests still pass
    result = server.detect_action_fast("what are my tasks")
    assert result is not None
    assert result["action"] == "TASK_QUERY"


# ── Settings endpoints ────────────────────────────────────────────────────────

from fastapi.testclient import TestClient


def test_settings_status_returns_expected_keys():
    client = TestClient(server.app)
    resp = client.get("/api/settings/status")
    assert resp.status_code == 200
    data = resp.json()
    assert "anthropic_key" in data
    assert "groq_key" in data
    assert "elevenlabs_key" in data
    assert "telegram_configured" in data


def test_settings_preferences_returns_user_name():
    client = TestClient(server.app)
    resp = client.get("/api/settings/preferences")
    assert resp.status_code == 200
    data = resp.json()
    assert "user_name" in data
    assert "calendar_accounts" in data


def test_settings_keys_rejects_missing_body():
    client = TestClient(server.app)
    resp = client.post("/api/settings/keys", json={})
    # Should return 422 (validation error) or 400
    assert resp.status_code in (400, 422)
