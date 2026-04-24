import os
import re
import subprocess
import time
from datetime import datetime, date, timedelta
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
