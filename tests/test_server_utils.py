import os
os.environ.setdefault("JARVIS_DB_PATH", ":memory:")
os.environ.setdefault("ANTHROPIC_API_KEY", "test")
os.environ.setdefault("GROQ_API_KEY", "test")
os.environ.setdefault("ELEVENLABS_API_KEY", "test")

import server
from server import _build_speech


def test_stt_cloud_code():
    assert server.apply_stt_corrections("cloud code is great") == "Claude Code is great"

def test_stt_clock_code():
    assert server.apply_stt_corrections("clock code helped me") == "Claude Code helped me"

def test_stt_travis():
    assert server.apply_stt_corrections("travis open chrome") == "JARVIS open chrome"

def test_stt_quad_code():
    assert server.apply_stt_corrections("quad code fixed it") == "Claude Code fixed it"

def test_stt_no_change():
    assert server.apply_stt_corrections("open spotify") == "open spotify"


def test_is_echo_true_high_overlap():
    jarvis_said = "Right away sir I will open Chrome for you now"
    user_said   = "right away sir I will open Chrome for you now"
    assert server.is_echo(user_said, jarvis_said) is True

def test_is_echo_false_low_overlap():
    jarvis_said = "Right away sir I will open Chrome"
    user_said   = "what is the weather like today"
    assert server.is_echo(user_said, jarvis_said) is False

def test_is_echo_false_short_text():
    jarvis_said = "Right away sir I will help you with that task done"
    user_said   = "done"
    assert server.is_echo(user_said, jarvis_said) is False


def test_strip_markdown_code_block():
    text = "Here is code:\n```python\nprint('hello')\n```\nDone."
    result = server.strip_markdown(text)
    assert "```" not in result
    assert "print" not in result

def test_strip_markdown_bold():
    result = server.strip_markdown("This is **bold** text.")
    assert "**" not in result
    assert "bold" in result

def test_strip_markdown_bullets():
    result = server.strip_markdown("Items:\n- one\n- two\n- three")
    assert "- " not in result
    assert "one" in result

def test_strip_markdown_headers():
    result = server.strip_markdown("## Section\nContent here.")
    assert "##" not in result
    assert "Section" in result


def test_chunk_short_text_no_split():
    chunks = server.chunk_text("Hello sir.")
    assert len(chunks) == 1
    assert chunks[0][0] == "Hello sir."

def test_chunk_sir_gets_longer_pause():
    text = "Right away, sir. The task is done."
    chunks = server.chunk_text(text)
    sir_chunk = next((c for c in chunks if "sir" in c[0].lower()), None)
    if sir_chunk:
        assert sir_chunk[1] >= 0.45

def test_chunk_max_six_chunks():
    text = "One, two, three, four, five, six, seven, eight, nine, ten, eleven, twelve, sir."
    chunks = server.chunk_text(text)
    assert len(chunks) <= 6

def test_chunk_empty_string():
    chunks = server.chunk_text("")
    assert chunks == [("", 0.0)]


def _ok(system: str, detail: str = "test") -> dict:
    return {"system": system, "status": "ok", "detail": detail}


def test_build_speech_welcome_opener():
    results = [_ok("weather", "22°C"), _ok("calendar", "No events"), _ok("email"), _ok("market"), _ok("system")]
    speech = _build_speech(results, hour=9, welcome=True)
    assert speech.startswith("Welcome home, sir.")
    assert "Good morning" not in speech


def test_build_speech_normal_morning():
    results = [_ok("weather", "22°C"), _ok("calendar", "No events"), _ok("email"), _ok("market"), _ok("system")]
    speech = _build_speech(results, hour=9, welcome=False)
    assert "Good morning, sir." in speech
    assert "Welcome home" not in speech


def test_build_speech_welcome_includes_weather():
    results = [_ok("weather", "partly cloudy, 18°C"), _ok("calendar", "2 events"), _ok("email"), _ok("market"), _ok("system")]
    speech = _build_speech(results, hour=14, welcome=True)
    assert "18°C" in speech or "partly cloudy" in speech
