# Wake Listener Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run a macOS LaunchAgent that detects a double clap + "wake up jarvis" phrase and launches the JARVIS server + app.

**Architecture:** A Python daemon (`wake_listener.py`) uses `sounddevice` to monitor the mic for two amplitude spikes within 1.5s, then records 3s of audio and sends it to Groq Whisper. On phrase match it checks if the server is up, starts it if not, then opens the Tauri app (or browser fallback). A LaunchAgent plist auto-starts it at login.

**Tech Stack:** Python 3.11+, sounddevice, numpy, groq, httpx, macOS launchctl

---

## File Structure

| File | Action | Responsibility |
|---|---|---|
| `wake_listener.py` | Create | Daemon: clap detection, phrase check, app launch |
| `tests/test_wake_listener.py` | Create | Unit tests for `ClapDetector`, `phrase_matches`, `pcm_to_wav`, launch logic |
| `scripts/com.jarvis.wake.plist` | Create | LaunchAgent template with `__PYTHON__` / `__JARVIS_DIR__` placeholders |
| `scripts/install_wake_agent.sh` | Create | Substitutes placeholders, loads agent via launchctl |

---

### Task 1: ClapDetector class (TDD)

**Files:**
- Create: `wake_listener.py` (skeleton with `ClapDetector` only)
- Create: `tests/test_wake_listener.py`

- [ ] **Step 1: Write failing tests for ClapDetector**

Create `tests/test_wake_listener.py`:

```python
import time
import pytest
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import wake_listener


def test_single_clap_no_trigger():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    assert d.process_chunk(rms=0.5, now=0.0) is False


def test_double_clap_triggers():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    assert d.process_chunk(rms=0.5, now=0.0) is False   # first clap
    assert d.process_chunk(rms=0.5, now=0.8) is True    # second clap within window


def test_clap_too_slow_no_trigger():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    d.process_chunk(rms=0.5, now=0.0)   # first clap
    assert d.process_chunk(rms=0.5, now=2.0) is False   # second clap too late (>1.5s)


def test_below_threshold_no_trigger():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    d.process_chunk(rms=0.5, now=0.0)
    assert d.process_chunk(rms=0.05, now=0.5) is False  # second not loud enough


def test_debounce_prevents_immediate_retrigger():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    d.process_chunk(rms=0.5, now=0.0)
    d.process_chunk(rms=0.5, now=0.5)   # triggers
    # Claps within debounce window should not trigger again
    d.process_chunk(rms=0.5, now=1.0)
    assert d.process_chunk(rms=0.5, now=1.5) is False


def test_reset_debounce_allows_retrigger():
    d = wake_listener.ClapDetector(threshold=0.30, clap_window=1.5, debounce=2.0)
    d.process_chunk(rms=0.5, now=0.0)
    d.process_chunk(rms=0.5, now=0.5)  # triggers, sets debounce
    d.reset_debounce()
    d.process_chunk(rms=0.5, now=1.0)
    assert d.process_chunk(rms=0.5, now=1.8) is True
```

- [ ] **Step 2: Run to confirm failure**

```bash
cd /Users/shrikant.aher/jarvis
source .venv/bin/activate
pytest tests/test_wake_listener.py -v 2>&1 | head -20
```

Expected: `ModuleNotFoundError: No module named 'wake_listener'`

- [ ] **Step 3: Implement ClapDetector in wake_listener.py**

Create `wake_listener.py` with just the class (rest added in later tasks):

