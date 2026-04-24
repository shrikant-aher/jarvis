"""work_mode.py — Persistent Claude Code session management for JARVIS."""

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Optional

SESSION_PATH = Path("data/active_session.json")

CASUAL_PATTERNS = (
    r"^(hi|hello|hey)\b",
    r"^good (morning|afternoon|evening|night)\b",
    r"^(what time|what'?s the time|what'?s the date)\b",
    r"^(how are you|you okay|you good)\b",
    r"^(thanks|thank you|cheers|appreciate)\b",
    r"^(ok|okay|cool|got it|understood|sounds good|perfect|great)\b",
    r"^(yes|no|yep|nope|sure|right|correct|exactly|definitely)\b",
    r"^(bye|goodbye|see you|later|cya)\b",
)


def is_casual_question(text: str) -> bool:
    """Return True for greetings, acknowledgments, and short casual messages."""
    t = text.strip().lower()
    if len(t.split()) > 10:
        return False
    return any(re.search(p, t) for p in CASUAL_PATTERNS)


class WorkSession:
    """Manages a persistent Claude Code (-p) session across multiple messages."""

    def __init__(self) -> None:
        self.working_dir: str = ""
        self.project_name: str = ""
        self.message_count: int = 0

    def _find_claude(self) -> str:
        """Locate the claude CLI executable."""
        found = shutil.which("claude")
        if found:
            return found
        for candidate in (
            Path.home() / ".local/bin/claude",
            Path("/opt/homebrew/bin/claude"),
            Path("/usr/local/bin/claude"),
        ):
            if candidate.exists():
                return str(candidate)
        return "claude"

    def _save(self) -> None:
        SESSION_PATH.parent.mkdir(parents=True, exist_ok=True)
        SESSION_PATH.write_text(json.dumps({
            "working_dir": self.working_dir,
            "project_name": self.project_name,
            "message_count": self.message_count,
        }))

    def restore(self) -> bool:
        """Load last session from disk. Returns True if a valid session was found."""
        if not SESSION_PATH.exists():
            return False
        try:
            data = json.loads(SESSION_PATH.read_text())
            self.working_dir = data.get("working_dir", "")
            self.project_name = data.get("project_name", "")
            self.message_count = data.get("message_count", 0)
            return bool(self.working_dir)
        except Exception:
            return False

    def start(self, working_dir: str, project_name: str) -> bool:
        """Initialise a new work session for the given directory."""
        self.working_dir = working_dir
        self.project_name = project_name
        self.message_count = 0
        self._save()
        return True

    def send(self, user_text: str) -> str:
        """Send a prompt to Claude Code. Returns the response text."""
        claude_path = self._find_claude()
        cmd = [
            claude_path, "-p", user_text,
            "--output-format", "text",
            "--dangerously-skip-permissions",
        ]
        if self.message_count > 0:
            cmd.append("--continue")
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300,
                cwd=self.working_dir or None,
            )
            self.message_count += 1
            self._save()
            return result.stdout.strip() or result.stderr.strip() or "Done, sir."
        except subprocess.TimeoutExpired:
            return "Timed out after 5 minutes, sir."
        except FileNotFoundError:
            return "Claude CLI not found. Install with: npm install -g @anthropic-ai/claude-code"
        except Exception as e:
            return f"Error: {e}"

    def stop(self) -> None:
        """Clear session state and remove the saved session file."""
        self.working_dir = ""
        self.project_name = ""
        self.message_count = 0
        if SESSION_PATH.exists():
            SESSION_PATH.unlink()
