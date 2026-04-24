# JARVIS Phase 2b — Browser, Work Mode, Planner, Settings

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give JARVIS the ability to browse the web for research, launch persistent Claude Code work sessions, interactively plan tasks before acting, describe the screen via Claude vision, and let the user manage all API keys through a polished frontend settings panel.

**Architecture:** Five new modules (browser.py, work_mode.py, planner.py) are synchronous Python called via `asyncio.to_thread` from server.py. Server.py gains a SCREEN fast-path (screenshot → Claude vision), a RESEARCH action handler (browser.py search+visit), a multi-turn BUILD action that stores a `TaskPlanner` in `SessionState`, and six `/api/settings/*` REST endpoints. The frontend gains a lazily-loaded `settings.ts` slide-in panel with API key management, status dots, and a first-time wizard. The `_dispatch_action` signature gains a `session` parameter to support BUILD's multi-turn planner.

**Tech Stack:** Playwright sync API (Chromium), subprocess (claude -p), Anthropic vision API, FastAPI REST, TypeScript + fetch

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `browser.py` | Create | Playwright web search, visit, research, screenshot |
| `work_mode.py` | Create | `WorkSession` class wrapping `claude -p` subprocess, `is_casual_question()` |
| `planner.py` | Create | `TaskPlanner` dataclass: multi-turn Q&A → structured build prompt |
| `server.py` | Modify | SCREEN fast action, RESEARCH + BUILD dispatch, planner in SessionState, `_dispatch_action(session)`, `_run_work_session`, settings REST endpoints |
| `frontend/index.html` | Modify | Add Settings button to menu dropdown |
| `frontend/src/settings.ts` | Create | Slide-in settings panel: API keys, status dots, preferences, first-time wizard |
| `frontend/src/main.ts` | Modify | Import and wire settings panel, btn-settings click handler, first-time check |
| `frontend/src/style.css` | Modify | Settings panel styles: slide-in, status dots, wizard |
| `tests/test_browser.py` | Create | Unit tests for pure functions + mocked playwright calls |
| `tests/test_work_mode.py` | Create | Unit tests for is_casual_question, WorkSession save/restore/send |
| `tests/test_planner.py` | Create | Unit tests for TaskPlanner state machine |
| `tests/test_server_phase2b.py` | Create | Unit tests for detect_action_fast SCREEN, settings endpoints |

---

## Task 1: browser.py — Playwright web browsing

**Files:**
- Create: `browser.py`
- Create: `tests/test_browser.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_browser.py`:

```python
import pytest
from unittest.mock import MagicMock, patch


# ── Pure utility ──────────────────────────────────────────────────────────────

def test_clean_text_collapses_newlines():
    from browser import _clean_text
    raw = "line one\n\n\n\nline two\n\n\nline three"
    result = _clean_text(raw)
    assert "line one" in result
    assert "line two" in result
    assert "\n\n\n" not in result


def test_clean_text_truncates_at_5000():
    from browser import _clean_text
    long = "x" * 6000
    assert len(_clean_text(long)) == 5000


def test_clean_text_empty():
    from browser import _clean_text
    assert _clean_text("") == ""


def test_search_result_dataclass():
    from browser import SearchResult
    r = SearchResult(title="Test", url="https://example.com", snippet="A snippet")
    assert r.title == "Test"
    assert r.url == "https://example.com"
    assert r.snippet == "A snippet"


def test_page_content_dataclass():
    from browser import PageContent
    p = PageContent(url="https://example.com", title="Example", text="Hello world")
    assert p.text == "Hello world"


def test_research_result_dataclass():
    from browser import ResearchResult, PageContent
    src = PageContent(url="https://example.com", title="Ex", text="content")
    r = ResearchResult(topic="AI trends", sources=[src], summary="Summary text")
    assert r.topic == "AI trends"
    assert len(r.sources) == 1


def test_close_with_no_browser_started():
    """close() with nothing started must not raise."""
    import browser
    browser._pw = None
    browser._browser = None
    browser._page = None
    browser.close()  # must not raise


def test_search_calls_page_goto(monkeypatch):
    from browser import SearchResult
    mock_page = MagicMock()
    mock_el = MagicMock()
    mock_title = MagicMock()
    mock_title.inner_text.return_value = "Test Result"
    mock_url_el = MagicMock()
    mock_url_el.inner_text.return_value = "example.com"
    mock_snippet = MagicMock()
    mock_snippet.inner_text.return_value = "A snippet about something"
    mock_el.query_selector.side_effect = lambda sel: {
        ".result__a": mock_title,
        ".result__url": mock_url_el,
        ".result__snippet": mock_snippet,
    }.get(sel)
    mock_page.query_selector_all.return_value = [mock_el]

    import browser
    monkeypatch.setattr(browser, "_get_page", lambda: mock_page)

    results = browser.search("test query")
    mock_page.goto.assert_called_once()
    assert len(results) == 1
    assert results[0].title == "Test Result"


def test_visit_returns_page_content(monkeypatch):
    mock_page = MagicMock()
    mock_page.title.return_value = "Example Page"
    mock_page.url = "https://example.com"
    mock_el = MagicMock()
    mock_el.inner_text.return_value = "This is the main content of the page."
    mock_page.query_selector.side_effect = lambda sel: mock_el if sel == "main" else None

    import browser
    monkeypatch.setattr(browser, "_get_page", lambda: mock_page)

    result = browser.visit("https://example.com")
    assert result.title == "Example Page"
    assert "main content" in result.text


def test_research_combines_sources(monkeypatch):
    import browser
    from browser import SearchResult, PageContent

    monkeypatch.setattr(browser, "search", lambda q: [
        SearchResult(title="Article 1", url="https://a.com", snippet=""),
        SearchResult(title="Article 2", url="https://b.com", snippet=""),
    ])
    monkeypatch.setattr(browser, "visit", lambda url: PageContent(
        url=url, title=f"Title for {url}", text=f"Content from {url}"
    ))

    result = browser.research("machine learning")
    assert result.topic == "machine learning"
    assert len(result.sources) == 2
    assert "https://a.com" in result.summary or "Content from" in result.summary
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_browser.py -v 2>&1 | head -15
```

Expected: `ModuleNotFoundError: No module named 'browser'`

- [ ] **Step 3: Create `browser.py`**

