# JARVIS — Voice AI Assistant for macOS

> Upgraded by Roman —
> https://www.instagram.com/ai_hackswithroman/
> Original architecture inspired by Taoufik's CLAUDE.md blueprint.

You are Claude Code. Build/upgrade the JARVIS voice assistant in this directory. JARVIS is a **voice-first AI assistant for macOS** — the user speaks, JARVIS listens, executes tasks, and responds with a British butler personality. A particle orb visualization reacts to audio.

When the build is complete, print:

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
JARVIS is ready, sir.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

---

## Architecture Overview

```
Microphone → Groq Whisper STT → WebSocket → FastAPI (Python) → Claude Sonnet (streaming) → ElevenLabs TTS → WebSocket → Browser Speaker
                                                    ↓
                                    AppleScript Bridge (Calendar, Mail, Notes, Terminal)
                                                    ↓
                                    Computer Use API (screen control, clicking, typing)
                                                    ↓
                                    Playwright Browser (web browsing, searching, posting)
                                                    ↓
                                    Telegram Bot (task notifications with priority colors)
                                                    ↓
                                    Claude Code Tasks (background builds, research)
```

| Layer         | Tech                                                                                     |
| ------------- | ---------------------------------------------------------------------------------------- |
| Backend       | FastAPI + Python (`server.py`, main file ~2300 lines)                                    |
| Frontend      | Vite + TypeScript + Three.js (audio-reactive particle orb)                               |
| Communication | WebSocket (JSON messages + base64 binary audio)                                          |
| STT           | **Groq Whisper** (`whisper-large-v3-turbo`) — <300ms latency, replaces Web Speech API    |
| AI (brain)    | **Claude Sonnet** (`claude-sonnet-4-6`) with streaming — smart + fast                    |
| TTS           | ElevenLabs Turbo (`eleven_turbo_v2_5`, British "George" voice) with macOS `say` fallback |
| Computer Use  | Anthropic Computer Use API — screen control, clicking, typing                            |
| Browser       | Playwright (visible Chromium) — search, navigate, click, type, screenshot                |
| System        | AppleScript for all macOS integrations (no OAuth)                                        |
| Storage       | SQLite with FTS5 full-text search                                                        |
| Notifications | Telegram Bot — task alerts with 🔴🟠🔵 priority colors                                   |

---

## Prerequisites

Before building, you need:

- **macOS** (AppleScript integrations require it)
- **Python 3.11+**
- **Node.js 18+**
- **Google Chrome** (Web Speech API fallback — see Troubleshooting)
- **Anthropic API key** — from console.anthropic.com
- **ElevenLabs API key** — from elevenlabs.io (for the British voice)
- **Groq API key** — from console.groq.com (free tier: 2000 min/day)
- **Telegram Bot Token** — from @BotFather (for task notifications)
- **Fish Audio API key** (optional fallback) — from fish.audio

---

## Build Order

Build files in this order. Each section below has the complete specification.

1. Project structure and configuration files
2. Backend modules (memory.py, calendar_access.py, mail_access.py, notes_access.py, actions.py, browser.py, work_mode.py, planner.py, telegram_notify.py)
3. Main server (server.py)
4. Frontend (index.html, style.css, main.ts, orb.ts, voice.ts, ws.ts, settings.ts)
5. Install dependencies, generate SSL certs, test

---

## 1. Configuration Files

### .env.example

```env
# ── Required API Keys ─────────────────────────────
ANTHROPIC_API_KEY=your-anthropic-api-key-here
ELEVENLABS_API_KEY=your-elevenlabs-api-key-here
GROQ_API_KEY=your-groq-api-key-here

# ── Telegram Notifications ────────────────────────
TELEGRAM_BOT_TOKEN=your-telegram-bot-token
TELEGRAM_CHAT_ID=your-telegram-chat-id

# ── Optional: Voice Settings ──────────────────────
# ELEVENLABS_VOICE_ID=JBFqnCBsd6RMkjVDRZzb  # "George" British voice
# FISH_API_KEY=your-fish-audio-api-key-here
# FISH_VOICE_ID=612b878b113047d9a770c069c8b4fdfe

# ── Optional: User Settings ──────────────────────
# USER_NAME=Roman
# CALENDAR_ACCOUNTS=you@gmail.com,work@company.com

# ── Optional: Wake & Ambient ─────────────────────
# JARVIS_AMBIENT_ENABLED=true
# JARVIS_AMBIENT_DIR=/path/to/your/nature/sounds
# JARVIS_WAKE_KEY=your-random-secret
# JARVIS_WAKE_URL=https://localhost:8340/api/wake
# JARVIS_CLAP_THRESHOLD=0.30
```

### requirements.txt

```
anthropic>=0.39.0,<1.0
httpx>=0.27.0,<1.0
fastapi>=0.115.0,<1.0
uvicorn[standard]>=0.32.0,<1.0
pydantic>=2.0.0,<3.0
websockets>=13.0,<16.0
playwright>=1.40.0,<2.0
pyyaml>=6.0,<7.0
sounddevice>=0.4.6,<1.0
numpy>=1.26.0,<3.0
groq>=0.9.0
python-telegram-bot>=21.0
```

### frontend/package.json

```json
{
  "name": "jarvis-frontend",
  "private": true,
  "version": "0.2.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc && vite build",
    "preview": "vite preview"
  },
  "devDependencies": {
    "typescript": "^5.7.0",
    "vite": "^6.0.0"
  },
  "dependencies": {
    "@types/three": "^0.183.1",
    "three": "^0.183.2"
  }
}
```

### frontend/tsconfig.json

```json
{
  "compilerOptions": {
    "target": "ES2020",
    "useDefineForClassFields": true,
    "module": "ESNext",
    "lib": ["ES2020", "DOM", "DOM.Iterable"],
    "skipLibCheck": true,
    "moduleResolution": "bundler",
    "allowImportingTsExtensions": true,
    "isolatedModules": true,
    "moduleDetection": "force",
    "noEmit": true,
    "strict": true,
    "noUnusedLocals": false,
    "noUnusedParameters": false,
    "noFallthroughCasesInSwitch": true,
    "forceConsistentCasingInFileNames": true
  },
  "include": ["src"]
}
```

### frontend/vite.config.ts

```typescript
import { defineConfig } from "vite";

export default defineConfig({
  server: {
    port: 5173,
    proxy: {
      "/ws": {
        target: "https://localhost:8340",
        ws: true,
        secure: false,
      },
      "/api": {
        target: "https://localhost:8340",
        secure: false,
      },
    },
  },
  build: {
    outDir: "dist",
  },
});
```

### .gitignore

```
.env
.env.local
node_modules/
.venv/
venv/
__pycache__/
*.pyc
*.db
*.db-shm
*.db-wal
data/*.jsonl
data/active_session.json
data/.jarvis_output.txt
*.pem
dist/
.vite/
frontend/.vite/
.DS_Store
.vscode/
.idea/
```

