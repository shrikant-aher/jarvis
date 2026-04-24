from unittest.mock import patch, MagicMock
import pytest


def _mock_run(returncode=0, stdout="", stderr=""):
    m = MagicMock()
    m.returncode = returncode
    m.stdout = stdout
    m.stderr = stderr
    return m


def test_open_app_success():
    with patch("subprocess.run", return_value=_mock_run(0)) as mock_run:
        from actions import open_app
        result = open_app("Spotify")
    assert result["success"] is True
    assert "Spotify" in result["confirmation"]


def test_open_app_failure():
    with patch("subprocess.run", return_value=_mock_run(1, stderr="error")):
        from actions import open_app
        result = open_app("FakeApp123")
    assert result["success"] is False


def test_open_browser_chrome():
    with patch("subprocess.run", return_value=_mock_run(0)):
        from actions import open_browser
        result = open_browser("https://example.com")
    assert result["success"] is True
    assert "example.com" in result["confirmation"]


def test_open_terminal_no_command():
    with patch("subprocess.run", return_value=_mock_run(0)):
        from actions import open_terminal
        result = open_terminal()
    assert result["success"] is True


def test_open_terminal_with_command():
    with patch("subprocess.run", return_value=_mock_run(0)):
        from actions import open_terminal
        result = open_terminal("ls -la")
    assert result["success"] is True


def test_get_chrome_tab_info_success():
    with patch("subprocess.run", return_value=_mock_run(0, stdout="GitHub|||https://github.com")):
        from actions import get_chrome_tab_info
        result = get_chrome_tab_info()
    assert result["title"] == "GitHub"
    assert result["url"] == "https://github.com"


def test_get_chrome_tab_info_failure():
    with patch("subprocess.run", return_value=_mock_run(1, stderr="Chrome not open")):
        from actions import get_chrome_tab_info
        result = get_chrome_tab_info()
    assert result["title"] == ""
    assert result["url"] == ""


def test_take_screenshot_returns_bytes():
    fake_bytes = b"\x89PNG\r\n\x1a\n"  # PNG header
    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = fake_bytes
    with patch("subprocess.run", return_value=mock_result):
        from actions import take_screenshot
        result = take_screenshot()
    assert isinstance(result, bytes)
    assert len(result) > 0
