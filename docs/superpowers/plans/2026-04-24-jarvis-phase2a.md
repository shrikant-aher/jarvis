# JARVIS Phase 2a — macOS Integrations + Action Tags

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give JARVIS the ability to take real actions — read your Calendar, Mail, Notes, open apps, and dispatch voice-triggered actions (ADD_TASK, BROWSE, OPEN_APP, REMEMBER, etc.) after responding.

**Architecture:** Five standalone macOS modules (telegram_notify, calendar_access, mail_access, notes_access, actions) communicate with macOS apps via `osascript` subprocess calls. Server.py gains an action tag extraction function, a fast-path keyword detector for instant calendar/mail/task answers, a context cache update that prepends live calendar+mail data to the system prompt, and an async action dispatcher called after TTS delivery. Phase 2b (browser.py, work_mode.py, planner.py, settings.ts) is a separate plan.

**Tech Stack:** Python asyncio subprocess (osascript), httpx (Telegram), re (action tag regex), existing FastAPI/WebSocket server from Phase 1

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `telegram_notify.py` | Create | Fire-and-forget Telegram notifications with priority emojis |
| `calendar_access.py` | Create | Apple Calendar events via AppleScript, in-memory cache |
| `mail_access.py` | Create | Apple Mail read-only via AppleScript |
| `notes_access.py` | Create | Apple Notes read + create via AppleScript |
| `actions.py` | Create | open_browser, open_app, open_terminal, take_screenshot, get_chrome_tab_info |
| `server.py` | Modify | Action tags, fast detection, context cache, action dispatch, briefing |
| `tests/test_telegram.py` | Create | Unit tests: no-token guard, message format |
| `tests/test_calendar.py` | Create | Unit tests: date parsing, formatting functions |
| `tests/test_mail.py` | Create | Unit tests: sender parsing, formatting |
| `tests/test_notes.py` | Create | Unit tests: HTML conversion |
| `tests/test_actions.py` | Create | Unit tests: AppleScript shell calls mocked |
| `tests/test_server_actions.py` | Create | Unit tests: action tag extraction, fast detection |

---

## Task 1: Fix two Phase 1 issues + pre-flight

**Files:**
- Modify: `server.py` (two targeted fixes)

These two non-blocking issues were flagged in the Phase 1 final review and must be fixed before Phase 2 adds more complexity on top of them.

- [ ] **Step 1: Fix double-speak UI text gap in speak_chunked**

Currently when cloud TTS fails on the first chunk, no `audio` message (which carries the `text` field for the UI) ever reaches the frontend. Add a `text`-only message when falling back to `say`:

In `server.py`, find the `speak_chunked` function. Find the block where `cloud_failed` is first set to True (when `provider == "say"` OR when `audio_bytes` is None and we switch to say fallback). After the `tts_fallback` send_json, add a `text` message if this is the first chunk:

Find this section in speak_chunked (it appears twice, in two elif branches):
```python
                cloud_failed = True
                await ws.send_json({"type": "tts_fallback", "message": "switching to local voice"})
                await _synthesize_say(chunk_text_val)
```

The first time this block appears (when `provider == "say"`), add the text message:
```python
                cloud_failed = True
                await ws.send_json({"type": "tts_fallback", "message": "switching to local voice"})
                if first_chunk:
                    ui_text = (full_text_for_ui or text)
                    await ws.send_json({"type": "text", "text": ui_text})
                    first_chunk = False
                await _synthesize_say(chunk_text_val)
```

