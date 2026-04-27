# JARVIS — Voice AI Assistant for macOS

Voice-first AI assistant. User speaks → Groq Whisper STT → FastAPI → Claude Sonnet (streaming) → ElevenLabs TTS → browser speaker. A Three.js particle orb reacts to audio.

> Full original build spec: `docs/build-spec.md`

## Stack

| Layer | Tech |
|---|---|
| Backend | FastAPI + Python (`server.py`) |
| Frontend | Vite + TypeScript + Three.js (`frontend/src/`) |
| STT | Groq Whisper `whisper-large-v3-turbo` (<300ms) |
| AI | Claude Sonnet `claude-sonnet-4-6` streaming |
| TTS | ElevenLabs Turbo `eleven_turbo_v2_5` → Fish Audio → macOS `say` |
| macOS | AppleScript (Calendar, Mail, Notes, Terminal) |
| Browser | Playwright (visible Chromium) |
| Storage | SQLite + FTS5 (`data/jarvis.db`) |
| Notifications | Telegram Bot (🔴🟠🔵 priority colors) |

**Port:** 8340 (backend), 5173 (frontend dev)

## Quick Start

```bash
# Backend
source .venv/bin/activate && python server.py

# Frontend
cd frontend && npm run dev

# Open Chrome → http://localhost:5173
```

## JARVIS Personality Rules

These apply to every response JARVIS speaks. Enforce when editing `server.py` system prompt.

- British butler elegance with dry wit
- Mix "sir" (~60%) and user's name (~40%), never both in same sentence
- Economy of language — 1 sentence ideal, 2 max, NEVER 3
- No markdown, no bullets — prose only (this is speech)
- Use contractions and "..." for pauses, em dashes for pivots
- BANNED: "Absolutely", "Great question", "I'd be happy to", "Of course", "How can I help", "Is there anything else", "I apologize", "As an AI", any sentence starting with "I"
- USE INSTEAD: "Will do, sir.", "Right away, sir.", "Understood.", "Consider it done."
- Camera-safe: never name people/companies/deals, never quote confidential numbers
- After summarizing, always offer ONE concrete action as a question

## Action Tags

LLM embeds these in responses; server parses and dispatches them:

```
[ACTION:BUILD] description
[ACTION:BROWSE] url or query
[ACTION:RESEARCH] brief
[ACTION:OPEN_TERMINAL]
[ACTION:PROMPT_PROJECT] project_name ||| prompt
[ACTION:ADD_TASK] priority ||| title ||| description ||| due_date
[ACTION:ADD_NOTE] topic ||| content
[ACTION:COMPLETE_TASK] task_id
[ACTION:REMEMBER] content
[ACTION:CREATE_NOTE] title ||| body
[ACTION:READ_NOTE] title search
[ACTION:SCREEN]
[ACTION:RUN_SKILL] skill-name ||| topic
[ACTION:OPEN_APP] app_name
[ACTION:TELEGRAM] priority ||| message
[ACTION:OPEN_CALENDAR]
[ACTION:SCHEDULE_EVENT] title ||| date ||| time
```

## Key Implementation Gotchas

1. AppleScript uses `|||` as field delimiter everywhere — never change this
2. Escape quotes in AppleScript: `value.replace('"', '\\"')`
3. **800ms echo delay** in `main.ts` is critical — JARVIS's TTS gets transcribed back without it
4. **`abort()` not `stop()`** in `voice.ts` pause — `stop()` flushes buffered audio causing echo
5. Background context refresh runs in a daemon thread (not asyncio) every 30s
6. Session summary updates every 5 turns when history > 20 messages
7. Memory extraction runs async after every message >15 chars, never blocks response
8. ElevenLabs latches off on 401/402/403/429 for the rest of the session
9. Calendar.app: process calendars in batches of 2 (chokes on parallel osascript)
10. Task priorities: `critical`→🔴, `medium`→🟠, `low`→🔵

## File Map

```
server.py               — FastAPI backend (~2300 lines)
memory.py               — SQLite memory/tasks/notes + FTS5
calendar_access.py      — Apple Calendar via AppleScript
mail_access.py          — Apple Mail read-only via AppleScript
notes_access.py         — Apple Notes read/create via AppleScript
actions.py              — System actions (Terminal, Chrome, screenshots)
browser.py              — Playwright web browsing
work_mode.py            — Persistent Claude Code sessions
planner.py              — Interactive task planning
telegram_notify.py      — Telegram notifications
frontend/src/main.ts    — State machine (idle/listening/thinking/speaking)
frontend/src/orb.ts     — Three.js particle orb visualization
frontend/src/voice.ts   — Speech input + audio output
frontend/src/ws.ts      — WebSocket client with reconnect
frontend/src/settings.ts — Settings panel + first-time setup
data/jarvis.db          — SQLite database
data/usage_log.jsonl    — Token usage append-only log
```
