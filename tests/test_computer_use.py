import pytest
from unittest.mock import MagicMock, patch


# ── Pure / bash functions ─────────────────────────────────────────────────────

def test_run_bash_returns_output(monkeypatch):
    import computer_use
    mock_result = MagicMock()
    mock_result.stdout = "hello world\n"
    mock_result.stderr = ""
    monkeypatch.setattr("subprocess.run", lambda *a, **kw: mock_result)
    result = computer_use._run_bash("echo hello world")
    assert "hello world" in result


def test_run_bash_handles_timeout(monkeypatch):
    import computer_use
    import subprocess
    def raise_timeout(*a, **kw):
        raise subprocess.TimeoutExpired("cmd", 30)
    monkeypatch.setattr("subprocess.run", raise_timeout)
    result = computer_use._run_bash("sleep 100")
    assert "timed out" in result.lower()


def test_run_bash_truncates_at_2000(monkeypatch):
    import computer_use
    mock_result = MagicMock()
    mock_result.stdout = "x" * 3000
    mock_result.stderr = ""
    monkeypatch.setattr("subprocess.run", lambda *a, **kw: mock_result)
    result = computer_use._run_bash("big output")
    assert len(result) == 2000


# ── Mouse / keyboard primitives ───────────────────────────────────────────────

def test_click_calls_pyautogui(monkeypatch):
    import computer_use
    calls = []
    monkeypatch.setattr(computer_use.pyautogui, "click", lambda x, y: calls.append((x, y)))
    computer_use._click(100, 200)
    assert calls == [(100, 200)]


def test_double_click_calls_pyautogui(monkeypatch):
    import computer_use
    calls = []
    monkeypatch.setattr(computer_use.pyautogui, "doubleClick", lambda x, y: calls.append((x, y)))
    computer_use._double_click(50, 75)
    assert calls == [(50, 75)]


def test_key_press_single_maps_return(monkeypatch):
    import computer_use
    pressed = []
    monkeypatch.setattr(computer_use.pyautogui, "press", lambda k: pressed.append(k))
    computer_use._key_press("Return")
    assert pressed == ["enter"]


def test_key_press_combo_calls_hotkey(monkeypatch):
    import computer_use
    combos = []
    monkeypatch.setattr(computer_use.pyautogui, "hotkey", lambda *keys: combos.append(keys))
    computer_use._key_press("ctrl+c")
    assert combos[0] == ("ctrl", "c")


def test_key_press_escape(monkeypatch):
    import computer_use
    pressed = []
    monkeypatch.setattr(computer_use.pyautogui, "press", lambda k: pressed.append(k))
    computer_use._key_press("Escape")
    assert pressed == ["esc"]


# ── Tool call dispatch ────────────────────────────────────────────────────────

def test_execute_tool_call_screenshot(monkeypatch):
    import computer_use
    monkeypatch.setattr(computer_use, "take_screenshot", lambda: b"png_bytes")
    result = computer_use._execute_tool_call("computer", {"action": "screenshot"})
    assert result == b"png_bytes"


def test_execute_tool_call_click_returns_screenshot(monkeypatch):
    import computer_use
    monkeypatch.setattr(computer_use, "take_screenshot", lambda: b"after_click")
    monkeypatch.setattr(computer_use, "_click", lambda x, y: None)
    result = computer_use._execute_tool_call("computer", {"action": "left_click", "coordinate": [10, 20]})
    assert result == b"after_click"


def test_execute_tool_call_bash(monkeypatch):
    import computer_use
    monkeypatch.setattr(computer_use, "_run_bash", lambda cmd: "bash output")
    result = computer_use._execute_tool_call("bash", {"command": "ls"})
    assert result == "bash output"


def test_execute_tool_call_unknown_returns_string(monkeypatch):
    import computer_use
    result = computer_use._execute_tool_call("unknown_tool", {})
    assert isinstance(result, str)
    assert "unknown" in result.lower()


# ── execute_task vision loop ──────────────────────────────────────────────────

def test_execute_task_returns_text_when_done(monkeypatch):
    import computer_use
    monkeypatch.setattr(computer_use, "take_screenshot", lambda: b"fake_png")

    mock_client = MagicMock()
    text_block = MagicMock()
    text_block.text = "I have saved the file successfully."
    text_block.type = "text"
    response = MagicMock()
    response.content = [text_block]
    response.stop_reason = "end_turn"
    mock_client.beta.messages.create.return_value = response

    result = computer_use.execute_task("save the file", mock_client)
    assert "saved" in result
    mock_client.beta.messages.create.assert_called_once()


def test_execute_task_loops_on_tool_use(monkeypatch):
    import computer_use
    monkeypatch.setattr(computer_use, "take_screenshot", lambda: b"fake_png")
    monkeypatch.setattr(computer_use, "_click", lambda x, y: None)

    mock_client = MagicMock()

    # Round 1: tool use
    tool_block = MagicMock()
    tool_block.type = "tool_use"
    tool_block.name = "computer"
    tool_block.id = "tu_001"
    tool_block.input = {"action": "left_click", "coordinate": [100, 200]}
    resp1 = MagicMock()
    resp1.content = [tool_block]
    resp1.stop_reason = "tool_use"

    # Round 2: done
    text_block = MagicMock()
    text_block.text = "Clicked the button."
    text_block.type = "text"
    resp2 = MagicMock()
    resp2.content = [text_block]
    resp2.stop_reason = "end_turn"

    mock_client.beta.messages.create.side_effect = [resp1, resp2]

    result = computer_use.execute_task("click the save button", mock_client)
    assert mock_client.beta.messages.create.call_count == 2
    assert "Clicked" in result


def test_execute_task_respects_max_steps(monkeypatch):
    import computer_use
    monkeypatch.setattr(computer_use, "take_screenshot", lambda: b"fake_png")

    mock_client = MagicMock()
    # Always return tool_use — loop should stop at max_steps
    tool_block = MagicMock()
    tool_block.type = "tool_use"
    tool_block.name = "bash"
    tool_block.id = "tu_999"
    tool_block.input = {"command": "echo hi"}
    loop_resp = MagicMock()
    loop_resp.content = [tool_block]
    loop_resp.stop_reason = "tool_use"
    monkeypatch.setattr(computer_use, "_run_bash", lambda cmd: "hi")
    mock_client.beta.messages.create.return_value = loop_resp

    computer_use.execute_task("loop forever", mock_client, max_steps=3)
    assert mock_client.beta.messages.create.call_count == 3


def test_computer_use_tools_types():
    import computer_use
    type_names = {t["type"] for t in computer_use.COMPUTER_USE_TOOLS}
    assert "computer_20250124" in type_names
    assert "bash_20250124" in type_names
    assert "text_editor_20250124" in type_names