Apply the same pattern to the second `cloud_failed = True` block (when `audio_bytes` is None but provider wasn't "say").

- [ ] **Step 2: Simplify _stream closure in generate_response**

The `_stream` inner function mutates `full_text` via `nonlocal`. Simplify it to return the string directly:

Find `generate_response` in server.py. Replace the `_stream` closure + `await asyncio.to_thread(_stream)` pattern with:

```python
    def _do_stream() -> str:
        result = ""
        with anthropic_client.messages.stream(
            model="claude-sonnet-4-6",
            max_tokens=1024,
            system=system,
            messages=messages,
        ) as stream:
            for chunk in stream.text_stream:
                result += chunk
            try:
                usage = stream.get_final_message().usage
                log_usage("api", usage.input_tokens, usage.output_tokens)
            except Exception:
                pass
        return result

    try:
        full_text = await asyncio.to_thread(_do_stream)
    except Exception as e:
        print(f"[LLM] Error: {e}")
        full_text = "My apologies — a brief hiccup on the line, sir."
```

Remove the `full_text = ""` declaration before the try block and remove the old `nonlocal full_text` pattern.

- [ ] **Step 3: Verify all tests still pass**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/ -v 2>&1 | tail -10
```

Expected: 30/30 pass.

- [ ] **Step 4: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add server.py && git commit -m "fix: speak_chunked UI text on say fallback; simplify _stream closure"
```

---

## Task 2: telegram_notify.py

**Files:**
- Create: `telegram_notify.py`
- Create: `tests/test_telegram.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_telegram.py`:

```python
import os
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.fixture(autouse=True)
def clear_env(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)


async def test_notify_task_no_token_returns_silently(monkeypatch):
    """With no token configured, notify_task must not raise."""
    import importlib
    import telegram_notify
    importlib.reload(telegram_notify)
    await telegram_notify.notify_task("Deploy app", priority="critical")  # must not raise


async def test_notify_task_critical_emoji(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "tok")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123")
    import importlib
    import telegram_notify
    importlib.reload(telegram_notify)

    posted = {}
    async def fake_post(url, *, json=None, **kwargs):
        posted.update(json or {})
        resp = MagicMock()
        return resp

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = fake_post

    with patch("httpx.AsyncClient", return_value=mock_client):
        await telegram_notify.notify_task("Fix login", priority="critical", due="2026-05-01", project="web")

    assert "🔴" in posted["text"]
    assert "Fix login" in posted["text"]
    assert "web" in posted["text"]
    assert "2026-05-01" in posted["text"]


async def test_notify_task_medium_emoji(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "tok")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123")
    import importlib
    import telegram_notify
    importlib.reload(telegram_notify)

    posted = {}
    async def fake_post(url, *, json=None, **kwargs):
        posted.update(json or {})
        return MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = fake_post

    with patch("httpx.AsyncClient", return_value=mock_client):
        await telegram_notify.notify_task("Review PR", priority="medium")

    assert "🟠" in posted["text"]


async def test_briefing_no_token_returns_silently(monkeypatch):
    import importlib
    import telegram_notify
    importlib.reload(telegram_notify)
    await telegram_notify.send_morning_briefing([], [])  # must not raise


async def test_briefing_includes_tasks(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "tok")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123")
    import importlib
    import telegram_notify
    importlib.reload(telegram_notify)

    posted = {}
    async def fake_post(url, *, json=None, **kwargs):
        posted.update(json or {})
        return MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = fake_post

    tasks = [{"title": "Ship v2", "priority": "critical"}]
    events = [{"start": "9:00 AM", "title": "Team standup"}]

    with patch("httpx.AsyncClient", return_value=mock_client):
        await telegram_notify.send_morning_briefing(tasks, events)

    assert "Ship v2" in posted["text"]
    assert "Team standup" in posted["text"]
    assert "🔴" in posted["text"]
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/test_telegram.py -v 2>&1 | head -15
```

Expected: `ModuleNotFoundError: No module named 'telegram_notify'`

- [ ] **Step 3: Create `telegram_notify.py`**

```python
import os
import httpx

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

PRIORITY_EMOJI = {"critical": "🔴", "medium": "🟠", "low": "🔵"}


async def notify_task(title: str, priority: str = "medium", due: str = "", project: str = "") -> None:
    """Send a task notification to Telegram with priority color. Fire-and-forget."""
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return
    emoji = PRIORITY_EMOJI.get(priority, "🔵")
    msg = f"{emoji} {title}"
    if project:
        msg += f"\nProject: {project}"
    if due:
        msg += f"\nDue: {due}"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
                json={"chat_id": TELEGRAM_CHAT_ID, "text": msg},
            )
    except Exception as e:
        print(f"[Telegram] notify_task error: {e}")


async def send_morning_briefing(tasks: list, events: list) -> None:
    """Send morning briefing with today's events + open tasks."""
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return
    lines = ["☀️ Morning Briefing\n"]
    if events:
        lines.append("📅 Calendar:")
        for e in events[:5]:
            lines.append(f"  • {e.get('start', '')} — {e.get('title', '')}")
        lines.append("")
    if tasks:
        lines.append("📋 Open Tasks:")
        for t in tasks:
            emoji = PRIORITY_EMOJI.get(t.get("priority", "medium"), "🔵")
            lines.append(f"  {emoji} {t.get('title', '')}")
    else:
        lines.append("✅ No open tasks!")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
                json={"chat_id": TELEGRAM_CHAT_ID, "text": "\n".join(lines)},
            )
    except Exception as e:
        print(f"[Telegram] briefing error: {e}")
```

- [ ] **Step 4: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/test_telegram.py -v
```

Expected: 5/5 pass.

- [ ] **Step 5: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add telegram_notify.py tests/test_telegram.py && git commit -m "feat: telegram_notify.py — task notifications with priority emojis"
```

---

## Task 3: calendar_access.py

**Files:**
- Create: `calendar_access.py`
- Create: `tests/test_calendar.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_calendar.py`:

```python
import pytest
from datetime import datetime, date
from unittest.mock import patch, MagicMock


def test_parse_applescript_date_full():
    from calendar_access import _parse_applescript_date
    dt = _parse_applescript_date("Wednesday, March 18, 2026 at 2:00:00 PM")
    assert dt is not None
    assert dt.year == 2026
    assert dt.month == 3
    assert dt.day == 18
    assert dt.hour == 14
    assert dt.minute == 0


def test_parse_applescript_date_am():
    from calendar_access import _parse_applescript_date
    dt = _parse_applescript_date("Monday, April 7, 2026 at 9:30:00 AM")
    assert dt is not None
    assert dt.hour == 9
    assert dt.minute == 30


def test_parse_applescript_date_invalid():
    from calendar_access import _parse_applescript_date
    assert _parse_applescript_date("not a date") is None
    assert _parse_applescript_date("") is None


def test_format_events_for_context_empty():
    from calendar_access import format_events_for_context
    result = format_events_for_context([])
    assert result == "" or "no" in result.lower() or result == "No events today."


def test_format_events_for_context_with_events():
    from calendar_access import format_events_for_context
    events = [
        {"title": "Team standup", "start": "9:00 AM", "all_day": False, "calendar": "Work"},
        {"title": "Dentist", "start": "All day", "all_day": True, "calendar": "Personal"},
    ]
    result = format_events_for_context(events)
    assert "Team standup" in result
    assert "Dentist" in result


def test_format_schedule_summary_empty():
    from calendar_access import format_schedule_summary
    result = format_schedule_summary([])
    assert "clear" in result.lower() or "no" in result.lower() or "free" in result.lower()


def test_format_schedule_summary_one_event():
    from calendar_access import format_schedule_summary
    events = [{"title": "Board meeting", "start": "2:00 PM", "all_day": False}]
    result = format_schedule_summary(events)
    assert "1" in result or "one" in result.lower()


def test_format_schedule_summary_multiple():
    from calendar_access import format_schedule_summary
    events = [
        {"title": "Standup", "start": "9:00 AM", "all_day": False},
        {"title": "Lunch", "start": "12:00 PM", "all_day": False},
        {"title": "Review", "start": "3:00 PM", "all_day": False},
    ]
    result = format_schedule_summary(events)
    assert "3" in result


def test_get_todays_events_returns_list():
    from calendar_access import get_todays_events
    with patch("calendar_access._fetch_calendar_events", return_value=[]):
        with patch("calendar_access._get_calendar_names", return_value=["Work"]):
            # Reset cache so it calls the patched functions
            import calendar_access
            calendar_access._cache_date = None
            result = get_todays_events()
    assert isinstance(result, list)
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/test_calendar.py -v 2>&1 | head -15
```

Expected: `ModuleNotFoundError: No module named 'calendar_access'`

- [ ] **Step 3: Create `calendar_access.py`**

```python
import os
import re
import subprocess
import time
from datetime import datetime, date
from typing import Optional

CALENDAR_ACCOUNTS = os.getenv("CALENDAR_ACCOUNTS", "")

# In-memory cache
_cache_events: list[dict] = []
_cache_date: Optional[date] = None


def _ensure_calendar_running() -> None:
    """Launch Calendar.app in background if not already running."""
    script = 'tell application "Calendar" to launch'
    try:
        subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)
        time.sleep(2)
    except Exception:
        pass


def _get_calendar_names() -> list[str]:
    """Return calendar names from env var or auto-discover all calendars."""
    if CALENDAR_ACCOUNTS:
        return [c.strip() for c in CALENDAR_ACCOUNTS.split(",") if c.strip()]
    script = 'tell application "Calendar" to get name of every calendar'
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            raw = result.stdout.strip()
            # AppleScript returns comma-separated list: "Work, Personal, Family"
            return [n.strip() for n in raw.split(",") if n.strip()]
    except Exception:
        pass
    return []


def _parse_applescript_date(s: str) -> Optional[datetime]:
    """Parse AppleScript date string: 'Wednesday, March 18, 2026 at 2:00:00 PM'"""
    s = s.strip()
    if not s:
        return None
    # With weekday
    for fmt in (
        "%A, %B %d, %Y at %I:%M:%S %p",
        "%A, %B %d, %Y at %I:%M %p",
        "%B %d, %Y at %I:%M:%S %p",
        "%B %d, %Y at %I:%M %p",
    ):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _fetch_calendar_events(cal_name: str, timeout: int = 12) -> list[dict]:
    """Fetch today's events from a single calendar via AppleScript."""
    safe_name = cal_name.replace('"', '\\"')
    script = f'''tell application "Calendar"
  try
    set cal to calendar "{safe_name}"
    set dateList to start date of every event of cal
    set summaryList to summary of every event of cal
    set allDayList to allday event of every event of cal
    set output to ""
    repeat with i from 1 to count of dateList
      set output to output & ((item i of dateList) as string) & "|||" & (item i of summaryList) & "|||" & (item i of allDayList) & linefeed
    end repeat
    return output
  on error
    return ""
  end try
end tell'''
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=timeout
        )
        if result.returncode != 0 or not result.stdout.strip():
            return []
    except Exception as e:
        print(f"[Calendar] AppleScript error for '{cal_name}': {e}")
        return []

    today = datetime.now().date()
    events = []
    for line in result.stdout.strip().splitlines():
        parts = line.split("|||")
        if len(parts) < 3:
            continue
        date_str, title, all_day_str = parts[0], parts[1], parts[2].strip()
        start_dt = _parse_applescript_date(date_str)
        if start_dt is None:
            continue
        if start_dt.date() != today:
            continue
        all_day = all_day_str.lower() == "true"
        start_label = "All day" if all_day else start_dt.strftime("%-I:%M %p")
        events.append({
            "calendar": cal_name,
            "title": title.strip(),
            "start": start_label,
            "start_dt": start_dt,
            "all_day": all_day,
        })
    return events


def refresh_cache() -> None:
    """Refresh today's events from all calendars. Processes in batches of 2."""
    global _cache_events, _cache_date
    _ensure_calendar_running()
    names = _get_calendar_names()
    all_events: list[dict] = []
    # Process in batches of 2 — Calendar.app chokes on parallel osascript
    for i in range(0, len(names), 2):
        batch = names[i:i+2]
        for name in batch:
            try:
                events = _fetch_calendar_events(name)
                all_events.extend(events)
            except Exception as e:
                print(f"[Calendar] Error fetching '{name}': {e}")
    # Sort: all-day first, then by start time
    all_events.sort(key=lambda e: (not e["all_day"], e.get("start_dt") or datetime.min))
    _cache_events = all_events
    _cache_date = datetime.now().date()


def get_todays_events() -> list[dict]:
    """Return cached today's events, refreshing if stale (first call or new day)."""
    global _cache_date
    today = datetime.now().date()
    if _cache_date != today:
        refresh_cache()
    return _cache_events


def get_upcoming_events(hours: int = 4) -> list[dict]:
    """Return non-all-day events starting in the next N hours."""
    now = datetime.now()
    from datetime import timedelta
    cutoff = now + timedelta(hours=hours)
    events = get_todays_events()
    return [
        e for e in events
        if not e["all_day"]
        and e.get("start_dt") is not None
        and now <= e["start_dt"] <= cutoff
    ]


def format_events_for_context(events: list[dict]) -> str:
    """Return a text summary of events for the LLM system prompt."""
    if not events:
        return "No events today."
    lines = []
    for e in events:
        lines.append(f"• {e['start']} — {e['title']}")
    return "\n".join(lines)


def format_schedule_summary(events: list[dict]) -> str:
    """Return a voice-friendly schedule summary."""
    if not events:
        return "Your schedule is clear today, sir."
    n = len(events)
    return f"You have {n} event{'s' if n > 1 else ''} today, sir."
```

- [ ] **Step 4: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/test_calendar.py -v
```

Expected: all pass (the `get_todays_events` test mocks the subprocess calls).

- [ ] **Step 5: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add calendar_access.py tests/test_calendar.py && git commit -m "feat: calendar_access.py — Apple Calendar via AppleScript with caching"
```

---

## Task 4: mail_access.py

**Files:**
- Create: `mail_access.py`
- Create: `tests/test_mail.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_mail.py`:

```python
def test_short_sender_display_name():
    from mail_access import _short_sender
    assert _short_sender("John Doe <john@example.com>") == "John Doe"


def test_short_sender_plain_email():
    from mail_access import _short_sender
    assert _short_sender("jane@example.com") == "jane@example.com"


def test_short_sender_empty():
    from mail_access import _short_sender
    assert _short_sender("") == ""


def test_format_unread_summary_zero():
    from mail_access import format_unread_summary
    result = format_unread_summary({"total": 0, "accounts": {}})
    assert "clear" in result.lower() or "inbox" in result.lower() or "no" in result.lower()


def test_format_unread_summary_one():
    from mail_access import format_unread_summary
    result = format_unread_summary({"total": 1, "accounts": {"Gmail": 1}})
    assert "1" in result


def test_format_unread_summary_multiple_accounts():
    from mail_access import format_unread_summary
    result = format_unread_summary({"total": 5, "accounts": {"Gmail": 3, "Work": 2}})
    assert "5" in result


def test_format_messages_for_voice_empty():
    from mail_access import format_messages_for_voice
    result = format_messages_for_voice([])
    assert isinstance(result, str)


def test_format_messages_for_voice_one():
    from mail_access import format_messages_for_voice
    msgs = [{"sender": "Alice <alice@example.com>", "subject": "Hello there", "date": "", "read": False, "preview": ""}]
    result = format_messages_for_voice(msgs)
    assert "Alice" in result
    assert "Hello there" in result


def test_format_messages_for_voice_truncates():
    from mail_access import format_messages_for_voice
    msgs = [
        {"sender": f"Sender{i}", "subject": f"Subject {i}", "date": "", "read": False, "preview": ""}
        for i in range(10)
    ]
    result = format_messages_for_voice(msgs)
    # Should not list all 10 individually
    assert isinstance(result, str)
    assert len(result) < 500
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/test_mail.py -v 2>&1 | head -10
```

Expected: `ModuleNotFoundError: No module named 'mail_access'`

- [ ] **Step 3: Create `mail_access.py`**

```python
import subprocess
import time
from typing import Optional


def _ensure_mail_running() -> None:
    script = 'tell application "Mail" to launch'
    try:
        subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)
        time.sleep(1)
    except Exception:
        pass


def _run_mail_script(script: str, timeout: int = 20) -> Optional[str]:
    """Run an AppleScript against Mail.app. Returns stdout or None on error."""
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=timeout
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception as e:
        print(f"[Mail] AppleScript error: {e}")
    return None


def _short_sender(sender: str) -> str:
    """Extract display name from 'Name <email>' or return raw."""
    if "<" in sender and ">" in sender:
        return sender[:sender.index("<")].strip()
    return sender


def get_unread_count() -> dict:
    """Return {total: int, accounts: {name: count}}."""
    _ensure_mail_running()
    script = '''tell application "Mail"
  set total to count (messages of inbox whose read status is false)
  return total as string
end tell'''
    raw = _run_mail_script(script)
    try:
        total = int(raw or "0")
    except ValueError:
        total = 0
    return {"total": total, "accounts": {"Inbox": total}}


def get_recent_messages(count: int = 10) -> list[dict]:
    """Return list of recent message dicts: {sender, subject, date, read, preview}."""
    _ensure_mail_running()
    n = min(count, 20)
    script = f'''tell application "Mail"
  try
    set msgs to messages 1 through {n} of inbox
    set output to ""
    repeat with m in msgs
      set rs to read status of m as string
      set output to output & sender of m & "|||" & subject of m & "|||" & (date received of m as string) & "|||" & rs & linefeed
    end repeat
    return output
  on error
    return ""
  end try
end tell'''
    raw = _run_mail_script(script) or ""
    messages = []
    for line in raw.splitlines():
        parts = line.split("|||")
        if len(parts) < 4:
            continue
        sender, subject, date_str, read_str = parts[0], parts[1], parts[2], parts[3].strip()
        messages.append({
            "sender": sender.strip(),
            "subject": subject.strip(),
            "date": date_str.strip(),
            "read": read_str.lower() == "true",
            "preview": "",
        })
    return messages


def get_unread_messages(count: int = 10) -> list[dict]:
    """Return unread messages only."""
    return [m for m in get_recent_messages(count * 2) if not m["read"]][:count]


def search_mail(query: str, count: int = 10) -> list[dict]:
    """Search messages by subject or sender."""
    safe_query = query.replace('"', '\\"')
    script = f'''tell application "Mail"
  try
    set found to (messages of inbox whose subject contains "{safe_query}" or sender contains "{safe_query}")
    set msgs to items 1 through (count of found min {count}) of found
    set output to ""
    repeat with m in msgs
      set rs to read status of m as string
      set output to output & sender of m & "|||" & subject of m & "|||" & (date received of m as string) & "|||" & rs & linefeed
    end repeat
    return output
  on error
    return ""
  end try
end tell'''
    raw = _run_mail_script(script, timeout=25) or ""
    messages = []
    for line in raw.splitlines():
        parts = line.split("|||")
        if len(parts) < 4:
            continue
        sender, subject, date_str, read_str = parts[0], parts[1], parts[2], parts[3].strip()
        messages.append({
            "sender": sender.strip(),
            "subject": subject.strip(),
            "date": date_str.strip(),
            "read": read_str.lower() == "true",
            "preview": "",
        })
    return messages


def read_message(subject_match: str) -> dict:
    """Read full content of a message matching subject. Content truncated to 3000 chars."""
    safe = subject_match.replace('"', '\\"')
    script = f'''tell application "Mail"
  try
    set found to (first message of inbox whose subject contains "{safe}")
    set c to content of found
    if length of c > 3000 then set c to text 1 thru 3000 of c
    return sender of found & "|||" & subject of found & "|||" & (date received of found as string) & "|||" & c
  on error
    return ""
  end try
end tell'''
    raw = _run_mail_script(script, timeout=30) or ""
    parts = raw.split("|||", 3)
    if len(parts) < 4:
        return {"sender": "", "subject": "", "date": "", "content": ""}
    return {
        "sender": parts[0].strip(),
        "subject": parts[1].strip(),
        "date": parts[2].strip(),
        "content": parts[3].strip(),
    }


def format_unread_summary(unread: dict) -> str:
    """Voice-friendly unread count: 'Inbox is clear, sir.' or 'You have N unread messages.'"""
    total = unread.get("total", 0)
    if total == 0:
        return "Inbox is clear, sir."
    accounts = unread.get("accounts", {})
    if len(accounts) <= 1:
        return f"You have {total} unread message{'s' if total > 1 else ''}, sir."
    parts = ", ".join(f"{name} {cnt}" for name, cnt in accounts.items() if cnt > 0)
    return f"You have {total} unread messages: {parts}, sir."


def format_messages_for_voice(messages: list[dict]) -> str:
    """Voice-friendly list of messages, max 3."""
    if not messages:
        return "No messages, sir."
    shown = messages[:3]
    parts = []
    for m in shown:
        name = _short_sender(m["sender"])
        parts.append(f"{name}: {m['subject']}")
    result = ". ".join(parts)
    if len(messages) > 3:
        result += f", and {len(messages) - 3} more"
    return result + "."
```

- [ ] **Step 4: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/test_mail.py -v
```

Expected: all pass.

- [ ] **Step 5: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add mail_access.py tests/test_mail.py && git commit -m "feat: mail_access.py — Apple Mail read-only via AppleScript"
```

---

## Task 5: notes_access.py

**Files:**
- Create: `notes_access.py`
- Create: `tests/test_notes.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_notes.py`:

```python
def test_body_to_html_plain_text():
    from notes_access import _body_to_html
    result = _body_to_html("Hello world")
    assert "Hello world" in result
    assert "<div>" in result or "<p>" in result


def test_body_to_html_header():
    from notes_access import _body_to_html
    result = _body_to_html("# Meeting Notes")
    assert "<h2>Meeting Notes</h2>" in result


def test_body_to_html_bullet():
    from notes_access import _body_to_html
    result = _body_to_html("- Buy milk")
    assert "Buy milk" in result
    assert "<li>" in result


def test_body_to_html_checkbox():
    from notes_access import _body_to_html
    result = _body_to_html("- [ ] finish report")
    # Should produce some checkbox-like HTML
    assert "finish report" in result
    assert 'type="checkbox"' in result or "checkbox" in result


def test_body_to_html_blank_line():
    from notes_access import _body_to_html
    result = _body_to_html("line one\n\nline two")
    assert "<br" in result or "line one" in result


def test_body_to_html_multiline():
    from notes_access import _body_to_html
    result = _body_to_html("# Title\n- item 1\n- [ ] task\nPlain text")
    assert "Title" in result
    assert "item 1" in result
    assert "task" in result
    assert "Plain text" in result
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/test_notes.py -v 2>&1 | head -10
```

Expected: `ModuleNotFoundError: No module named 'notes_access'`

- [ ] **Step 3: Create `notes_access.py`**

```python
import re
import subprocess
import time
from typing import Optional


def _ensure_notes_running() -> None:
    script = 'tell application "Notes" to launch'
    try:
        subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)
        time.sleep(1)
    except Exception:
        pass


def _run_notes_script(script: str, timeout: int = 20) -> Optional[str]:
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=timeout
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception as e:
        print(f"[Notes] AppleScript error: {e}")
    return None


def _body_to_html(body: str) -> str:
    """Convert plain text body to Apple Notes HTML format."""
    lines = body.split("\n")
    html_lines = []
    for line in lines:
        if not line.strip():
            html_lines.append("<br>")
        elif re.match(r"^- \[ \] ", line):
            text = line[6:]
            html_lines.append(
                f'<ul class="Apple-dash-list"><li><input type="checkbox">&nbsp;{text}</li></ul>'
            )
        elif re.match(r"^- ", line):
            text = line[2:]
            html_lines.append(f'<ul class="Apple-dash-list"><li>{text}</li></ul>')
        elif re.match(r"^# ", line):
            text = line[2:]
            html_lines.append(f"<h2>{text}</h2>")
        else:
            html_lines.append(f"<div>{line}</div>")
    return "\n".join(html_lines)


def get_recent_notes(count: int = 10) -> list[dict]:
    """Return list of recent note dicts: {title, date, folder}."""
    _ensure_notes_running()
    n = min(count, 20)
    script = f'''tell application "Notes"
  try
    set allNotes to notes of default account
    set noteCount to count of allNotes
    set limit to {n} min noteCount
    set output to ""
    repeat with i from 1 to limit
      set n to item i of allNotes
      set output to output & name of n & "|||" & (modification date of n as string) & "|||" & name of container of n & linefeed
    end repeat
    return output
  on error
    return ""
  end try
end tell'''
    raw = _run_notes_script(script) or ""
    notes = []
    for line in raw.splitlines():
        parts = line.split("|||")
        if len(parts) >= 3:
            notes.append({
                "title": parts[0].strip(),
                "date": parts[1].strip(),
                "folder": parts[2].strip(),
            })
    return notes


def read_note(title_match: str) -> dict:
    """Read note body matching title. Content truncated to 3000 chars."""
    safe = title_match.replace('"', '\\"')
    script = f'''tell application "Notes"
  try
    set found to (first note whose name contains "{safe}")
    set b to body of found
    if length of b > 3000 then set b to text 1 thru 3000 of b
    return name of found & "|||" & b
  on error
    return ""
  end try
end tell'''
    raw = _run_notes_script(script, timeout=25) or ""
    parts = raw.split("|||", 1)
    if len(parts) < 2:
        return {"title": "", "body": ""}
    # Strip HTML tags from body for voice reading
    body = re.sub(r"<[^>]+>", "", parts[1]).strip()
    return {"title": parts[0].strip(), "body": body[:3000]}


def search_notes_apple(query: str, count: int = 5) -> list[dict]:
    """Search notes by title or body content."""
    safe = query.replace('"', '\\"')
    script = f'''tell application "Notes"
  try
    set found to (notes whose name contains "{safe}" or body contains "{safe}")
    set limit to {count} min (count of found)
    set output to ""
    repeat with i from 1 to limit
      set n to item i of found
      set output to output & name of n & "|||" & (modification date of n as string) & linefeed
    end repeat
    return output
  on error
    return ""
  end try
end tell'''
    raw = _run_notes_script(script, timeout=25) or ""
    notes = []
    for line in raw.splitlines():
        parts = line.split("|||")
        if len(parts) >= 2:
            notes.append({"title": parts[0].strip(), "date": parts[1].strip()})
    return notes


def create_apple_note(title: str, body: str, folder: str = "Notes") -> bool:
    """Create an Apple Note with HTML-formatted body. Returns True on success."""
    _ensure_notes_running()
    html_body = _body_to_html(body)
    safe_title = title.replace('"', '\\"')
    safe_folder = folder.replace('"', '\\"')
    safe_body = html_body.replace("\\", "\\\\").replace('"', '\\"')
    script = f'''tell application "Notes"
  try
    tell account "iCloud"
      tell folder "{safe_folder}"
        make new note with properties {{name:"{safe_title}", body:"{safe_body}"}}
      end tell
    end tell
    return "ok"
  on error
    tell default account
      make new note with properties {{name:"{safe_title}", body:"{safe_body}"}}
    end tell
    return "ok"
  end try
end tell'''
    raw = _run_notes_script(script, timeout=20) or ""
    return "ok" in raw.lower()


def get_note_folders() -> list[str]:
    """Return list of folder names in Notes."""
    _ensure_notes_running()
    script = '''tell application "Notes"
  try
    return name of every folder of default account
  on error
    return ""
  end try
end tell'''
    raw = _run_notes_script(script) or ""
    if not raw:
        return []
    return [f.strip() for f in raw.split(",") if f.strip()]
```

- [ ] **Step 4: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/test_notes.py -v
```

Expected: all pass.

- [ ] **Step 5: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add notes_access.py tests/test_notes.py && git commit -m "feat: notes_access.py — Apple Notes read/create via AppleScript"
```

---

## Task 6: actions.py

**Files:**
- Create: `actions.py`
- Create: `tests/test_actions.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_actions.py`:

```python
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
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/test_actions.py -v 2>&1 | head -10
```

Expected: `ModuleNotFoundError: No module named 'actions'`

- [ ] **Step 3: Create `actions.py`**

```python
import subprocess
from typing import Optional


def open_app(app_name: str) -> dict:
    """Open any macOS application by name. Returns {success, confirmation}."""
    script = f'tell application "{app_name.replace(chr(34), chr(92)+chr(34))}" to activate'
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            return {"success": True, "confirmation": f"Opening {app_name}, sir."}
        return {"success": False, "confirmation": f"Couldn't open {app_name}, sir."}
    except Exception as e:
        print(f"[Actions] open_app error: {e}")
        return {"success": False, "confirmation": f"Failed to open {app_name}, sir."}


def open_browser(url: str, browser: str = "chrome") -> dict:
    """Open a URL in Chrome (default) or Firefox."""
    app = "Google Chrome" if browser == "chrome" else "Firefox"
    safe_url = url.replace('"', '\\"')
    script = f'''tell application "{app}"
  activate
  if (count of windows) = 0 then
    make new window
  end if
  set URL of active tab of front window to "{safe_url}"
end tell'''
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=15
        )
        if result.returncode == 0:
            return {"success": True, "confirmation": f"Opening {url} in {app}, sir."}
        # Fallback: try open command
        subprocess.run(["open", url], timeout=5)
        return {"success": True, "confirmation": f"Opening {url}, sir."}
    except Exception as e:
        print(f"[Actions] open_browser error: {e}")
        return {"success": False, "confirmation": f"Couldn't open the browser, sir."}


def open_terminal(command: str = "") -> dict:
    """Open Terminal.app, optionally running a command."""
    if command:
        safe_cmd = command.replace('"', '\\"')
        script = f'''tell application "Terminal"
  activate
  do script "{safe_cmd}"
end tell'''
    else:
        script = 'tell application "Terminal" to activate'
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            msg = f"Terminal opened with: {command}" if command else "Terminal opened, sir."
            return {"success": True, "confirmation": msg}
        return {"success": False, "confirmation": "Couldn't open Terminal, sir."}
    except Exception as e:
        print(f"[Actions] open_terminal error: {e}")
        return {"success": False, "confirmation": "Terminal error, sir."}


def get_chrome_tab_info() -> dict:
    """Return {title, url} of the active Chrome tab."""
    script = '''tell application "Google Chrome"
  try
    set t to title of active tab of front window
    set u to URL of active tab of front window
    return t & "|||" & u
  on error
    return ""
  end try
end tell'''
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0 and "|||" in result.stdout:
            parts = result.stdout.strip().split("|||", 1)
            return {"title": parts[0].strip(), "url": parts[1].strip()}
    except Exception as e:
        print(f"[Actions] get_chrome_tab_info error: {e}")
    return {"title": "", "url": ""}


def take_screenshot() -> bytes:
    """Capture the screen and return PNG bytes."""
    try:
        result = subprocess.run(
            ["screencapture", "-x", "-t", "png", "-"],
            capture_output=True, timeout=10
        )
        if result.returncode == 0:
            return result.stdout
    except Exception as e:
        print(f"[Actions] take_screenshot error: {e}")
    return b""
```

- [ ] **Step 4: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/test_actions.py -v
```

Expected: all pass.

- [ ] **Step 5: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add actions.py tests/test_actions.py && git commit -m "feat: actions.py — open_browser, open_app, open_terminal, screenshot"
```

---

## Task 7: server.py — action tag extraction + fast detection

**Files:**
- Modify: `server.py` (append after the existing utility functions, before API clients section)
- Create: `tests/test_server_actions.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_server_actions.py`:

```python
import os
os.environ.setdefault("JARVIS_DB_PATH", ":memory:")
os.environ.setdefault("ANTHROPIC_API_KEY", "test")
os.environ.setdefault("GROQ_API_KEY", "test")
os.environ.setdefault("ELEVENLABS_API_KEY", "test")

import server


# ── Action tag extraction ─────────────────────────────────────────────────────

def test_extract_action_browse():
    clean, action = server.extract_action(
        "Opening Chrome now, sir. [ACTION:BROWSE] https://example.com"
    )
    assert clean == "Opening Chrome now, sir."
    assert action is not None
    assert action["action"] == "BROWSE"
    assert action["payload"] == "https://example.com"


def test_extract_action_add_task():
    clean, action = server.extract_action(
        "Done. [ACTION:ADD_TASK] critical ||| Fix login bug ||| Users can't log in ||| 2026-05-01"
    )
    assert "Done." in clean
    assert action["action"] == "ADD_TASK"
    assert "critical" in action["payload"]


def test_extract_action_remember():
    clean, action = server.extract_action(
        "Noted, sir. [ACTION:REMEMBER] User prefers TypeScript over JavaScript")
    assert action["action"] == "REMEMBER"
    assert "TypeScript" in action["payload"]


def test_extract_action_none():
    clean, action = server.extract_action("Just a normal response, sir.")
    assert clean == "Just a normal response, sir."
    assert action is None


def test_extract_action_open_app():
    clean, action = server.extract_action("Right away, sir. [ACTION:OPEN_APP] Spotify")
    assert action["action"] == "OPEN_APP"
    assert action["payload"] == "Spotify"


def test_extract_action_complete_task():
    clean, action = server.extract_action("Done. [ACTION:COMPLETE_TASK] 42")
    assert action["action"] == "COMPLETE_TASK"
    assert action["payload"] == "42"


# ── Fast action detection ─────────────────────────────────────────────────────

def test_fast_detect_calendar():
    result = server.detect_action_fast("what's on my calendar today")
    assert result is not None
    assert result["action"] == "CALENDAR_QUERY"


def test_fast_detect_schedule():
    result = server.detect_action_fast("show me my schedule")
    assert result is not None
    assert result["action"] == "CALENDAR_QUERY"


def test_fast_detect_mail():
    result = server.detect_action_fast("check my email")
    assert result is not None
    assert result["action"] == "MAIL_QUERY"


def test_fast_detect_tasks():
    result = server.detect_action_fast("what are my tasks")
    assert result is not None
    assert result["action"] == "TASK_QUERY"


def test_fast_detect_usage():
    result = server.detect_action_fast("what's the api cost")
    assert result is not None
    assert result["action"] == "USAGE_QUERY"


def test_fast_detect_open_spotify():
    result = server.detect_action_fast("open spotify")
    assert result is not None
    assert result["action"] == "OPEN_APP"
    assert result["payload"] == "spotify"


def test_fast_detect_open_chrome():
    result = server.detect_action_fast("open chrome")
    assert result is not None
    assert result["action"] == "OPEN_APP"
    assert result["payload"] == "chrome"


def test_fast_detect_none_long_text():
    long = " ".join(["word"] * 26)
    assert server.detect_action_fast(long) is None


def test_fast_detect_none_no_match():
    assert server.detect_action_fast("tell me about quantum physics") is None
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/test_server_actions.py -v 2>&1 | head -15
```

Expected: `AttributeError: module 'server' has no attribute 'extract_action'`

- [ ] **Step 3: Append to server.py (after the utility functions section, before `# ── API clients`)**

Find the comment `# ── API clients` in server.py and insert the following BEFORE it:

```python
# ── Action tag system ─────────────────────────────────────────────────────────

ACTION_TAGS = (
    "BUILD", "BROWSE", "RESEARCH", "OPEN_TERMINAL", "PROMPT_PROJECT",
    "RUN_SKILL", "ADD_TASK", "ADD_NOTE", "COMPLETE_TASK", "REMEMBER",
    "CREATE_NOTE", "READ_NOTE", "SCREEN", "OPEN_APP", "TELEGRAM",
    "CREATE_VIDEO", "OPEN_CALENDAR", "SCHEDULE_EVENT",
)

_ACTION_PATTERN = re.compile(
    r'\[ACTION:(' + '|'.join(ACTION_TAGS) + r')\]\s*(.*?)$',
    re.DOTALL,
)


def extract_action(text: str) -> tuple[str, dict | None]:
    """Extract [ACTION:TAG] payload from LLM response.

    Returns (clean_text_for_tts, action_dict_or_None).
    action_dict has keys: action (str), payload (str).
    clean_text is everything before the tag.
    """
    m = _ACTION_PATTERN.search(text)
    if not m:
        return text, None
    clean = text[:m.start()].strip()
    return clean, {"action": m.group(1), "payload": m.group(2).strip()}


# ── Fast action detection ─────────────────────────────────────────────────────

def detect_action_fast(text: str) -> dict | None:
    """Keyword-based detection for obvious voice commands. No LLM needed.

    Only processes messages ≤25 words. Returns action dict or None to fall through to LLM.
    """
    words = text.split()
    if len(words) > 25:
        return None
    t = text.lower()

    # Calendar / schedule
    if any(k in t for k in (
        "my calendar", "my schedule", "my meetings", "what's on today",
        "what do i have today", "open calendar", "show me my schedule",
        "any meetings", "today's events",
    )):
        return {"action": "CALENDAR_QUERY"}

    # Mail / email
    if any(k in t for k in (
        "check my email", "any new emails", "unread mail", "check email",
        "my inbox", "new messages", "any emails",
    )):
        return {"action": "MAIL_QUERY"}

    # Tasks
    if any(k in t for k in (
        "my tasks", "my to do", "open tasks", "what are my tasks",
        "show tasks", "task list",
    )):
        return {"action": "TASK_QUERY"}

    # Usage / cost
    if any(k in t for k in (
        "api cost", "token usage", "what's the cost", "api usage",
        "how much have", "usage today",
    )):
        return {"action": "USAGE_QUERY"}

    # Open specific apps
    for app in (
        "spotify", "chrome", "finder", "messages", "calendar",
        "mail", "notes", "terminal", "safari", "slack",
        "notion", "figma", "vs code", "xcode",
    ):
        if f"open {app}" in t:
            return {"action": "OPEN_APP", "payload": app}

    return None
```

- [ ] **Step 4: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/test_server_actions.py -v
```

Expected: all pass.

- [ ] **Step 5: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/ -v 2>&1 | tail -5
```

Expected: all pass (30 existing + new action tests).

- [ ] **Step 6: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add server.py tests/test_server_actions.py && git commit -m "feat: server action tags — extract_action() and detect_action_fast()"
```

---

## Task 8: server.py — calendar + mail context in cache + system prompt

**Files:**
- Modify: `server.py` (update `_ContextCache` dataclass, update `_refresh_context_loop`, update `generate_response`)

No new tests needed — the existing 30 tests cover the affected code paths. We verify by import check.

- [ ] **Step 1: Update `_ContextCache` dataclass**

In `server.py`, find the `_ContextCache` dataclass definition:
```python
@dataclass
class _ContextCache:
    weather: str = ""
    screen: str = ""
```

Replace it with:
```python
@dataclass
class _ContextCache:
    weather: str = ""
    screen: str = ""
    calendar: str = ""
    mail: str = ""
```

- [ ] **Step 2: Update `_refresh_context_loop` to fetch calendar + mail**

In `server.py`, find `_refresh_context_loop`. After the existing `screen` fetch block (which ends with `except Exception: pass` and the `print` line), add:

```python
        # Calendar context
        try:
            from calendar_access import get_todays_events, format_events_for_context
            events = await asyncio.get_event_loop().run_in_executor(None, get_todays_events)
            context_cache.calendar = format_events_for_context(events)
        except Exception as e:
            print(f"[ctx] calendar refresh error: {e}")

        # Mail context
        try:
            from mail_access import get_unread_count, format_unread_summary
            unread = await asyncio.get_event_loop().run_in_executor(None, get_unread_count)
            context_cache.mail = format_unread_summary(unread)
        except Exception as e:
            print(f"[ctx] mail refresh error: {e}")
```

**Important:** `_refresh_context_loop` runs in a daemon thread, not an async context. Replace `await asyncio.get_event_loop().run_in_executor(...)` with direct synchronous calls:

```python
        # Calendar context
        try:
            from calendar_access import get_todays_events, format_events_for_context
            events = get_todays_events()
            context_cache.calendar = format_events_for_context(events)
        except Exception as e:
            print(f"[ctx] calendar refresh error: {e}")

        # Mail context
        try:
            from mail_access import get_unread_count, format_unread_summary
            unread = get_unread_count()
            context_cache.mail = format_unread_summary(unread)
        except Exception as e:
            print(f"[ctx] mail refresh error: {e}")
```

- [ ] **Step 3: Update `generate_response` to pass calendar + mail to system prompt**

In `server.py`, find the `generate_response` function. Find the `.format()` call on `JARVIS_SYSTEM_PROMPT`:

```python
        JARVIS_SYSTEM_PROMPT.format(
            user_name=USER_NAME,
            current_time=now_str,
            weather_info=context_cache.weather or "unavailable",
            screen_context=context_cache.screen or "unknown",
            calendar_context="",   # Phase 2
            mail_context="",       # Phase 2
            active_tasks=format_tasks_for_voice(await asyncio.to_thread(get_open_tasks)),
            dispatch_context="",   # Phase 2
            known_projects="",     # Phase 2
        )
```

Replace `calendar_context=""` and `mail_context=""` with live values:

```python
        JARVIS_SYSTEM_PROMPT.format(
            user_name=USER_NAME,
            current_time=now_str,
            weather_info=context_cache.weather or "unavailable",
            screen_context=context_cache.screen or "unknown",
            calendar_context=context_cache.calendar or "Not loaded yet.",
            mail_context=context_cache.mail or "Not loaded yet.",
            active_tasks=format_tasks_for_voice(await asyncio.to_thread(get_open_tasks)),
            dispatch_context="",   # Phase 2b
            known_projects="",     # Phase 2b
        )
```

- [ ] **Step 4: Verify imports and test suite**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -c "import server; print('Context cache OK')" && python -m pytest tests/ -v 2>&1 | tail -5
```

Expected: `Context cache OK` and all tests pass.

- [ ] **Step 5: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add server.py && git commit -m "feat: server context cache — live calendar + mail in LLM system prompt"
```

---

## Task 9: server.py — action dispatch + _handle_message wiring

**Files:**
- Modify: `server.py` (add imports at top, add `_dispatch_action`, `_handle_fast_action`, update `_handle_message`)

- [ ] **Step 1: Add module imports at top of server.py**

Find the memory imports block in server.py:
```python
from memory import (
    build_memory_context,
    extract_memories,
    get_open_tasks,
    format_tasks_for_voice,
)
```

Add two more imports below it:
```python
from memory import (
    build_memory_context,
    extract_memories,
    get_open_tasks,
    format_tasks_for_voice,
    create_task,
    complete_task,
    create_note,
    remember,
)
```

Also add at the top of server.py (in the imports section, after `from dotenv import load_dotenv`):
```python
from telegram_notify import notify_task as _telegram_notify_task
```

- [ ] **Step 2: Add `_handle_fast_action` function to server.py**

Append after the `_fire_and_forget` helper (or before the `SessionState` dataclass):

```python
# ── Fast action handler ───────────────────────────────────────────────────────

async def _handle_fast_action(ws: WebSocket, action: dict) -> bool:
    """Handle fast-path actions from detect_action_fast. Returns True if handled."""
    tag = action.get("action", "")

    if tag == "CALENDAR_QUERY":
        try:
            from calendar_access import get_todays_events, format_schedule_summary
            events = await asyncio.to_thread(get_todays_events)
            speech = format_schedule_summary(events)
        except Exception:
            speech = "Calendar isn't responding at the moment, sir."
        await speak_chunked(ws, speech)
        await ws.send_json({"type": "status", "state": "idle"})
        return True

    elif tag == "MAIL_QUERY":
        try:
            from mail_access import get_unread_count, format_unread_summary
            unread = await asyncio.to_thread(get_unread_count)
            speech = format_unread_summary(unread)
        except Exception:
            speech = "Mail isn't responding at the moment, sir."
        await speak_chunked(ws, speech)
        await ws.send_json({"type": "status", "state": "idle"})
        return True

    elif tag == "TASK_QUERY":
        tasks = await asyncio.to_thread(get_open_tasks)
        speech = format_tasks_for_voice(tasks)
        await speak_chunked(ws, speech)
        await ws.send_json({"type": "status", "state": "idle"})
        return True

    elif tag == "USAGE_QUERY":
        records = _read_usage_log()
        today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        summary = _summarize_usage(records, today_start)
        cost = summary["cost_usd"]
        inp = summary["input_tokens"]
        out = summary["output_tokens"]
        speech = f"Today's API usage: {inp:,} input and {out:,} output tokens, costing ${cost:.4f} USD, sir."
        await speak_chunked(ws, speech)
        await ws.send_json({"type": "status", "state": "idle"})
        return True

    elif tag == "OPEN_APP":
        payload = action.get("payload", "")
        try:
            from actions import open_app
            result = await asyncio.to_thread(open_app, payload.title())
            speech = result.get("confirmation", f"Opening {payload}, sir.")
        except Exception:
            speech = f"Opening {payload}, sir."
        await speak_chunked(ws, speech)
        await ws.send_json({"type": "status", "state": "idle"})
        return True

    return False
```

- [ ] **Step 3: Add `_dispatch_action` function to server.py**

Append after `_handle_fast_action`:

```python
# ── Action dispatcher ─────────────────────────────────────────────────────────

async def _dispatch_action(ws: WebSocket, action: dict) -> None:
    """Dispatch a parsed [ACTION:TAG] payload after TTS delivery."""
    tag = action.get("action", "")
    payload = action.get("payload", "")

    try:
        if tag == "ADD_TASK":
            parts = [p.strip() for p in payload.split("|||")]
            priority = parts[0] if parts else "medium"
            title = parts[1] if len(parts) > 1 else payload
            description = parts[2] if len(parts) > 2 else ""
            due_date = parts[3] if len(parts) > 3 else ""
            await asyncio.to_thread(
                create_task, title, description, priority, due_date, "", "", []
            )
            _fire_and_forget(_telegram_notify_task(title, priority=priority, due=due_date))
            await ws.send_json({"type": "action_queued", "action": "ADD_TASK", "target": title})

        elif tag == "ADD_NOTE":
            parts = [p.strip() for p in payload.split("|||", 1)]
            topic = parts[0] if parts else ""
            content = parts[1] if len(parts) > 1 else payload
            await asyncio.to_thread(create_note, content, topic=topic)
            await ws.send_json({"type": "action_queued", "action": "ADD_NOTE", "target": topic})

        elif tag == "COMPLETE_TASK":
            try:
                task_id = int(payload.strip())
                await asyncio.to_thread(complete_task, task_id)
                await ws.send_json({"type": "action_queued", "action": "COMPLETE_TASK", "target": str(task_id)})
            except (ValueError, Exception) as e:
                print(f"[Dispatch] COMPLETE_TASK error: {e}")

        elif tag == "REMEMBER":
            await asyncio.to_thread(remember, payload)
            await ws.send_json({"type": "action_queued", "action": "REMEMBER", "target": payload[:60]})

        elif tag == "BROWSE":
            from actions import open_browser
            await asyncio.to_thread(open_browser, payload)
            await ws.send_json({"type": "action_queued", "action": "BROWSE", "target": payload})

        elif tag == "OPEN_APP":
            from actions import open_app
            await asyncio.to_thread(open_app, payload)
            await ws.send_json({"type": "action_queued", "action": "OPEN_APP", "target": payload})

        elif tag == "OPEN_CALENDAR":
            from actions import open_app
            await asyncio.to_thread(open_app, "Calendar")
            await ws.send_json({"type": "action_queued", "action": "OPEN_CALENDAR", "target": "Calendar"})

        elif tag == "OPEN_TERMINAL":
            from actions import open_terminal
            await asyncio.to_thread(open_terminal)
            await ws.send_json({"type": "action_queued", "action": "OPEN_TERMINAL", "target": ""})

        elif tag == "CREATE_NOTE":
            parts = [p.strip() for p in payload.split("|||", 1)]
            title = parts[0] if parts else ""
            body = parts[1] if len(parts) > 1 else ""
            from notes_access import create_apple_note
            await asyncio.to_thread(create_apple_note, title, body)
            await ws.send_json({"type": "action_queued", "action": "CREATE_NOTE", "target": title})

        elif tag == "TELEGRAM":
            parts = [p.strip() for p in payload.split("|||", 1)]
            priority = parts[0] if parts else "medium"
            msg = parts[1] if len(parts) > 1 else payload
            _fire_and_forget(_telegram_notify_task(msg, priority=priority))

        else:
            print(f"[Dispatch] Unhandled action tag: {tag}")

    except Exception as e:
        print(f"[Dispatch] {tag} error: {e}")
```

- [ ] **Step 4: Update `_handle_message` to use extract_action + fast detection + dispatch**

In `server.py`, find `_handle_message`. The current flow is:
1. echo filter
2. STT corrections
3. send thinking
4. try/finally block with generate_response → speak_chunked → session updates

Replace with the updated flow:

```python
async def _handle_message(websocket: WebSocket, session: SessionState, text: str):
    """Process one user message: echo-filter → fast-path → LLM → TTS → action dispatch → memory."""
    # Echo filter
    if is_echo(text, session.last_response):
        print(f"[WS] Echo discarded: {text[:60]}")
        return

    # STT corrections
    text = apply_stt_corrections(text)
    print(f"[WS] User: {text}")

    # Signal thinking
    await websocket.send_json({"type": "status", "state": "thinking"})

    # Fast-path: handle obvious commands without calling LLM
    fast_action = detect_action_fast(text)
    if fast_action:
        handled = await _handle_fast_action(websocket, fast_action)
        if handled:
            return

    try:
        # Generate LLM response
        response = await generate_response(
            text,
            session.history,
            session.last_response,
            session.session_summary,
        )

        # Extract action tag before stripping markdown
        speech_text_raw, action = extract_action(response)
        print(f"[WS] JARVIS: {speech_text_raw[:80] + ('...' if len(speech_text_raw) > 80 else '')}")
        if action:
            print(f"[WS] Action: {action['action']} — {action['payload'][:60]}")

        # Strip markdown for TTS
        speech_text = strip_markdown(speech_text_raw)

        # Deliver speech
        await speak_chunked(websocket, speech_text, full_text_for_ui=response)

        # Dispatch action after speech (fire-and-forget)
        if action:
            _fire_and_forget(_dispatch_action(websocket, action))

        # Update session state
        session.history.append({"role": "user", "content": text})
        session.history.append({"role": "assistant", "content": response})
        if len(session.history) > 60:
            session.history = session.history[-60:]
        session.last_response = response
        session.turn_count += 1

        # Rolling session summary every 5 turns when history is large
        if session.turn_count % 5 == 0 and len(session.history) > 20:
            _fire_and_forget(_update_session_summary(session))

        # Extract memories asynchronously
        if len(text) > 15 and anthropic_client:
            _fire_and_forget(extract_memories(text, response, anthropic_client))

    finally:
        await websocket.send_json({"type": "status", "state": "idle"})
```

- [ ] **Step 5: Verify server imports**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -c "import server; print('Dispatch OK')"
```

Expected: `Dispatch OK`

- [ ] **Step 6: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/ -v 2>&1 | tail -10
```

Expected: all tests pass.

- [ ] **Step 7: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add server.py && git commit -m "feat: server action dispatch — _handle_fast_action, _dispatch_action, wired into _handle_message"
```

---

## Task 10: server.py — briefing greeting on WebSocket connect

**Files:**
- Modify: `server.py` (add `_last_connection_time`, `_send_briefing`, update `websocket_voice`)

- [ ] **Step 1: Add briefing support to server.py**

Find the `_SESSION_START = time.time()` line in server.py. Directly after it, add:

```python
_last_connection_time: float = 0.0
```

- [ ] **Step 2: Add `_send_briefing` function**

Append after `_fire_and_forget` (or just before `_handle_fast_action`):

```python
# ── WebSocket briefing ────────────────────────────────────────────────────────

async def _send_briefing(ws: WebSocket) -> None:
    """Send a time-of-day greeting with weather + critical tasks on connect."""
    try:
        hour = datetime.now().hour
        if hour < 12:
            greeting = "Good morning, sir."
        elif hour < 17:
            greeting = "Good afternoon, sir."
        else:
            greeting = "Good evening, sir."

        parts = [greeting]
        if context_cache.weather:
            parts.append(f"It's {context_cache.weather}.")

        tasks = await asyncio.to_thread(get_open_tasks)
        critical = [t for t in tasks if t.get("priority") == "critical"]
        if critical:
            n = len(critical)
            parts.append(
                f"You have {n} critical task{'s' if n > 1 else ''} pending, sir."
            )

        speech = " ".join(parts)
        await ws.send_json({"type": "status", "state": "thinking"})
        await speak_chunked(ws, speech)
        await ws.send_json({"type": "status", "state": "idle"})
    except Exception as e:
        print(f"[WS] Briefing error: {e}")
```

- [ ] **Step 3: Update `websocket_voice` to send briefing on connect**

In `server.py`, find `websocket_voice`:

```python
@app.websocket("/ws/voice")
async def websocket_voice(websocket: WebSocket):
    await websocket.accept()
    session = SessionState()
    print("[WS] Client connected")
```

Replace with:

```python
@app.websocket("/ws/voice")
async def websocket_voice(websocket: WebSocket):
    global _last_connection_time
    await websocket.accept()
    session = SessionState()
    print("[WS] Client connected")

    # Send briefing greeting if more than 60 seconds since last connection
    now = time.time()
    if now - _last_connection_time > 60:
        _fire_and_forget(_send_briefing(websocket))
    _last_connection_time = now
```

- [ ] **Step 4: Verify server starts**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -c "import server; print('Briefing OK')"
```

Expected: `Briefing OK`

- [ ] **Step 5: Run full test suite**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/ -v 2>&1 | tail -10
```

Expected: all tests pass.

- [ ] **Step 6: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add server.py && git commit -m "feat: WebSocket briefing — time-of-day greeting with weather + critical tasks on connect"
```

---

## Task 11: Smoke test Phase 2a

**Files:**
- None (verification only)

- [ ] **Step 1: Run full Python test suite**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -m pytest tests/ -v
```

Expected: all tests pass (30 original + new Phase 2a tests).

- [ ] **Step 2: Verify server starts**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python server.py &
sleep 3
curl -sk https://localhost:8340/api/health
kill %1
```

Expected: `{"status":"online","name":"JARVIS","version":"0.2.0"}`

- [ ] **Step 3: Verify module imports**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python -c "
import telegram_notify
import calendar_access
import mail_access
import notes_access
import actions
import server
print('All Phase 2a modules OK')
"
```

Expected: `All Phase 2a modules OK`

- [ ] **Step 4: Commit final state**

```bash
cd /Users/shrikant.aher/jarvis && git add -A && git status && git commit -m "feat: Phase 2a complete — macOS integrations + action tags operational" --allow-empty
```

---

## Post-Build: Phase 2b Preview

Phase 2b will add:
- `browser.py` — Playwright Chromium (visible), DuckDuckGo search, page text extraction, screenshots
- `work_mode.py` — Persistent `claude -p` sessions, WorkSession class
- `planner.py` — Interactive task planner with smart questions
- `settings.ts` — Frontend settings panel with API key management, status dots, first-time wizard
- Computer Use API integration in server.py for screen control actions
