import time
import pytest
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import wake_listener


def test_single_clap_no_trigger():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    assert d.process_chunk(rms=0.5, now=0.0) is False


def test_double_clap_triggers():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    assert d.process_chunk(rms=0.5, now=0.0) is False   # first clap
    assert d.process_chunk(rms=0.5, now=0.8) is True    # second clap within window


def test_clap_too_slow_no_trigger():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    d.process_chunk(rms=0.5, now=0.0)   # first clap
    assert d.process_chunk(rms=0.5, now=2.0) is False   # second clap too late (>1.5s)


def test_below_threshold_no_trigger():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    d.process_chunk(rms=0.5, now=0.0)
    assert d.process_chunk(rms=0.05, now=0.5) is False  # second not loud enough


def test_debounce_prevents_immediate_retrigger():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    d.process_chunk(rms=0.5, now=0.0)
    d.process_chunk(rms=0.5, now=0.5)   # triggers
    # Claps within debounce window should not trigger again
    d.process_chunk(rms=0.5, now=1.0)
    assert d.process_chunk(rms=0.5, now=1.5) is False


def test_reset_debounce_allows_retrigger():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    d.process_chunk(rms=0.5, now=0.0)
    d.process_chunk(rms=0.5, now=0.5)  # triggers, sets debounce
    d.reset_debounce()
    d.process_chunk(rms=0.5, now=1.0)
    assert d.process_chunk(rms=0.5, now=1.8) is True


def test_late_clap_becomes_new_first_clap():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    d.process_chunk(rms=0.5, now=0.0)   # first clap
    d.process_chunk(rms=0.5, now=2.0)   # too late — window expired, becomes new first
    assert d.process_chunk(rms=0.5, now=3.0) is True  # valid pair off the "late" clap


import io
import wave
import numpy as np


def test_phrase_matches_exact():
    assert wake_listener.phrase_matches("wake up jarvis") is True


def test_phrase_matches_case_insensitive():
    assert wake_listener.phrase_matches("Wake Up JARVIS please") is True


def test_phrase_matches_partial_wake():
    assert wake_listener.phrase_matches("jarvis") is False


def test_phrase_matches_partial_jarvis():
    assert wake_listener.phrase_matches("wake up") is False


def test_phrase_matches_empty():
    assert wake_listener.phrase_matches("") is False


def test_pcm_to_wav_valid_format():
    samples = np.zeros(16_000, dtype=np.float32)  # 1 second silence
    wav_bytes = wake_listener.pcm_to_wav(samples, 16_000)
    buf = io.BytesIO(wav_bytes)
    with wave.open(buf, "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 16_000
        assert wf.getnframes() == 16_000


from unittest.mock import patch, MagicMock


def test_is_server_running_true():
    mock_response = MagicMock()
    mock_response.status_code = 200
    with patch("wake_listener.httpx.get", return_value=mock_response):
        assert wake_listener.is_server_running() is True


def test_is_server_running_false_on_exception():
    with patch("wake_listener.httpx.get", side_effect=Exception("refused")):
        assert wake_listener.is_server_running() is False


def test_launch_jarvis_server_already_running():
    with patch("wake_listener.is_server_running", return_value=True), \
         patch("wake_listener.open_app") as mock_open, \
         patch("wake_listener._post_wake_signal"):
        wake_listener.launch_jarvis()
        mock_open.assert_called_once()


def test_launch_jarvis_server_not_running():
    with patch("wake_listener.is_server_running", side_effect=[False, True]), \
         patch("wake_listener.subprocess.Popen") as mock_popen, \
         patch("wake_listener.open_app") as mock_open, \
         patch("wake_listener.time.sleep"), \
         patch("wake_listener._post_wake_signal"):
        wake_listener.launch_jarvis()
        mock_popen.assert_called_once()
        mock_open.assert_called_once()


def test_open_app_falls_back_to_browser():
    failed = MagicMock(returncode=1)
    with patch("wake_listener.subprocess.run", return_value=failed) as mock_run:
        wake_listener.open_app()
        calls = [str(c) for c in mock_run.call_args_list]
        assert any("localhost:5173" in c for c in calls)


def test_transcribe_no_api_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    wake_listener.groq_client = None
    samples = np.zeros(16_000, dtype=np.float32)
    result = wake_listener.transcribe(samples)
    assert "wake" in result.lower()
    assert "jarvis" in result.lower()


def test_transcribe_groq_called():
    mock_groq = MagicMock()
    mock_groq.audio.transcriptions.create.return_value = "wake up jarvis"
    wake_listener.groq_client = mock_groq
    samples = np.zeros(16_000, dtype=np.float32)
    result = wake_listener.transcribe(samples)
    assert result == "wake up jarvis"
    mock_groq.audio.transcriptions.create.assert_called_once()


def test_post_wake_signal_success():
    with patch("wake_listener.httpx.post") as mock_post, \
         patch("wake_listener.time.sleep"):
        mock_post.return_value = MagicMock(status_code=200)
        wake_listener._post_wake_signal()
        mock_post.assert_called_once()
        call_url = mock_post.call_args[0][0]
        assert "/api/wake" in call_url


def test_post_wake_signal_failure_is_logged(caplog):
    import logging
    with patch("wake_listener.httpx.post", side_effect=Exception("refused")), \
         patch("wake_listener.time.sleep"):
        with caplog.at_level(logging.WARNING, logger="root"):
            wake_listener._post_wake_signal()
        assert any("wake signal" in r.message.lower() for r in caplog.records)


def test_post_wake_signal_sends_wake_key_header():
    with patch("wake_listener.httpx.post") as mock_post, \
         patch("wake_listener.time.sleep"), \
         patch.dict(os.environ, {"JARVIS_WAKE_KEY": "secret123"}):
        mock_post.return_value = MagicMock(status_code=200)
        wake_listener._post_wake_signal()
        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args[1]
        assert call_kwargs.get("headers", {}).get("X-Jarvis-Wake-Key") == "secret123"