```python
"""JARVIS Wake Listener — double clap + Groq Whisper phrase → launch JARVIS."""
from __future__ import annotations

import io
import logging
import os
import struct
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

import httpx
import numpy as np
import sounddevice as sd
from dotenv import load_dotenv
from groq import Groq

# ── Config ────────────────────────────────────────────────────────────────────

JARVIS_DIR = Path(__file__).parent
load_dotenv(JARVIS_DIR / ".env")

SAMPLE_RATE = 16_000
CHUNK_SIZE = 512
CLAP_THRESHOLD = float(os.getenv("JARVIS_CLAP_THRESHOLD", "0.30"))
CLAP_WINDOW = 1.5       # seconds between two claps
RECORD_SECONDS = 3      # audio captured after clap pair
DEBOUNCE_SECONDS = 2.0  # ignore claps right after a trigger
SERVER_URL = "https://localhost:8340"
LOG_PATH = JARVIS_DIR / "data" / "wake_listener.log"


# ── Clap Detector ─────────────────────────────────────────────────────────────

class ClapDetector:
    """Stateful RMS-threshold clap pair detector."""

    def __init__(
        self,
        threshold: float = CLAP_THRESHOLD,
        clap_window: float = CLAP_WINDOW,
        debounce: float = DEBOUNCE_SECONDS,
    ) -> None:
        self.threshold = threshold
        self.clap_window = clap_window
        self.debounce = debounce
        self._last_clap: float = 0.0
        self._last_trigger: float = 0.0

    def process_chunk(self, rms: float, now: float) -> bool:
        """Return True when a valid second clap is detected."""
        if rms <= self.threshold:
            return False
        if now - self._last_trigger < self.debounce:
            return False
        if self._last_clap > 0 and (now - self._last_clap) < self.clap_window:
            self._last_clap = 0.0
            self._last_trigger = now
            return True
        self._last_clap = now
        return False

    def reset_debounce(self) -> None:
        self._last_trigger = 0.0
```

- [ ] **Step 4: Run tests — confirm passing**

```bash
pytest tests/test_wake_listener.py -v
```

Expected: 6 tests PASSED.

- [ ] **Step 5: Commit**

```bash
git add wake_listener.py tests/test_wake_listener.py
git commit -m "feat: ClapDetector with full test coverage"
```

---

### Task 2: Audio utilities — phrase_matches + pcm_to_wav (TDD)

**Files:**
- Modify: `wake_listener.py` — add `phrase_matches`, `pcm_to_wav`
- Modify: `tests/test_wake_listener.py` — add utility tests

- [ ] **Step 1: Add failing tests**

Append to `tests/test_wake_listener.py`:

```python
def test_phrase_matches_exact():
    assert wake_listener.phrase_matches("wake up jarvis") is True


def test_phrase_matches_case_insensitive():
    assert wake_listener.phrase_matches("Wake Up JARVIS please") is True


def test_phrase_matches_partial_wake():
    assert wake_listener.phrase_matches("jarvis") is False


def test_phrase_matches_partial_jarvis():
    assert wake_listener.phrase_matches("wake up") is False


def test_phrase_matches_empty():
    assert wake_listener.phrase_matches("") is False


def test_pcm_to_wav_valid_format():
    samples = np.zeros(16_000, dtype=np.float32)  # 1 second silence
    wav_bytes = wake_listener.pcm_to_wav(samples, 16_000)
    buf = io.BytesIO(wav_bytes)
    with wave.open(buf, "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 16_000
        assert wf.getnframes() == 16_000
```

- [ ] **Step 2: Run to confirm failure**

```bash
pytest tests/test_wake_listener.py::test_phrase_matches_exact -v
```

Expected: `AttributeError: module 'wake_listener' has no attribute 'phrase_matches'`

- [ ] **Step 3: Add utilities to wake_listener.py**

Add after the `ClapDetector` class:

```python
# ── Audio utilities ───────────────────────────────────────────────────────────

def phrase_matches(transcript: str) -> bool:
    """Return True if transcript contains both 'wake' and 'jarvis'."""
    t = transcript.lower()
    return "wake" in t and "jarvis" in t


def pcm_to_wav(pcm: np.ndarray, sample_rate: int) -> bytes:
    """Convert float32 PCM array to WAV bytes (16-bit mono, in memory)."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes((pcm * 32_767).astype(np.int16).tobytes())
    return buf.getvalue()
```

- [ ] **Step 4: Run — confirm passing**

```bash
pytest tests/test_wake_listener.py -v
```

Expected: all 12 tests PASSED.

- [ ] **Step 5: Commit**

```bash
git add wake_listener.py tests/test_wake_listener.py
git commit -m "feat: phrase_matches + pcm_to_wav utilities"
```

---

### Task 3: Launch sequence (TDD with mocks)

**Files:**
- Modify: `wake_listener.py` — add `is_server_running`, `start_server`, `open_app`, `launch_jarvis`
- Modify: `tests/test_wake_listener.py` — add launch tests

- [ ] **Step 1: Add failing tests**

Append to `tests/test_wake_listener.py`:

```python
from unittest.mock import patch, MagicMock


def test_is_server_running_true():
    mock_response = MagicMock()
    mock_response.status_code = 200
    with patch("wake_listener.httpx.get", return_value=mock_response):
        assert wake_listener.is_server_running() is True


def test_is_server_running_false_on_exception():
    with patch("wake_listener.httpx.get", side_effect=Exception("refused")):
        assert wake_listener.is_server_running() is False


def test_launch_jarvis_server_already_running():
    with patch("wake_listener.is_server_running", return_value=True), \
         patch("wake_listener.open_app") as mock_open:
        wake_listener.launch_jarvis()
        mock_open.assert_called_once()


def test_launch_jarvis_server_not_running():
    with patch("wake_listener.is_server_running", side_effect=[False, True]), \
         patch("wake_listener.subprocess.Popen") as mock_popen, \
         patch("wake_listener.open_app") as mock_open, \
         patch("wake_listener.time.sleep"):
        wake_listener.launch_jarvis()
        mock_popen.assert_called_once()
        mock_open.assert_called_once()


def test_open_app_falls_back_to_browser():
    failed = MagicMock(returncode=1)
    with patch("wake_listener.subprocess.run", return_value=failed) as mock_run:
        wake_listener.open_app()
        calls = [str(c) for c in mock_run.call_args_list]
        assert any("localhost:5173" in c for c in calls)
```

- [ ] **Step 2: Run to confirm failure**

```bash
pytest tests/test_wake_listener.py::test_is_server_running_true -v
```

Expected: `AttributeError: module 'wake_listener' has no attribute 'is_server_running'`

- [ ] **Step 3: Add launch functions to wake_listener.py**

Add after the audio utilities:

```python
# ── Launch sequence ───────────────────────────────────────────────────────────

def is_server_running() -> bool:
    try:
        r = httpx.get(f"{SERVER_URL}/api/health", timeout=2.0, verify=False)
        return r.status_code == 200
    except Exception:
        return False


def start_server() -> None:
    logging.info("Starting JARVIS server...")
    subprocess.Popen(
        [sys.executable, "server.py"],
        cwd=str(JARVIS_DIR),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(8):
        time.sleep(1)
        if is_server_running():
            logging.info("Server is up")
            return
    logging.warning("Server did not come up within 8 s")


def open_app() -> None:
    result = subprocess.run(["open", "-a", "JARVIS"], capture_output=True)
    if result.returncode != 0:
        logging.info("Tauri app not found — opening browser")
        subprocess.run(["open", "http://localhost:5173"])


def launch_jarvis() -> None:
    logging.info("Launching JARVIS...")
    if not is_server_running():
        start_server()
    open_app()
```

- [ ] **Step 4: Run — confirm passing**

```bash
pytest tests/test_wake_listener.py -v
```

Expected: all 17 tests PASSED.

- [ ] **Step 5: Commit**

```bash
git add wake_listener.py tests/test_wake_listener.py
git commit -m "feat: launch sequence with server health check"
```

---

### Task 4: Groq transcription + listen loop

**Files:**
- Modify: `wake_listener.py` — add `transcribe`, `setup_logging`, `listen`, `__main__`

- [ ] **Step 1: Add transcription test**

Append to `tests/test_wake_listener.py`:

```python
def test_transcribe_no_api_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    # Re-init the module-level groq_client to None
    wake_listener.groq_client = None
    samples = np.zeros(16_000, dtype=np.float32)
    result = wake_listener.transcribe(samples)
    # Should return the safe fallback string
    assert "wake" in result.lower()
    assert "jarvis" in result.lower()


def test_transcribe_groq_called(monkeypatch):
    mock_groq = MagicMock()
    mock_groq.audio.transcriptions.create.return_value = "wake up jarvis"
    wake_listener.groq_client = mock_groq
    samples = np.zeros(16_000, dtype=np.float32)
    result = wake_listener.transcribe(samples)
    assert result == "wake up jarvis"
    mock_groq.audio.transcriptions.create.assert_called_once()
```

- [ ] **Step 2: Run to confirm failure**

```bash
pytest tests/test_wake_listener.py::test_transcribe_no_api_key -v
```

Expected: `AttributeError: module 'wake_listener' has no attribute 'transcribe'`

- [ ] **Step 3: Add transcribe + setup_logging + listen + main to wake_listener.py**

