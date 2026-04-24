# JARVIS Phase 1 — Core Voice Loop Design

**Date:** 2026-04-24  
**Scope:** Phase 1 of a phased build. Delivers a fully working speak→think→respond loop with particle orb visualization.

---

## What Gets Built

Phase 1 is the minimum slice where JARVIS can hear you, think, and speak back — with the full visual orb reacting to audio.

**Deferred to Phase 2:** macOS integrations (Calendar, Mail, Notes, AppleScript), action tag dispatch (BUILD, BROWSE, ADD_TASK, etc.), Computer Use API, Playwright browser, Telegram notifications, settings UI, project scanner.

---

## Files

```
jarvis/
├── .env.example
├── .gitignore
├── requirements.txt
├── server.py              # FastAPI + WebSocket core (Phase 1 subset)
├── memory.py              # SQLite memory, tasks, notes
├── data/
│   └── ambient/
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   └── src/
│       ├── main.ts        # state machine
│       ├── orb.ts         # Three.js particle orb
│       ├── voice.ts       # mic input + audio output
│       ├── ws.ts          # WebSocket client
│       └── style.css
```

---

## Architecture

```
Browser mic
  → Web Speech API (transcript) OR MediaRecorder (audio_data → Groq Whisper)
  → WebSocket /ws/voice
  → server.py: echo filter → memory context → Claude Sonnet streaming
  → natural speech chunking
  → ElevenLabs Turbo → Fish Audio fallback → macOS say fallback
  → WebSocket: audio chunks (base64 MP3)
  → Browser: Web Audio API queue → AudioContext → speakers
  → AnalyserNode → Three.js orb reacts to bass/mid
```

---

## Backend (server.py) — Phase 1 scope

- `.env` loading, PATH augmentation (`~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin`)
- Constants: `TTS_PROVIDER`, `ELEVENLABS_VOICE_ID`, `ELEVENLABS_MODEL_ID`, `USER_NAME`, `DEFAULT_PORT=8340`
- Groq Whisper STT: `transcribe_audio(bytes) -> str`, `POST /api/transcribe`
- Claude Sonnet streaming: `generate_response()` with JARVIS system prompt, last 20 messages, memory context, session summary
- TTS chain: ElevenLabs Turbo (`eleven_turbo_v2_5`) → Fish Audio → `say -v Daniel`
- Natural speech chunking: pause constants (`_PAUSE_SIR=0.60`, `_PAUSE_SENT=0.45`, `_PAUSE_DASH=0.25`, `_PAUSE_COMMA=0.18`), max 6 chunks, merge fragments <3 words
- `speak_chunked(ws, text)`: status→speaking, audio chunks with pauses, fallback on cloud failure
- Echo filter: word-overlap ratio >0.45 + len>4 → discard
- STT corrections: regex map (`cloud code` → `Claude Code`, `travis` → `JARVIS`, etc.)
- Memory integration: `build_memory_context()` prepended to system prompt, `extract_memories()` async after each turn
- Three-tier context: immediate history (20 msgs) + session summary (Haiku, every 5 turns when history>20) + SQLite memories
- Background context refresh thread: weather (`wttr.in`), screen (AppleScript active windows) — every 30s
- REST: `GET /api/health`, `GET /api/usage`, `POST /api/restart`
- WebSocket: `transcript` and `audio_data` in; `audio`, `status`, `text` out
- CORS: localhost:5173, localhost:8340, 127.0.0.1 variants
- SSL: auto-detect `cert.pem`/`key.pem`
- Usage logging: append-only `data/usage_log.jsonl`

**Not in Phase 1:** action tags, action dispatch, ClaudeTask manager, project scanner, `fast_action_detect`, all macOS module imports

---

## memory.py

- SQLite at `data/jarvis.db`, WAL mode, `row_factory = sqlite3.Row`
- Tables: `memories`, `tasks`, `notes` + FTS5 virtual tables for each
- Key functions: `remember()`, `recall()`, `build_memory_context()`, `extract_memories()` (async, Haiku)
- `init_db()` called at module import

---

## Frontend

- **ws.ts**: auto-reconnecting WebSocket, exponential backoff (1s→30s), JSON broadcast to handlers
- **voice.ts**: Web Speech API continuous recognition, `abort()` (not `stop()`) on pause; Web Audio API player with analyser, queue-based playback, autoplay unlock overlay
- **orb.ts**: 2000 particles, 4 states (idle/listening/thinking/speaking), connection lines, electrons in thinking state, audio-reactive (bass push, mid pulse during speaking), lerp at 0.02/frame
- **main.ts**: state machine (idle→listening→thinking→speaking), 800ms echo delay on idle, wires orb analyser to audio player
- **style.css**: #050508 background, cyan #0ea5e9 accent, mute + menu controls

---

## Build Approach

**Backend first, then frontend (Approach B):**

1. Config files + directory structure
2. `memory.py`
3. `server.py`
4. Frontend files
5. SSL cert generation
6. Dependency install instructions

---

## Success Criteria

- `python server.py` starts without errors
- `npm run dev` serves frontend at localhost:5173
- Speaking into mic produces a JARVIS voice response with British personality
- Particle orb reacts visually to audio (contracts when thinking, pulses when speaking)
- Memory persists across conversations (SQLite)