```python
"""browser.py — Playwright web browsing for JARVIS research actions."""

import re
from dataclasses import dataclass
from typing import Optional
import urllib.parse

# Module-level persistent Playwright state
_pw = None
_browser = None
_page = None

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str


@dataclass
class PageContent:
    url: str
    title: str
    text: str


@dataclass
class ResearchResult:
    topic: str
    sources: list[PageContent]
    summary: str


def _clean_text(raw: str) -> str:
    """Collapse excessive newlines and truncate to 5000 chars."""
    cleaned = re.sub(r"\n{3,}", "\n\n", raw).strip()
    return cleaned[:5000]


def _get_page():
    """Return the singleton Playwright page, launching browser if needed."""
    global _pw, _browser, _page
    if _pw is None:
        from playwright.sync_api import sync_playwright
        _pw = sync_playwright().start()
        _browser = _pw.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )
    if _page is None or _page.is_closed():
        ctx = _browser.new_context(
            user_agent=_USER_AGENT,
            viewport={"width": 1280, "height": 800},
        )
        _page = ctx.new_page()
    return _page


def search(query: str) -> list[SearchResult]:
    """Search DuckDuckGo HTML endpoint. Returns top 5 results."""
    page = _get_page()
    encoded = urllib.parse.quote_plus(query)
    page.goto(f"https://html.duckduckgo.com/html/?q={encoded}", timeout=15000)
    results = []
    for el in page.query_selector_all(".result")[:5]:
        title_el = el.query_selector(".result__a")
        url_el = el.query_selector(".result__url")
        snippet_el = el.query_selector(".result__snippet")
        if not title_el:
            continue
        results.append(SearchResult(
            title=(title_el.inner_text() or "").strip(),
            url=(url_el.inner_text() if url_el else "").strip(),
            snippet=(snippet_el.inner_text() if snippet_el else "").strip(),
        ))
    return results


def visit(url: str) -> PageContent:
    """Navigate to URL and extract main text content."""
    page = _get_page()
    page.goto(url, timeout=30000, wait_until="domcontentloaded")
    title = page.title() or url
    text = ""
    for selector in ("main", "article", "[role='main']", "#content", "body"):
        el = page.query_selector(selector)
        if el:
            raw = el.inner_text() or ""
            text = _clean_text(raw)
            if len(text) > 200:
                break
    return PageContent(url=url, title=title, text=text)


def navigate(url: str) -> dict:
    """Navigate to URL, return {title, url}."""
    page = _get_page()
    page.goto(url, timeout=30000, wait_until="domcontentloaded")
    return {"title": page.title(), "url": page.url}


def click_element(selector: str) -> dict:
    """Click an element on the current page."""
    page = _get_page()
    try:
        page.click(selector, timeout=5000)
        return {"success": True, "selector": selector}
    except Exception as e:
        return {"success": False, "error": str(e)}


def type_text(text: str) -> dict:
    """Type text on the current page."""
    page = _get_page()
    try:
        page.keyboard.type(text)
        return {"success": True}
    except Exception as e:
        return {"success": False, "error": str(e)}


def take_screenshot() -> bytes:
    """Capture current page as PNG bytes."""
    page = _get_page()
    return page.screenshot(full_page=False)


def screenshot(url: str, path: Optional[str] = None) -> str:
    """Navigate to URL, take full-page screenshot, return path."""
    page = _get_page()
    page.goto(url, timeout=30000)
    out_path = path or "/tmp/jarvis_screenshot.png"
    page.screenshot(path=out_path, full_page=True)
    return out_path


def research(topic: str) -> ResearchResult:
    """Search for topic, visit top 3 results, compile summary."""
    results = search(topic)
    sources: list[PageContent] = []
    for r in results[:3]:
        try:
            content = visit(r.url)
            sources.append(content)
        except Exception:
            continue
    parts = [f"From {s.title}:\n{s.text[:1500]}" for s in sources]
    summary = "\n\n---\n\n".join(parts) if parts else f"No content found for: {topic}"
    return ResearchResult(topic=topic, sources=sources, summary=_clean_text(summary))


def close() -> None:
    """Shut down Playwright browser and clean up."""
    global _pw, _browser, _page
    try:
        if _browser:
            _browser.close()
        if _pw:
            _pw.stop()
    except Exception:
        pass
    _pw = None
    _browser = None
    _page = None
```

- [ ] **Step 4: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_browser.py -v
```

Expected: all pass. (Playwright itself is not launched — `_get_page` is monkeypatched in tests that need it.)

- [ ] **Step 5: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/ -v 2>&1 | tail -5
```

Expected: all pass.

- [ ] **Step 6: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add browser.py tests/test_browser.py && git commit -m "feat: browser.py — Playwright web search, visit, research"
```

---

## Task 2: work_mode.py — Claude Code session management

**Files:**
- Create: `work_mode.py`
- Create: `tests/test_work_mode.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_work_mode.py`:

```python
import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch


# ── is_casual_question ────────────────────────────────────────────────────────

def test_casual_greeting():
    from work_mode import is_casual_question
    assert is_casual_question("hi") is True
    assert is_casual_question("Hello there") is True
    assert is_casual_question("hey") is True


def test_casual_acknowledgment():
    from work_mode import is_casual_question
    assert is_casual_question("thanks") is True
    assert is_casual_question("ok cool") is True
    assert is_casual_question("got it") is True


def test_casual_short_yes_no():
    from work_mode import is_casual_question
    assert is_casual_question("yes") is True
    assert is_casual_question("no") is True
    assert is_casual_question("sure") is True


def test_not_casual_build_request():
    from work_mode import is_casual_question
    assert is_casual_question("build me a React todo app with authentication") is False


def test_not_casual_technical():
    from work_mode import is_casual_question
    assert is_casual_question("fix the login bug in the auth service") is False


def test_not_casual_long_message():
    from work_mode import is_casual_question
    assert is_casual_question("hi there how are you doing today I hope things are well") is False


# ── WorkSession save/restore ──────────────────────────────────────────────────

def test_work_session_start_saves(tmp_path, monkeypatch):
    from work_mode import WorkSession, SESSION_PATH
    monkeypatch.setattr("work_mode.SESSION_PATH", tmp_path / "session.json")
    s = WorkSession()
    result = s.start("/tmp/myproject", "myproject")
    assert result is True
    assert s.working_dir == "/tmp/myproject"
    assert s.project_name == "myproject"
    assert s.message_count == 0
    assert (tmp_path / "session.json").exists()


def test_work_session_restore(tmp_path, monkeypatch):
    from work_mode import WorkSession
    session_path = tmp_path / "session.json"
    monkeypatch.setattr("work_mode.SESSION_PATH", session_path)
    session_path.write_text(json.dumps({
        "working_dir": "/tmp/proj",
        "project_name": "proj",
        "message_count": 3,
    }))
    s = WorkSession()
    result = s.restore()
    assert result is True
    assert s.working_dir == "/tmp/proj"
    assert s.message_count == 3


def test_work_session_restore_missing(tmp_path, monkeypatch):
    from work_mode import WorkSession
    monkeypatch.setattr("work_mode.SESSION_PATH", tmp_path / "nonexistent.json")
    s = WorkSession()
    assert s.restore() is False


def test_work_session_stop_clears(tmp_path, monkeypatch):
    from work_mode import WorkSession
    session_path = tmp_path / "session.json"
    monkeypatch.setattr("work_mode.SESSION_PATH", session_path)
    s = WorkSession()
    s.start("/tmp/p", "p")
    s.stop()
    assert s.working_dir == ""
    assert s.message_count == 0
    assert not session_path.exists()


def test_work_session_send_first_message(tmp_path, monkeypatch):
    from work_mode import WorkSession
    monkeypatch.setattr("work_mode.SESSION_PATH", tmp_path / "session.json")
    s = WorkSession()
    s.start("/tmp/proj", "proj")

    mock_result = MagicMock()
    mock_result.stdout = "Task completed successfully."
    mock_result.stderr = ""

    with patch("subprocess.run", return_value=mock_result) as mock_run:
        response = s.send("build a todo app")

    assert response == "Task completed successfully."
    assert s.message_count == 1
    # First message: no --continue flag
    cmd = mock_run.call_args[0][0]
    assert "--continue" not in cmd