### Directory structure to create:

```
jarvis/
├── data/
│   └── ambient/
├── frontend/
│   └── src/
├── scripts/
└── helpers/
```

---

## 2. Backend Modules

### memory.py — SQLite Memory, Tasks & Notes

Database path: `data/jarvis.db`. Use WAL pragma for concurrent access. `row_factory = sqlite3.Row`.

**Tables:**

```sql
CREATE TABLE IF NOT EXISTS memories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  type TEXT NOT NULL,  -- 'fact', 'preference', 'project', 'person', 'decision'
  content TEXT NOT NULL,
  source TEXT DEFAULT '',
  importance INTEGER DEFAULT 5,  -- 1-10
  created_at REAL NOT NULL,  -- time.time()
  last_accessed REAL,
  access_count INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  description TEXT DEFAULT '',
  priority TEXT DEFAULT 'medium',  -- 'critical', 'medium', 'low'
  status TEXT DEFAULT 'open',  -- 'open', 'in_progress', 'done', 'cancelled'
  due_date TEXT,  -- YYYY-MM-DD
  due_time TEXT,  -- HH:MM
  project TEXT DEFAULT '',
  tags TEXT DEFAULT '[]',  -- JSON array
  notes TEXT DEFAULT '',
  created_at REAL NOT NULL,
  completed_at REAL
);

CREATE TABLE IF NOT EXISTS notes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT DEFAULT '',
  content TEXT NOT NULL,
  topic TEXT DEFAULT '',
  tags TEXT DEFAULT '[]',
  created_at REAL NOT NULL,
  updated_at REAL
);

-- FTS5 virtual tables for full-text search
CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(content, type, source, content='memories', content_rowid='id');
CREATE VIRTUAL TABLE IF NOT EXISTS task_fts USING fts5(title, description, project, notes, content='tasks', content_rowid='id');
CREATE VIRTUAL TABLE IF NOT EXISTS note_fts USING fts5(title, content, topic, content='notes', content_rowid='id');
```

**Priority system with Telegram colors:**

```python
PRIORITY_EMOJI = {
    "critical": "🔴",  # Red — do it NOW
    "medium": "🟠",    # Orange — do it today
    "low": "🔵",       # Blue — it can wait
}
```

**Key functions:**

- `remember(content, mem_type="fact", source="", importance=5) -> int` — insert + update FTS
- `recall(query, limit=5) -> list[dict]` — FTS search, sanitize query (remove apostrophes, FTS operators, keep words >2 chars, join with OR, max 5 words). Update last_accessed and access_count on matches.
- `get_recent_memories(limit=10)`, `get_important_memories(limit=10)`
- `create_task(title, description, priority, due_date, due_time, project, tags) -> int`
- `get_open_tasks(project=None)` — ordered by priority (critical→medium→low), then due_date
- `get_tasks_for_date(date_str)`, `complete_task(task_id)`, `search_tasks(query, limit)`
- `create_note(content, title, topic, tags) -> int`, `search_notes(query, limit)`
- `build_memory_context(user_message) -> str` — combines high-priority tasks (up to 5), relevant memories (recall with user message, limit 3), important memories (limit 3, deduplicated)
- `format_tasks_for_voice(tasks) -> str` — voice-friendly with priority indicators: "You have 2 critical tasks and 3 medium priority items, sir."
- `format_plan_for_voice(tasks, events) -> str` — combines calendar events + tasks for day planning
- `extract_memories(user_text, jarvis_response, anthropic_client) -> list[str]` (async) — calls Haiku to extract facts from conversation. Only for messages >15 chars. System prompt tells it to extract CONCRETE facts only (preferences, decisions, names, dates, plans, goals), return JSON array of `{type, content, importance}`. Model: `claude-haiku-4-5-20251001`, max_tokens: 200. Store each via `remember()`.

Call `init_db()` at module import.

### telegram_notify.py — Telegram Task Notifications

Sends task notifications to Roman's Telegram with priority color coding.

```python
import os
import httpx

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

PRIORITY_EMOJI = {"critical": "🔴", "medium": "🟠", "low": "🔵"}

async def notify_task(title: str, priority: str = "medium", due: str = "", project: str = ""):
    """Send a task notification to Telegram with priority color."""
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return
    emoji = PRIORITY_EMOJI.get(priority, "🔵")
    msg = f"{emoji} {title}"
    if project:
        msg += f"\nProject: {project}"
    if due:
        msg += f"\nDue: {due}"
    async with httpx.AsyncClient() as client:
        await client.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": msg}
        )

async def send_morning_briefing(tasks: list, events: list):
    """Send morning briefing to Telegram with today's tasks and calendar."""
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return
    lines = ["☀️ Morning Briefing\n"]
    if events:
        lines.append("📅 Calendar:")
        for e in events[:5]:
            lines.append(f"  • {e.get('start', '')} — {e.get('title', '')}")
        lines.append("")
    if tasks:
        lines.append("📋 Open Tasks:")
        for t in tasks:
            emoji = PRIORITY_EMOJI.get(t.get("priority", "medium"), "🔵")
            lines.append(f"  {emoji} {t.get('title', '')}")
    else:
        lines.append("✅ No open tasks!")
    async with httpx.AsyncClient() as client:
        await client.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": "\n".join(lines)}
        )
```

### calendar_access.py — Apple Calendar (AppleScript)

Fetches today's events via AppleScript. Processes calendars from `CALENDAR_ACCOUNTS` env var (comma-separated) or auto-discovers all calendars.

**Core AppleScript template** (bulk fetch per calendar):

```applescript
tell application "Calendar"
  set cal to calendar "{cal_name}"
  set dateList to start date of every event of cal
  set summaryList to summary of every event of cal
  set allDayList to allday event of every event of cal
  set output to ""
  repeat with i from 1 to count of dateList
    set output to output & ((item i of dateList) as string) & "|||" & (item i of summaryList) & "|||" & (item i of allDayList) & linefeed
  end repeat
  return output
end tell
```

**Key behavior:**

- `_ensure_calendar_running()` — launches Calendar.app in background if not running, waits 2s
- `_parse_applescript_date(s)` — parses dates like "Wednesday, March 18, 2026 at 2:00:00 PM"
- `_fetch_calendar_events(cal_name, timeout=12)` — runs AppleScript, filters to today's events, returns list of `{calendar, title, start, start_dt, all_day}`
- `refresh_cache()` — processes calendars in batches of 2 (Calendar.app chokes on parallel osascript), sorts all-day first then by time
- `get_todays_events()` — returns cached events, refreshes on first call
- `get_upcoming_events(hours=4)` — filters to next N hours, excludes all-day
- `format_events_for_context(events)` — text for LLM context
- `format_schedule_summary(events)` — voice-friendly: "Your schedule is clear today, sir." / "You have {count} events today."

