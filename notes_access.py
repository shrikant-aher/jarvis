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
