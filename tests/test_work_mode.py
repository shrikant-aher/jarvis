import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch


# ── is_casual_question ────────────────────────────────────────────────────────

def test_casual_greeting():
    from work_mode import is_casual_question
    assert is_casual_question("hi") is True
    assert is_casual_question("Hello there") is True
    assert is_casual_question("hey") is True


def test_casual_acknowledgment():
    from work_mode import is_casual_question
    assert is_casual_question("thanks") is True
    assert is_casual_question("ok cool") is True
    assert is_casual_question("got it") is True


def test_casual_short_yes_no():
    from work_mode import is_casual_question
    assert is_casual_question("yes") is True
    assert is_casual_question("no") is True
    assert is_casual_question("sure") is True


def test_not_casual_build_request():
    from work_mode import is_casual_question
    assert is_casual_question("build me a React todo app with authentication") is False


def test_not_casual_technical():
    from work_mode import is_casual_question
    assert is_casual_question("fix the login bug in the auth service") is False


def test_not_casual_long_message():
    from work_mode import is_casual_question
    assert is_casual_question("hi there how are you doing today I hope things are well") is False


# ── WorkSession save/restore ──────────────────────────────────────────────────

def test_work_session_start_saves(tmp_path, monkeypatch):
    from work_mode import WorkSession, SESSION_PATH
    monkeypatch.setattr("work_mode.SESSION_PATH", tmp_path / "session.json")
    s = WorkSession()
    result = s.start("/tmp/myproject", "myproject")
    assert result is True
    assert s.working_dir == "/tmp/myproject"
    assert s.project_name == "myproject"
    assert s.message_count == 0
    assert (tmp_path / "session.json").exists()


def test_work_session_restore(tmp_path, monkeypatch):
    from work_mode import WorkSession
    session_path = tmp_path / "session.json"
    monkeypatch.setattr("work_mode.SESSION_PATH", session_path)
    session_path.write_text(json.dumps({
        "working_dir": "/tmp/proj",
        "project_name": "proj",
        "message_count": 3,
    }))
    s = WorkSession()
    result = s.restore()
    assert result is True
    assert s.working_dir == "/tmp/proj"
    assert s.message_count == 3


def test_work_session_restore_missing(tmp_path, monkeypatch):
    from work_mode import WorkSession
    monkeypatch.setattr("work_mode.SESSION_PATH", tmp_path / "nonexistent.json")
    s = WorkSession()
    assert s.restore() is False


def test_work_session_stop_clears(tmp_path, monkeypatch):
    from work_mode import WorkSession
    session_path = tmp_path / "session.json"
    monkeypatch.setattr("work_mode.SESSION_PATH", session_path)
    s = WorkSession()
    s.start("/tmp/p", "p")
    s.stop()
    assert s.working_dir == ""
    assert s.message_count == 0
    assert not session_path.exists()


def test_work_session_send_first_message(tmp_path, monkeypatch):
    from work_mode import WorkSession
    monkeypatch.setattr("work_mode.SESSION_PATH", tmp_path / "session.json")
    s = WorkSession()
    s.start("/tmp/proj", "proj")

    mock_result = MagicMock()
    mock_result.stdout = "Task completed successfully."
    mock_result.stderr = ""

    with patch("subprocess.run", return_value=mock_result) as mock_run:
        response = s.send("build a todo app")

    assert response == "Task completed successfully."
    assert s.message_count == 1
    # First message: no --continue flag
    cmd = mock_run.call_args[0][0]
    assert "--continue" not in cmd


def test_work_session_send_second_message_uses_continue(tmp_path, monkeypatch):
    from work_mode import WorkSession
    monkeypatch.setattr("work_mode.SESSION_PATH", tmp_path / "session.json")
    s = WorkSession()
    s.start("/tmp/proj", "proj")
    s.message_count = 1  # simulate already sent one

    mock_result = MagicMock()
    mock_result.stdout = "Continued."
    mock_result.stderr = ""

    with patch("subprocess.run", return_value=mock_result) as mock_run:
        s.send("add tests")

    cmd = mock_run.call_args[0][0]
    assert "--continue" in cmd