### mail_access.py — Apple Mail (Read-Only)

All read-only. Uses AppleScript to query Mail.app. Same pattern: `_ensure_mail_running()`, `_run_mail_script(script, timeout=20)`.

**Functions:**

- `get_unread_count() -> {total: int, accounts: {name: count}}` — per-account unread
- `get_recent_messages(count=10) -> list[{sender, subject, date, read, preview}]` — preview is first 150 chars
- `get_unread_messages(count=10)` — same but filtered to unread
- `search_mail(query, count=10)` — searches subject AND sender
- `read_message(subject_match) -> {sender, subject, date, content}` — content truncated to 3000 chars
- `format_unread_summary(unread)` — voice: "Inbox is clear, sir." / "You have {total} unread messages: {account1} {count1}, ..."
- `format_messages_for_voice(messages)` — voice: "One message from {sender}: {subject}."
- `_short_sender(sender)` — extracts name from "John Doe <john@example.com>"

All AppleScript output uses `|||` as delimiter. Escape quotes in queries: `value.replace('"', '\\"')`.

### notes_access.py — Apple Notes

- `get_recent_notes(count=10) -> list[{title, date, folder}]`
- `read_note(title_match) -> {title, body}` — content truncated to 3000 chars
- `search_notes_apple(query, count=5) -> list[{title, date}]`
- `create_apple_note(title, body, folder="Notes") -> bool` — converts body to HTML (`_body_to_html`): blank lines→`<br>`, `- [ ] task`→checkbox, `- item`→bullet, `# text`→`<h2>`, plain→`<div>`
- `get_note_folders() -> list[str]`

### actions.py — System Actions & AppleScript

- `open_browser(url, browser="chrome") -> {success, confirmation}` — AppleScript to activate Chrome/Firefox and open URL
- `open_terminal(command="") -> {success, confirmation}` — AppleScript to open Terminal.app, optionally run a command
- `open_claude_in_project(project_dir, prompt) -> {success, confirmation}` — writes prompt to CLAUDE.md, opens Terminal with `cd project_dir && claude --dangerously-skip-permissions`
- `prompt_existing_terminal(project_name, prompt) -> {success, confirmation}` — finds Terminal window matching project name, types prompt via System Events
- `get_chrome_tab_info() -> {title, url}` — reads active Chrome tab
- `monitor_build(project_dir, ws, synthesize_fn) -> None` (async) — polls for `.jarvis_output.txt` completion marker, timeout 600s, notifies via WebSocket
- `execute_action(intent, projects) -> {success, confirmation, project_dir}` — routes by intent action type
- `_generate_project_name(prompt) -> str` — kebab-case from meaningful words
- `open_app(app_name) -> {success, confirmation}` — opens any Mac application via AppleScript
- `take_screenshot() -> bytes` — captures screen via screencapture command

### browser.py — Playwright Web Browsing

Uses Playwright (visible Chromium, not headless). User agent mimics Chrome.

- `search(query) -> list[SearchResult]` — DuckDuckGo HTML search (`https://html.duckduckgo.com/html/?q={query}`), extracts top 5 results via JS `.result` selector
- `visit(url) -> PageContent` — extracts text from main/article/body (strips nav, footer, ads, scripts), truncated to 5000 chars
- `screenshot(url, path=None) -> str` — full-page screenshot PNG
- `research(topic) -> ResearchResult` — search + visit top 3 + compile summary
- `click_element(selector) -> dict` — clicks element on current page
- `type_text(text) -> dict` — types text on current page
- `take_screenshot() -> bytes` — screenshot of current page for Claude vision
- `navigate(url) -> dict` — navigates to URL, returns title
- `close()` — cleanup

### work_mode.py — Persistent Claude Code Sessions

Interactive `claude -p` sessions for ongoing project work.

- `WorkSession` class with `start(working_dir, project_name)`, `send(user_text) -> str` (300s timeout), `stop()`, `restore() -> bool`
- `send()` builds command: `[claude_path, "-p", "--output-format", "text", "--dangerously-skip-permissions"]`, adds `"--continue"` if message_count > 0
- Session state saved to `data/active_session.json`
- `is_casual_question(text) -> bool` — detects casual chat (greetings, time/weather, short acknowledgments) to route to Haiku instead of Claude Code

### planner.py — Task Planning with Smart Questions

Interactive planning for build/fix/research/refactor tasks.

**Bypass phrases**: "just do it", "figure it out", "just go", "skip planning", "don't ask", "stop asking", "wing it", "surprise me", "do your thing"

**Smart defaults per task type**: build → React + Tailwind, fix → diagnose in-place, research → comprehensive summary, refactor → readability

**Question maps per task type** (each has key, question text, default):

- build: project?, tech_stack? (default React+Tailwind), details?
- fix: project?, error?, expected behavior?
- research: depth? (default quick overview), sources?, output format?
- refactor: project?, target file?, goal? (default readability)

**TaskPlanner class**: `start_planning()` → classifies request, builds question list, auto-matches project → `process_answer()` → records answers, advances questions → `handle_confirmation()` → yes/no/modify → `build_prompt()` → generates structured prompt for Claude Code

Classification uses Haiku LLM (`claude-haiku-4-5-20251001`, max_tokens: 400) or falls back to keyword heuristics.

---

## 3. Main Server (server.py)

This is the core — ~2300 lines. Build it carefully.

### Environment & Config

Load `.env` from server directory. Augment PATH for launchd (add `~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin`).

**Constants:**

```python
TTS_PROVIDER = os.getenv("TTS_PROVIDER", "auto")  # "elevenlabs", "fish", "auto"
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb")  # "George" British
ELEVENLABS_MODEL_ID = "eleven_turbo_v2_5"  # Turbo = 2-3x faster output
ELEVENLABS_API_URL = "https://api.elevenlabs.io/v1/text-to-speech"
FISH_VOICE_ID = os.getenv("FISH_VOICE_ID", "612b878b113047d9a770c069c8b4fdfe")
FISH_API_URL = "https://api.fish.audio/v1/tts"
USER_NAME = os.getenv("USER_NAME", "sir")
DEFAULT_PORT = 8340
```

### Speech-to-Text: Groq Whisper (PRIMARY)

Replaces Web Speech API for reliable, fast transcription. Web Speech API remains as browser-side fallback.

```python
from groq import Groq

groq_client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

async def transcribe_audio(audio_bytes: bytes, language: str = "en") -> str:
    """Transcribe audio using Groq Whisper — <300ms latency."""
    transcription = groq_client.audio.transcriptions.create(
        file=("audio.wav", audio_bytes),
        model="whisper-large-v3-turbo",
        language=language,
        response_format="text"
    )
    return transcription
```