def test_work_session_send_second_message_uses_continue(tmp_path, monkeypatch):
    from work_mode import WorkSession
    monkeypatch.setattr("work_mode.SESSION_PATH", tmp_path / "session.json")
    s = WorkSession()
    s.start("/tmp/proj", "proj")
    s.message_count = 1  # simulate already sent one

    mock_result = MagicMock()
    mock_result.stdout = "Continued."
    mock_result.stderr = ""

    with patch("subprocess.run", return_value=mock_result) as mock_run:
        s.send("add tests")

    cmd = mock_run.call_args[0][0]
    assert "--continue" in cmd
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_work_mode.py -v 2>&1 | head -15
```

Expected: `ModuleNotFoundError: No module named 'work_mode'`

- [ ] **Step 3: Create `work_mode.py`**

```python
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
```

- [ ] **Step 4: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_work_mode.py -v
```

Expected: all pass.

- [ ] **Step 5: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/ -v 2>&1 | tail -5
```

Expected: all pass.

- [ ] **Step 6: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add work_mode.py tests/test_work_mode.py && git commit -m "feat: work_mode.py — WorkSession for persistent claude -p sessions"
```

---

## Task 3: planner.py — Interactive task planning

**Files:**
- Create: `planner.py`
- Create: `tests/test_planner.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_planner.py`:

```python
import pytest


# ── has_bypass_phrase ─────────────────────────────────────────────────────────

def test_bypass_just_do_it():
    from planner import has_bypass_phrase
    assert has_bypass_phrase("just do it") is True


def test_bypass_wing_it():
    from planner import has_bypass_phrase
    assert has_bypass_phrase("just wing it") is True


def test_bypass_skip_planning():
    from planner import has_bypass_phrase
    assert has_bypass_phrase("skip planning please") is True


def test_bypass_not_triggered():
    from planner import has_bypass_phrase
    assert has_bypass_phrase("build a React todo app") is False
    assert has_bypass_phrase("fix the login bug") is False


# ── classify_task_keyword ─────────────────────────────────────────────────────

def test_classify_build():
    from planner import classify_task_keyword
    assert classify_task_keyword("build me a landing page") == "build"
    assert classify_task_keyword("create a new React app") == "build"
    assert classify_task_keyword("scaffold a FastAPI backend") == "build"


def test_classify_fix():
    from planner import classify_task_keyword
    assert classify_task_keyword("fix the login bug") == "fix"
    assert classify_task_keyword("debug the payment error") == "fix"
    assert classify_task_keyword("there's an issue with auth") == "fix"


def test_classify_research():
    from planner import classify_task_keyword
    assert classify_task_keyword("research best practices for caching") == "research"
    assert classify_task_keyword("look up how React hooks work") == "research"


def test_classify_refactor():
    from planner import classify_task_keyword
    assert classify_task_keyword("refactor the database module") == "refactor"
    assert classify_task_keyword("clean up the auth service") == "refactor"


def test_classify_defaults_to_build():
    from planner import classify_task_keyword
    # Unrecognised request defaults to build
    assert classify_task_keyword("do something interesting") == "build"


# ── TaskPlanner state machine ─────────────────────────────────────────────────

def test_planner_start_returns_first_question():
    from planner import TaskPlanner
    p = TaskPlanner()
    q = p.start_planning("build a todo app")
    assert isinstance(q, str)
    assert len(q) > 5  # something meaningful
    assert not p.is_done()


def test_planner_bypass_at_start_skips_questions():
    from planner import TaskPlanner
    p = TaskPlanner()
    q = p.start_planning("just do it, build a todo app")
    assert q == ""
    assert p.is_done()


def test_planner_process_answer_advances():
    from planner import TaskPlanner
    p = TaskPlanner()
    p.start_planning("build a todo app")
    q2 = p.process_answer("my-todo-app")
    assert isinstance(q2, str)
    # Second question should be different content from first


def test_planner_bypass_mid_conversation():
    from planner import TaskPlanner
    p = TaskPlanner()
    p.start_planning("build a landing page")
    p.process_answer("my-site")
    # Bypass in mid-conversation
    result = p.process_answer("just go")
    assert result == ""
    assert p.is_done()


def test_planner_completes_after_all_questions():
    from planner import TaskPlanner
    p = TaskPlanner()
    p.start_planning("build a landing page")
    # Answer all build questions (project, tech_stack, details)
    q2 = p.process_answer("my-project")
    q3 = p.process_answer("React + Tailwind")
    done_q = p.process_answer("dark mode, mobile responsive")
    assert done_q == ""
    assert p.is_done()


def test_planner_build_prompt_contains_request():
    from planner import TaskPlanner
    p = TaskPlanner()
    p.start_planning("build a landing page")
    p.process_answer("my-site")
    p.process_answer("React + Tailwind")
    p.process_answer("just go")
    prompt = p.build_prompt()
    assert "build" in prompt.lower() or "landing" in prompt.lower()
    assert isinstance(prompt, str)
    assert len(prompt) > 20


def test_planner_build_prompt_includes_answers():
    from planner import TaskPlanner
    p = TaskPlanner()
    p.start_planning("build a todo app")
    p.process_answer("super-todo")
    p.process_answer("Vue + Vite")
    p.process_answer("offline support")
    prompt = p.build_prompt()
    assert "super-todo" in prompt
    assert "Vue" in prompt
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_planner.py -v 2>&1 | head -15
```

Expected: `ModuleNotFoundError: No module named 'planner'`

- [ ] **Step 3: Create `planner.py`**

