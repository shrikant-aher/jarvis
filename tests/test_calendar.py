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
            with patch("calendar_access._ensure_calendar_running"):
                # Reset cache so it calls the patched functions
                import calendar_access
                calendar_access._cache_date = None
                result = get_todays_events()
    assert isinstance(result, list)