**Why Groq Whisper over Web Speech API:**

- Web Speech API requires Chrome, breaks in other browsers
- Web Speech API has inconsistent latency (500ms-3s)
- Groq Whisper: <300ms, works with any audio input, supports Czech
- Free tier: 2000 minutes/day — more than enough

**Add WebSocket endpoint for audio upload:**

```
POST /api/transcribe → accepts audio blob, returns transcription text
```

### AI Model: Claude Sonnet with Streaming

Upgrade from Haiku to Sonnet for smarter responses. Streaming compensates for slightly higher latency — first words arrive just as fast.

```python
# In generate_response():
with client.messages.stream(
    model="claude-sonnet-4-6",      # smarter than Haiku
    max_tokens=1024,                 # more complex responses when needed
    system=system_prompt,
    messages=messages,
    tools=TOOLS,                     # tool calling for actions
) as stream:
    for text in stream.text_stream:
        yield text  # send chunks to TTS progressively
```

### Computer Use API — Screen Control

JARVIS can see the screen and interact with it. Add as a separate mode triggered by voice commands like "look at my screen", "click on that", "type this".

```python
COMPUTER_USE_TOOLS = [
    {
        "type": "computer_20250124",
        "name": "computer",
        "display_width_px": 1920,
        "display_height_px": 1080,
        "display_number": 1,
    },
    {
        "type": "bash_20250124",
        "name": "bash"
    },
    {
        "type": "text_editor_20250124",
        "name": "str_replace_based_edit_tool"
    }
]

# Usage in tool loop:
response = client.beta.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=4096,
    tools=COMPUTER_USE_TOOLS,
    betas=["computer-use-2025-01-24"],
    messages=messages
)
```

**What Computer Use enables:**

- Click on anything on screen
- Type text anywhere
- See what's on the monitor (screenshot → vision)
- Open apps, browse, post to social media
- Fill forms, navigate complex UIs

### The System Prompt

This defines JARVIS's personality. It MUST be included verbatim in server.py as a format string. Key variables: `{user_name}`, `{current_time}`, `{weather_info}`, `{screen_context}`, `{calendar_context}`, `{mail_context}`, `{active_tasks}`, `{dispatch_context}`, `{known_projects}`, `{project_dir}`.

**PERSONALITY RULES:**

- British butler elegance with dry wit
- Mix "sir" (~60%) and user's name (~40%), never both in same sentence
- Economy of language — 1 sentence ideal, 2 max, NEVER 3
- No markdown, no bullets — prose only (this is speech)
- Use contractions: "I'm", "you're", "don't"
- Use "..." for pauses, em dashes for pivots
- Calm when things go wrong
- Observational humor, never jokes
- Quiet swagger — confident without boasting
- Speaks Czech when Roman speaks Czech, English when Roman speaks English
- BANNED PHRASES: "Absolutely", "Great question", "I'd be happy to", "Of course", "How can I help", "Is there anything else", "I apologize", "As an AI", "Let me know if", "Feel free to", any sentence starting with "I"
- USE INSTEAD: "Will do, sir.", "Right away, sir.", "Understood.", "Consider it done.", "Done, sir."

**CAMERA-SAFE MODE (always on):**

- NEVER name specific people, companies, clients, or deals
- NEVER quote confidential numbers (revenue, salaries, deal amounts)
- DO speak in categories/counts: "three pending items", "a scheduled call"

**OFFERING ACTIONS:**

After summarizing, always offer ONE concrete action in question form: "Shall I add it to your calendar?" / "Would you like me to draft the follow-up?"

### Action Tag System

Tags embedded in LLM response, parsed by server:

```
[ACTION:BUILD] description — create a project via Claude Code
[ACTION:BROWSE] url or search query — open in Chrome
[ACTION:RESEARCH] detailed brief — deep research with web browsing
[ACTION:OPEN_TERMINAL] — fresh Claude Code terminal
[ACTION:PROMPT_PROJECT] project_name ||| prompt — connect to existing project
[ACTION:ADD_TASK] priority ||| title ||| description ||| due_date
[ACTION:ADD_NOTE] topic ||| content
[ACTION:COMPLETE_TASK] task_id
[ACTION:REMEMBER] content — store fact about user
[ACTION:CREATE_NOTE] title ||| body — create Apple Note
[ACTION:READ_NOTE] title search
[ACTION:SCREEN] — capture and describe screen
[ACTION:RUN_SKILL] skill-name ||| topic — run Claude Code slash command
[ACTION:OPEN_APP] app_name — open any Mac application
[ACTION:TELEGRAM] priority ||| message — send notification to Telegram
[ACTION:CREATE_VIDEO] topic ||| style — trigger video creation pipeline
[ACTION:OPEN_CALENDAR] — open Apple Calendar
[ACTION:SCHEDULE_EVENT] title ||| date ||| time — add calendar event
```

**CAPABILITIES listed in prompt:**

Open Terminal, Chrome, any Mac app, spawn Claude Code, create project folders, check Desktop projects/git, plan tasks by asking questions, see screen (windows + screenshot vision + Computer Use), read calendar, read email (READ-ONLY), read/create Apple Notes, manage tasks with priorities (🔴critical/🟠medium/🔵low), remember facts, send Telegram notifications, browse web and click elements, take screenshots, create videos.

### Action Tag Extraction

```python
ACTION_TAGS = ("BUILD", "BROWSE", "RESEARCH", "OPEN_TERMINAL", "PROMPT_PROJECT",
               "RUN_SKILL", "ADD_TASK", "ADD_NOTE", "COMPLETE_TASK", "REMEMBER",
               "CREATE_NOTE", "READ_NOTE", "SCREEN", "OPEN_APP", "TELEGRAM",
               "CREATE_VIDEO", "OPEN_CALENDAR", "SCHEDULE_EVENT")

_ACTION_PATTERN = re.compile(
    r'\[ACTION:(' + '|'.join(ACTION_TAGS) + r')\]\s*(.*?)$',
    re.DOTALL,
)
```

Extract action returns `(clean_text_for_tts, action_dict_or_none)`. Clean text = everything before the tag.

### Speech-to-Text Corrections

Apply before processing:

```python
STT_CORRECTIONS = {
    r"\bcloud code\b": "Claude Code",
    r"\bclock code\b": "Claude Code",
    r"\bquad code\b": "Claude Code",
    r"\bclawed code\b": "Claude Code",
    r"\bclod code\b": "Claude Code",
    r"\bcloud\b": "Claude",
    r"\bquad\b": "Claude",
    r"\btravis\b": "JARVIS",
    r"\bjarves\b": "JARVIS",
}
```

### Fast Action Detection

`detect_action_fast(text) -> dict | None` — keyword-based for obvious commands (no LLM needed). Only for messages < 25 words. Returns None to fall through to LLM.

Patterns:

- Screen: "look at my screen", "what's on my screen", "what do you see"
- Terminal: "open claude", "start claude", "launch claude"
- Calendar: "my calendar", "my schedule", "my meetings", "what's on today", "open calendar"
- Mail: "check my email", "any new emails", "unread mail"
- Tasks: "my tasks", "my to do", "open tasks"
- Dispatch: "where are we", "project status", "how's the build", "is it done"
- Usage: "usage", "api cost", "token usage", "what's the cost"
- Apps: "open spotify", "open chrome", "open finder", "open messages"

### TTS System

**Provider chain:** ElevenLabs Turbo first (primary), Fish Audio fallback, macOS `say` last resort.

**ElevenLabs call (PRIMARY):**

```python
POST https://api.elevenlabs.io/v1/text-to-speech/{ELEVENLABS_VOICE_ID}
Headers: xi-api-key: {key}, Content-Type: application/json, Accept: audio/mpeg
Body: {
    "text": text,
    "model_id": "eleven_turbo_v2_5",
    "voice_settings": {"stability": 0.45, "similarity_boost": 0.75, "style": 0.35, "use_speaker_boost": true}
}
```

Latch off ElevenLabs on 401/402/403/429 for rest of session.

**Fish Audio call (FALLBACK):**

```python
POST https://api.fish.audio/v1/tts
Headers: Authorization: Bearer {FISH_API_KEY}, Content-Type: application/json
Body: {"text": text, "reference_id": FISH_VOICE_ID, "format": "mp3"}
Returns: MP3 bytes
```

**macOS `say` fallback (LAST RESORT):** `say -v Daniel text` (British voice, 30s timeout)

### Natural Speech Chunking

Split text into chunks with pauses between for natural delivery:

```python
_PAUSE_SIR = 0.60    # after "sir." or "sir,"
_PAUSE_SENT = 0.45   # after . ? !
_PAUSE_DASH = 0.25   # after " — "
_PAUSE_COMMA = 0.18  # after ", "
_MIN_WORDS_FOR_CHUNKING = 6
_MAX_CHUNKS_PER_UTTERANCE = 6
_MERGE_IF_PAUSE_BELOW = 0.35
```

Algorithm: scan for break points (sir., sentence-end, em-dash, comma), build chunks, merge fragments <3 words with small pauses, cap at 6 chunks by merging smallest pauses.

### Chunked TTS Delivery

`speak_chunked(ws, text, full_text_for_ui=None) -> bool`:

1. Send `{type: "status", state: "speaking"}`
2. For each chunk: synthesize → send `{type: "audio", data: base64, text: ui_text}` (full text only on first chunk) → sleep(pause)
3. On cloud TTS failure: send `tts_fallback` message, switch to macOS `say` for remaining chunks
4. Returns True on success

### LLM Response Generation

`generate_response(text, client, task_mgr, projects, history, last_response, session_summary)`:

Build system prompt with:

- JARVIS_SYSTEM_PROMPT.format(...) with current time, weather, screen, calendar, mail, tasks, dispatches, projects
- Append memory context from `build_memory_context(text)`
- Append session summary if exists
- Append last response (first 150 chars) to avoid repetition

Messages: last 20 from history + current user message.

Model: `claude-sonnet-4-6`, max_tokens: 1024 (streaming).

### Markdown Stripping for TTS

Strip code blocks, inline code, bold/italic, headers, links, bullets, numbered lists, double newlines→period, single newlines→space. Also strip banned phrases.

### Echo Filter

Before processing transcript, check if it's JARVIS's own speech picked up by mic:

```python
echo_words = set(last_jarvis_response.lower().split())
user_words = set(user_text.lower().split())
overlap = len(echo_words & user_words)
ratio_user = overlap / max(1, len(user_words))
ratio_echo = overlap / max(1, len(echo_words))
max_ratio = max(ratio_user, ratio_echo)
if max_ratio > 0.45 and len(user_words) > 4:
    # Discard as echo
```

### Context Management (Three-Tier Memory)

**Tier 1: Immediate History** — last 20 messages in `messages` list

**Tier 2: Session Summary** — rolling Haiku summary of older messages, updated every 5 turns when history > 20

**Tier 3: Persistent Memory** — SQLite via memory module, extracted async after each turn

**Context cache** refreshed in background thread every 30s:

- Weather: `https://wttr.in/?format=%l:+%C,+%t` (free, no auth)
- Calendar: via calendar_access module
- Mail: via mail_access module
- Screen: via AppleScript (active windows)

### ClaudeTask Manager

Manages background `claude -p` subprocesses. Max 3 concurrent.

```python
@dataclass
class ClaudeTask:
    id: str              # uuid[:8]
    prompt: str
    status: str          # pending, running, completed, failed, cancelled
    working_dir: str
    pid: Optional[int]
    result: str
    error: str
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
```

`spawn(prompt, working_dir)` → creates project dir on Desktop if needed → writes prompt to `.jarvis_prompt.md` → opens Terminal with `cat .jarvis_prompt.md | claude -p --dangerously-skip-permissions | tee .jarvis_output.txt` → monitors output for completion marker → notifies via WebSocket.

### Project Scanner

`scan_projects()` — scans ~/Desktop for directories with `.git` subdirectory (depth 1), extracts branch from `.git/HEAD`.

### WebSocket Protocol

**Endpoint:** `ws://localhost:8340/ws/voice`

**Client → Server:**

```json
{"type": "transcript", "text": "user spoken text", "isFinal": true}
{"type": "audio_data", "data": "<base64 audio>", "format": "wav"}
{"type": "fix_self"}
```

**Server → Client:**

```json
{"type": "audio", "data": "<base64 MP3>", "text": "spoken text for UI"}
{"type": "status", "state": "idle|thinking|speaking|working"}
{"type": "text", "text": "fallback when no audio"}
{"type": "task_spawned", "task_id": "...", "prompt": "..."}
{"type": "task_complete", "name": "...", "summary": "..."}
{"type": "action_queued", "action": "...", "target": "..."}
{"type": "tts_fallback", "message": "switching to local voice"}
```

### WebSocket Handler Flow

On connect:

1. Register WebSocket with task manager
2. Send briefing greeting if >60s since last connection (weather + time-of-day)
3. Optionally play ambient audio

Main loop per transcript/audio message:

1. If audio_data: transcribe via Groq Whisper
2. Apply speech corrections
3. Check echo filter — discard if echo
4. Try `detect_action_fast()` — handle calendar/mail/tasks/screen instantly from cache
5. If no fast action: generate LLM response via `generate_response()`
6. Extract action tags from response
7. Strip markdown from speech text
8. Deliver speech via `speak_chunked()`
9. Dispatch action in background (BUILD, BROWSE, PROMPT_PROJECT, ADD_TASK w/ Telegram notify, etc.)
10. Store conversation in history
11. Extract memories in background
12. Send `{type: "status", state: "idle"}`