```python
"""planner.py — Interactive multi-turn task planner for JARVIS BUILD actions."""

from __future__ import annotations
from dataclasses import dataclass, field


BYPASS_PHRASES = (
    "just do it", "figure it out", "just go", "skip planning",
    "don't ask", "stop asking", "wing it", "surprise me",
    "do your thing", "just build it", "just start",
)

QUESTION_MAPS: dict[str, list[tuple[str, str, str]]] = {
    "build": [
        ("project", "What should I name this project?", "my-project"),
        ("tech_stack", "What tech stack — React + Tailwind, Vue, FastAPI, or something else?", "React + Tailwind"),
        ("details", "Any specific features or requirements I should know?", ""),
    ],
    "fix": [
        ("project", "Which project or file needs fixing?", ""),
        ("error", "What error or problem are you seeing?", ""),
        ("expected", "What should happen instead?", ""),
    ],
    "research": [
        ("depth", "How deep should I go — quick overview or comprehensive?", "quick overview"),
        ("sources", "Any specific sources to check?", ""),
        ("output", "How would you like the findings presented?", "summary"),
    ],
    "refactor": [
        ("project", "Which project?", ""),
        ("target", "Which file or area to refactor?", ""),
        ("goal", "What's the goal — readability, performance, or something else?", "readability"),
    ],
}

_BUILD_KEYWORDS = ("build", "create", "make", "scaffold", "generate", "set up", "new app", "new project")
_FIX_KEYWORDS = ("fix", "debug", "error", "bug", "broken", "issue", "problem", "failing", "crash")
_RESEARCH_KEYWORDS = ("research", "find out", "look up", "investigate", "explore", "search for", "how does")
_REFACTOR_KEYWORDS = ("refactor", "clean up", "reorganize", "restructure", "improve", "simplify")


def has_bypass_phrase(text: str) -> bool:
    """Return True if the user wants to skip planning questions."""
    t = text.lower().strip()
    return any(phrase in t for phrase in BYPASS_PHRASES)


def classify_task_keyword(text: str) -> str:
    """Keyword-based classification: build | fix | research | refactor."""
    t = text.lower()
    if any(k in t for k in _FIX_KEYWORDS):
        return "fix"
    if any(k in t for k in _RESEARCH_KEYWORDS):
        return "research"
    if any(k in t for k in _REFACTOR_KEYWORDS):
        return "refactor"
    return "build"


@dataclass
class TaskPlanner:
    """State machine for gathering project details through voice questions."""

    original_request: str = ""
    task_type: str = "build"
    answers: dict[str, str] = field(default_factory=dict)
    _questions: list[tuple[str, str, str]] = field(default_factory=list)
    _question_index: int = 0
    _done: bool = False

    def start_planning(self, request: str) -> str:
        """Begin planning. Returns first question, or '' if bypassed."""
        self.original_request = request
        if has_bypass_phrase(request):
            self._done = True
            return ""
        self.task_type = classify_task_keyword(request)
        self._questions = list(QUESTION_MAPS.get(self.task_type, QUESTION_MAPS["build"]))
        self._question_index = 0
        self.answers = {}
        return self._questions[0][1] if self._questions else ""

    def process_answer(self, answer: str) -> str:
        """Record this answer, return next question or '' when done."""
        if self._done or self._question_index >= len(self._questions):
            return ""
        if has_bypass_phrase(answer):
            # Fill remaining questions with their defaults
            for key, _, default in self._questions[self._question_index:]:
                self.answers.setdefault(key, default)
            self._done = True
            return ""
        key, _, default = self._questions[self._question_index]
        self.answers[key] = answer.strip() or default
        self._question_index += 1
        if self._question_index >= len(self._questions):
            self._done = True
            return ""
        return self._questions[self._question_index][1]

    def is_done(self) -> bool:
        return self._done

    def build_prompt(self) -> str:
        """Assemble a structured prompt for Claude Code from collected answers."""
        lines = [
            f"Task type: {self.task_type.upper()}",
            f"Original request: {self.original_request}",
        ]
        if self.answers:
            lines.append("\nDetails:")
            for key, val in self.answers.items():
                if val:
                    lines.append(f"- {key.replace('_', ' ').title()}: {val}")
        lines.append(
            "\nImplement this step by step. Write tests as you go. Commit frequently."
        )
        return "\n".join(lines)
```

- [ ] **Step 4: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_planner.py -v
```

Expected: all pass.

- [ ] **Step 5: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/ -v 2>&1 | tail -5
```

Expected: all pass.

- [ ] **Step 6: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add planner.py tests/test_planner.py && git commit -m "feat: planner.py — interactive multi-turn task planner"
```

---

## Task 4: server.py — SCREEN fast action + Claude vision describe

**Files:**
- Modify: `server.py` (detect_action_fast, _handle_fast_action, new _describe_screenshot function)
- Create: `tests/test_server_phase2b.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_server_phase2b.py`:

```python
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
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_server_phase2b.py::test_fast_detect_screen_look -v 2>&1 | tail -5
```

Expected: FAIL — `assert result is not None` (SCREEN_QUERY not yet in detect_action_fast)

- [ ] **Step 3: Add SCREEN_QUERY to detect_action_fast in server.py**

In `server.py`, find `detect_action_fast`. Find the `# Open specific apps` loop near the bottom. Insert BEFORE it:

```python
    # Screen
    if any(k in t for k in (
        "look at my screen", "what's on my screen", "what do you see",
        "describe my screen", "what's on the screen",
    )):
        return {"action": "SCREEN_QUERY"}
```

- [ ] **Step 4: Add `_describe_screenshot` async function to server.py**

Find `# ── Fast action handler` in server.py. Insert the following BEFORE it:

```python
# ── Screen vision ─────────────────────────────────────────────────────────────

async def _describe_screenshot(image_bytes: bytes) -> str:
    """Send a screenshot to Claude vision and return a voice-friendly description."""
    if not anthropic_client or not image_bytes:
        return "Vision isn't available at the moment, sir."
    import base64
    b64 = base64.b64encode(image_bytes).decode()

    def _do() -> str:
        msg = anthropic_client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=150,
            messages=[{
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": "image/png", "data": b64},
                    },
                    {
                        "type": "text",
                        "text": (
                            "Describe what's on this screen in 1-2 short sentences, "
                            "suitable for voice output. Be concise and specific."
                        ),
                    },
                ],
            }],
        )
        return msg.content[0].text if msg.content else "Screen captured, sir."

    try:
        return await asyncio.to_thread(_do)
    except Exception as e:
        print(f"[Vision] Error: {e}")
        return "Couldn't analyse the screen, sir."

```

- [ ] **Step 5: Add SCREEN_QUERY handler to `_handle_fast_action`**

In `_handle_fast_action`, find the final `return False`. Insert BEFORE it:

```python
    elif tag == "SCREEN_QUERY":
        try:
            from actions import take_screenshot
            image_bytes = await asyncio.to_thread(take_screenshot)
            speech = await _describe_screenshot(image_bytes)
        except Exception:
            speech = "Couldn't capture the screen, sir."
        await speak_chunked(ws, speech)
        return True

```

- [ ] **Step 6: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_server_phase2b.py -v
```

Expected: all 4 tests pass.

- [ ] **Step 7: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/ -v 2>&1 | tail -5
```

Expected: all pass.

- [ ] **Step 8: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add server.py tests/test_server_phase2b.py && git commit -m "feat: server SCREEN fast action — screenshot + Claude vision describe"
```

---

## Task 5: server.py — RESEARCH action dispatch via browser.py

**Files:**
- Modify: `server.py` (`_dispatch_action` RESEARCH + SCREEN branches)

No new tests needed — the action dispatch pattern is covered by the existing test_server_actions.py structure. Verify by import check.

- [ ] **Step 1: Add RESEARCH and SCREEN to `_dispatch_action`**

In `server.py`, find `_dispatch_action`. Find the line `else: print(f"[Dispatch] Unhandled action tag: {tag}")`. Insert BEFORE it:

```python
        elif tag == "RESEARCH":
            try:
                from browser import research
                result = await asyncio.to_thread(research, payload)
                summary = result.summary[:500] if result.summary else f"No results for: {payload}"
                # Store research as a note for context
                await asyncio.to_thread(create_note, summary, topic=f"Research: {payload[:40]}")
                await ws.send_json({"type": "action_queued", "action": "RESEARCH", "target": payload[:60]})
            except Exception as e:
                print(f"[Dispatch] RESEARCH error: {e}")

        elif tag == "SCREEN":
            try:
                from actions import take_screenshot
                image_bytes = await asyncio.to_thread(take_screenshot)
                description = await _describe_screenshot(image_bytes)
                await speak_chunked(ws, description)
            except Exception as e:
                print(f"[Dispatch] SCREEN error: {e}")

```

- [ ] **Step 2: Verify server imports cleanly**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -c "import server; print('RESEARCH + SCREEN dispatch OK')"
```

Expected: `RESEARCH + SCREEN dispatch OK`

