import os
os.environ.setdefault("JARVIS_DB_PATH", ":memory:")
os.environ.setdefault("ANTHROPIC_API_KEY", "test")
os.environ.setdefault("GROQ_API_KEY", "test")
os.environ.setdefault("ELEVENLABS_API_KEY", "test")

import server


# ── Action tag extraction ─────────────────────────────────────────────────────

def test_extract_action_browse():
    clean, action = server.extract_action(
        "Opening Chrome now, sir. [ACTION:BROWSE] https://example.com"
    )
    assert clean == "Opening Chrome now, sir."
    assert action is not None
    assert action["action"] == "BROWSE"
    assert action["payload"] == "https://example.com"


def test_extract_action_add_task():
    clean, action = server.extract_action(
        "Done. [ACTION:ADD_TASK] critical ||| Fix login bug ||| Users can't log in ||| 2026-05-01"
    )
    assert "Done." in clean
    assert action["action"] == "ADD_TASK"
    assert "critical" in action["payload"]


def test_extract_action_remember():
    clean, action = server.extract_action(
        "Noted, sir. [ACTION:REMEMBER] User prefers TypeScript over JavaScript")
    assert action["action"] == "REMEMBER"
    assert "TypeScript" in action["payload"]


def test_extract_action_none():
    clean, action = server.extract_action("Just a normal response, sir.")
    assert clean == "Just a normal response, sir."
    assert action is None


def test_extract_action_open_app():
    clean, action = server.extract_action("Right away, sir. [ACTION:OPEN_APP] Spotify")
    assert action["action"] == "OPEN_APP"
    assert action["payload"] == "Spotify"


def test_extract_action_complete_task():
    clean, action = server.extract_action("Done. [ACTION:COMPLETE_TASK] 42")
    assert action["action"] == "COMPLETE_TASK"
    assert action["payload"] == "42"


# ── Fast action detection ─────────────────────────────────────────────────────

def test_fast_detect_calendar():
    result = server.detect_action_fast("what's on my calendar today")
    assert result is not None
    assert result["action"] == "CALENDAR_QUERY"


def test_fast_detect_schedule():
    result = server.detect_action_fast("show me my schedule")
    assert result is not None
    assert result["action"] == "CALENDAR_QUERY"


def test_fast_detect_mail():
    result = server.detect_action_fast("check my email")
    assert result is not None
    assert result["action"] == "MAIL_QUERY"


def test_fast_detect_tasks():
    result = server.detect_action_fast("what are my tasks")
    assert result is not None
    assert result["action"] == "TASK_QUERY"


def test_fast_detect_usage():
    result = server.detect_action_fast("what's the api cost")
    assert result is not None
    assert result["action"] == "USAGE_QUERY"


def test_fast_detect_open_spotify():
    result = server.detect_action_fast("open spotify")
    assert result is not None
    assert result["action"] == "OPEN_APP"
    assert result["payload"] == "spotify"


def test_fast_detect_open_chrome():
    result = server.detect_action_fast("open chrome")
    assert result is not None
    assert result["action"] == "OPEN_APP"
    assert result["payload"] == "chrome"


def test_fast_detect_none_long_text():
    long = " ".join(["word"] * 26)
    assert server.detect_action_fast(long) is None


def test_fast_detect_none_no_match():
    assert server.detect_action_fast("tell me about quantum physics") is None