### REST API Routes

```
GET  /api/health     → {"status": "online", "name": "JARVIS", "version": "0.2.0"}
GET  /api/usage      → session/today/week/month/all-time token usage with costs
GET  /api/tasks      → list all tasks
GET  /api/tasks/{id} → single task
POST /api/tasks      → spawn new task {prompt, working_dir}
DELETE /api/tasks/{id} → cancel task
GET  /api/projects   → Desktop git repos
POST /api/restart    → restart server (2s delay)
POST /api/wake       → trigger wake greeting (requires X-Jarvis-Wake-Key header)
POST /api/transcribe → transcribe audio via Groq Whisper

# Settings
POST /api/settings/keys           → save API key to .env {key_name, key_value}
POST /api/settings/test-anthropic → test Anthropic key
POST /api/settings/test-fish      → test Fish Audio key
GET  /api/settings/status         → system status (installed tools, accessible services, env keys)
GET  /api/settings/preferences    → {user_name, calendar_accounts}
POST /api/settings/preferences    → save preferences to .env
```

### CORS

Allow origins: localhost:5173, localhost:8340, 127.0.0.1 variants (both http and https).

### SSL

Auto-enable HTTPS if `cert.pem` and `key.pem` exist in server directory. Or pass `--ssl` flag.

### Startup

```python
uvicorn.run("server:app", host="127.0.0.1", port=8340,
            ws_ping_interval=20, ws_ping_timeout=20,
            ssl_keyfile=..., ssl_certfile=...)
```

CLI args: `--host`, `--port`, `--reload`, `--ssl`

### Usage Tracking

Append to `data/usage_log.jsonl`:

```json
{
  "ts": 1709123456.789,
  "date": "2024-02-28",
  "type": "api|tts",
  "input_tokens": 1234,
  "output_tokens": 567
}
```

Cost calculation: input $3.00/1M tokens, output $15.00/1M tokens (Sonnet pricing).

---

## 4. Frontend

### frontend/index.html

```html
<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>JARVIS</title>
    <link rel="stylesheet" href="/src/style.css" />
  </head>
  <body>
    <canvas id="orb-canvas"></canvas>
    <div id="controls">
      <button id="btn-mute" title="Mute/Unmute">
        <svg
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.5"
        >
          <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
          <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
          <line x1="12" y1="19" x2="12" y2="23" />
        </svg>
      </button>
      <button id="btn-menu" title="Menu">
        <svg
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.5"
        >
          <circle cx="12" cy="12" r="1" />
          <circle cx="12" cy="5" r="1" />
          <circle cx="12" cy="19" r="1" />
        </svg>
      </button>
    </div>
    <div id="menu-dropdown" style="display:none">
      <button id="btn-settings">Settings</button>
      <button id="btn-restart">Restart Server</button>
      <button id="btn-fix-self">Fix Yourself</button>
    </div>
    <div id="status-text"></div>
    <div id="jarvis-label">JARVIS</div>
    <div id="error-text"></div>
    <script type="module" src="/src/main.ts"></script>
  </body>
</html>
```

### frontend/src/style.css