- [ ] **Step 3: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/ -v 2>&1 | tail -5
```

Expected: all pass.

- [ ] **Step 4: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add server.py && git commit -m "feat: server RESEARCH + SCREEN action dispatch via browser.py"
```

---

## Task 6: server.py — BUILD action + multi-turn planner + work session

**Files:**
- Modify: `server.py` (SessionState gains planner field, _dispatch_action gains session param, _run_work_session, BUILD in _dispatch_action, _handle_message planner check)

This is the most complex server.py task. Five targeted changes.

- [ ] **Step 1: Add `planner` field to `SessionState`**

In `server.py`, find:
```python
@dataclass
class SessionState:
    history: list[dict] = field(default_factory=list)
    last_response: str = ""
    session_summary: str = ""
    turn_count: int = 0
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
```

- [ ] **Step 2: Add `_run_work_session` async function**

Find `# ── WebSocket briefing` in server.py. Insert BEFORE it:

```python
# ── Work session runner ───────────────────────────────────────────────────────

async def _run_work_session(ws: WebSocket, prompt: str) -> None:
    """Spawn a WorkSession, send the prompt to Claude Code, notify via WebSocket."""
    from work_mode import WorkSession
    import re, time as _time
    # Generate a project name from the first meaningful words
    words = re.findall(r"[a-z0-9]+", prompt.lower())[:4]
    name = "-".join(words) or "jarvis-project"
    suffix = str(int(_time.time()))[-4:]
    project_dir = str(Path.home() / "Desktop" / f"{name}-{suffix}")
    Path(project_dir).mkdir(parents=True, exist_ok=True)

    session = WorkSession()
    session.start(project_dir, name)

    await ws.send_json({"type": "status", "state": "working"})
    await ws.send_json({"type": "task_spawned", "task_id": name, "prompt": prompt[:80]})
    print(f"[Build] Starting {name} in {project_dir}")

    try:
        result = await asyncio.to_thread(session.send, prompt)
        summary = result[:150] + "..." if len(result) > 150 else result
        await ws.send_json({"type": "task_complete", "name": name, "summary": summary})
        speech = f"Done, sir. {summary[:100]}"
        await speak_chunked(ws, speech)
    except Exception as e:
        print(f"[Build] Error: {e}")
        await speak_chunked(ws, "The build ran into a problem, sir. Check the terminal.")

```

- [ ] **Step 3: Update `_dispatch_action` signature and add BUILD handler**

In `server.py`, find:
```python
async def _dispatch_action(ws: WebSocket, action: dict) -> None:
```

Replace with:
```python
async def _dispatch_action(ws: WebSocket, action: dict, session: SessionState) -> None:
```

Then find the RESEARCH handler you added in Task 5. Add BUILD BEFORE it:

```python
        if tag == "BUILD":
            from planner import TaskPlanner
            planner = TaskPlanner()
            first_q = planner.start_planning(payload)
            session.planner = planner
            if first_q:
                await speak_chunked(ws, first_q)
            else:
                # Bypass phrase in original request — go directly
                session.planner = None
                prompt = planner.build_prompt()
                _fire_and_forget(_run_work_session(ws, prompt))

        elif tag == "ADD_TASK":
```

- [ ] **Step 4: Update the `_dispatch_action` call site in `_handle_message`**

In `server.py`, find:
```python
        if action:
            _fire_and_forget(_dispatch_action(websocket, action))
```

Replace with:
```python
        if action:
            _fire_and_forget(_dispatch_action(websocket, action, session))
```

- [ ] **Step 5: Add planner check to `_handle_message` (BEFORE fast-path)**

In `server.py`, find `_handle_message`. Find the block:
```python
    # Signal thinking
    await websocket.send_json({"type": "status", "state": "thinking"})

    # Fast-path: handle obvious commands without calling LLM
```

Insert BEFORE the "Signal thinking" line:

```python
    # Active planner: route directly to planner — skip fast-path and LLM
    if session.planner is not None and not session.planner.is_done():
        await websocket.send_json({"type": "status", "state": "thinking"})
        try:
            next_q = session.planner.process_answer(text)
            if next_q:
                await speak_chunked(websocket, next_q)
            else:
                # All questions answered — launch work session
                prompt = session.planner.build_prompt()
                session.planner = None
                _fire_and_forget(_run_work_session(websocket, prompt))
        finally:
            await websocket.send_json({"type": "status", "state": "idle"})
        return

```

- [ ] **Step 6: Verify server imports cleanly**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -c "import server; print('BUILD + planner OK')"
```

Expected: `BUILD + planner OK`

- [ ] **Step 7: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/ -v 2>&1 | tail -5
```

Expected: all pass.

- [ ] **Step 8: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add server.py && git commit -m "feat: server BUILD action — multi-turn planner + WorkSession execution"
```

---

## Task 7: server.py — Settings REST endpoints

**Files:**
- Modify: `server.py` (six new REST endpoints under `/api/settings/`)

These endpoints let the frontend settings panel save API keys and test connections.

- [ ] **Step 1: Add settings endpoints to `tests/test_server_phase2b.py`**

Append to the existing `tests/test_server_phase2b.py`:

```python
# ── Settings endpoints ────────────────────────────────────────────────────────

from fastapi.testclient import TestClient


def test_settings_status_returns_expected_keys():
    client = TestClient(server.app)
    resp = client.get("/api/settings/status")
    assert resp.status_code == 200
    data = resp.json()
    assert "anthropic_key" in data
    assert "groq_key" in data
    assert "elevenlabs_key" in data
    assert "telegram_configured" in data


def test_settings_preferences_returns_user_name():
    client = TestClient(server.app)
    resp = client.get("/api/settings/preferences")
    assert resp.status_code == 200
    data = resp.json()
    assert "user_name" in data
    assert "calendar_accounts" in data


def test_settings_keys_rejects_missing_body():
    client = TestClient(server.app)
    resp = client.post("/api/settings/keys", json={})
    # Should return 422 (validation error) or 400
    assert resp.status_code in (400, 422)
```

- [ ] **Step 2: Run new tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_server_phase2b.py::test_settings_status_returns_expected_keys -v 2>&1 | tail -5
```

Expected: FAIL — 404 (endpoint does not exist yet)

- [ ] **Step 3: Add settings REST endpoints to `server.py`**

Find `# ── REST: restart` in server.py. Insert BEFORE it:

```python
# ── REST: settings ────────────────────────────────────────────────────────────

def _env_path() -> Path:
    return _SERVER_DIR / ".env"


def _read_env() -> dict[str, str]:
    """Read .env file as a key→value dict, preserving comments."""
    env_path = _env_path()
    if not env_path.exists():
        return {}
    result: dict[str, str] = {}
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            result[k.strip()] = v.strip()
    return result


def _write_env_key(key: str, value: str) -> None:
    """Update or append a key in the .env file."""
    env_path = _env_path()
    lines: list[str] = env_path.read_text().splitlines() if env_path.exists() else []
    found = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(f"{key}=") or stripped.startswith(f"# {key}="):
            lines[i] = f"{key}={value}"
            found = True
            break
    if not found:
        lines.append(f"{key}={value}")
    env_path.write_text("\n".join(lines) + "\n")


@app.get("/api/settings/status")
async def settings_status():
    env = _read_env()
    return {
        "anthropic_key": bool(env.get("ANTHROPIC_API_KEY")),
        "groq_key": bool(env.get("GROQ_API_KEY")),
        "elevenlabs_key": bool(env.get("ELEVENLABS_API_KEY")),
        "fish_key": bool(env.get("FISH_API_KEY")),
        "telegram_configured": bool(env.get("TELEGRAM_BOT_TOKEN") and env.get("TELEGRAM_CHAT_ID")),
        "server_port": DEFAULT_PORT,
    }


@app.get("/api/settings/preferences")
async def settings_get_preferences():
    env = _read_env()
    return {
        "user_name": env.get("USER_NAME", "sir"),
        "calendar_accounts": env.get("CALENDAR_ACCOUNTS", ""),
    }


class _PreferencesBody(BaseModel):
    user_name: str = ""
    calendar_accounts: str = ""


@app.post("/api/settings/preferences")
async def settings_save_preferences(body: _PreferencesBody):
    if body.user_name:
        _write_env_key("USER_NAME", body.user_name)
    if body.calendar_accounts is not None:
        _write_env_key("CALENDAR_ACCOUNTS", body.calendar_accounts)
    return {"ok": True}


class _KeyBody(BaseModel):
    key_name: str
    key_value: str


@app.post("/api/settings/keys")
async def settings_save_key(body: _KeyBody):
    if not body.key_name or not body.key_value:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="key_name and key_value required")
    allowed = {
        "ANTHROPIC_API_KEY", "GROQ_API_KEY", "ELEVENLABS_API_KEY",
        "FISH_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID",
        "ELEVENLABS_VOICE_ID", "FISH_VOICE_ID", "USER_NAME", "CALENDAR_ACCOUNTS",
    }
    if body.key_name not in allowed:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=f"Unknown key: {body.key_name}")
    _write_env_key(body.key_name, body.key_value)
    return {"ok": True}


@app.post("/api/settings/test-anthropic")
async def settings_test_anthropic(request: Request):
    body = await request.json()
    key = body.get("key", "")
    if not key:
        return {"ok": False, "error": "No key provided"}
    try:
        import anthropic as _anthropic_test
        c = _anthropic_test.Anthropic(api_key=key)
        def _ping():
            c.messages.create(
                model="claude-haiku-4-5-20251001",
                max_tokens=5,
                messages=[{"role": "user", "content": "hi"}],
            )
        await asyncio.to_thread(_ping)
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)[:100]}


@app.post("/api/settings/test-fish")
async def settings_test_fish(request: Request):
    body = await request.json()
    key = body.get("key", "")
    if not key:
        return {"ok": False, "error": "No key provided"}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                "https://api.fish.audio/v1/model",
                headers={"Authorization": f"Bearer {key}"},
            )
        return {"ok": resp.status_code == 200}
    except Exception as e:
        return {"ok": False, "error": str(e)[:100]}

```

Note: `_PreferencesBody` and `_KeyBody` need `BaseModel` imported. Add to server.py imports at top:
```python
from pydantic import BaseModel
```

Check if `BaseModel` is already imported — if it is, skip adding it.

- [ ] **Step 4: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/test_server_phase2b.py -v
```

Expected: all pass.

- [ ] **Step 5: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/ -v 2>&1 | tail -5
```

Expected: all pass.

- [ ] **Step 6: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add server.py tests/test_server_phase2b.py && git commit -m "feat: server settings REST endpoints — keys, preferences, test-anthropic, test-fish"
```

---

## Task 8: Frontend settings panel (index.html + settings.ts + main.ts + style.css)

**Files:**
- Modify: `frontend/index.html` (add Settings button)
- Create: `frontend/src/settings.ts`
- Modify: `frontend/src/main.ts` (import + wire settings panel)
- Modify: `frontend/src/style.css` (settings panel styles)

- [ ] **Step 1: Add Settings button to `frontend/index.html`**

In `frontend/index.html`, find:
```html
    <div id="menu-dropdown" style="display:none">
      <button id="btn-restart">Restart Server</button>
      <button id="btn-fix-self">Fix Yourself</button>
    </div>
```

Replace with:
```html
    <div id="menu-dropdown" style="display:none">
      <button id="btn-settings">Settings</button>
      <button id="btn-restart">Restart Server</button>
      <button id="btn-fix-self">Fix Yourself</button>
    </div>
    <div id="settings-panel" class="settings-panel settings-hidden">
      <div class="settings-header">
        <span>Settings</span>
        <button id="settings-close">✕</button>
      </div>
      <div class="settings-body" id="settings-body">
        <!-- populated by settings.ts -->
      </div>
    </div>
    <div id="settings-overlay" class="settings-overlay settings-hidden"></div>
```

- [ ] **Step 2: Create `frontend/src/settings.ts`**

```typescript
// settings.ts — Slide-in settings panel for JARVIS

const panel    = document.getElementById("settings-panel")!;
const overlay  = document.getElementById("settings-overlay")!;
const closeBtn = document.getElementById("settings-close")!;
const body     = document.getElementById("settings-body")!;

let loaded = false;

// ── Open / Close ──────────────────────────────────────────────────────────────

export function openSettings() {
  panel.classList.remove("settings-hidden");
  overlay.classList.remove("settings-hidden");
  if (!loaded) { loaded = true; renderSettings(); }
}

function closeSettings() {
  panel.classList.add("settings-hidden");
  overlay.classList.add("settings-hidden");
}

closeBtn.addEventListener("click", closeSettings);
overlay.addEventListener("click", closeSettings);

// ── Render ────────────────────────────────────────────────────────────────────

async function renderSettings() {
  body.innerHTML = `<div class="settings-loading">Loading…</div>`;
  const [status, prefs] = await Promise.all([
    fetch("/api/settings/status").then(r => r.json()).catch(() => ({})),
    fetch("/api/settings/preferences").then(r => r.json()).catch(() => ({})),
  ]);
  body.innerHTML = buildHTML(status, prefs);
  wireEvents(status, prefs);
}

function dot(ok: boolean) {
  return `<span class="status-dot ${ok ? "dot-green" : "dot-red"}"></span>`;
}

function buildHTML(status: Record<string,unknown>, prefs: Record<string,string>) {
  return `
<section class="settings-section">
  <h3>API Keys</h3>
  ${keyRow("ANTHROPIC_API_KEY", "Anthropic",  "sk-ant-…", !!status.anthropic_key, true)}
  ${keyRow("GROQ_API_KEY",      "Groq",        "gsk_…",    !!status.groq_key,      false)}
  ${keyRow("ELEVENLABS_API_KEY","ElevenLabs",  "…",        !!status.elevenlabs_key,false)}
  ${keyRow("FISH_API_KEY",      "Fish Audio",  "…",        !!status.fish_key,      false)}
</section>
<section class="settings-section">
  <h3>Telegram</h3>
  ${keyRow("TELEGRAM_BOT_TOKEN","Bot Token", "…",  false, false)}
  ${keyRow("TELEGRAM_CHAT_ID",  "Chat ID",   "…",  false, false)}
</section>
<section class="settings-section">
  <h3>Connection Status</h3>
  <div class="status-grid">
    <div>${dot(!!status.anthropic_key)} Claude API</div>
    <div>${dot(!!status.groq_key)} Groq STT</div>
    <div>${dot(!!status.elevenlabs_key)} ElevenLabs TTS</div>
    <div>${dot(!!status.telegram_configured)} Telegram</div>
  </div>
</section>
<section class="settings-section">
  <h3>Preferences</h3>
  <label class="settings-label">Your name
    <input class="settings-input" id="pref-name" type="text" value="${escHtml(prefs.user_name || "")}" placeholder="sir"/>
  </label>
  <label class="settings-label">Calendar accounts (comma-separated)
    <input class="settings-input" id="pref-calendars" type="text" value="${escHtml(prefs.calendar_accounts || "")}" placeholder="you@gmail.com"/>
  </label>
  <button class="settings-btn" id="btn-save-prefs">Save Preferences</button>
  <span id="prefs-saved" style="display:none;color:var(--accent);margin-left:8px">✓ Saved</span>
</section>
<section class="settings-section">
  <h3>System Info</h3>
  <div class="settings-info">Server port: ${status.server_port ?? 8340}</div>
</section>
`;
}

