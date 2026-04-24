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
