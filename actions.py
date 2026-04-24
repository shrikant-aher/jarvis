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
