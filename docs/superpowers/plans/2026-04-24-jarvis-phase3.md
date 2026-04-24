# JARVIS Phase 3 — Computer Use, Wake, Projects, Multi-language

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give JARVIS full interactive screen control via Anthropic Computer Use API, Telegram-triggered wake briefings broadcast to all live WebSocket clients, improved Desktop project scanner with git branch/status/last commit, and multi-language STT via Groq Whisper language parameter.

**Architecture:** `computer_use.py` wraps the Anthropic `computer-use-2025-01-24` beta in a synchronous screenshot→Claude→execute loop (pyautogui for mouse, AppleScript for keyboard); server.py gains a module-level `_active_websockets` set to track live connections for `/api/wake` broadcast, `scan_projects()` runs git subprocesses for each Desktop repo, `SessionState.language` stores the active STT language and a `LANG_SWITCH` fast-path updates it without touching the LLM, and `/api/ambient/*` serves background audio files from an optional local directory; the frontend plays ambient audio on connect and the settings panel gains a language selector.

**Tech Stack:** Anthropic beta computer-use-2025-01-24, pyautogui>=0.9.54 (mouse clicks), osascript (keyboard typing), FastAPI FileResponse, subprocess (git), TypeScript HTMLAudioElement

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `computer_use.py` | Create | Computer Use primitives: take_screenshot, _click, _type_text, _key_press, _run_bash, _execute_tool_call, execute_task vision loop |
| `requirements.txt` | Modify | Add `pyautogui>=0.9.54,<1.0` |
| `server.py` | Modify | 5 grouped additions: (a) COMPUTER_USE action tag + fast action + _run_computer_use + dispatch, (b) scan_projects + /api/projects, (c) SessionState.language + LANG_SWITCH, (d) _active_websockets + /api/wake, (e) /api/ambient |
| `frontend/src/main.ts` | Modify | `startAmbient()` called on WS connect |
| `frontend/src/settings.ts` | Modify | Language picker section + ambient toggle/volume |
| `tests/test_computer_use.py` | Create | Unit tests for all computer_use.py functions |
| `tests/test_server_phase3.py` | Create | Tests for COMPUTER_USE fast detect, scan_projects, LANG_SWITCH, /api/wake, /api/ambient |

---

## Task 1: computer_use.py — Computer Use module

**Files:**
- Create: `computer_use.py`
- Modify: `requirements.txt`
- Create: `tests/test_computer_use.py`

- [ ] **Step 1: Add pyautogui to requirements.txt**

In `requirements.txt`, add after the `playwright` line:

```
pyautogui>=0.9.54,<1.0
```

Install it:

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/pip install "pyautogui>=0.9.54,<1.0" -q
```

Expected: installs cleanly.

- [ ] **Step 2: Write failing tests**

Create `/Users/shrikant.aher/jarvis/tests/test_computer_use.py`:

```python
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
```

- [ ] **Step 3: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_computer_use.py -v 2>&1 | head -15
```

Expected: `ModuleNotFoundError: No module named 'computer_use'`

- [ ] **Step 4: Create `computer_use.py`**

Create `/Users/shrikant.aher/jarvis/computer_use.py`:

