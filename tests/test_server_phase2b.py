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