**Theme:** Near-black background (#050508), cyan accent (#0ea5e9 family), minimal UI.

Key styles:

- `html, body`: 100% viewport, overflow hidden, background #050508, system font
- `#orb-canvas`: fixed, full viewport
- `#status-text`: fixed bottom 40px center, rgba(14,165,233,0.5), 13px uppercase, 2px letter-spacing, 300 weight
- `#jarvis-label`: fixed bottom 16px center, rgba(14,165,233,0.2), 10px, 4px letter-spacing
- `#controls`: fixed top-right 16px, flex, gap 8px, z-index 20
- Control buttons: 36x36px, border 1px rgba(14,165,233,0.15), border-radius 8px, background rgba(14,165,233,0.05), color rgba(14,165,233,0.4). Hover: brighter.
- `.muted` state: red color rgba(239,68,68,0.6)
- `#menu-dropdown`: fixed top 58px right 16px, background rgba(10,10,15,0.95), backdrop-filter blur(12px), border-radius 8px
- `#error-text`: fixed top 40px center, red rgba(239,68,68,0.7), default opacity 0
- Settings panel: 420px slide-in from right, glass-morphism with 24px backdrop blur, status dots with glow animations

### frontend/src/ws.ts — WebSocket Client

Auto-connecting WebSocket with exponential backoff reconnection.

```typescript
export interface JarvisSocket {
  send(data: Record<string, unknown>): void;
  onMessage(handler: (msg: Record<string, unknown>) => void): void;
  onConnectionChange(handler: (connected: boolean) => void): void;
  close(): void;
  isConnected(): boolean;
}
```

- Initial reconnect delay: 1000ms, doubles on each failure, caps at 30000ms
- Resets delay on successful connect
- JSON parse all messages, broadcast to handlers
- Connection change notifications only fire on state transitions

### frontend/src/voice.ts — Speech Input & Audio Output

**VoiceInput** — Web Speech API (browser fallback) + Groq Whisper (primary):

```typescript
// Web Speech API as fallback
recognition.continuous = true;
recognition.interimResults = true;
recognition.lang = "en-US";
```

- Only emit final transcripts via `onTranscript` callback
- Auto-restart on `onend` if `shouldListen && !paused`
- **CRITICAL: `pause()` uses `abort()` not `stop()`** — `stop()` flushes buffered audio through the recognizer, causing JARVIS's own voice to be transcribed as user speech. `abort()` discards buffered audio immediately.
- Handle errors: "not-allowed" → show error, "no-speech" / "aborted" → ignore

**AudioPlayer** — Web Audio API:

```typescript
const audioCtx = new AudioContext();
const analyser = audioCtx.createAnalyser();
analyser.fftSize = 256;
analyser.smoothingTimeConstant = 0.8;
analyser.connect(audioCtx.destination);
```

- Queue-based: `enqueue(base64)` decodes base64 → AudioBuffer → queue → play sequentially
- `stop()` clears queue and stops current source
- `onFinished(cb)` fires when queue empties (all audio played)
- `getAnalyser()` returns the AnalyserNode for orb visualization
- Browser autoplay: resume AudioContext on click/keydown/touchstart. If suspended at page load, show unlock overlay ("CLICK TO ENABLE AUDIO" with "Chrome requires one click before I can speak, sir.")
- `ensureUnlocked()` — called on page load, shows overlay immediately if context is suspended

### frontend/src/main.ts — State Machine

**States:** `"idle" | "listening" | "thinking" | "speaking"`

**State transitions:**

- `idle`: delay 800ms then resume voiceInput (echo dissipation)
- `listening`: resume voiceInput
- `thinking`: pause voiceInput
- `speaking`: pause voiceInput

**Startup:**

1. Create orb, socket, audioPlayer, voiceInput
2. Connect audioPlayer analyser to orb: `orb.setAnalyser(audioPlayer.getAnalyser())`
3. After 1000ms: `voiceInput.start()`, transition to "listening"
4. After 2000ms: `checkFirstTimeSetup()` (opens settings if no API keys)

**Voice input handler:** on transcript → stop current audio → send `{type: "transcript", text, isFinal: true}` → transition to "thinking"

**Audio finished:** transition to "idle"

**WebSocket messages:**

- `audio`: if data, transition to "speaking", enqueue audio. If no data, transition to idle.
- `status`: thinking → transition thinking. working → transition thinking + show "working...". idle → transition idle.
- `task_complete`: show info toast "✓ {name} done"
- `action_queued`: show info toast "→ {action}"
- `tts_fallback`: show info for 4s

**Connection change:** on reconnect → show "✓ reconnected", restart voice, transition listening. On disconnect (after first successful connect) → show "reconnecting to JARVIS...", stop voice, transition idle.

**Mute button:** toggle `isMuted`, add/remove `.muted` class, pause/resume voice

**Menu:** toggle dropdown visibility, close on document click

**Restart:** POST /api/restart, reload after 4s

**Fix Self:** send `{type: "fix_self"}` via WebSocket

### frontend/src/orb.ts — Three.js Particle Orb Visualization

This is the visual identity of JARVIS. **Every number matters.**

```typescript
export type OrbState = "idle" | "listening" | "thinking" | "speaking";
export function createOrb(canvas: HTMLCanvasElement): Orb;
```

**Setup:**

- 2000 particles
- Renderer: WebGL, antialias, pixelRatio=devicePixelRatio, clearColor #050508
- Camera: PerspectiveCamera(45deg, aspect, 1, 1000), position.z = 80
- Particle material: PointsMaterial, color #4ca8e8, size 0.4, transparent, opacity 0.6, sizeAttenuation, AdditiveBlending, no depthWrite
- Connection lines: LineSegments, max 8000 segments, LineBasicMaterial #4ca8e8, AdditiveBlending, starts at opacity 0
- Electrons: Points, max 200, white #ffffff, size 0.8, AdditiveBlending

**Particle initialization (sphere distribution):**

```
theta = random() * PI * 2
phi = acos(2 * random() - 1)
r = pow(random(), 0.5) * 25
x = r * sin(phi) * cos(theta)
y = r * sin(phi) * sin(theta)
z = r * cos(phi)
phase[i] = random() * 1000
```

**State targets:**

| State     | Radius | Speed | Brightness | Size | Lines | Electrons |
| --------- | ------ | ----- | ---------- | ---- | ----- | --------- |
| idle      | 28     | 0.2   | 0.5        | 0.35 | 0.15  | 0         |
| listening | 22     | 0.3   | 0.65       | 0.4  | 0.4   | 0         |
| thinking  | 16     | 0.5   | 0.7        | 0.3  | 1.0   | 0.015     |
| speaking  | 18     | 0.2   | 0.7        | 0.4  | 0.8   | 0         |

**Interpolation:** all targets lerp at 0.02 per frame (2%).

**Audio analysis:**

- FFT size 256 → 128 bins
- Bass: bins 0-7, normalized by 8x255
- Mid: bins 8-23, normalized by 16x255
- Bass threshold: 0.05, Mid threshold: 0.1

**Particle physics per frame:**

```
// Sine/cosine noise motion
vel[x] += sin(t*0.05 + phase) * 0.001 * speed
vel[y] += cos(t*0.06 + phase*1.3) * 0.001 * speed
vel[z] += sin(t*0.055 + phase*0.7) * 0.001 * speed

// Position-influenced noise
vel[x] += sin(t*0.02 + phase*2.1 + y*0.1) * 0.0008 * speed
vel[y] += cos(t*0.025 + phase*1.7 + z*0.1) * 0.0008 * speed
vel[z] += sin(t*0.022 + phase*0.9 + x*0.1) * 0.0008 * speed

// Central attraction
dist = sqrt(x^2 + y^2 + z^2) || 0.01
pull = max(0, dist - radius) * 0.002 + 0.0003
vel -= (pos/dist) * pull

// Bass response: push outward
if bass > 0.05: vel += (pos/dist) * bass * 0.02

// Mid response (speaking only)
if state == "speaking" && mid > 0.1:
  pulse = sin(t*8 + phase)
  vel[x,y] += (pos/dist) * mid * 0.012 * pulse

// Drag: 0.992 per frame
vel *= 0.992
pos += vel
```

**Connection lines:**

- Max distance: 8 _ (1 + bass _ 0.5)
- Test every 4th particle (step = max(1, floor(2000/600)))
- Squared distance check for performance
- Opacity: lineAmount \* 0.12

**Electrons (thinking state only):**

- Max 3 alive, spawn every ~1 second
- Speed: 0.003 + random() \* 0.003 (2-4 second travel)
- Linear interpolation from start to end of a connection line
- Remove when t >= 1

**Transition tumble:**

- On state change: transitionEnergy = 1.0
- Decay: \*= 0.985 per frame
- Spin: x += energy _ 0.012 _ sin(t*1.7), y += energy * 0.015, z += energy _ 0.008 _ cos(t\*1.3)

**Depth Z breathing:**

- Default: sin(t*0.12) * 8
- Thinking: sin(t*0.3) * 15 + sin(t*0.9) * 6
- Speaking: sin(t*0.15) * 6 - bass \* 10
- Velocity-based approach: cloudZVel += (target - cloudZ) _ 0.008, cloudZVel _= 0.94

**Color shifts (lerp 0.015/frame):**

- Thinking: #6ec4ff (lighter cyan)
- Speaking: #5ab8f0
- Default: #4ca8e8

**Camera orbit:** x = sin(t*0.02)*5, y = cos(t*0.03)*3, lookAt(0, 0, cloudZ\*0.2)

### frontend/src/settings.ts — Settings Panel

Lazy-loaded sliding panel from right side with:

1. **API Keys section** — Anthropic key, Groq key, ElevenLabs key, Fish Audio key with test buttons
2. **Telegram section** — Bot Token, Chat ID with test button
3. **Connection Status** — green/red/yellow dots for Claude CLI, Calendar, Mail, Notes, Server, Groq, Telegram
4. **User Preferences** — Name, Calendar Accounts
5. **System Info** — Memory count, Task count, Server port, Uptime

**First-time setup wizard:** 3 steps — API keys (Anthropic + Groq + ElevenLabs) → test → name/preferences → done. Auto-opens if no Anthropic key detected.

API calls:

- `GET /api/settings/status` → populate status dots
- `GET /api/settings/preferences` → populate form
- `POST /api/settings/keys` → save key
- `POST /api/settings/test-anthropic` → test key
- `POST /api/settings/test-fish` → test key
- `POST /api/settings/preferences` → save preferences

---

## 5. Setup & Run Instructions

### Step-by-step (tested on macOS Sequoia)

```bash
# 1. Create Python virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 2. Install Python dependencies
pip install -r requirements.txt

# 3. Install Playwright browser (needed for web browsing)
playwright install chromium

# 4. Set up environment
cp .env.example .env
# Edit .env with your API keys (ANTHROPIC_API_KEY, ELEVENLABS_API_KEY, GROQ_API_KEY)

# 5. Install frontend dependencies
cd frontend && npm install && cd ..

# 6. Generate SSL certificates (required for mic access)
openssl req -x509 -newkey rsa:2048 -keyout key.pem -out cert.pem -days 365 -nodes -subj '/CN=localhost'

# 7. Start backend (Terminal 1)
python server.py

# 8. Start frontend (Terminal 2)
cd frontend && npm run dev

# 9. Open Chrome (MUST be Chrome — see troubleshooting)
open http://localhost:5173

# 10. Click anywhere on the page to enable audio, then speak
```

### Quick start (after first setup)

```bash
# Terminal 1:
cd ~/Desktop/jarvis && source .venv/bin/activate && python server.py

# Terminal 2:
cd ~/Desktop/jarvis/frontend && npm run dev

# Then open Chrome to localhost:5173
```

Or use `start.sh`:

```bash
chmod +x start.sh && ./start.sh
```

---

## 6. Troubleshooting (Common Issues)

### "No audio / JARVIS won't speak"

**Problem:** Browser blocks autoplay audio until user interacts with the page.
**Fix:** Click anywhere on the page first. You'll see a "CLICK TO ENABLE AUDIO" overlay if audio is blocked. One click and it works.

### "Speech recognition not working / mic not detected"

**Problem:** Web Speech API only works in Chrome. Safari, Firefox, Arc — none work.
**Fix:** Open `http://localhost:5173` in **Google Chrome** specifically. Not Brave, not Edge, not Safari. Chrome.

**If Chrome still doesn't detect mic:**

1. Go to `chrome://settings/content/microphone`
2. Make sure localhost:5173 is allowed
3. Check macOS System Preferences → Privacy & Security → Microphone → Chrome must be enabled
4. Try `https://localhost:5173` (with SSL) if HTTP doesn't prompt for mic

### "SSL certificate errors"

**Problem:** Self-signed cert causes browser warnings.
**Fix:**

1. When Chrome shows "Your connection is not private", click "Advanced" → "Proceed to localhost"
2. Or add the cert to macOS Keychain: `sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain cert.pem`

### "JARVIS echoes itself / transcribes its own speech"

**Problem:** Mic picks up JARVIS's TTS output and sends it back.
**Fix:** Already handled by the 800ms echo delay + echo filter in server.py. If still happening:

- Use headphones
- Lower speaker volume
- The echo filter checks word overlap (>45%) and discards matches

### "Calendar/Mail not working"

**Problem:** macOS security blocks AppleScript access.
**Fix:**

1. Open System Preferences → Privacy & Security → Automation
2. Allow Terminal (or your terminal app) to control Calendar.app and Mail.app
3. First run may show a permission popup — click "OK"

### "ElevenLabs voice sounds robotic / fails"

**Problem:** Wrong model or API limit hit.
**Fix:**

- Check you're using `eleven_turbo_v2_5` (not v1)
- Free tier = 10,000 chars/month. After that, JARVIS falls back to macOS `say` automatically
- Check ElevenLabs dashboard for usage

### "Groq Whisper not transcribing"

**Problem:** Missing or invalid GROQ_API_KEY.
**Fix:**

1. Get free key from console.groq.com
2. Add to .env: `GROQ_API_KEY=gsk_...`
3. Free tier = 2000 minutes/day (more than enough)
4. JARVIS falls back to Web Speech API if Groq fails

---

## 7. What JARVIS Can Do (Task Examples)

### Voice Commands (just say these):

| Say this...                                  | JARVIS does...                                   |
| -------------------------------------------- | ------------------------------------------------ |
| "What's on my calendar today?"               | Reads today's events from Apple Calendar         |
| "Check my email"                             | Shows unread count and recent messages           |
| "Add a task: fix the landing page, critical" | Creates task with 🔴 priority, notifies Telegram |
| "Open Chrome" / "Open Spotify"               | Opens the Mac app                                |
| "Look at my screen"                          | Takes screenshot, describes what's visible       |
| "Search for React best practices"            | Opens DuckDuckGo, reads top results              |
| "Build me a landing page for "               | Spawns Claude Code project                       |
| "What are my tasks?"                         | Lists open tasks by priority                     |
| "Mark task 3 as done"                        | Completes the task                               |
| "Remember that the deploy is on Friday"      | Stores in persistent memory                      |
| "Create a note about the meeting"            | Creates Apple Note                               |
| "Open my calendar"                           | Opens Apple Calendar app                         |
| "Plan my day"                                | Reviews calendar + tasks, suggests time blocks   |
| "Send this to my Telegram"                   | Sends message with priority color                |

### Priority System:

When adding tasks, JARVIS categorizes by urgency and sends color-coded Telegram notifications:

- 🔴 **Critical** — needs immediate attention, red alert
- 🟠 **Medium** — should be done today, orange
- 🔵 **Low** — can wait, blue, no rush

---

## Key Implementation Notes

1. **All AppleScript execution** uses `asyncio.create_subprocess_exec("osascript", "-e", script)` with timeouts
2. **All AppleScript output** uses `|||` as field delimiter to avoid conflicts with names/titles
3. **Escape quotes** in all AppleScript string interpolation: `value.replace('"', '\\"')`
4. **Port 8340** is hardcoded in multiple places (server, vite proxy, frontend WebSocket)
5. **The 800ms echo delay** in main.ts is critical — without it, JARVIS's TTS gets picked up by the mic and transcribed as user speech
6. **`abort()` vs `stop()`** in voice.ts pause — `stop()` flushes buffered audio and causes echo, `abort()` discards it
7. **Usage logging** is append-only JSONL at `data/usage_log.jsonl`
8. **Background context refresh** runs in a daemon thread (not asyncio) every 30 seconds
9. **Session summary** updates every 5 turns when history exceeds 20 messages
10. **Memory extraction** runs async after every user message >15 chars, never blocks response
11. **Groq Whisper** is primary STT — Web Speech API is browser-side fallback only
12. **Claude Sonnet** replaces Haiku for smarter responses — streaming compensates for latency
13. **Computer Use API** runs in a separate mode for screen interaction tasks
14. **Telegram notifications** are fire-and-forget — never block the voice response
15. **ElevenLabs Turbo** (`eleven_turbo_v2_5`) is 2-3x faster than standard model