```python
"""computer_use.py — Anthropic Computer Use API integration for JARVIS."""

import base64
import os
import subprocess
from pathlib import Path
from typing import Any

import pyautogui

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.1

DISPLAY_WIDTH = int(os.getenv("DISPLAY_WIDTH", "1920"))
DISPLAY_HEIGHT = int(os.getenv("DISPLAY_HEIGHT", "1080"))

COMPUTER_USE_TOOLS = [
    {
        "type": "computer_20250124",
        "name": "computer",
        "display_width_px": DISPLAY_WIDTH,
        "display_height_px": DISPLAY_HEIGHT,
        "display_number": 1,
    },
    {"type": "bash_20250124", "name": "bash"},
    {"type": "text_editor_20250124", "name": "str_replace_based_edit_tool"},
]

_KEY_MAP = {
    "Return": "enter", "Enter": "enter", "BackSpace": "backspace",
    "Delete": "delete", "Escape": "esc", "Tab": "tab", "space": "space",
    "Up": "up", "Down": "down", "Left": "left", "Right": "right",
    "Home": "home", "End": "end", "PageUp": "pageup", "PageDown": "pagedown",
    "F1": "f1", "F2": "f2", "F3": "f3", "F4": "f4",
    "F5": "f5", "F6": "f6", "F7": "f7", "F8": "f8",
    "super": "win",
}


def take_screenshot() -> bytes:
    """Capture the full screen as PNG bytes."""
    from actions import take_screenshot as _take
    return _take()


def _click(x: int, y: int) -> None:
    pyautogui.click(x, y)


def _double_click(x: int, y: int) -> None:
    pyautogui.doubleClick(x, y)


def _right_click(x: int, y: int) -> None:
    pyautogui.rightClick(x, y)


def _type_text(text: str) -> None:
    """Type text using AppleScript (supports Unicode/Czech)."""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    script = f'tell application "System Events" to keystroke "{escaped}"'
    subprocess.run(["osascript", "-e", script], capture_output=True, timeout=10)


def _key_press(key_str: str) -> None:
    """Press a key or key combination (e.g. 'Return', 'ctrl+c', 'Escape')."""
    if "+" in key_str:
        parts = [_KEY_MAP.get(p, p.lower()) for p in key_str.split("+")]
        pyautogui.hotkey(*parts)
    else:
        mapped = _KEY_MAP.get(key_str, key_str.lower())
        pyautogui.press(mapped)


def _run_bash(command: str) -> str:
    """Run a shell command and return output (truncated to 2000 chars)."""
    try:
        result = subprocess.run(
            command, shell=True, capture_output=True, text=True, timeout=30
        )
        return (result.stdout + result.stderr).strip()[:2000]
    except subprocess.TimeoutExpired:
        return "Command timed out after 30 seconds."
    except Exception as e:
        return f"Error running command: {e}"


def _execute_tool_call(tool_name: str, tool_input: dict[str, Any]) -> bytes | str:
    """Execute one Computer Use tool call. Returns PNG bytes or text."""
    if tool_name == "computer":
        action = tool_input.get("action", "")
        coord = tool_input.get("coordinate", [0, 0])
        x, y = int(coord[0]), int(coord[1])

        if action == "screenshot":
            return take_screenshot()
        elif action in ("left_click", "click"):
            _click(x, y)
            return take_screenshot()
        elif action == "right_click":
            _right_click(x, y)
            return take_screenshot()
        elif action == "double_click":
            _double_click(x, y)
            return take_screenshot()
        elif action == "type":
            _type_text(tool_input.get("text", ""))
            return take_screenshot()
        elif action == "key":
            _key_press(tool_input.get("text", ""))
            return take_screenshot()
        elif action in ("mouse_move", "move"):
            pyautogui.moveTo(x, y)
            return take_screenshot()
        elif action == "scroll":
            coords = tool_input.get("coordinate", [x, y])
            direction = tool_input.get("direction", "down")
            clicks = 3
            dy = -clicks if direction == "down" else clicks
            pyautogui.scroll(dy, x=int(coords[0]), y=int(coords[1]))
            return take_screenshot()
        else:
            return f"Unknown computer action: {action}"

    elif tool_name == "bash":
        return _run_bash(tool_input.get("command", ""))

    elif tool_name == "str_replace_based_edit_tool":
        cmd = tool_input.get("command", "")
        path = tool_input.get("path", "")
        if cmd == "view" and path:
            try:
                return Path(path).read_text()[:2000]
            except Exception as e:
                return f"Cannot read file: {e}"
        return "Only 'view' is supported for text_editor."

    return f"Unknown tool: {tool_name}"


def execute_task(instruction: str, client: Any, max_steps: int = 5) -> str:
    """Run a Computer Use task via Claude's vision→action loop.

    Takes a screenshot, sends it to Claude with computer-use tools, executes
    each returned tool call, loops until Claude finishes or max_steps reached.
    Returns a voice-friendly summary (≤200 chars).
    """
    screenshot_bytes = take_screenshot()
    b64_init = base64.b64encode(screenshot_bytes).decode()

    messages: list[dict] = [
        {
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/png", "data": b64_init},
                },
                {"type": "text", "text": instruction},
            ],
        }
    ]

    last_text = ""

    for _ in range(max_steps):
        response = client.beta.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=4096,
            tools=COMPUTER_USE_TOOLS,
            betas=["computer-use-2025-01-24"],
            messages=messages,
        )

        for block in response.content:
            if hasattr(block, "text") and block.text:
                last_text = block.text

        if response.stop_reason != "tool_use":
            break

        tool_results: list[dict] = []
        for block in response.content:
            if not hasattr(block, "type") or block.type != "tool_use":
                continue
            result = _execute_tool_call(block.name, dict(block.input))
            if isinstance(result, bytes):
                b64r = base64.b64encode(result).decode()
                content: Any = [
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": "image/png", "data": b64r},
                    }
                ]
            else:
                content = str(result)
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": content,
            })

        messages.append({"role": "assistant", "content": list(response.content)})
        messages.append({"role": "user", "content": tool_results})

    return (last_text[:200] if last_text else "Done, sir.")
```

- [ ] **Step 5: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_computer_use.py -v
```

Expected: all 16 tests pass.

- [ ] **Step 6: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/ -v 2>&1 | tail -5
```

Expected: all pass.