function keyRow(envKey: string, label: string, placeholder: string, configured: boolean, showTest: boolean) {
  const testBtn = showTest
    ? `<button class="settings-btn-sm" data-test="${envKey}">Test</button>`
    : "";
  const status = configured
    ? `<span class="key-configured">✓ configured</span>`
    : `<span class="key-missing">not set</span>`;
  return `
<div class="key-row" data-env="${envKey}">
  <div class="key-label">${label} ${status}</div>
  <div class="key-input-row">
    <input class="settings-input key-input" type="password" placeholder="${placeholder}" autocomplete="off"/>
    <button class="settings-btn-sm" data-save="${envKey}">Save</button>
    ${testBtn}
  </div>
  <div class="key-feedback" id="fb-${envKey}"></div>
</div>`;
}

function escHtml(s: string) {
  return s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}

// ── Events ────────────────────────────────────────────────────────────────────

function wireEvents(_status: Record<string,unknown>, _prefs: Record<string,string>) {
  // Save API key buttons
  body.querySelectorAll<HTMLButtonElement>("[data-save]").forEach(btn => {
    btn.addEventListener("click", async () => {
      const envKey = btn.dataset.save!;
      const row = body.querySelector<HTMLElement>(`[data-env="${envKey}"]`)!;
      const input = row.querySelector<HTMLInputElement>(".key-input")!;
      const fb = document.getElementById(`fb-${envKey}`)!;
      const val = input.value.trim();
      if (!val) { fb.textContent = "Enter a value first."; return; }
      const res = await fetch("/api/settings/keys", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ key_name: envKey, key_value: val }),
      }).then(r => r.json()).catch(() => ({ok: false}));
      fb.textContent = res.ok ? "✓ Saved — restart server to apply" : "✗ Failed";
      input.value = "";
    });
  });

  // Test buttons (Anthropic and Fish)
  body.querySelectorAll<HTMLButtonElement>("[data-test]").forEach(btn => {
    btn.addEventListener("click", async () => {
      const envKey = btn.dataset.test!;
      const row = body.querySelector<HTMLElement>(`[data-env="${envKey}"]`)!;
      const input = row.querySelector<HTMLInputElement>(".key-input")!;
      const fb = document.getElementById(`fb-${envKey}`)!;
      const key = input.value.trim();
      if (!key) { fb.textContent = "Enter key first."; return; }
      fb.textContent = "Testing…";
      const endpoint = envKey === "ANTHROPIC_API_KEY"
        ? "/api/settings/test-anthropic"
        : "/api/settings/test-fish";
      const res = await fetch(endpoint, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ key }),
      }).then(r => r.json()).catch(() => ({ok: false}));
      fb.textContent = res.ok ? "✓ Key works!" : `✗ ${res.error ?? "Failed"}`;
    });
  });

  // Save preferences
  document.getElementById("btn-save-prefs")?.addEventListener("click", async () => {
    const name = (document.getElementById("pref-name") as HTMLInputElement).value.trim();
    const calendars = (document.getElementById("pref-calendars") as HTMLInputElement).value.trim();
    await fetch("/api/settings/preferences", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ user_name: name, calendar_accounts: calendars }),
    });
    const saved = document.getElementById("prefs-saved")!;
    saved.style.display = "inline";
    setTimeout(() => { saved.style.display = "none"; }, 2000);
  });
}

// ── First-time wizard ─────────────────────────────────────────────────────────

export async function checkFirstTimeSetup() {
  try {
    const status = await fetch("/api/settings/status").then(r => r.json());
    if (!status.anthropic_key) {
      openSettings();
    }
  } catch {
    // Server not ready yet — skip
  }
}
```

- [ ] **Step 3: Add settings styles to `frontend/src/style.css`**

Append to `frontend/src/style.css`:

```css
/* ── Settings panel ────────────────────────────────────────────────────────── */

:root {
  --accent: #0ea5e9;
  --accent-dim: rgba(14,165,233,0.15);
  --surface: rgba(10,10,15,0.97);
}

.settings-hidden { display: none !important; }

.settings-overlay {
  position: fixed; inset: 0;
  background: rgba(0,0,0,0.4);
  z-index: 40;
}

.settings-panel {
  position: fixed; top: 0; right: 0; bottom: 0;
  width: 420px; max-width: 100vw;
  background: var(--surface);
  backdrop-filter: blur(24px);
  border-left: 1px solid rgba(14,165,233,0.12);
  z-index: 50;
  display: flex; flex-direction: column;
  animation: slideIn 0.2s ease;
}

@keyframes slideIn {
  from { transform: translateX(100%); }
  to   { transform: translateX(0); }
}

.settings-header {
  display: flex; align-items: center; justify-content: space-between;
  padding: 16px 20px;
  border-bottom: 1px solid rgba(14,165,233,0.1);
  color: rgba(14,165,233,0.8);
  font-size: 14px; font-weight: 600; letter-spacing: 1px;
}

.settings-header button {
  background: none; border: none; color: rgba(14,165,233,0.4);
  font-size: 16px; cursor: pointer; padding: 4px 8px;
  transition: color 0.2s;
}
.settings-header button:hover { color: rgba(14,165,233,0.8); }

.settings-body {
  flex: 1; overflow-y: auto; padding: 16px 20px;
}

.settings-loading {
  color: rgba(14,165,233,0.4); text-align: center; padding: 40px;
}

.settings-section {
  margin-bottom: 28px;
}

.settings-section h3 {
  font-size: 11px; font-weight: 600; letter-spacing: 2px;
  color: rgba(14,165,233,0.5); text-transform: uppercase;
  margin: 0 0 12px;
}

.key-row { margin-bottom: 14px; }

.key-label {
  font-size: 13px; color: rgba(255,255,255,0.7);
  margin-bottom: 6px; display: flex; align-items: center; gap: 8px;
}

.key-configured { color: rgba(34,197,94,0.8); font-size: 11px; }
.key-missing    { color: rgba(239,68,68,0.6);  font-size: 11px; }

.key-input-row {
  display: flex; gap: 6px;
}

.settings-input {
  flex: 1; background: rgba(14,165,233,0.06);
  border: 1px solid rgba(14,165,233,0.15); border-radius: 6px;
  color: rgba(255,255,255,0.85); font-size: 13px;
  padding: 7px 10px; outline: none; font-family: monospace;
}
.settings-input:focus { border-color: rgba(14,165,233,0.4); }

