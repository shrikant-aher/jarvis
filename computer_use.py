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