Append after the launch sequence section:

```python
# ── Groq transcription ────────────────────────────────────────────────────────

groq_client: Groq | None = (
    Groq(api_key=os.environ["GROQ_API_KEY"])
    if os.getenv("GROQ_API_KEY")
    else None
)


def transcribe(pcm: np.ndarray) -> str:
    if not groq_client:
        logging.warning("No GROQ_API_KEY — treating clap pair as wake phrase match")
        return "wake up jarvis"
    wav_bytes = pcm_to_wav(pcm, SAMPLE_RATE)
    return groq_client.audio.transcriptions.create(
        file=("audio.wav", wav_bytes),
        model="whisper-large-v3-turbo",
        language="en",
        response_format="text",
    )


# ── Logging setup ─────────────────────────────────────────────────────────────

def setup_logging() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [wake] %(levelname)s %(message)s",
        handlers=[
            logging.FileHandler(LOG_PATH),
            logging.StreamHandler(sys.stdout),
        ],
    )


# ── Main listen loop ──────────────────────────────────────────────────────────

def listen() -> None:
    detector = ClapDetector()
    recording = False
    recorded_chunks: list[np.ndarray] = []
    record_start = 0.0

    def _check_phrase(audio: np.ndarray) -> None:
        try:
            transcript = transcribe(audio)
            logging.info(f"Transcript: {transcript!r}")
            if phrase_matches(transcript):
                logging.info("Wake phrase matched — launching JARVIS")
                launch_jarvis()
            else:
                logging.info("Phrase not matched — back to listening")
                detector.reset_debounce()
        except Exception as exc:
            logging.error(f"Phrase check failed: {exc}")
            detector.reset_debounce()

    def _callback(indata: np.ndarray, frames: int, time_info, status) -> None:
        nonlocal recording, recorded_chunks, record_start

        now = time.monotonic()
        samples = indata[:, 0].copy()

        if recording:
            recorded_chunks.append(samples)
            if now - record_start >= RECORD_SECONDS:
                recording = False
                audio = np.concatenate(recorded_chunks)
                recorded_chunks = []
                threading.Thread(target=_check_phrase, args=(audio,), daemon=True).start()
            return

        rms = float(np.sqrt(np.mean(samples ** 2)))
        if detector.process_chunk(rms=rms, now=now):
            logging.info(f"Clap pair detected (RMS={rms:.3f}) — recording phrase...")
            recording = True
            record_start = now
            recorded_chunks = []

    logging.info(f"Wake listener active (threshold={CLAP_THRESHOLD}, rate={SAMPLE_RATE})")
    with sd.InputStream(
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="float32",
        blocksize=CHUNK_SIZE,
        callback=_callback,
    ):
        while True:
            time.sleep(0.1)


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    setup_logging()
    while True:
        try:
            listen()
        except Exception as exc:
            logging.error(f"Listener crashed: {exc} — restarting in 30 s")
            time.sleep(30)
```

- [ ] **Step 4: Run all tests**

```bash
pytest tests/test_wake_listener.py -v
```

Expected: all 19 tests PASSED.

- [ ] **Step 5: Smoke-test the module imports cleanly**

```bash
python -c "import wake_listener; print('OK')"
```

Expected: `OK`

- [ ] **Step 6: Commit**

```bash
git add wake_listener.py tests/test_wake_listener.py
git commit -m "feat: complete wake_listener.py with transcription and listen loop"
```

---

### Task 5: LaunchAgent plist + install script

**Files:**
- Create: `scripts/com.jarvis.wake.plist`
- Create: `scripts/install_wake_agent.sh`

- [ ] **Step 1: Create the plist template**

Create `scripts/com.jarvis.wake.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.jarvis.wake</string>

    <key>ProgramArguments</key>
    <array>
        <string>__PYTHON__</string>
        <string>__JARVIS_DIR__/wake_listener.py</string>
    </array>

    <key>WorkingDirectory</key>
    <string>__JARVIS_DIR__</string>

    <key>RunAtLoad</key>
    <true/>

    <key>KeepAlive</key>
    <true/>

    <key>StandardOutPath</key>
    <string>__JARVIS_DIR__/data/wake_listener.log</string>

    <key>StandardErrorPath</key>
    <string>__JARVIS_DIR__/data/wake_listener.log</string>

    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
    </dict>
</dict>
</plist>
```