.settings-btn {
  background: var(--accent-dim); border: 1px solid rgba(14,165,233,0.25);
  border-radius: 6px; color: rgba(14,165,233,0.8);
  font-size: 12px; padding: 7px 14px; cursor: pointer;
  transition: background 0.2s, color 0.2s;
}
.settings-btn:hover { background: rgba(14,165,233,0.25); color: #fff; }

.settings-btn-sm {
  background: var(--accent-dim); border: 1px solid rgba(14,165,233,0.2);
  border-radius: 6px; color: rgba(14,165,233,0.7);
  font-size: 11px; padding: 6px 10px; cursor: pointer; white-space: nowrap;
  transition: background 0.15s;
}
.settings-btn-sm:hover { background: rgba(14,165,233,0.2); color: #fff; }

.key-feedback {
  font-size: 11px; margin-top: 4px; min-height: 14px;
  color: rgba(34,197,94,0.8);
}

.settings-label {
  display: flex; flex-direction: column; gap: 5px;
  font-size: 12px; color: rgba(255,255,255,0.5);
  margin-bottom: 10px;
}

.settings-info {
  font-size: 12px; color: rgba(255,255,255,0.35);
  margin-bottom: 4px;
}

/* Status dots */
.status-grid {
  display: grid; grid-template-columns: 1fr 1fr;
  gap: 8px;
}
.status-grid > div {
  display: flex; align-items: center; gap: 6px;
  font-size: 12px; color: rgba(255,255,255,0.5);
}

.status-dot {
  width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0;
}
.dot-green { background: rgba(34,197,94,0.85); box-shadow: 0 0 6px rgba(34,197,94,0.5); }
.dot-red   { background: rgba(239,68,68,0.7);  box-shadow: 0 0 6px rgba(239,68,68,0.3); }
```

- [ ] **Step 4: Wire settings in `frontend/src/main.ts`**

In `frontend/src/main.ts`, add the import at the top (after existing imports):

```typescript
import { openSettings, checkFirstTimeSetup } from "./settings";
```

Find the button declarations at the top:
```typescript
const btnFixSelf  = document.getElementById("btn-fix-self") as HTMLButtonElement;
```

Add after it:
```typescript
const btnSettings = document.getElementById("btn-settings") as HTMLButtonElement;
```

Find the `btnFixSelf.addEventListener` block. Add BEFORE it:
```typescript
btnSettings.addEventListener("click", () => {
  menuDrop.style.display = "none";
  openSettings();
});
```

Find the `// ── Startup` section at the bottom. Add AFTER the last line (`audioPlayer.ensureUnlocked()` related lines):
```typescript
// Check first-time setup after 2s (server needs time to start)
setTimeout(checkFirstTimeSetup, 2000);
```

- [ ] **Step 5: Verify TypeScript compiles clean**

```bash
cd /Users/shrikant.aher/jarvis/frontend && npx tsc --noEmit 2>&1
```

Expected: no errors. If there are type errors, fix them before proceeding.

Common fixes needed:
- If `msg.text` in `main.ts` shows "Property 'text' does not exist on type Record<string, unknown>": cast as `msg.text as string | undefined`
- The existing `socket.onMessage` handler in main.ts uses `msg.type`, `msg.data`, `msg.text`, `msg.state`, etc. These are already cast implicitly. If TypeScript complains, add explicit casts: `(msg.text as string)`.

- [ ] **Step 6: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add frontend/index.html frontend/src/settings.ts frontend/src/main.ts frontend/src/style.css && git commit -m "feat: settings.ts — API key management, status dots, first-time wizard"
```

---

## Task 9: Smoke test Phase 2b

**Files:**
- None (verification only)

- [ ] **Step 1: Run full Python test suite**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -m pytest tests/ -v
```

Expected: all tests pass (82 original + new Phase 2b tests).

- [ ] **Step 2: Verify TypeScript compiles**

```bash
cd /Users/shrikant.aher/jarvis/frontend && npx tsc --noEmit 2>&1
```

Expected: no errors.

- [ ] **Step 3: Verify all Phase 2b modules import**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python -c "
import browser
import work_mode
import planner
import server
# Verify new server symbols exist
assert hasattr(server, '_describe_screenshot')
assert hasattr(server, '_run_work_session')
assert hasattr(server, 'checkFirstTimeSetup') is False  # TS only
print('All Phase 2b modules OK')
"
```

Expected: `All Phase 2b modules OK`

- [ ] **Step 4: Verify server starts and health check passes**

```bash
cd /Users/shrikant.aher/jarvis && /Users/shrikant.aher/jarvis/.venv/bin/python server.py &
sleep 4
curl -sk https://localhost:8340/api/health
curl -sk https://localhost:8340/api/settings/status
kill %1 2>/dev/null; wait 2>/dev/null
```

Expected:
```
{"status":"online","name":"JARVIS","version":"0.2.0"}
{"anthropic_key":true,"groq_key":true,"elevenlabs_key":true,...}
```

- [ ] **Step 5: Final commit**

```bash
cd /Users/shrikant.aher/jarvis && git add -A && git status
git commit -m "feat: Phase 2b complete — browser, work_mode, planner, settings panel" --allow-empty
```

---

## Post-build: Phase 3 preview

Phase 3 will add:
- Full interactive Computer Use API (screen control, clicking, typing — not just screenshot describe)
- Telegram wake command (POST /api/wake handler and frontend ambient audio)
- Project scanner improvements (git status, branch, last commit)
- Multi-language STT (Czech support via Groq Whisper language param)

---

## Self-Review

### Spec coverage check

| Requirement (CLAUDE.md) | Task |
|---|---|
| browser.py: search, visit, research, screenshot, click_element, type_text, navigate, close | Task 1 |
| work_mode.py: WorkSession.start/send/stop/restore, is_casual_question | Task 2 |
| planner.py: bypass phrases, smart defaults, question maps, TaskPlanner, build_prompt | Task 3 |
| SCREEN action (voice → describe screen) | Task 4 |
| RESEARCH action tag dispatch | Task 5 |
| BUILD action tag → planner → work_mode | Task 6 |
| /api/settings/* REST endpoints | Task 7 |
| settings.ts: API keys, status dots, preferences, first-time wizard | Task 8 |
| Computer Use API (full interactive) | Deferred to Phase 3 — interactive computer use requires display infrastructure not in scope here |

### Placeholder scan — none found

All steps contain actual code. No TBDs.

### Type consistency check

- `SearchResult`, `PageContent`, `ResearchResult` defined in Task 1, used in Task 1 tests only
- `WorkSession.send()` returns `str` in Task 2 — used as `str` in Task 6's `_run_work_session`
- `TaskPlanner` dataclass defined in Task 3 — `session.planner` typed as `object` in Task 6 SessionState (avoids circular import; runtime duck-typing safe since `is_done()` and `process_answer()` are called by name)
- `_dispatch_action(ws, action, session)` signature change in Task 6 — the call site `_fire_and_forget(_dispatch_action(websocket, action, session))` updated in same task ✓
- `openSettings`, `checkFirstTimeSetup` exported from settings.ts and imported in main.ts ✓
