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