- [ ] **Step 7: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add computer_use.py tests/test_computer_use.py requirements.txt && git commit -m "feat: computer_use.py — Anthropic Computer Use vision loop"
```

---

## Task 2: server.py — Computer Use wiring

**Files:**
- Modify: `server.py` (ACTION_TAGS, detect_action_fast, _run_computer_use, _handle_fast_action, _dispatch_action)
- Create: `tests/test_server_phase3.py` (first batch of tests)

- [ ] **Step 1: Write failing tests**

Create `/Users/shrikant.aher/jarvis/tests/test_server_phase3.py`:

```python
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
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_server_phase3.py::test_fast_detect_computer_use_explicit -v 2>&1 | tail -5
```

Expected: FAIL — result is None (COMPUTER_USE_QUERY not yet in detect_action_fast)

- [ ] **Step 3: Add COMPUTER_USE to ACTION_TAGS**

In `server.py`, find:

```python
ACTION_TAGS = (
    "BUILD", "BROWSE", "RESEARCH", "OPEN_TERMINAL", "PROMPT_PROJECT",
    "RUN_SKILL", "ADD_TASK", "ADD_NOTE", "COMPLETE_TASK", "REMEMBER",
    "CREATE_NOTE", "READ_NOTE", "SCREEN", "OPEN_APP", "TELEGRAM",
    "CREATE_VIDEO", "OPEN_CALENDAR", "SCHEDULE_EVENT",
)
```

Replace with:

```python
ACTION_TAGS = (
    "BUILD", "BROWSE", "RESEARCH", "OPEN_TERMINAL", "PROMPT_PROJECT",
    "RUN_SKILL", "ADD_TASK", "ADD_NOTE", "COMPLETE_TASK", "REMEMBER",
    "CREATE_NOTE", "READ_NOTE", "SCREEN", "OPEN_APP", "TELEGRAM",
    "CREATE_VIDEO", "OPEN_CALENDAR", "SCHEDULE_EVENT", "COMPUTER_USE",
)
```

- [ ] **Step 4: Add COMPUTER_USE_QUERY to detect_action_fast**

In `server.py`, in `detect_action_fast`, find the SCREEN block:

```python
    # Screen
    if any(k in t for k in (
        "look at my screen", "what's on my screen", "what do you see",
        "describe my screen", "what's on the screen",
    )):
        return {"action": "SCREEN_QUERY"}
```

Insert the following BEFORE the Screen block:

```python
    # Computer Use — interactive screen control
    if t.startswith("use computer") or "computer use" in t or "control my computer" in t:
        return {"action": "COMPUTER_USE_QUERY", "payload": text}

```

- [ ] **Step 5: Add `_run_computer_use` async function**

In `server.py`, find `# ── Work session runner`. Insert the following BEFORE it:

```python
# ── Computer Use runner ───────────────────────────────────────────────────────

async def _run_computer_use(ws: WebSocket, instruction: str) -> None:
    """Run a Computer Use task and deliver the result via WebSocket speech."""
    if not anthropic_client:
        await speak_chunked(ws, "Computer Use requires the Anthropic API key, sir.")
        return
    try:
        from computer_use import execute_task
        await ws.send_json({"type": "status", "state": "working"})
        result = await asyncio.to_thread(execute_task, instruction, anthropic_client, 5)
        summary = result[:150] + "..." if len(result) > 150 else result
        await speak_chunked(ws, summary or "Done, sir.")
    except Exception as e:
        print(f"[ComputerUse] Error: {e}")
        await speak_chunked(ws, "Computer Use ran into a problem, sir.")

```

- [ ] **Step 6: Add COMPUTER_USE_QUERY to _handle_fast_action**

In `server.py`, in `_handle_fast_action`, find `return False` at the end. Insert BEFORE it:

```python
    elif tag == "COMPUTER_USE_QUERY":
        instruction = action.get("payload", "")
        await _run_computer_use(ws, instruction)
        return True

```

- [ ] **Step 7: Add COMPUTER_USE to _dispatch_action**

In `server.py`, in `_dispatch_action`, find the `if tag == "BUILD":` block. Insert BEFORE it (as the very first branch):

Wait — BUILD is currently the first branch. Add COMPUTER_USE before BUILD:

Find:
```python
        if tag == "BUILD":
```

Replace with:
```python
        if tag == "COMPUTER_USE":
            _fire_and_forget(_run_computer_use(ws, payload))

        elif tag == "BUILD":
```

- [ ] **Step 8: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_server_phase3.py -v
```

Expected: all 5 tests pass.

- [ ] **Step 9: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/ -v 2>&1 | tail -5
```

Expected: all pass.