- [ ] **Step 2: Create the install script**

Create `scripts/install_wake_agent.sh`:

```bash
#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
JARVIS_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

# Prefer venv python (has sounddevice, groq, etc.)
if [ -f "$JARVIS_DIR/.venv/bin/python" ]; then
    PYTHON="$JARVIS_DIR/.venv/bin/python"
elif [ -f "$JARVIS_DIR/venv/bin/python" ]; then
    PYTHON="$JARVIS_DIR/venv/bin/python"
else
    PYTHON="$(which python3)"
fi

PLIST_SRC="$SCRIPT_DIR/com.jarvis.wake.plist"
PLIST_DST="$HOME/Library/LaunchAgents/com.jarvis.wake.plist"

echo "Python:    $PYTHON"
echo "JARVIS:    $JARVIS_DIR"
echo "Installing to $PLIST_DST"

sed \
    -e "s|__PYTHON__|$PYTHON|g" \
    -e "s|__JARVIS_DIR__|$JARVIS_DIR|g" \
    "$PLIST_SRC" > "$PLIST_DST"

# Unload existing agent if running
launchctl unload "$PLIST_DST" 2>/dev/null || true

launchctl load "$PLIST_DST"

echo ""
echo "Wake listener installed and started."
echo ""
echo "  Status:  launchctl list | grep jarvis"
echo "  Logs:    tail -f $JARVIS_DIR/data/wake_listener.log"
echo "  Stop:    launchctl unload $PLIST_DST"
echo "  Restart: launchctl unload $PLIST_DST && launchctl load $PLIST_DST"
```

- [ ] **Step 3: Make install script executable**

```bash
chmod +x /Users/shrikant.aher/jarvis/scripts/install_wake_agent.sh
```

- [ ] **Step 4: Commit**

```bash
git add scripts/com.jarvis.wake.plist scripts/install_wake_agent.sh
git commit -m "feat: LaunchAgent plist + install script for wake listener"
```

---

### Task 6: Install and verify

- [ ] **Step 1: Run the install script**

```bash
cd /Users/shrikant.aher/jarvis
bash scripts/install_wake_agent.sh
```

Expected output ends with:
```
Wake listener installed and started.
  Status:  launchctl list | grep jarvis
  Logs:    tail -f .../data/wake_listener.log
```

- [ ] **Step 2: Confirm agent is running**

```bash
launchctl list | grep jarvis
```

Expected: a line like `1234  0  com.jarvis.wake` (PID + 0 exit code)

- [ ] **Step 3: Confirm logs are streaming**

```bash
tail -f /Users/shrikant.aher/jarvis/data/wake_listener.log
```

Expected: `[wake] INFO Wake listener active (threshold=0.30, rate=16000)`

Press Ctrl-C to exit tail.

- [ ] **Step 4: Live clap test**

Clap twice in quick succession near your microphone. Check logs:

```bash
tail -20 /Users/shrikant.aher/jarvis/data/wake_listener.log
```

Expected lines:
```
[wake] INFO Clap pair detected (RMS=0.4xx) — recording phrase...
[wake] INFO Transcript: 'wake up jarvis'
[wake] INFO Wake phrase matched — launching JARVIS
[wake] INFO Launching JARVIS...
```

- [ ] **Step 5: Update .env.example with JARVIS_CLAP_THRESHOLD note**

The env var is already documented in `.env.example` — verify it's present:

```bash
grep "CLAP_THRESHOLD" /Users/shrikant.aher/jarvis/.env.example
```

Expected: `# JARVIS_CLAP_THRESHOLD=0.30`

- [ ] **Step 6: Final commit**

```bash
git add .
git commit -m "feat: wake listener complete — double clap + Groq phrase → launch JARVIS"
```

---

## Tuning Reference

If clap detection is too sensitive (random sounds trigger it), increase threshold:

```env
JARVIS_CLAP_THRESHOLD=0.45
```

If claps are not detected (quiet environment), lower threshold:

```env
JARVIS_CLAP_THRESHOLD=0.20
```

Restart the agent after changing the value:

```bash
launchctl unload ~/Library/LaunchAgents/com.jarvis.wake.plist
launchctl load ~/Library/LaunchAgents/com.jarvis.wake.plist
```
