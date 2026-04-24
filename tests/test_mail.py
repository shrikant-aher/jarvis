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