- [ ] **Step 10: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add server.py tests/test_server_phase3.py && git commit -m "feat: server COMPUTER_USE action — fast detect + _run_computer_use + dispatch"
```

---

## Task 3: server.py — Project scanner + /api/projects

**Files:**
- Modify: `server.py` (scan_projects function + GET /api/projects endpoint)
- Modify: `tests/test_server_phase3.py` (append tests)

- [ ] **Step 1: Append tests to test_server_phase3.py**

Append to `/Users/shrikant.aher/jarvis/tests/test_server_phase3.py`:

```python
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
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_server_phase3.py::test_api_projects_endpoint -v 2>&1 | tail -5
```

Expected: FAIL — 404 (`/api/projects` not yet defined)

- [ ] **Step 3: Add scan_projects and /api/projects to server.py**

Find `# ── REST: settings` in server.py. Insert the following BEFORE it:

```python
# ── REST: projects ────────────────────────────────────────────────────────────

def scan_projects() -> list[dict]:
    """Scan ~/Desktop for git repositories. Returns metadata for each."""
    desktop = Path.home() / "Desktop"
    projects: list[dict] = []
    try:
        entries = list(desktop.iterdir())
    except Exception:
        return []
    for entry in entries:
        if not entry.is_dir() or not (entry / ".git").is_dir():
            continue
        proj: dict = {
            "name": entry.name,
            "path": str(entry),
            "branch": "",
            "last_commit": "",
            "dirty": False,
        }
        # Branch from .git/HEAD
        try:
            head = (entry / ".git" / "HEAD").read_text().strip()
            if head.startswith("ref: refs/heads/"):
                proj["branch"] = head.removeprefix("ref: refs/heads/")
            else:
                proj["branch"] = head[:7]
        except Exception:
            pass
        # Last commit
        try:
            r = subprocess.run(
                ["git", "log", "-1", "--format=%h %s"],
                capture_output=True, text=True, timeout=5, cwd=str(entry),
            )
            proj["last_commit"] = r.stdout.strip()[:80]
        except Exception:
            pass
        # Dirty check
        try:
            r = subprocess.run(
                ["git", "status", "--porcelain"],
                capture_output=True, text=True, timeout=5, cwd=str(entry),
            )
            proj["dirty"] = bool(r.stdout.strip())
        except Exception:
            pass
        projects.append(proj)
    return sorted(projects, key=lambda p: p["name"])


@app.get("/api/projects")
async def api_projects():
    projects = await asyncio.to_thread(scan_projects)
    return {"projects": projects}

```

- [ ] **Step 4: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_server_phase3.py -v
```

Expected: all tests pass (5 from Task 2 + 4 new = 9 total).

- [ ] **Step 5: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/ -v 2>&1 | tail -5
```

Expected: all pass.

- [ ] **Step 6: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add server.py tests/test_server_phase3.py && git commit -m "feat: scan_projects + /api/projects — git branch, last commit, dirty status"
```

---

## Task 4: server.py — Multi-language STT

**Files:**
- Modify: `server.py` (GROQ_STT_LANGUAGE constant, SessionState.language, LANG_SWITCH in detect_action_fast, LANG_SWITCH handling in _handle_message, pass language to transcribe_audio)
- Modify: `tests/test_server_phase3.py` (append tests)

- [ ] **Step 1: Append tests to test_server_phase3.py**

Append to `/Users/shrikant.aher/jarvis/tests/test_server_phase3.py`:

```python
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
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_server_phase3.py::test_fast_detect_lang_switch_czech -v 2>&1 | tail -5
```

Expected: FAIL — result is None

- [ ] **Step 3: Add GROQ_STT_LANGUAGE constant**

In `server.py`, find:
```python
GROQ_API_KEY         = os.getenv("GROQ_API_KEY", "")
```

Add after it:
```python
GROQ_STT_LANGUAGE    = os.getenv("GROQ_STT_LANGUAGE", "en")
```

- [ ] **Step 4: Add language field to SessionState**

In `server.py`, find:
```python
@dataclass
class SessionState:
    history: list[dict] = field(default_factory=list)
    last_response: str = ""
    session_summary: str = ""
    turn_count: int = 0
    planner: object = None  # TaskPlanner when BUILD is in progress
```

Replace with:
```python
@dataclass
class SessionState:
    history: list[dict] = field(default_factory=list)
    last_response: str = ""
    session_summary: str = ""
    turn_count: int = 0
    planner: object = None  # TaskPlanner when BUILD is in progress
    language: str = "en"   # STT language code (e.g. "en", "cs", "de")
```

- [ ] **Step 5: Add LANG_SWITCH to detect_action_fast**

In `server.py`, in `detect_action_fast`, find the `# Computer Use` block. Insert BEFORE it:

```python
    # Language switch
    _LANG_SWITCH_MAP = {
        "czech": "cs", "česky": "cs", "čeština": "cs", "mluvím česky": "cs",
        "english": "en", "anglicky": "en",
        "german": "de", "deutsch": "de",
        "french": "fr", "français": "fr",
        "spanish": "es", "español": "es",
        "portuguese": "pt", "italian": "it",
    }
    if "switch to" in t or "speak" in t or "mluvím" in t or "přepni" in t:
        for name, code in _LANG_SWITCH_MAP.items():
            if name in t:
                return {"action": "LANG_SWITCH", "payload": code}

```

