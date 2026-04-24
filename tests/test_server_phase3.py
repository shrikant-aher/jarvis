import os
os.environ.setdefault("JARVIS_DB_PATH", ":memory:")
os.environ.setdefault("ANTHROPIC_API_KEY", "test")
os.environ.setdefault("GROQ_API_KEY", "test")
os.environ.setdefault("ELEVENLABS_API_KEY", "test")

import server


# ── COMPUTER_USE fast detection ───────────────────────────────────────────────

def test_fast_detect_computer_use_explicit():
    result = server.detect_action_fast("use computer to open safari")
    assert result is not None
    assert result["action"] == "COMPUTER_USE_QUERY"
    assert "safari" in result["payload"].lower()


def test_fast_detect_computer_use_phrase():
    result = server.detect_action_fast("computer use open the file")
    assert result is not None
    assert result["action"] == "COMPUTER_USE_QUERY"


def test_fast_detect_computer_use_control():
    result = server.detect_action_fast("control my computer and open finder")
    assert result is not None
    assert result["action"] == "COMPUTER_USE_QUERY"


def test_fast_detect_no_false_positive_screen():
    # "look at my screen" should still be SCREEN_QUERY not COMPUTER_USE_QUERY
    result = server.detect_action_fast("look at my screen")
    assert result is not None
    assert result["action"] == "SCREEN_QUERY"


def test_computer_use_in_action_tags():
    assert "COMPUTER_USE" in server.ACTION_TAGS


# ── Project scanner ───────────────────────────────────────────────────────────

import tempfile
from pathlib import Path
from fastapi.testclient import TestClient


def test_scan_projects_empty_desktop(monkeypatch, tmp_path):
    monkeypatch.setattr("server.Path.home", lambda: tmp_path)
    (tmp_path / "Desktop").mkdir()
    result = server.scan_projects()
    assert isinstance(result, list)
    assert result == []


def test_scan_projects_finds_git_repo(monkeypatch, tmp_path):
    monkeypatch.setattr("server.Path.home", lambda: tmp_path)
    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    repo = desktop / "my-project"
    repo.mkdir()
    git_dir = repo / ".git"
    git_dir.mkdir()
    (git_dir / "HEAD").write_text("ref: refs/heads/main\n")
    # Mock subprocess for git log and git status
    import subprocess as _sp
    original_run = _sp.run
    def mock_run(cmd, *a, **kw):
        m = original_run.__class__.__new__(original_run.__class__)
        mock = type("R", (), {"stdout": "", "stderr": "", "returncode": 0})()
        if "log" in cmd:
            mock.stdout = "abc1234 Initial commit\n"
        return mock
    monkeypatch.setattr("subprocess.run", mock_run)
    result = server.scan_projects()
    assert len(result) == 1
    assert result[0]["name"] == "my-project"
    assert result[0]["branch"] == "main"


def test_scan_projects_skips_non_git(monkeypatch, tmp_path):
    monkeypatch.setattr("server.Path.home", lambda: tmp_path)
    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    (desktop / "just-a-folder").mkdir()
    result = server.scan_projects()
    assert result == []


def test_api_projects_endpoint():
    import server
    import server as _s
    original = _s.scan_projects
    _s.scan_projects = lambda: [{"name": "test-proj", "path": "/tmp/test", "branch": "main", "last_commit": "abc1234 Test", "dirty": False}]
    client = TestClient(server.app)
    resp = client.get("/api/projects")
    assert resp.status_code == 200
    data = resp.json()
    assert "projects" in data
    _s.scan_projects = original


# ── Multi-language STT ────────────────────────────────────────────────────────

def test_fast_detect_lang_switch_czech():
    result = server.detect_action_fast("switch to Czech")
    assert result is not None
    assert result["action"] == "LANG_SWITCH"
    assert result["payload"] == "cs"


def test_fast_detect_lang_switch_english():
    result = server.detect_action_fast("switch to English")
    assert result is not None
    assert result["action"] == "LANG_SWITCH"
    assert result["payload"] == "en"


def test_fast_detect_lang_switch_mluvim_cesky():
    result = server.detect_action_fast("mluvím česky")
    assert result is not None
    assert result["action"] == "LANG_SWITCH"
    assert result["payload"] == "cs"


def test_fast_detect_no_lang_match():
    result = server.detect_action_fast("tell me about music")
    assert result is None or result.get("action") != "LANG_SWITCH"


def test_session_state_has_language_field():
    s = server.SessionState()
    assert hasattr(s, "language")
    assert isinstance(s.language, str)


# ── /api/wake endpoint ────────────────────────────────────────────────────────

def test_api_wake_no_key_required_when_env_empty(monkeypatch):
    monkeypatch.setattr(server, "JARVIS_WAKE_KEY", "")
    monkeypatch.setattr(server, "_active_websockets", set())
    client = TestClient(server.app)
    resp = client.post("/api/wake")
    assert resp.status_code == 200
    assert resp.json()["clients"] == 0


def test_api_wake_rejects_wrong_key(monkeypatch):
    monkeypatch.setattr(server, "JARVIS_WAKE_KEY", "secret123")
    client = TestClient(server.app)
    resp = client.post("/api/wake", headers={"X-Jarvis-Wake-Key": "wrongkey"})
    assert resp.status_code == 401


def test_api_wake_accepts_correct_key(monkeypatch):
    monkeypatch.setattr(server, "JARVIS_WAKE_KEY", "secret123")
    monkeypatch.setattr(server, "_active_websockets", set())
    client = TestClient(server.app)
    resp = client.post("/api/wake", headers={"X-Jarvis-Wake-Key": "secret123"})
    assert resp.status_code == 200
    assert "clients" in resp.json()


# ── /api/ambient endpoints ────────────────────────────────────────────────────

def test_api_ambient_list_no_dir_configured(monkeypatch):
    monkeypatch.setattr(server, "JARVIS_AMBIENT_DIR", server.Path(""))
    client = TestClient(server.app)
    resp = client.get("/api/ambient/list")
    assert resp.status_code == 200
    assert resp.json()["files"] == []


def test_api_ambient_list_with_files(monkeypatch, tmp_path):
    (tmp_path / "rain.mp3").write_bytes(b"fake_audio")
    (tmp_path / "birds.ogg").write_bytes(b"fake_audio2")
    monkeypatch.setattr(server, "JARVIS_AMBIENT_DIR", tmp_path)
    client = TestClient(server.app)
    resp = client.get("/api/ambient/list")
    assert resp.status_code == 200
    files = resp.json()["files"]
    assert "rain.mp3" in files
    assert "birds.ogg" in files


def test_api_ambient_file_not_found(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "JARVIS_AMBIENT_DIR", tmp_path)
    client = TestClient(server.app)
    resp = client.get("/api/ambient/nonexistent.mp3")
    assert resp.status_code == 404


def test_api_ambient_file_serves(monkeypatch, tmp_path):
    audio_bytes = b"fake_mp3_data"
    (tmp_path / "nature.mp3").write_bytes(audio_bytes)
    monkeypatch.setattr(server, "JARVIS_AMBIENT_DIR", tmp_path)
    client = TestClient(server.app)
    resp = client.get("/api/ambient/nature.mp3")
    assert resp.status_code == 200
    assert resp.content == audio_bytes
