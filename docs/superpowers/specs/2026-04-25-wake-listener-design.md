# Wake Listener Design — Double Clap + "Wake Up JARVIS"

**Date:** 2026-04-25
**Status:** Approved

## Summary

A lightweight background daemon that monitors the microphone for a double clap followed by the phrase "wake up jarvis". When detected, it starts the JARVIS Python server (if not already running) and opens the Tauri desktop app (or browser fallback).

## Architecture

```
macOS Login
    └── LaunchAgent (com.jarvis.wake.plist)
            └── wake_listener.py  [always running, ~1% CPU]
                    │
                    ├── sounddevice mic stream (16kHz mono)
                    │       │
                    │       ├── [RMS spike > threshold] → record clap time
                    │       └── [2nd spike within 1.5s] → CLAP PAIR DETECTED
                    │
                    ├── record 3s of audio after clap pair
                    │
                    ├── Groq Whisper transcription
                    │       └── transcript contains "wake" + "jarvis"?
                    │               ├── NO  → back to listening
                    │               └── YES → launch sequence
                    │
                    └── launch sequence
                            ├── check if server already running (GET /api/health)
                            ├── if not: start server.py via subprocess
                            ├── wait up to 8s for server to be ready
                            └── open Tauri app (open -a JARVIS) or browser fallback
```

## New Files

| File | Purpose |
|---|---|
| `wake_listener.py` | Main daemon script (project root) |
| `scripts/com.jarvis.wake.plist` | LaunchAgent plist template |
| `scripts/install_wake_agent.sh` | One-time setup script |

## Component Details

### Phase 1 — Clap Detection

- `sounddevice.InputStream` at 16kHz mono, 512-sample chunks
- Per-chunk RMS computed as `sqrt(mean(samples^2))`
- Spike threshold: `JARVIS_CLAP_THRESHOLD` env var (default `0.30`)
- Two spikes within 1.5s → clap pair confirmed
- 2s debounce after confirmation to ignore echoes

### Phase 2 — Wake Phrase Capture

- Record 3s of PCM immediately after clap pair
- Convert to WAV bytes in memory (no temp files)
- Send to Groq `whisper-large-v3-turbo`
- Match: lowercased transcript contains both `"wake"` and `"jarvis"`
- No match → log and return to listening

### Phase 3 — Launch Sequence

1. `GET https://localhost:8340/api/health` (2s timeout, SSL verify off)
2. If not running: `subprocess.Popen([sys.executable, "server.py"])` from jarvis dir
3. Poll `/api/health` every 1s, up to 8s
4. `subprocess.run(["open", "-a", "JARVIS"])` — fallback: `open http://localhost:5173`

### LaunchAgent (plist)

- `KeepAlive = true` — restarts automatically on crash
- `RunAtLoad = true` — starts immediately on login
- stdout/stderr → `data/wake_listener.log`
- `install_wake_agent.sh` substitutes `__PYTHON__` and `__JARVIS_DIR__` placeholders, copies to `~/Library/LaunchAgents/`, runs `launchctl load`

## Error Handling

| Scenario | Handling |
|---|---|
| Mic permission denied | Log, retry after 30s |
| Groq key missing | Skip phrase check — two claps alone trigger launch |
| Groq call fails/timeout | Log, return to listening, no launch |
| Server already running | Skip Popen, open app directly |
| Tauri app not installed | Fall back to `open http://localhost:5173` |
| False clap (loud noise) | Phrase check acts as second gate |
| Listener crashes | `KeepAlive=true` restarts within seconds |
| App already open | `open -a JARVIS` brings existing window to front |

## Configuration

All via `.env`:

```env
JARVIS_CLAP_THRESHOLD=0.30   # RMS amplitude threshold for clap detection
GROQ_API_KEY=gsk_...          # Required for Whisper phrase check
```

## Dependencies

No new dependencies — `sounddevice`, `numpy`, `groq`, and `httpx` are all already in `requirements.txt`.