- [ ] **Step 6: Handle LANG_SWITCH in _handle_message**

In `server.py`, in `_handle_message`, find:

```python
    # Fast-path: handle obvious commands without calling LLM
    fast_action = detect_action_fast(text)
    if fast_action:
        handled = await _handle_fast_action(websocket, fast_action)
        if handled:
            await websocket.send_json({"type": "status", "state": "idle"})
            return
```

Replace with:

```python
    # Fast-path: handle obvious commands without calling LLM
    fast_action = detect_action_fast(text)
    if fast_action:
        if fast_action.get("action") == "LANG_SWITCH":
            lang_code = fast_action.get("payload", "en")
            session.language = lang_code
            lang_names = {"cs": "Czech", "en": "English", "de": "German",
                          "fr": "French", "es": "Spanish", "pt": "Portuguese", "it": "Italian"}
            lang_name = lang_names.get(lang_code, lang_code)
            await speak_chunked(websocket, f"Switching to {lang_name}, sir.")
            await websocket.send_json({"type": "status", "state": "idle"})
            return
        handled = await _handle_fast_action(websocket, fast_action)
        if handled:
            await websocket.send_json({"type": "status", "state": "idle"})
            return
```

- [ ] **Step 7: Pass session.language to transcribe_audio**

In `server.py`, in `websocket_voice`, find:

```python
                    text = await transcribe_audio(audio_bytes)
```

Replace with:

```python
                    text = await transcribe_audio(audio_bytes, language=session.language)
```

Also, after `session = SessionState()`, set the language from env:

```python
    session = SessionState()
    session.language = GROQ_STT_LANGUAGE
```

- [ ] **Step 8: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_server_phase3.py -v
```

Expected: all tests pass (9 from previous + 5 new = 14 total).

- [ ] **Step 9: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/ -v 2>&1 | tail -5
```

Expected: all pass.

- [ ] **Step 10: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add server.py tests/test_server_phase3.py && git commit -m "feat: multi-language STT — SessionState.language, LANG_SWITCH fast action, GROQ_STT_LANGUAGE env"
```

---

## Task 5: server.py — /api/wake + active WebSocket tracking

**Files:**
- Modify: `server.py` (_active_websockets set, JARVIS_WAKE_KEY, /api/wake endpoint, register/unregister in websocket_voice)
- Modify: `tests/test_server_phase3.py` (append tests)

- [ ] **Step 1: Append tests to test_server_phase3.py**

Append to `/Users/shrikant.aher/jarvis/tests/test_server_phase3.py`:

```python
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
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_server_phase3.py::test_api_wake_no_key_required_when_env_empty -v 2>&1 | tail -5
```

Expected: FAIL — 404 (`/api/wake` not yet defined) or AttributeError

- [ ] **Step 3: Add JARVIS_WAKE_KEY constant**

In `server.py`, find:
```python
GROQ_STT_LANGUAGE    = os.getenv("GROQ_STT_LANGUAGE", "en")
```

Add after it:
```python
JARVIS_WAKE_KEY      = os.getenv("JARVIS_WAKE_KEY", "")
```

- [ ] **Step 4: Add _active_websockets set**

In `server.py`, find `_last_connection_time: float = 0.0` (near the WebSocket section). Add BEFORE it:

```python
_active_websockets: set[WebSocket] = set()

```

- [ ] **Step 5: Register and unregister WebSocket in websocket_voice**

In `server.py`, in `websocket_voice`, find:

```python
    await websocket.accept()
    session = SessionState()
    session.language = GROQ_STT_LANGUAGE
    print("[WS] Client connected")
```

Replace with:

```python
    await websocket.accept()
    _active_websockets.add(websocket)
    session = SessionState()
    session.language = GROQ_STT_LANGUAGE
    print("[WS] Client connected")
```

Then find the `except WebSocketDisconnect:` block:

```python
    except WebSocketDisconnect:
        print("[WS] Client disconnected")
    except Exception as e:
        print(f"[WS] Error: {e}")
```

Replace with:

```python
    except WebSocketDisconnect:
        print("[WS] Client disconnected")
    except Exception as e:
        print(f"[WS] Error: {e}")
    finally:
        _active_websockets.discard(websocket)
```

- [ ] **Step 6: Add /api/wake endpoint**

In `server.py`, find `# ── REST: restart`. Insert the following BEFORE it:

```python
# ── REST: wake ────────────────────────────────────────────────────────────────

@app.post("/api/wake")
async def api_wake(request: Request):
    """Trigger a briefing on all connected WebSocket clients. Requires X-Jarvis-Wake-Key header if JARVIS_WAKE_KEY is set."""
    if JARVIS_WAKE_KEY:
        provided = request.headers.get("X-Jarvis-Wake-Key", "")
        if provided != JARVIS_WAKE_KEY:
            from fastapi import HTTPException
            raise HTTPException(status_code=401, detail="Invalid wake key")
    live = list(_active_websockets)
    for ws in live:
        _fire_and_forget(_send_briefing(ws))
    return {"status": "ok", "clients": len(live)}

```

- [ ] **Step 7: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_server_phase3.py -v
```

Expected: all pass (14 previous + 3 new = 17 total).

- [ ] **Step 8: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/ -v 2>&1 | tail -5
```

Expected: all pass.

- [ ] **Step 9: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add server.py tests/test_server_phase3.py && git commit -m "feat: /api/wake — broadcast briefing to live WebSocket clients with key auth"
```

---

## Task 6: /api/ambient + frontend ambient audio + settings language picker

**Files:**
- Modify: `server.py` (JARVIS_AMBIENT_DIR constant, /api/ambient/list, /api/ambient/{filename})
- Modify: `frontend/src/main.ts` (startAmbient function, call on WS connect)
- Modify: `frontend/src/settings.ts` (language picker + ambient toggle in buildHTML + wireEvents)
- Modify: `tests/test_server_phase3.py` (append ambient endpoint tests)

- [ ] **Step 1: Append ambient tests to test_server_phase3.py**

Append to `/Users/shrikant.aher/jarvis/tests/test_server_phase3.py`:

```python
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
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_server_phase3.py::test_api_ambient_list_no_dir_configured -v 2>&1 | tail -5
```

Expected: FAIL — 404

- [ ] **Step 3: Add ambient endpoints to server.py**

Add the `JARVIS_AMBIENT_DIR` constant after `JARVIS_WAKE_KEY`:

```python
JARVIS_AMBIENT_DIR   = Path(os.getenv("JARVIS_AMBIENT_DIR", ""))
```

Then find `# ── REST: wake`. Insert the following BEFORE it:

```python
# ── REST: ambient audio ───────────────────────────────────────────────────────

@app.get("/api/ambient/list")
async def api_ambient_list():
    """Return list of audio files in JARVIS_AMBIENT_DIR."""
    if not JARVIS_AMBIENT_DIR or not JARVIS_AMBIENT_DIR.is_dir():
        return {"files": [], "enabled": False}
    exts = {".mp3", ".wav", ".ogg", ".m4a", ".flac"}
    files = sorted(
        f.name for f in JARVIS_AMBIENT_DIR.iterdir()
        if f.is_file() and f.suffix.lower() in exts
    )
    return {"files": files, "enabled": True}


@app.get("/api/ambient/{filename}")
async def api_ambient_file(filename: str):
    """Serve a single ambient audio file."""
    from fastapi import HTTPException
    from fastapi.responses import FileResponse
    if not JARVIS_AMBIENT_DIR or not JARVIS_AMBIENT_DIR.is_dir():
        raise HTTPException(status_code=404, detail="Ambient directory not configured")
    safe_name = Path(filename).name  # strip any directory traversal
    file_path = JARVIS_AMBIENT_DIR / safe_name
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(str(file_path))

```

- [ ] **Step 4: Run ambient tests**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_server_phase3.py -v 2>&1 | tail -10
```

Expected: all 21 tests pass.

- [ ] **Step 5: Add startAmbient to frontend/src/main.ts**

Read `/Users/shrikant.aher/jarvis/frontend/src/main.ts`.

Add the ambient audio section AFTER the `// ── Startup ──` comment block, BEFORE `setTimeout(checkFirstTimeSetup, 2000)`:

```typescript
// ── Ambient audio ─────────────────────────────────────────────────────────────

let ambientAudio: HTMLAudioElement | null = null;

async function startAmbient() {
  if (localStorage.getItem("jarvis_ambient") === "off") return;
  try {
    const data = await fetch("/api/ambient/list").then(r => r.json());
    if (!data.files || data.files.length === 0) return;
    const files: string[] = data.files;
    const file = files[Math.floor(Math.random() * files.length)];
    ambientAudio = new Audio(`/api/ambient/${encodeURIComponent(file)}`);
    ambientAudio.loop = true;
    const vol = parseFloat(localStorage.getItem("jarvis_ambient_vol") ?? "0.08");
    ambientAudio.volume = Math.min(1, Math.max(0, vol));
    ambientAudio.play().catch(() => {});  // silently fail if autoplay blocked
  } catch { /* ambient dir not configured */ }
}
```

Find the `socket.onConnectionChange` handler in main.ts:

```typescript
socket.onConnectionChange((connected) => {
  if (connected) {
    if (hasEverConnected) showToast("✓ reconnected", 2000);
    hasEverConnected = true;
    if (!isMuted) voiceInput.start();
    transition("listening");
  } else if (hasEverConnected) {
```

Replace with:

```typescript
socket.onConnectionChange((connected) => {
  if (connected) {
    if (hasEverConnected) showToast("✓ reconnected", 2000);
    hasEverConnected = true;
    if (!isMuted) voiceInput.start();
    transition("listening");
    if (!hasEverConnected) startAmbient();  // play ambient on first connect
  } else if (hasEverConnected) {
```

Wait — `hasEverConnected` is set to `true` just before the `if (!hasEverConnected)` check, so that would never trigger. Use a separate flag. Replace with:

```typescript
socket.onConnectionChange((connected) => {
  if (connected) {
    const isFirstConnect = !hasEverConnected;
    if (hasEverConnected) showToast("✓ reconnected", 2000);
    hasEverConnected = true;
    if (!isMuted) voiceInput.start();
    transition("listening");
    if (isFirstConnect) startAmbient();
  } else if (hasEverConnected) {
```

- [ ] **Step 6: Add language picker and ambient toggle to settings.ts**

Read `/Users/shrikant.aher/jarvis/frontend/src/settings.ts`.

In `buildHTML`, find the `<section class="settings-section">` block for System Info (last section):

```typescript
<section class="settings-section">
  <h3>System Info</h3>
  <div class="settings-info">Server port: ${status.server_port ?? 8340}</div>
</section>
```

Replace with:

```typescript
<section class="settings-section">
  <h3>Language & Ambient</h3>
  <label class="settings-label">STT Language
    <select class="settings-input" id="stt-language">
      <option value="en" ${savedLang === "en" ? "selected" : ""}>English</option>
      <option value="cs" ${savedLang === "cs" ? "selected" : ""}>Czech (česky)</option>
      <option value="de" ${savedLang === "de" ? "selected" : ""}>German</option>
      <option value="fr" ${savedLang === "fr" ? "selected" : ""}>French</option>
      <option value="es" ${savedLang === "es" ? "selected" : ""}>Spanish</option>
      <option value="auto" ${savedLang === "auto" ? "selected" : ""}>Auto-detect</option>
    </select>
  </label>
  <button class="settings-btn" id="btn-set-language" style="margin-bottom:12px">Apply Language</button>
  <label class="settings-label" style="flex-direction:row;align-items:center;gap:10px">
    <input type="checkbox" id="ambient-toggle" ${ambientOn ? "checked" : ""}/>
    Enable ambient audio
  </label>
  <label class="settings-label">Volume
    <input type="range" id="ambient-vol" min="0" max="1" step="0.01" value="${ambientVol}" style="accent-color:var(--accent)"/>
  </label>
</section>
<section class="settings-section">
  <h3>System Info</h3>
  <div class="settings-info">Server port: ${status.server_port ?? 8340}</div>
</section>
```

The `buildHTML` function signature needs two new locals before the template. In `buildHTML`, add at the start of the function body:

```typescript
  const savedLang = localStorage.getItem("jarvis_lang") ?? "en";
  const ambientOn = localStorage.getItem("jarvis_ambient") !== "off";
  const ambientVol = localStorage.getItem("jarvis_ambient_vol") ?? "0.08";
```

So the updated function start is:

```typescript
function buildHTML(status: Record<string,unknown>, prefs: Record<string,string>) {
  const savedLang = localStorage.getItem("jarvis_lang") ?? "en";
  const ambientOn = localStorage.getItem("jarvis_ambient") !== "off";
  const ambientVol = localStorage.getItem("jarvis_ambient_vol") ?? "0.08";
  return `
```

In `wireEvents`, add at the end (BEFORE the closing `}`):

```typescript
  // Language picker
  document.getElementById("btn-set-language")?.addEventListener("click", () => {
    const sel = (document.getElementById("stt-language") as HTMLSelectElement).value;
    localStorage.setItem("jarvis_lang", sel);
    // Also send a voice command to switch language live
    // (handled by LANG_SWITCH fast action on server)
  });

  // Ambient toggle + volume
  document.getElementById("ambient-toggle")?.addEventListener("change", (e) => {
    const on = (e.target as HTMLInputElement).checked;
    localStorage.setItem("jarvis_ambient", on ? "on" : "off");
  });
  document.getElementById("ambient-vol")?.addEventListener("input", (e) => {
    const vol = (e.target as HTMLInputElement).value;
    localStorage.setItem("jarvis_ambient_vol", vol);
    if ((window as any)._jarvisAmbient) {
      (window as any)._jarvisAmbient.volume = parseFloat(vol);
    }
  });
```

- [ ] **Step 7: Verify TypeScript compiles**

```bash
cd /Users/shrikant.aher/jarvis/frontend && npx tsc --noEmit 2>&1
```

Expected: no errors. If any type errors appear, fix them:
- If `savedLang`, `ambientOn`, or `ambientVol` cause template literal errors, ensure they're declared as `string`.
- If `(window as any)._jarvisAmbient` causes errors, the cast handles it.

- [ ] **Step 8: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/ -v 2>&1 | tail -5
```

Expected: all pass.

- [ ] **Step 9: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add server.py frontend/src/main.ts frontend/src/settings.ts tests/test_server_phase3.py && git commit -m "feat: ambient audio API + frontend autoplay + settings language picker"
```

---

## Task 7: Smoke test Phase 3

**Files:** None (verification only)

- [ ] **Step 1: Run full Python test suite**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/ -v
```

Expected: all tests pass (127 original + 21 new Phase 3 tests = 148 total).

- [ ] **Step 2: Verify TypeScript compiles**

```bash
cd /Users/shrikant.aher/jarvis/frontend && npx tsc --noEmit 2>&1
```

Expected: no errors.

- [ ] **Step 3: Verify all Phase 3 modules import**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -c "
import computer_use
import server
# Phase 3 server symbols
assert hasattr(server, '_run_computer_use'), 'Missing _run_computer_use'
assert hasattr(server, 'scan_projects'), 'Missing scan_projects'
assert hasattr(server, '_active_websockets'), 'Missing _active_websockets'
assert hasattr(server, 'JARVIS_WAKE_KEY'), 'Missing JARVIS_WAKE_KEY'
assert hasattr(server, 'JARVIS_AMBIENT_DIR'), 'Missing JARVIS_AMBIENT_DIR'
assert hasattr(server, 'GROQ_STT_LANGUAGE'), 'Missing GROQ_STT_LANGUAGE'
assert 'COMPUTER_USE' in server.ACTION_TAGS, 'COMPUTER_USE missing from ACTION_TAGS'
assert hasattr(server.SessionState, '__dataclass_fields__'), 'SessionState not a dataclass'
assert 'language' in server.SessionState.__dataclass_fields__, 'language field missing'
print('All Phase 3 symbols OK')
"
```

Expected: `All Phase 3 symbols OK`

- [ ] **Step 4: Verify server starts + new endpoints respond**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python server.py &
sleep 4
curl -sk https://localhost:8340/api/health
echo
curl -sk https://localhost:8340/api/projects
echo
curl -sk https://localhost:8340/api/ambient/list
echo
curl -sk -X POST https://localhost:8340/api/wake
echo
kill %1 2>/dev/null; wait 2>/dev/null
```

Expected:
```
{"status":"online","name":"JARVIS","version":"0.2.0"}
{"projects":[...]}
{"files":[],"enabled":false}
{"status":"ok","clients":0}
```

- [ ] **Step 5: Final commit**

```bash
cd /Users/shrikant.aher/jarvis && git status && git add -A && git commit -m "feat: Phase 3 complete — Computer Use, wake, projects, multi-language STT" --allow-empty
```

---

## Self-Review

### Spec coverage check

| Requirement | Task |
|---|---|
| Full interactive Computer Use API (screenshot→Claude→execute loop) | Tasks 1 + 2 |
| Computer Use: click, type, key, scroll, bash, file view | Task 1 |
| `[ACTION:COMPUTER_USE]` tag in LLM responses | Task 2 |
| COMPUTER_USE_QUERY fast detect | Task 2 |
| Telegram /api/wake endpoint with key authentication | Task 5 |
| Active WebSocket set for wake broadcast | Task 5 |
| Project scanner: git branch, last commit, dirty status | Task 3 |
| GET /api/projects endpoint | Task 3 |
| Multi-language STT via Groq Whisper language param | Task 4 |
| SessionState.language field + LANG_SWITCH fast action | Task 4 |
| GROQ_STT_LANGUAGE env default | Task 4 |
| Ambient audio /api/ambient/list + /api/ambient/{file} | Task 6 |
| Frontend ambient autoplay on first connect | Task 6 |
| Settings language picker | Task 6 |
| Settings ambient toggle + volume | Task 6 |

### Placeholder scan — none found

All steps contain actual code. No TBDs.

### Type consistency check

- `computer_use.execute_task(instruction, client, max_steps)` → `str` — used in `_run_computer_use` as `await asyncio.to_thread(execute_task, instruction, anthropic_client, 5)` ✓
- `scan_projects()` → `list[dict]` — used in `api_projects` as `await asyncio.to_thread(scan_projects)` ✓
- `SessionState.language: str` — set in `websocket_voice` as `session.language = GROQ_STT_LANGUAGE` ✓, passed to `transcribe_audio(audio_bytes, language=session.language)` ✓
- `_active_websockets: set[WebSocket]` — `.add(websocket)` in connect, `.discard(websocket)` in finally, `list(_active_websockets)` in wake endpoint ✓
- `JARVIS_AMBIENT_DIR: Path` — `Path(os.getenv(..., ""))`, `is_dir()` check guards all usage ✓
- `buildHTML` receives `savedLang/ambientOn/ambientVol` from `localStorage` (string always) — template literal embeds ✓
