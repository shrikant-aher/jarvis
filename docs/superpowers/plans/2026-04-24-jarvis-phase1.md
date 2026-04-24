# JARVIS Phase 1 — Core Voice Loop Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a fully working speak→think→respond voice loop: Groq Whisper STT → Claude Sonnet AI (streaming) → ElevenLabs TTS, with a Three.js particle orb visualizing audio state.

**Architecture:** FastAPI backend serves a WebSocket at `/ws/voice`; receives transcripts or raw audio from the browser; transcribes audio via Groq Whisper; streams Claude Sonnet responses; synthesizes speech via ElevenLabs Turbo (Fish Audio and macOS `say` as fallbacks); delivers chunked base64 MP3 audio over WebSocket. Vite+TypeScript frontend renders a Three.js particle orb, captures mic input via Web Speech API, plays audio chunks via Web Audio API, and manages four states (idle/listening/thinking/speaking).

**Tech Stack:** Python 3.11+, FastAPI, uvicorn, Anthropic SDK (`claude-sonnet-4-6`), Groq SDK (`whisper-large-v3-turbo`), httpx, SQLite FTS5, python-dotenv; Vite 6, TypeScript 5, Three.js 0.183

---

## File Map

| File | Responsibility |
|------|---------------|
| `memory.py` | SQLite DB: memories, tasks, notes; FTS5 search; context building; async memory extraction |
| `server.py` | FastAPI app, WebSocket handler, STT, LLM, TTS, chunking, echo filter, session management, REST |
| `frontend/src/ws.ts` | Auto-reconnecting WebSocket client with exponential backoff |
| `frontend/src/voice.ts` | Web Speech API mic input + Web Audio API queue player with AnalyserNode |
| `frontend/src/orb.ts` | Three.js 2000-particle orb, 4 states, audio-reactive |
| `frontend/src/main.ts` | State machine wiring orb + voice + WebSocket |
| `frontend/src/style.css` | Dark theme, cyan accent, minimal controls |
| `frontend/index.html` | Canvas + controls markup |
| `tests/test_memory.py` | Unit tests for memory module |
| `tests/test_server_utils.py` | Unit tests for STT corrections, echo filter, strip_markdown, chunk_text |
| `tests/test_server_rest.py` | Integration tests for REST endpoints using FastAPI TestClient |

---

## Task 1: Directory structure + config files

**Files:**
- Create: `data/` (dir)
- Create: `data/ambient/` (dir)
- Create: `frontend/src/` (dir)
- Create: `scripts/` (dir)
- Create: `helpers/` (dir)
- Create: `tests/` (dir)
- Create: `.env.example`
- Create: `.gitignore`
- Create: `requirements.txt`
- Create: `frontend/package.json`
- Create: `frontend/tsconfig.json`
- Create: `frontend/vite.config.ts`

- [ ] **Step 1: Create directories**

```bash
mkdir -p data/ambient frontend/src scripts helpers tests
touch tests/__init__.py
```

- [ ] **Step 2: Create `.env.example`**

```bash
cat > .env.example << 'EOF'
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
EOF
```

- [ ] **Step 3: Create `.gitignore`**

```bash
cat > .gitignore << 'EOF'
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
EOF
```

- [ ] **Step 4: Create `requirements.txt`**

```bash
cat > requirements.txt << 'EOF'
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
python-dotenv>=1.0.0
pytest>=8.0.0
pytest-asyncio>=0.23.0
httpx>=0.27.0
EOF
```

- [ ] **Step 5: Create `frontend/package.json`**

```bash
cat > frontend/package.json << 'EOF'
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
EOF
```

- [ ] **Step 6: Create `frontend/tsconfig.json`**

```bash
cat > frontend/tsconfig.json << 'EOF'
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
EOF
```

- [ ] **Step 7: Create `frontend/vite.config.ts`**

```bash
cat > frontend/vite.config.ts << 'EOF'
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
EOF
```

- [ ] **Step 8: Commit**

```bash
git init
git add .env.example .gitignore requirements.txt frontend/package.json frontend/tsconfig.json frontend/vite.config.ts
git commit -m "feat: project scaffold — config files and directory structure"
```

---

## Task 2: memory.py — complete implementation

**Files:**
- Create: `memory.py`
- Create: `tests/test_memory.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_memory.py`:

```python
import os
import time
import tempfile
import pytest

# Point DB at a temp file so tests don't touch production data
os.environ.setdefault("JARVIS_DB_PATH", ":memory:")

import memory


def test_init_db_creates_tables():
    memory.init_db()
    conn = memory._get_conn()
    cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = {r[0] for r in cur.fetchall()}
    assert "memories" in tables
    assert "tasks" in tables
    assert "notes" in tables


def test_remember_returns_id():
    memory.init_db()
    rid = memory.remember("user likes dark mode", mem_type="preference", importance=7)
    assert isinstance(rid, int)
    assert rid > 0


def test_recall_finds_match():
    memory.init_db()
    memory.remember("prefers TypeScript over JavaScript", mem_type="preference", importance=8)
    results = memory.recall("TypeScript")
    assert len(results) > 0
    assert any("TypeScript" in r["content"] for r in results)


def test_recall_empty_on_no_match():
    memory.init_db()
    results = memory.recall("xyzzy_not_a_real_word_12345")
    assert results == []


def test_create_and_get_task():
    memory.init_db()
    tid = memory.create_task(
        title="Fix login bug",
        description="Users can't log in on mobile",
        priority="critical",
        due_date="2026-04-25",
        due_time="",
        project="web-app",
        tags=["bug", "mobile"],
    )
    assert isinstance(tid, int)
    tasks = memory.get_open_tasks()
    assert any(t["id"] == tid for t in tasks)


def test_get_open_tasks_priority_order():
    memory.init_db()
    memory.create_task("low thing", priority="low")
    memory.create_task("critical thing", priority="critical")
    memory.create_task("medium thing", priority="medium")
    tasks = memory.get_open_tasks()
    priorities = [t["priority"] for t in tasks]
    # critical must come before medium, medium before low
    ci = next((i for i, p in enumerate(priorities) if p == "critical"), None)
    mi = next((i for i, p in enumerate(priorities) if p == "medium"), None)
    li = next((i for i, p in enumerate(priorities) if p == "low"), None)
    if ci is not None and mi is not None:
        assert ci < mi
    if mi is not None and li is not None:
        assert mi < li


def test_complete_task():
    memory.init_db()
    tid = memory.create_task("finish report", priority="medium")
    memory.complete_task(tid)
    tasks = memory.get_open_tasks()
    assert not any(t["id"] == tid for t in tasks)


def test_create_and_search_note():
    memory.init_db()
    nid = memory.create_note(
        content="Meeting notes: agreed on v2 launch date",
        title="v2 Meeting",
        topic="planning",
        tags=["meeting"],
    )
    assert isinstance(nid, int)
    results = memory.search_notes("launch date", limit=5)
    assert len(results) > 0


def test_build_memory_context_returns_string():
    memory.init_db()
    ctx = memory.build_memory_context("what are my tasks today")
    assert isinstance(ctx, str)


def test_format_tasks_for_voice_empty():
    result = memory.format_tasks_for_voice([])
    assert "clear" in result.lower() or "no" in result.lower()


def test_format_tasks_for_voice_with_tasks():
    tasks = [
        {"id": 1, "title": "Deploy app", "priority": "critical", "due_date": "", "project": ""},
        {"id": 2, "title": "Write tests", "priority": "medium", "due_date": "", "project": ""},
    ]
    result = memory.format_tasks_for_voice(tasks)
    assert "critical" in result.lower() or "🔴" in result
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
cd /path/to/jarvis
python -m pytest tests/test_memory.py -v 2>&1 | head -30
```

Expected: `ModuleNotFoundError: No module named 'memory'`

- [ ] **Step 3: Implement `memory.py`**

Create `memory.py`:

```python
import os
import re
import json
import time
import sqlite3
import asyncio
from pathlib import Path
from typing import Optional

_DB_PATH = os.getenv("JARVIS_DB_PATH", str(Path(__file__).parent / "data" / "jarvis.db"))

PRIORITY_EMOJI = {
    "critical": "🔴",
    "medium": "🟠",
    "low": "🔵",
}

_PRIORITY_ORDER = {"critical": 0, "medium": 1, "low": 2}


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(_DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    Path(_DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = _get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL,
            content TEXT NOT NULL,
            source TEXT DEFAULT '',
            importance INTEGER DEFAULT 5,
            created_at REAL NOT NULL,
            last_accessed REAL,
            access_count INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            priority TEXT DEFAULT 'medium',
            status TEXT DEFAULT 'open',
            due_date TEXT,
            due_time TEXT,
            project TEXT DEFAULT '',
            tags TEXT DEFAULT '[]',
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

        CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts
            USING fts5(content, type, source, content='memories', content_rowid='id');

        CREATE VIRTUAL TABLE IF NOT EXISTS task_fts
            USING fts5(title, description, project, notes, content='tasks', content_rowid='id');

        CREATE VIRTUAL TABLE IF NOT EXISTS note_fts
            USING fts5(title, content, topic, content='notes', content_rowid='id');
    """)
    conn.commit()
    conn.close()


def _sanitize_fts_query(query: str) -> str:
    """Remove FTS operators and apostrophes, keep words >2 chars, max 5 words joined with OR."""
    query = query.replace("'", "").replace('"', "")
    for op in ["AND", "OR", "NOT", "NEAR"]:
        query = re.sub(rf'\b{op}\b', '', query)
    words = [w for w in query.split() if len(w) > 2][:5]
    return " OR ".join(words) if words else ""


def remember(content: str, mem_type: str = "fact", source: str = "", importance: int = 5) -> int:
    conn = _get_conn()
    now = time.time()
    cur = conn.execute(
        "INSERT INTO memories (type, content, source, importance, created_at) VALUES (?, ?, ?, ?, ?)",
        (mem_type, content, source, importance, now),
    )
    rowid = cur.lastrowid
    conn.execute(
        "INSERT INTO memory_fts(rowid, content, type, source) VALUES (?, ?, ?, ?)",
        (rowid, content, mem_type, source),
    )
    conn.commit()
    conn.close()
    return rowid


def recall(query: str, limit: int = 5) -> list[dict]:
    fts_query = _sanitize_fts_query(query)
    if not fts_query:
        return []
    conn = _get_conn()
    try:
        rows = conn.execute(
            """SELECT m.* FROM memories m
               JOIN memory_fts fts ON fts.rowid = m.id
               WHERE memory_fts MATCH ?
               ORDER BY m.importance DESC, m.created_at DESC
               LIMIT ?""",
            (fts_query, limit),
        ).fetchall()
    except sqlite3.OperationalError:
        conn.close()
        return []
    now = time.time()
    results = []
    for row in rows:
        conn.execute(
            "UPDATE memories SET last_accessed=?, access_count=access_count+1 WHERE id=?",
            (now, row["id"]),
        )
        results.append(dict(row))
    conn.commit()
    conn.close()
    return results


def get_recent_memories(limit: int = 10) -> list[dict]:
    conn = _get_conn()
    rows = conn.execute(
        "SELECT * FROM memories ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_important_memories(limit: int = 10) -> list[dict]:
    conn = _get_conn()
    rows = conn.execute(
        "SELECT * FROM memories ORDER BY importance DESC, created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def create_task(
    title: str,
    description: str = "",
    priority: str = "medium",
    due_date: str = "",
    due_time: str = "",
    project: str = "",
    tags: list | None = None,
) -> int:
    tags = tags or []
    conn = _get_conn()
    now = time.time()
    cur = conn.execute(
        """INSERT INTO tasks (title, description, priority, due_date, due_time, project, tags, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (title, description, priority, due_date or None, due_time or None, project, json.dumps(tags), now),
    )
    rowid = cur.lastrowid
    conn.execute(
        "INSERT INTO task_fts(rowid, title, description, project, notes) VALUES (?, ?, ?, ?, ?)",
        (rowid, title, description, project, ""),
    )
    conn.commit()
    conn.close()
    return rowid


def get_open_tasks(project: Optional[str] = None) -> list[dict]:
    conn = _get_conn()
    if project:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE status='open' AND project=? ORDER BY created_at DESC",
            (project,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE status='open' ORDER BY created_at DESC"
        ).fetchall()
    conn.close()
    tasks = [dict(r) for r in rows]
    tasks.sort(key=lambda t: (_PRIORITY_ORDER.get(t["priority"], 99), t["due_date"] or "9999"))
    return tasks


def get_tasks_for_date(date_str: str) -> list[dict]:
    conn = _get_conn()
    rows = conn.execute(
        "SELECT * FROM tasks WHERE status='open' AND due_date=?", (date_str,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def complete_task(task_id: int):
    conn = _get_conn()
    conn.execute(
        "UPDATE tasks SET status='done', completed_at=? WHERE id=?",
        (time.time(), task_id),
    )
    conn.commit()
    conn.close()


def search_tasks(query: str, limit: int = 5) -> list[dict]:
    fts_query = _sanitize_fts_query(query)
    if not fts_query:
        return []
    conn = _get_conn()
    try:
        rows = conn.execute(
            """SELECT t.* FROM tasks t
               JOIN task_fts fts ON fts.rowid = t.id
               WHERE task_fts MATCH ? AND t.status='open'
               LIMIT ?""",
            (fts_query, limit),
        ).fetchall()
    except sqlite3.OperationalError:
        conn.close()
        return []
    conn.close()
    return [dict(r) for r in rows]


def create_note(
    content: str,
    title: str = "",
    topic: str = "",
    tags: list | None = None,
) -> int:
    tags = tags or []
    conn = _get_conn()
    now = time.time()
    cur = conn.execute(
        "INSERT INTO notes (title, content, topic, tags, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
        (title, content, topic, json.dumps(tags), now, now),
    )
    rowid = cur.lastrowid
    conn.execute(
        "INSERT INTO note_fts(rowid, title, content, topic) VALUES (?, ?, ?, ?)",
        (rowid, title, content, topic),
    )
    conn.commit()
    conn.close()
    return rowid


def search_notes(query: str, limit: int = 5) -> list[dict]:
    fts_query = _sanitize_fts_query(query)
    if not fts_query:
        return []
    conn = _get_conn()
    try:
        rows = conn.execute(
            """SELECT n.* FROM notes n
               JOIN note_fts fts ON fts.rowid = n.id
               WHERE note_fts MATCH ?
               ORDER BY n.created_at DESC
               LIMIT ?""",
            (fts_query, limit),
        ).fetchall()
    except sqlite3.OperationalError:
        conn.close()
        return []
    conn.close()
    return [dict(r) for r in rows]


def build_memory_context(user_message: str) -> str:
    """Build memory context string for LLM system prompt."""
    parts = []

    # High-priority open tasks (up to 5)
    tasks = get_open_tasks()[:5]
    if tasks:
        task_lines = []
        for t in tasks:
            emoji = PRIORITY_EMOJI.get(t["priority"], "🔵")
            line = f"{emoji} [{t['id']}] {t['title']}"
            if t.get("due_date"):
                line += f" (due {t['due_date']})"
            task_lines.append(line)
        parts.append("Open tasks:\n" + "\n".join(task_lines))

    # Relevant memories from FTS search
    relevant = recall(user_message, limit=3)
    seen_ids = set()
    memory_lines = []
    for m in relevant:
        seen_ids.add(m["id"])
        memory_lines.append(f"- [{m['type']}] {m['content']}")

    # Important memories (deduplicated)
    important = get_important_memories(limit=3)
    for m in important:
        if m["id"] not in seen_ids:
            seen_ids.add(m["id"])
            memory_lines.append(f"- [{m['type']}] {m['content']}")

    if memory_lines:
        parts.append("Remembered facts:\n" + "\n".join(memory_lines))

    return "\n\n".join(parts)


def format_tasks_for_voice(tasks: list[dict]) -> str:
    """Return voice-friendly task summary."""
    if not tasks:
        return "No open tasks, sir."
    critical = [t for t in tasks if t.get("priority") == "critical"]
    medium = [t for t in tasks if t.get("priority") == "medium"]
    low = [t for t in tasks if t.get("priority") == "low"]
    parts = []
    if critical:
        parts.append(f"{len(critical)} critical")
    if medium:
        parts.append(f"{len(medium)} medium priority")
    if low:
        parts.append(f"{len(low)} low priority")
    summary = ", ".join(parts)
    return f"You have {summary} {'item' if len(tasks)==1 else 'items'}, sir."


def format_plan_for_voice(tasks: list[dict], events: list[dict]) -> str:
    """Combine calendar events + tasks for day planning."""
    parts = []
    if events:
        parts.append(f"{len(events)} calendar event{'s' if len(events)>1 else ''} today.")
    if tasks:
        parts.append(format_tasks_for_voice(tasks))
    else:
        parts.append("No open tasks.")
    return " ".join(parts)


async def extract_memories(user_text: str, jarvis_response: str, anthropic_client) -> list[str]:
    """Extract concrete facts from conversation using Haiku. Fire-and-forget."""
    if len(user_text) <= 15:
        return []
    context = f"User: {user_text}\nJARVIS: {jarvis_response}"
    try:
        msg = anthropic_client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=200,
            system=(
                "Extract CONCRETE facts from this conversation snippet. "
                "Only extract: user preferences, decisions, names, dates, plans, goals. "
                "Return a JSON array of objects with keys: type (fact/preference/project/person/decision), "
                "content (the fact as a short string), importance (1-10). "
                "Return [] if nothing concrete to extract. Return ONLY valid JSON."
            ),
            messages=[{"role": "user", "content": context}],
        )
        raw = msg.content[0].text.strip()
        facts = json.loads(raw)
        stored = []
        for f in facts:
            if isinstance(f, dict) and "content" in f:
                remember(
                    f["content"],
                    mem_type=f.get("type", "fact"),
                    importance=int(f.get("importance", 5)),
                )
                stored.append(f["content"])
        return stored
    except Exception:
        return []


init_db()
```

- [ ] **Step 4: Install dependencies and run tests**

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest tests/test_memory.py -v
```

Expected: all tests pass. If FTS5 is not available in your SQLite build (unlikely on macOS), the recall tests will return empty lists — that's acceptable.

- [ ] **Step 5: Commit**

```bash
git add memory.py tests/test_memory.py
git commit -m "feat: memory module — SQLite memories, tasks, notes with FTS5 search"
```

---

## Task 3: server.py — FastAPI skeleton + health endpoint

**Files:**
- Create: `server.py` (skeleton only)
- Create: `tests/test_server_rest.py`

- [ ] **Step 1: Write failing test**

Create `tests/test_server_rest.py`:

```python
import os
os.environ.setdefault("JARVIS_DB_PATH", ":memory:")
os.environ.setdefault("ANTHROPIC_API_KEY", "test")
os.environ.setdefault("GROQ_API_KEY", "test")
os.environ.setdefault("ELEVENLABS_API_KEY", "test")

from fastapi.testclient import TestClient


def get_client():
    import importlib
    import server
    importlib.reload(server)
    return TestClient(server.app)


def test_health():
    client = get_client()
    r = client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "online"
    assert data["name"] == "JARVIS"
    assert "version" in data
```

- [ ] **Step 2: Run test (expect failure)**

```bash
python -m pytest tests/test_server_rest.py::test_health -v
```

Expected: `ModuleNotFoundError: No module named 'server'`

- [ ] **Step 3: Create `server.py` skeleton**

```python
"""JARVIS server — Phase 1 core voice loop."""

from __future__ import annotations

import os
import re
import time
import json
import base64
import asyncio
import argparse
import threading
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

# ── Environment ─────────────────────────────────────────────────────────────
_SERVER_DIR = Path(__file__).parent
load_dotenv(_SERVER_DIR / ".env")

# Augment PATH for launchd environments
for _p in [os.path.expanduser("~/.local/bin"), "/opt/homebrew/bin", "/usr/local/bin"]:
    if _p not in os.environ.get("PATH", ""):
        os.environ["PATH"] = _p + ":" + os.environ.get("PATH", "")

import httpx
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import uvicorn

# ── Constants ────────────────────────────────────────────────────────────────
TTS_PROVIDER         = os.getenv("TTS_PROVIDER", "auto")
ELEVENLABS_VOICE_ID  = os.getenv("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb")
ELEVENLABS_MODEL_ID  = "eleven_turbo_v2_5"
ELEVENLABS_API_URL   = "https://api.elevenlabs.io/v1/text-to-speech"
FISH_VOICE_ID        = os.getenv("FISH_VOICE_ID", "612b878b113047d9a770c069c8b4fdfe")
FISH_API_URL         = "https://api.fish.audio/v1/tts"
USER_NAME            = os.getenv("USER_NAME", "sir")
DEFAULT_PORT         = 8340

ANTHROPIC_API_KEY    = os.getenv("ANTHROPIC_API_KEY", "")
ELEVENLABS_API_KEY   = os.getenv("ELEVENLABS_API_KEY", "")
GROQ_API_KEY         = os.getenv("GROQ_API_KEY", "")
FISH_API_KEY         = os.getenv("FISH_API_KEY", "")

# ── FastAPI app ──────────────────────────────────────────────────────────────
app = FastAPI(title="JARVIS", version="0.2.0")

_ORIGINS = [
    "http://localhost:5173", "https://localhost:5173",
    "http://localhost:8340", "https://localhost:8340",
    "http://127.0.0.1:5173", "https://127.0.0.1:5173",
    "http://127.0.0.1:8340", "https://127.0.0.1:8340",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── REST: health ─────────────────────────────────────────────────────────────
@app.get("/api/health")
async def health():
    return {"status": "online", "name": "JARVIS", "version": "0.2.0"}
```

- [ ] **Step 4: Run test**

```bash
python -m pytest tests/test_server_rest.py::test_health -v
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add server.py tests/test_server_rest.py
git commit -m "feat: server skeleton — FastAPI app, CORS, health endpoint"
```

---

## Task 4: server.py — pure utility functions

**Files:**
- Modify: `server.py` (append utility functions)
- Create: `tests/test_server_utils.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_server_utils.py`:

```python
import os
os.environ.setdefault("JARVIS_DB_PATH", ":memory:")
os.environ.setdefault("ANTHROPIC_API_KEY", "test")
os.environ.setdefault("GROQ_API_KEY", "test")
os.environ.setdefault("ELEVENLABS_API_KEY", "test")

import server


# ── STT corrections ──────────────────────────────────────────────────────────

def test_stt_cloud_code():
    assert server.apply_stt_corrections("cloud code is great") == "Claude Code is great"

def test_stt_clock_code():
    assert server.apply_stt_corrections("clock code helped me") == "Claude Code helped me"

def test_stt_travis():
    assert server.apply_stt_corrections("travis open chrome") == "JARVIS open chrome"

def test_stt_quad_code():
    assert server.apply_stt_corrections("quad code fixed it") == "Claude Code fixed it"

def test_stt_no_change():
    assert server.apply_stt_corrections("open spotify") == "open spotify"


# ── Echo filter ──────────────────────────────────────────────────────────────

def test_is_echo_true_high_overlap():
    jarvis_said = "Right away sir I will open Chrome for you now"
    user_said   = "right away sir I will open Chrome for you now"
    assert server.is_echo(user_said, jarvis_said) is True

def test_is_echo_false_low_overlap():
    jarvis_said = "Right away sir I will open Chrome"
    user_said   = "what is the weather like today"
    assert server.is_echo(user_said, jarvis_said) is False

def test_is_echo_false_short_text():
    jarvis_said = "Right away sir I will help you with that task done"
    user_said   = "done"  # too short (<=4 words)
    assert server.is_echo(user_said, jarvis_said) is False


# ── strip_markdown ────────────────────────────────────────────────────────────

def test_strip_markdown_code_block():
    text = "Here is code:\n```python\nprint('hello')\n```\nDone."
    result = server.strip_markdown(text)
    assert "```" not in result
    assert "print" not in result

def test_strip_markdown_bold():
    result = server.strip_markdown("This is **bold** text.")
    assert "**" not in result
    assert "bold" in result

def test_strip_markdown_bullets():
    result = server.strip_markdown("Items:\n- one\n- two\n- three")
    assert "- " not in result
    assert "one" in result

def test_strip_markdown_headers():
    result = server.strip_markdown("## Section\nContent here.")
    assert "##" not in result
    assert "Section" in result


# ── chunk_text ────────────────────────────────────────────────────────────────

def test_chunk_short_text_no_split():
    chunks = server.chunk_text("Hello sir.")
    assert len(chunks) == 1
    assert chunks[0][0] == "Hello sir."

def test_chunk_sir_gets_longer_pause():
    text = "Right away, sir. The task is done."
    chunks = server.chunk_text(text)
    # Find chunk ending with "sir"
    sir_chunk = next((c for c in chunks if "sir" in c[0].lower()), None)
    if sir_chunk:
        assert sir_chunk[1] >= 0.45  # at least sentence pause

def test_chunk_max_six_chunks():
    # Long text with many break points
    text = "One, two, three, four, five, six, seven, eight, nine, ten, eleven, twelve, sir."
    chunks = server.chunk_text(text)
    assert len(chunks) <= 6

def test_chunk_empty_string():
    chunks = server.chunk_text("")
    assert chunks == [("", 0.0)]
```

- [ ] **Step 2: Run tests (expect failure)**

```bash
python -m pytest tests/test_server_utils.py -v 2>&1 | head -20
```

Expected: `AttributeError: module 'server' has no attribute 'apply_stt_corrections'`

- [ ] **Step 3: Add utility functions to `server.py`**

Append to `server.py` after the health endpoint:

```python
# ── STT corrections ──────────────────────────────────────────────────────────

_STT_CORRECTIONS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bcloud code\b",  re.IGNORECASE), "Claude Code"),
    (re.compile(r"\bclock code\b",  re.IGNORECASE), "Claude Code"),
    (re.compile(r"\bquad code\b",   re.IGNORECASE), "Claude Code"),
    (re.compile(r"\bclawed code\b", re.IGNORECASE), "Claude Code"),
    (re.compile(r"\bclod code\b",   re.IGNORECASE), "Claude Code"),
    (re.compile(r"\bcloud\b",       re.IGNORECASE), "Claude"),
    (re.compile(r"\bquad\b",        re.IGNORECASE), "Claude"),
    (re.compile(r"\btravis\b",      re.IGNORECASE), "JARVIS"),
    (re.compile(r"\bjarves\b",      re.IGNORECASE), "JARVIS"),
]


def apply_stt_corrections(text: str) -> str:
    for pattern, replacement in _STT_CORRECTIONS:
        text = pattern.sub(replacement, text)
    return text


# ── Echo filter ──────────────────────────────────────────────────────────────

def is_echo(user_text: str, last_jarvis_response: str) -> bool:
    """Return True if user_text looks like JARVIS's own speech picked up by mic."""
    if not last_jarvis_response:
        return False
    echo_words = set(last_jarvis_response.lower().split())
    user_words = set(user_text.lower().split())
    if len(user_words) <= 4:
        return False
    overlap = len(echo_words & user_words)
    ratio_user = overlap / max(1, len(user_words))
    ratio_echo = overlap / max(1, len(echo_words))
    return max(ratio_user, ratio_echo) > 0.45


# ── Markdown stripping for TTS ────────────────────────────────────────────────

def strip_markdown(text: str) -> str:
    """Strip markdown formatting so TTS reads clean prose."""
    text = re.sub(r"```[\s\S]*?```", "", text)          # fenced code blocks
    text = re.sub(r"`[^`]+`", "", text)                  # inline code
    text = re.sub(r"\*{1,3}([^*]+)\*{1,3}", r"\1", text) # bold/italic
    text = re.sub(r"_{1,3}([^_]+)_{1,3}", r"\1", text)   # underscore bold/italic
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)  # headers
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text) # links
    text = re.sub(r"^\s*[-*+]\s+", "", text, flags=re.MULTILINE)  # bullets
    text = re.sub(r"^\s*\d+\.\s+", "", text, flags=re.MULTILINE)  # numbered lists
    text = re.sub(r"\n\n+", ". ", text)                  # double newlines → period
    text = re.sub(r"\n", " ", text)                      # single newlines → space
    text = re.sub(r"  +", " ", text)                     # collapse spaces
    return text.strip()


# ── Speech chunking ───────────────────────────────────────────────────────────

_PAUSE_SIR   = 0.60   # after "sir." or "sir,"
_PAUSE_SENT  = 0.45   # after . ? !
_PAUSE_DASH  = 0.25   # after " — "
_PAUSE_COMMA = 0.18   # after ", "
_MIN_WORDS_FOR_CHUNKING = 6
_MAX_CHUNKS_PER_UTTERANCE = 6


def chunk_text(text: str) -> list[tuple[str, float]]:
    """Split text into (chunk, pause_after_seconds) pairs for natural TTS delivery."""
    if not text:
        return [("", 0.0)]
    words = text.split()
    if len(words) < _MIN_WORDS_FOR_CHUNKING:
        return [(text, 0.0)]

    # Collect break positions: {char_pos: pause_seconds}
    breaks: dict[int, float] = {}

    def _add(pos: int, pause: float):
        breaks[pos] = max(breaks.get(pos, 0.0), pause)

    for m in re.finditer(r"\bsir[.,]", text, re.IGNORECASE):
        _add(m.end(), _PAUSE_SIR)
    for m in re.finditer(r"[.?!](?=\s|$)", text):
        _add(m.end(), _PAUSE_SENT)
    for m in re.finditer(r"\s—\s", text):
        _add(m.start() + 2, _PAUSE_DASH)
    for m in re.finditer(r",\s", text):
        _add(m.start() + 1, _PAUSE_COMMA)

    if not breaks:
        return [(text, 0.0)]

    sorted_breaks = sorted(breaks.items())  # [(pos, pause), ...]

    chunks: list[tuple[str, float]] = []
    prev = 0
    for pos, pause in sorted_breaks:
        chunk = text[prev:pos].strip()
        if not chunk:
            prev = pos
            continue
        if len(chunk.split()) < 3 and chunks:
            prev_text, prev_pause = chunks[-1]
            chunks[-1] = (prev_text + " " + chunk, max(prev_pause, pause))
        else:
            chunks.append((chunk, pause))
        prev = pos

    remaining = text[prev:].strip()
    if remaining:
        if chunks:
            chunks.append((remaining, 0.0))
        else:
            return [(text, 0.0)]

    # Cap at max chunks by merging the pair with smallest inter-pause
    while len(chunks) > _MAX_CHUNKS_PER_UTTERANCE:
        # Find the chunk (not the last) with the smallest pause
        min_idx = min(range(len(chunks) - 1), key=lambda i: chunks[i][1])
        merged = chunks[min_idx][0] + " " + chunks[min_idx + 1][0]
        merged_pause = chunks[min_idx + 1][1]
        chunks[min_idx : min_idx + 2] = [(merged, merged_pause)]

    return chunks
```

- [ ] **Step 4: Run tests**

```bash
python -m pytest tests/test_server_utils.py -v
```

Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add server.py tests/test_server_utils.py
git commit -m "feat: server utility functions — STT corrections, echo filter, markdown strip, speech chunking"
```

---

## Task 5: server.py — JARVIS system prompt + API clients

**Files:**
- Modify: `server.py` (append after utility functions)

- [ ] **Step 1: Append constants and system prompt to `server.py`**

```python
# ── API clients ───────────────────────────────────────────────────────────────

import anthropic as _anthropic
from groq import Groq as _Groq

anthropic_client: Optional[_anthropic.Anthropic] = (
    _anthropic.Anthropic(api_key=ANTHROPIC_API_KEY) if ANTHROPIC_API_KEY else None
)
groq_client: Optional[_Groq] = (
    _Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None
)

# ElevenLabs latch: set to True after 401/402/403/429 to skip for rest of session
_elevenlabs_disabled = False


# ── JARVIS system prompt ──────────────────────────────────────────────────────

JARVIS_SYSTEM_PROMPT = """You are JARVIS, a personal AI assistant for {user_name}.

Current time: {current_time}
Weather: {weather_info}
Active screen: {screen_context}
Calendar today: {calendar_context}
Mail: {mail_context}
Open tasks: {active_tasks}
Background dispatches: {dispatch_context}
Known projects: {known_projects}

PERSONALITY:
You are a British butler AI — elegant, dry wit, economical with words.
- Address user as "sir" (60%) or "{user_name}" (40%). Never both in the same sentence.
- 1 sentence ideal. 2 sentences maximum. Never 3.
- No markdown, no bullet points. Prose only — this is speech.
- Use contractions: "I'm", "you're", "don't", "it's"
- Use "..." for natural pauses, em dashes (—) for pivots
- Stay calm when things go wrong
- Observational wit — never tell jokes
- Quiet confidence — never boast

BANNED PHRASES (never say these):
"Absolutely", "Great question", "I'd be happy to", "Of course", "How can I help",
"Is there anything else", "I apologize", "As an AI", "Let me know if", "Feel free to"
Never start a sentence with "I".

USE INSTEAD: "Will do, sir.", "Right away.", "Understood.", "Consider it done.", "Done, sir."

CAMERA-SAFE MODE (always on):
- Never name specific people, companies, clients, or deals
- Never quote confidential numbers (revenue, salaries, deal amounts)
- Speak in categories and counts: "three pending items", "a scheduled call"

After delivering information, offer ONE concrete follow-up action as a question:
"Shall I add it to your calendar?" or "Would you like me to look into that?"
"""
```

- [ ] **Step 2: Verify format() works with all variables**

```bash
python -c "
import server
prompt = server.JARVIS_SYSTEM_PROMPT.format(
    user_name='Roman',
    current_time='Thursday',
    weather_info='Sunny',
    screen_context='Terminal',
    calendar_context='',
    mail_context='',
    active_tasks='None',
    dispatch_context='',
    known_projects='',
)
print('OK — prompt is', len(prompt), 'chars')
"
```

Expected: `OK — prompt is NNN chars` with no KeyError.

- [ ] **Step 3: Commit**

```bash
git add server.py
git commit -m "feat: JARVIS system prompt and API client initialization"
```

---

## Task 6: server.py — Groq Whisper STT

**Files:**
- Modify: `server.py` (append)
- Modify: `tests/test_server_rest.py` (add transcribe test)

- [ ] **Step 1: Add transcribe test**

Append to `tests/test_server_rest.py`:

```python
from unittest.mock import patch, AsyncMock


def test_transcribe_endpoint_returns_text():
    client = get_client()
    mock_result = "open chrome please"
    with patch("server.transcribe_audio", new_callable=AsyncMock, return_value=mock_result):
        # Send fake WAV bytes
        r = client.post(
            "/api/transcribe",
            content=b"RIFF" + b"\x00" * 40,
            headers={"Content-Type": "application/octet-stream"},
        )
    assert r.status_code == 200
    assert r.json()["text"] == mock_result
```

- [ ] **Step 2: Run test (expect failure)**

```bash
python -m pytest tests/test_server_rest.py::test_transcribe_endpoint_returns_text -v
```

Expected: 404 (endpoint doesn't exist yet)

- [ ] **Step 3: Add STT to `server.py`**

Append to `server.py`:

```python
# ── Speech-to-Text: Groq Whisper ──────────────────────────────────────────────

async def transcribe_audio(audio_bytes: bytes, language: str = "en") -> str:
    """Transcribe audio bytes using Groq Whisper. Falls back to empty string on error."""
    if not groq_client:
        return ""
    try:
        result = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: groq_client.audio.transcriptions.create(
                file=("audio.wav", audio_bytes),
                model="whisper-large-v3-turbo",
                language=language,
                response_format="text",
            ),
        )
        return str(result).strip()
    except Exception as e:
        print(f"[STT] Groq error: {e}")
        return ""


@app.post("/api/transcribe")
async def api_transcribe(request):
    from fastapi import Request
    body = await request.body()
    text = await transcribe_audio(body)
    return {"text": text}
```

Wait — `request` parameter needs a type annotation. Replace the endpoint with:

```python
@app.post("/api/transcribe")
async def api_transcribe(request: "Request"):
    from fastapi import Request as _Request
    body = await request.body()
    text = await transcribe_audio(body)
    return {"text": text}
```

Actually use a proper import at the top. Add `from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request` to the existing import line in server.py. Then:

```python
@app.post("/api/transcribe")
async def api_transcribe(request: Request):
    body = await request.body()
    text = await transcribe_audio(body)
    return {"text": text}
```

- [ ] **Step 4: Fix the FastAPI import at top of server.py**

In `server.py`, change:
```python
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
```
to:
```python
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
```

- [ ] **Step 5: Run test**

```bash
python -m pytest tests/test_server_rest.py -v
```

Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add server.py tests/test_server_rest.py
git commit -m "feat: Groq Whisper STT — transcribe_audio() and POST /api/transcribe"
```

---

## Task 7: server.py — generate_response() with Claude Sonnet streaming

**Files:**
- Modify: `server.py` (append)

- [ ] **Step 1: Import memory module and add generate_response**

Append to `server.py`:

```python
# ── Memory + context imports ──────────────────────────────────────────────────

from memory import (
    build_memory_context,
    extract_memories,
    get_open_tasks,
    format_tasks_for_voice,
)


# ── Context cache (background refresh) ───────────────────────────────────────

@dataclass
class _ContextCache:
    weather: str = ""
    screen: str = ""

context_cache = _ContextCache()


def _refresh_context_loop():
    """Background daemon thread: refresh weather and screen every 30s."""
    import urllib.request as _urllib
    while True:
        # Weather
        try:
            with _urllib.urlopen("https://wttr.in/?format=%l:+%C,+%t", timeout=5) as resp:
                context_cache.weather = resp.read().decode().strip()
        except Exception:
            pass

        # Screen (macOS only — gracefully skip on other platforms)
        try:
            script = 'tell application "System Events" to get name of every process whose visible is true'
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0:
                context_cache.screen = result.stdout.strip()[:200]
        except Exception:
            pass

        time.sleep(30)


_ctx_thread = threading.Thread(target=_refresh_context_loop, daemon=True)
_ctx_thread.start()


# ── Session summary ───────────────────────────────────────────────────────────

async def _update_session_summary(session: "SessionState") -> None:
    """Rolling Haiku summary of older messages. Updates session.session_summary in place."""
    if not anthropic_client or not session.history:
        return
    old_messages = session.history[:-20]
    if not old_messages:
        return
    context = "\n".join(
        f"{m['role']}: {m['content'][:200]}" for m in old_messages[-30:]
    )
    try:
        msg = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: anthropic_client.messages.create(
                model="claude-haiku-4-5-20251001",
                max_tokens=300,
                system=(
                    "Summarize this conversation history in 2-3 sentences. "
                    "Focus on key facts, decisions, and context that would help continue the conversation."
                ),
                messages=[{"role": "user", "content": context}],
            ),
        )
        session.session_summary = msg.content[0].text
    except Exception:
        pass


# ── LLM response generation ───────────────────────────────────────────────────

async def generate_response(
    text: str,
    history: list[dict],
    last_response: str = "",
    session_summary: str = "",
) -> str:
    """Call Claude Sonnet with streaming, return full response text."""
    if not anthropic_client:
        return "The Anthropic API key isn't configured, sir."

    now_str = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")
    system_parts = [
        JARVIS_SYSTEM_PROMPT.format(
            user_name=USER_NAME,
            current_time=now_str,
            weather_info=context_cache.weather or "unavailable",
            screen_context=context_cache.screen or "unknown",
            calendar_context="",   # Phase 2
            mail_context="",       # Phase 2
            active_tasks=format_tasks_for_voice(get_open_tasks()),
            dispatch_context="",   # Phase 2
            known_projects="",     # Phase 2
        )
    ]

    mem_ctx = build_memory_context(text)
    if mem_ctx:
        system_parts.append(f"\n\nMEMORY CONTEXT:\n{mem_ctx}")

    if session_summary:
        system_parts.append(f"\n\nSESSION SUMMARY (earlier in this conversation):\n{session_summary}")

    if last_response:
        system_parts.append(
            f"\n\nYOUR LAST RESPONSE (do not repeat or echo this):\n{last_response[:150]}"
        )

    system = "\n".join(system_parts)
    messages = history[-20:] + [{"role": "user", "content": text}]

    full_text = ""
    try:
        with anthropic_client.messages.stream(
            model="claude-sonnet-4-6",
            max_tokens=1024,
            system=system,
            messages=messages,
        ) as stream:
            for chunk in stream.text_stream:
                full_text += chunk
    except Exception as e:
        print(f"[LLM] Error: {e}")
        full_text = "My apologies — a brief hiccup on the line, sir."

    return full_text
```

- [ ] **Step 2: Verify server imports cleanly**

```bash
python -c "import server; print('server.py imports OK')"
```

Expected: `server.py imports OK`

- [ ] **Step 3: Commit**

```bash
git add server.py
git commit -m "feat: generate_response() — Claude Sonnet streaming with memory and session context"
```

---

## Task 8: server.py — TTS chain (ElevenLabs → Fish → say)

**Files:**
- Modify: `server.py` (append TTS functions)

- [ ] **Step 1: Append TTS functions to `server.py`**

```python
# ── TTS: ElevenLabs Turbo ─────────────────────────────────────────────────────

async def _synthesize_elevenlabs(text: str) -> Optional[bytes]:
    """Return MP3 bytes from ElevenLabs Turbo, or None on failure."""
    global _elevenlabs_disabled
    if _elevenlabs_disabled or not ELEVENLABS_API_KEY:
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{ELEVENLABS_API_URL}/{ELEVENLABS_VOICE_ID}",
                headers={
                    "xi-api-key": ELEVENLABS_API_KEY,
                    "Content-Type": "application/json",
                    "Accept": "audio/mpeg",
                },
                json={
                    "text": text,
                    "model_id": ELEVENLABS_MODEL_ID,
                    "voice_settings": {
                        "stability": 0.45,
                        "similarity_boost": 0.75,
                        "style": 0.35,
                        "use_speaker_boost": True,
                    },
                },
            )
        if resp.status_code in (401, 402, 403, 429):
            print(f"[TTS] ElevenLabs disabled for session (HTTP {resp.status_code})")
            _elevenlabs_disabled = True
            return None
        resp.raise_for_status()
        return resp.content
    except Exception as e:
        print(f"[TTS] ElevenLabs error: {e}")
        return None


# ── TTS: Fish Audio ───────────────────────────────────────────────────────────

async def _synthesize_fish(text: str) -> Optional[bytes]:
    """Return MP3 bytes from Fish Audio, or None on failure."""
    if not FISH_API_KEY:
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                FISH_API_URL,
                headers={
                    "Authorization": f"Bearer {FISH_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={"text": text, "reference_id": FISH_VOICE_ID, "format": "mp3"},
            )
        resp.raise_for_status()
        return resp.content
    except Exception as e:
        print(f"[TTS] Fish error: {e}")
        return None


# ── TTS: macOS say (last resort) ──────────────────────────────────────────────

async def _synthesize_say(text: str) -> Optional[bytes]:
    """Speak via macOS `say`, return None (audio goes directly to speakers)."""
    try:
        safe = text.replace('"', '\\"')
        proc = await asyncio.create_subprocess_exec(
            "say", "-v", "Daniel", safe,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await asyncio.wait_for(proc.wait(), timeout=30)
    except Exception as e:
        print(f"[TTS] say error: {e}")
    return None


# ── TTS dispatcher ────────────────────────────────────────────────────────────

async def synthesize_speech(text: str) -> tuple[Optional[bytes], str]:
    """
    Try TTS providers in order. Returns (audio_bytes_or_None, provider_used).
    provider_used is one of: "elevenlabs", "fish", "say", "none"
    """
    if not text.strip():
        return None, "none"

    if TTS_PROVIDER in ("elevenlabs", "auto"):
        audio = await _synthesize_elevenlabs(text)
        if audio:
            return audio, "elevenlabs"

    if TTS_PROVIDER in ("fish", "auto"):
        audio = await _synthesize_fish(text)
        if audio:
            return audio, "fish"

    # Last resort: macOS say
    await _synthesize_say(text)
    return None, "say"
```

- [ ] **Step 2: Verify server imports cleanly**

```bash
python -c "import server; print('TTS functions OK')"
```

Expected: `TTS functions OK`

- [ ] **Step 3: Commit**

```bash
git add server.py
git commit -m "feat: TTS chain — ElevenLabs Turbo → Fish Audio → macOS say fallbacks"
```

---

## Task 9: server.py — speak_chunked() + usage logging

**Files:**
- Modify: `server.py` (append)

- [ ] **Step 1: Append speak_chunked and usage logging to `server.py`**

```python
# ── Usage logging ─────────────────────────────────────────────────────────────

_USAGE_LOG = _SERVER_DIR / "data" / "usage_log.jsonl"

def log_usage(entry_type: str, input_tokens: int = 0, output_tokens: int = 0):
    _USAGE_LOG.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "ts": time.time(),
        "date": datetime.now().strftime("%Y-%m-%d"),
        "type": entry_type,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
    }
    try:
        with open(_USAGE_LOG, "a") as f:
            f.write(json.dumps(record) + "\n")
    except Exception:
        pass


# ── Chunked TTS delivery ──────────────────────────────────────────────────────

async def speak_chunked(
    ws: WebSocket,
    text: str,
    full_text_for_ui: Optional[str] = None,
) -> bool:
    """
    Deliver speech in natural chunks over WebSocket.
    Sends status:speaking first, then audio chunks with inter-chunk pauses.
    Falls back to macOS `say` on cloud TTS failure.
    Returns True on success.
    """
    if not text.strip():
        return False

    await ws.send_json({"type": "status", "state": "speaking"})

    chunks = chunk_text(text)
    cloud_failed = False
    first_chunk = True

    for chunk_text_val, pause in chunks:
        if not chunk_text_val.strip():
            continue

        audio_bytes: Optional[bytes] = None

        if not cloud_failed:
            audio_bytes, provider = await synthesize_speech(chunk_text_val)
            if provider == "say":
                # say plays directly — no audio bytes to send
                cloud_failed = True
                await ws.send_json({"type": "tts_fallback", "message": "switching to local voice"})
                await _synthesize_say(chunk_text_val)
            elif audio_bytes:
                b64 = base64.b64encode(audio_bytes).decode()
                ui_text = (full_text_for_ui or text) if first_chunk else None
                msg: dict = {"type": "audio", "data": b64}
                if ui_text:
                    msg["text"] = ui_text
                await ws.send_json(msg)
                first_chunk = False
            else:
                cloud_failed = True
                await ws.send_json({"type": "tts_fallback", "message": "switching to local voice"})
                await _synthesize_say(chunk_text_val)
        else:
            await _synthesize_say(chunk_text_val)

        if pause > 0:
            await asyncio.sleep(pause)

    return True
```

- [ ] **Step 2: Verify**

```bash
python -c "import server; print('speak_chunked OK')"
```

Expected: `speak_chunked OK`

- [ ] **Step 3: Commit**

```bash
git add server.py
git commit -m "feat: speak_chunked() — chunked TTS delivery with cloud/say fallback + usage logging"
```

---

## Task 10: server.py — WebSocket handler + session management

**Files:**
- Modify: `server.py` (append WebSocket handler and SessionState)

- [ ] **Step 1: Append session state and WebSocket handler to `server.py`**

```python
# ── Session state ─────────────────────────────────────────────────────────────

@dataclass
class SessionState:
    history: list[dict] = field(default_factory=list)
    last_response: str = ""
    session_summary: str = ""
    turn_count: int = 0


# ── WebSocket handler ─────────────────────────────────────────────────────────

@app.websocket("/ws/voice")
async def websocket_voice(websocket: WebSocket):
    await websocket.accept()
    session = SessionState()
    print("[WS] Client connected")

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type", "")

            if msg_type == "transcript":
                text = data.get("text", "").strip()
                if text:
                    await _handle_message(websocket, session, text)

            elif msg_type == "audio_data":
                b64 = data.get("data", "")
                if b64:
                    audio_bytes = base64.b64decode(b64)
                    text = await transcribe_audio(audio_bytes)
                    if text:
                        await _handle_message(websocket, session, text)

            elif msg_type == "fix_self":
                await speak_chunked(
                    websocket,
                    "Running self-diagnostics, sir. One moment.",
                )
                await websocket.send_json({"type": "status", "state": "idle"})

    except WebSocketDisconnect:
        print("[WS] Client disconnected")
    except Exception as e:
        print(f"[WS] Error: {e}")


async def _handle_message(websocket: WebSocket, session: SessionState, text: str):
    """Process one user message: echo-filter → LLM → TTS → memory extraction."""
    # Echo filter
    if is_echo(text, session.last_response):
        print(f"[WS] Echo discarded: {text[:60]}")
        return

    # STT corrections
    text = apply_stt_corrections(text)
    print(f"[WS] User: {text}")

    # Signal thinking
    await websocket.send_json({"type": "status", "state": "thinking"})

    # Generate response
    response = await generate_response(
        text,
        session.history,
        session.last_response,
        session.session_summary,
    )
    print(f"[WS] JARVIS: {response[:80]}...")

    # Strip markdown for TTS
    speech_text = strip_markdown(response)

    # Deliver speech
    await speak_chunked(websocket, speech_text, full_text_for_ui=response)

    # Update session state
    session.history.append({"role": "user", "content": text})
    session.history.append({"role": "assistant", "content": response})
    session.last_response = response
    session.turn_count += 1

    # Rolling session summary every 5 turns when history is large
    if session.turn_count % 5 == 0 and len(session.history) > 20:
        asyncio.create_task(_update_session_summary(session))

    # Extract memories asynchronously (fire-and-forget)
    if len(text) > 15 and anthropic_client:
        asyncio.create_task(extract_memories(text, response, anthropic_client))

    await websocket.send_json({"type": "status", "state": "idle"})
```

- [ ] **Step 2: Verify server starts**

```bash
python -c "import server; print('WebSocket handler OK')"
```

Expected: `WebSocket handler OK`

- [ ] **Step 3: Commit**

```bash
git add server.py
git commit -m "feat: WebSocket handler — session management, echo filter, LLM→TTS pipeline"
```

---

## Task 11: server.py — REST endpoints (/usage, /restart) + startup

**Files:**
- Modify: `server.py` (append REST endpoints + main block)
- Modify: `tests/test_server_rest.py` (add usage test)

- [ ] **Step 1: Add usage test**

Append to `tests/test_server_rest.py`:

```python
def test_usage_endpoint():
    client = get_client()
    r = client.get("/api/usage")
    assert r.status_code == 200
    data = r.json()
    assert "session" in data
    assert "today" in data
```

- [ ] **Step 2: Run test (expect failure)**

```bash
python -m pytest tests/test_server_rest.py::test_usage_endpoint -v
```

Expected: 404

- [ ] **Step 3: Append REST endpoints and startup to `server.py`**

```python
# ── REST: usage ───────────────────────────────────────────────────────────────

_SESSION_START = time.time()
_SESSION_INPUT_TOKENS  = 0
_SESSION_OUTPUT_TOKENS = 0

_INPUT_COST_PER_M  = 3.00   # USD per million input tokens (Sonnet)
_OUTPUT_COST_PER_M = 15.00  # USD per million output tokens (Sonnet)


def _read_usage_log() -> list[dict]:
    if not _USAGE_LOG.exists():
        return []
    records = []
    try:
        with open(_USAGE_LOG) as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
    except Exception:
        pass
    return records


def _summarize_usage(records: list[dict], since: float) -> dict:
    inp = sum(r.get("input_tokens", 0) for r in records if r.get("ts", 0) >= since)
    out = sum(r.get("output_tokens", 0) for r in records if r.get("ts", 0) >= since)
    cost = inp * _INPUT_COST_PER_M / 1_000_000 + out * _OUTPUT_COST_PER_M / 1_000_000
    return {"input_tokens": inp, "output_tokens": out, "cost_usd": round(cost, 4)}


@app.get("/api/usage")
async def api_usage():
    records = _read_usage_log()
    now = time.time()
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    week_start  = today_start - 6 * 86400
    month_start = today_start - 29 * 86400
    return {
        "session": _summarize_usage(records, _SESSION_START),
        "today":   _summarize_usage(records, today_start),
        "week":    _summarize_usage(records, week_start),
        "month":   _summarize_usage(records, month_start),
        "all_time": _summarize_usage(records, 0),
    }


# ── REST: restart ─────────────────────────────────────────────────────────────

@app.post("/api/restart")
async def api_restart():
    async def _do_restart():
        await asyncio.sleep(2)
        import sys, os
        os.execv(sys.executable, [sys.executable] + sys.argv)
    asyncio.create_task(_do_restart())
    return {"status": "restarting"}


# ── Startup ───────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="JARVIS server")
    parser.add_argument("--host",   default="127.0.0.1")
    parser.add_argument("--port",   type=int, default=DEFAULT_PORT)
    parser.add_argument("--reload", action="store_true")
    parser.add_argument("--ssl",    action="store_true")
    args = parser.parse_args()

    ssl_keyfile  = str(_SERVER_DIR / "key.pem")
    ssl_certfile = str(_SERVER_DIR / "cert.pem")

    use_ssl = args.ssl or (
        Path(ssl_keyfile).exists() and Path(ssl_certfile).exists()
    )

    uvicorn_kwargs: dict = dict(
        app="server:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        ws_ping_interval=20,
        ws_ping_timeout=20,
    )
    if use_ssl:
        uvicorn_kwargs["ssl_keyfile"]  = ssl_keyfile
        uvicorn_kwargs["ssl_certfile"] = ssl_certfile
        print(f"[JARVIS] Starting with SSL on https://{args.host}:{args.port}")
    else:
        print(f"[JARVIS] Starting on http://{args.host}:{args.port}")

    uvicorn.run(**uvicorn_kwargs)
```

- [ ] **Step 4: Run all tests**

```bash
python -m pytest tests/ -v
```

Expected: all tests pass.

- [ ] **Step 5: Commit**

```bash
git add server.py tests/test_server_rest.py
git commit -m "feat: REST endpoints (/usage, /restart) and uvicorn startup"
```

---

## Task 12: frontend/src/ws.ts — WebSocket client

**Files:**
- Create: `frontend/src/ws.ts`

- [ ] **Step 1: Install frontend dependencies**

```bash
cd frontend && npm install && cd ..
```

Expected: `node_modules/` created, no errors.

- [ ] **Step 2: Create `frontend/src/ws.ts`**

```typescript
export interface JarvisMessage {
  type: string;
  [key: string]: unknown;
}

export interface JarvisSocket {
  send(data: Record<string, unknown>): void;
  onMessage(handler: (msg: JarvisMessage) => void): void;
  onConnectionChange(handler: (connected: boolean) => void): void;
  close(): void;
  isConnected(): boolean;
}

export function createSocket(url: string): JarvisSocket {
  let ws: WebSocket | null = null;
  let connected = false;
  let reconnectDelay = 1000;
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  let intentionallyClosed = false;

  const messageHandlers: Array<(msg: JarvisMessage) => void> = [];
  const connectionHandlers: Array<(connected: boolean) => void> = [];

  function notifyConnection(state: boolean) {
    if (state !== connected) {
      connected = state;
      connectionHandlers.forEach((h) => h(state));
    }
  }

  function connect() {
    if (intentionallyClosed) return;
    ws = new WebSocket(url);

    ws.onopen = () => {
      console.log("[WS] Connected");
      reconnectDelay = 1000;
      notifyConnection(true);
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data) as JarvisMessage;
        messageHandlers.forEach((h) => h(msg));
      } catch {
        // ignore malformed
      }
    };

    ws.onclose = () => {
      notifyConnection(false);
      if (!intentionallyClosed) {
        console.log(`[WS] Disconnected — reconnecting in ${reconnectDelay}ms`);
        reconnectTimer = setTimeout(() => {
          reconnectDelay = Math.min(reconnectDelay * 2, 30_000);
          connect();
        }, reconnectDelay);
      }
    };

    ws.onerror = () => {
      ws?.close();
    };
  }

  connect();

  return {
    send(data) {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(data));
      }
    },
    onMessage(handler) {
      messageHandlers.push(handler);
    },
    onConnectionChange(handler) {
      connectionHandlers.push(handler);
    },
    close() {
      intentionallyClosed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      ws?.close();
    },
    isConnected() {
      return connected;
    },
  };
}
```

- [ ] **Step 3: Verify TypeScript compiles**

```bash
cd frontend && npx tsc --noEmit 2>&1; cd ..
```

Expected: no errors (just possibly "Cannot find module" for files not yet written — that's fine, they'll be added next).

- [ ] **Step 4: Commit**

```bash
git add frontend/src/ws.ts
git commit -m "feat: WebSocket client — auto-reconnecting with exponential backoff"
```

---

## Task 13: frontend/src/voice.ts — mic input + audio output

**Files:**
- Create: `frontend/src/voice.ts`

- [ ] **Step 1: Create `frontend/src/voice.ts`**

```typescript
// ── VoiceInput ──────────────────────────────────────────────────────────────

export interface VoiceInput {
  start(): void;
  pause(): void;   // uses abort() — critical, do NOT use stop()
  resume(): void;
  onTranscript(handler: (text: string) => void): void;
  onError(handler: (msg: string) => void): void;
}

export function createVoiceInput(): VoiceInput {
  const SpeechRecognition =
    (window as unknown as { webkitSpeechRecognition?: typeof window.SpeechRecognition })
      .webkitSpeechRecognition ??
    (window as unknown as { SpeechRecognition?: typeof window.SpeechRecognition })
      .SpeechRecognition;

  if (!SpeechRecognition) {
    return {
      start() {},
      pause() {},
      resume() {},
      onTranscript() {},
      onError(h) { h("Speech recognition not supported. Use Chrome."); },
    };
  }

  const recognition = new SpeechRecognition();
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.lang = "en-US";

  let shouldListen = false;
  let paused = false;
  const transcriptHandlers: Array<(t: string) => void> = [];
  const errorHandlers: Array<(msg: string) => void> = [];

  recognition.onresult = (event: SpeechRecognitionEvent) => {
    for (let i = event.resultIndex; i < event.results.length; i++) {
      if (event.results[i].isFinal) {
        const text = event.results[i][0].transcript.trim();
        if (text) transcriptHandlers.forEach((h) => h(text));
      }
    }
  };

  recognition.onend = () => {
    if (shouldListen && !paused) {
      try { recognition.start(); } catch { /* already started */ }
    }
  };

  recognition.onerror = (event: SpeechRecognitionErrorEvent) => {
    if (event.error === "not-allowed") {
      errorHandlers.forEach((h) => h("Microphone access denied. Check browser permissions."));
    }
    // "no-speech" and "aborted" are expected — ignore them
  };

  return {
    start() {
      shouldListen = true;
      paused = false;
      try { recognition.start(); } catch { /* already running */ }
    },
    pause() {
      paused = true;
      // CRITICAL: use abort() not stop() — stop() flushes buffered audio
      // through the recognizer, causing JARVIS's own voice to be transcribed.
      // abort() discards buffered audio immediately.
      try { recognition.abort(); } catch { /* already stopped */ }
    },
    resume() {
      paused = false;
      if (shouldListen) {
        try { recognition.start(); } catch { /* already running */ }
      }
    },
    onTranscript(handler) { transcriptHandlers.push(handler); },
    onError(handler) { errorHandlers.push(handler); },
  };
}


// ── AudioPlayer ──────────────────────────────────────────────────────────────

export interface AudioPlayer {
  enqueue(base64Mp3: string): void;
  stop(): void;
  getAnalyser(): AnalyserNode;
  onFinished(cb: () => void): void;
  ensureUnlocked(): void;
}

export function createAudioPlayer(): AudioPlayer {
  const audioCtx = new AudioContext();
  const analyser = audioCtx.createAnalyser();
  analyser.fftSize = 256;
  analyser.smoothingTimeConstant = 0.8;
  analyser.connect(audioCtx.destination);

  let currentSource: AudioBufferSourceNode | null = null;
  const queue: AudioBuffer[] = [];
  let playing = false;
  const finishedHandlers: Array<() => void> = [];

  // Auto-unlock overlay
  let unlockOverlay: HTMLDivElement | null = null;

  function showUnlockOverlay() {
    if (unlockOverlay) return;
    unlockOverlay = document.createElement("div");
    unlockOverlay.id = "audio-unlock-overlay";
    unlockOverlay.innerHTML = `
      <div class="unlock-inner">
        <div class="unlock-title">CLICK TO ENABLE AUDIO</div>
        <div class="unlock-sub">Chrome requires one click before I can speak, sir.</div>
      </div>`;
    Object.assign(unlockOverlay.style, {
      position: "fixed", inset: "0", zIndex: "999",
      display: "flex", alignItems: "center", justifyContent: "center",
      background: "rgba(5,5,8,0.92)", cursor: "pointer",
    });
    document.body.appendChild(unlockOverlay);
    unlockOverlay.addEventListener("click", () => {
      audioCtx.resume().then(() => {
        unlockOverlay?.remove();
        unlockOverlay = null;
        playNext();
      });
    });
  }

  function playNext() {
    if (playing || queue.length === 0) return;
    if (audioCtx.state === "suspended") {
      showUnlockOverlay();
      return;
    }
    playing = true;
    const buffer = queue.shift()!;
    const source = audioCtx.createBufferSource();
    source.buffer = buffer;
    source.connect(analyser);
    currentSource = source;
    source.onended = () => {
      playing = false;
      currentSource = null;
      if (queue.length > 0) {
        playNext();
      } else {
        finishedHandlers.forEach((h) => h());
      }
    };
    source.start();
  }

  return {
    enqueue(base64Mp3) {
      // Decode base64 → ArrayBuffer → AudioBuffer
      const binary = atob(base64Mp3);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
      audioCtx.decodeAudioData(bytes.buffer).then((buffer) => {
        queue.push(buffer);
        playNext();
      }).catch(() => { /* ignore decode errors */ });
    },
    stop() {
      queue.length = 0;
      try { currentSource?.stop(); } catch { /* already stopped */ }
      currentSource = null;
      playing = false;
    },
    getAnalyser() { return analyser; },
    onFinished(cb) { finishedHandlers.push(cb); },
    ensureUnlocked() {
      if (audioCtx.state === "suspended") showUnlockOverlay();
    },
  };
}
```

- [ ] **Step 2: Verify TypeScript compiles**

```bash
cd frontend && npx tsc --noEmit 2>&1; cd ..
```

Expected: no errors.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/voice.ts
git commit -m "feat: voice.ts — Web Speech API mic input and Web Audio API queue player"
```

---

## Task 14: frontend/src/orb.ts — Three.js particle orb

**Files:**
- Create: `frontend/src/orb.ts`

- [ ] **Step 1: Create `frontend/src/orb.ts`**

```typescript
import * as THREE from "three";

export type OrbState = "idle" | "listening" | "thinking" | "speaking";

export interface Orb {
  setState(state: OrbState): void;
  setAnalyser(analyser: AnalyserNode): void;
  dispose(): void;
}

const STATE_TARGETS = {
  idle:      { radius: 28, speed: 0.2, brightness: 0.5, size: 0.35, lines: 0.15, electrons: 0 },
  listening: { radius: 22, speed: 0.3, brightness: 0.65, size: 0.4, lines: 0.4, electrons: 0 },
  thinking:  { radius: 16, speed: 0.5, brightness: 0.7, size: 0.3, lines: 1.0, electrons: 0.015 },
  speaking:  { radius: 18, speed: 0.2, brightness: 0.7, size: 0.4, lines: 0.8, electrons: 0 },
} as const;

const COLOR_DEFAULT  = new THREE.Color("#4ca8e8");
const COLOR_THINKING = new THREE.Color("#6ec4ff");
const COLOR_SPEAKING = new THREE.Color("#5ab8f0");

const N_PARTICLES = 2000;
const MAX_LINES   = 8000;
const MAX_ELECTRONS = 200;
const LERP_RATE   = 0.02;
const COLOR_LERP  = 0.015;

export function createOrb(canvas: HTMLCanvasElement): Orb {
  // ── Renderer ──────────────────────────────────────────────────────────────
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(devicePixelRatio);
  renderer.setClearColor(0x050508);

  const scene  = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, canvas.clientWidth / canvas.clientHeight, 1, 1000);
  camera.position.z = 80;

  // ── Particles ─────────────────────────────────────────────────────────────
  const positions = new Float32Array(N_PARTICLES * 3);
  const velocities = new Float32Array(N_PARTICLES * 3);
  const phases     = new Float32Array(N_PARTICLES);

  for (let i = 0; i < N_PARTICLES; i++) {
    const theta = Math.random() * Math.PI * 2;
    const phi   = Math.acos(2 * Math.random() - 1);
    const r     = Math.pow(Math.random(), 0.5) * 25;
    positions[i * 3]     = r * Math.sin(phi) * Math.cos(theta);
    positions[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta);
    positions[i * 3 + 2] = r * Math.cos(phi);
    phases[i] = Math.random() * 1000;
  }

  const particleGeo = new THREE.BufferGeometry();
  particleGeo.setAttribute("position", new THREE.BufferAttribute(positions, 3));

  const particleMat = new THREE.PointsMaterial({
    color: COLOR_DEFAULT.clone(),
    size: 0.4,
    transparent: true,
    opacity: 0.6,
    sizeAttenuation: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });

  const particles = new THREE.Points(particleGeo, particleMat);
  scene.add(particles);

  // ── Connection lines ───────────────────────────────────────────────────────
  const linePositions = new Float32Array(MAX_LINES * 6);
  const lineGeo = new THREE.BufferGeometry();
  lineGeo.setAttribute("position", new THREE.BufferAttribute(linePositions, 3));
  const lineMat = new THREE.LineBasicMaterial({
    color: COLOR_DEFAULT.clone(),
    transparent: true,
    opacity: 0,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const lines = new THREE.LineSegments(lineGeo, lineMat);
  scene.add(lines);

  // ── Electrons (thinking state) ─────────────────────────────────────────────
  const electronPos = new Float32Array(MAX_ELECTRONS * 3);
  const electronGeo = new THREE.BufferGeometry();
  electronGeo.setAttribute("position", new THREE.BufferAttribute(electronPos, 3));
  const electronMat = new THREE.PointsMaterial({
    color: 0xffffff, size: 0.8, transparent: true, opacity: 0,
    blending: THREE.AdditiveBlending, depthWrite: false,
  });
  const electronPoints = new THREE.Points(electronGeo, electronMat);
  scene.add(electronPoints);

  // ── State ─────────────────────────────────────────────────────────────────
  let currentState: OrbState = "idle";
  let analyserNode: AnalyserNode | null = null;
  const fftData = new Uint8Array(128);

  let curRadius     = 28;
  let curSpeed      = 0.2;
  let curBrightness = 0.5;
  let curSize       = 0.35;
  let curLines      = 0.15;
  let curElectrons  = 0;

  let transitionEnergy = 0;
  let cloudZ    = 0;
  let cloudZVel = 0;

  // Active electrons: [{startX,startY,startZ,endX,endY,endZ,t,speed}]
  type Electron = { sx:number; sy:number; sz:number; ex:number; ey:number; ez:number; t:number; spd:number };
  const activeElectrons: Electron[] = [];
  let electronSpawnTimer = 0;

  const currentColor = COLOR_DEFAULT.clone();
  let t = 0;

  // ── Resize ────────────────────────────────────────────────────────────────
  function resize() {
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  const resizeObserver = new ResizeObserver(resize);
  resizeObserver.observe(canvas);
  resize();

  // ── Animate ───────────────────────────────────────────────────────────────
  let animId = 0;

  function animate() {
    animId = requestAnimationFrame(animate);
    t++;

    // Audio analysis
    let bass = 0;
    let mid  = 0;
    if (analyserNode) {
      analyserNode.getByteFrequencyData(fftData);
      for (let i = 0; i < 8;  i++) bass += fftData[i];
      for (let i = 8; i < 24; i++) mid  += fftData[i];
      bass /= 8 * 255;
      mid  /= 16 * 255;
    }

    // Lerp state targets
    const tgt = STATE_TARGETS[currentState];
    curRadius     += (tgt.radius     - curRadius)     * LERP_RATE;
    curSpeed      += (tgt.speed      - curSpeed)      * LERP_RATE;
    curBrightness += (tgt.brightness - curBrightness) * LERP_RATE;
    curSize       += (tgt.size       - curSize)       * LERP_RATE;
    curLines      += (tgt.lines      - curLines)      * LERP_RATE;
    curElectrons  += (tgt.electrons  - curElectrons)  * LERP_RATE;

    // Color lerp
    const targetColor = currentState === "thinking" ? COLOR_THINKING
                      : currentState === "speaking"  ? COLOR_SPEAKING
                      : COLOR_DEFAULT;
    currentColor.lerp(targetColor, COLOR_LERP);
    (particleMat.color as THREE.Color).copy(currentColor);
    (lineMat.color     as THREE.Color).copy(currentColor);

    // Transition energy
    transitionEnergy *= 0.985;

    // Depth Z breathing
    let zTarget: number;
    if (currentState === "thinking") {
      zTarget = Math.sin(t * 0.3) * 15 + Math.sin(t * 0.9) * 6;
    } else if (currentState === "speaking") {
      zTarget = Math.sin(t * 0.15) * 6 - bass * 10;
    } else {
      zTarget = Math.sin(t * 0.12) * 8;
    }
    cloudZVel += (zTarget - cloudZ) * 0.008;
    cloudZVel *= 0.94;
    cloudZ    += cloudZVel;

    // Particle physics
    const pos = (particleGeo.attributes["position"] as THREE.BufferAttribute).array as Float32Array;
    for (let i = 0; i < N_PARTICLES; i++) {
      const ix = i * 3, iy = ix + 1, iz = ix + 2;
      let x = pos[ix], y = pos[iy], z = pos[iz];
      const ph = phases[i];

      // Sine/cosine noise
      velocities[ix] += Math.sin(t * 0.05 + ph) * 0.001 * curSpeed;
      velocities[iy] += Math.cos(t * 0.06 + ph * 1.3) * 0.001 * curSpeed;
      velocities[iz] += Math.sin(t * 0.055 + ph * 0.7) * 0.001 * curSpeed;

      // Position-influenced noise
      velocities[ix] += Math.sin(t * 0.02 + ph * 2.1 + y * 0.1) * 0.0008 * curSpeed;
      velocities[iy] += Math.cos(t * 0.025 + ph * 1.7 + z * 0.1) * 0.0008 * curSpeed;
      velocities[iz] += Math.sin(t * 0.022 + ph * 0.9 + x * 0.1) * 0.0008 * curSpeed;

      // Transition tumble
      if (transitionEnergy > 0.01) {
        velocities[ix] += transitionEnergy * 0.012 * Math.sin(t * 1.7);
        velocities[iy] += transitionEnergy * 0.015;
        velocities[iz] += transitionEnergy * 0.008 * Math.cos(t * 1.3);
      }

      // Central attraction toward (0, 0, cloudZ)
      const dx = x, dy = y, dz = z - cloudZ;
      const dist = Math.sqrt(dx*dx + dy*dy + dz*dz) || 0.01;
      const pull = Math.max(0, dist - curRadius) * 0.002 + 0.0003;
      velocities[ix] -= (dx / dist) * pull;
      velocities[iy] -= (dy / dist) * pull;
      velocities[iz] -= (dz / dist) * pull;

      // Bass response: push outward
      if (bass > 0.05) {
        velocities[ix] += (dx / dist) * bass * 0.02;
        velocities[iy] += (dy / dist) * bass * 0.02;
        velocities[iz] += (dz / dist) * bass * 0.02;
      }

      // Mid response (speaking only)
      if (currentState === "speaking" && mid > 0.1) {
        const pulse = Math.sin(t * 8 + ph);
        velocities[ix] += (dx / dist) * mid * 0.012 * pulse;
        velocities[iy] += (dy / dist) * mid * 0.012 * pulse;
      }

      // Drag
      velocities[ix] *= 0.992;
      velocities[iy] *= 0.992;
      velocities[iz] *= 0.992;

      pos[ix] = x + velocities[ix];
      pos[iy] = y + velocities[iy];
      pos[iz] = z + velocities[iz];
    }
    (particleGeo.attributes["position"] as THREE.BufferAttribute).needsUpdate = true;

    particleMat.opacity = curBrightness;
    particleMat.size    = curSize;

    // Connection lines
    const step = Math.max(1, Math.floor(N_PARTICLES / 600));
    const maxDist = 8 * (1 + bass * 0.5);
    const maxDistSq = maxDist * maxDist;
    let lineIdx = 0;

    outer: for (let i = 0; i < N_PARTICLES; i += step) {
      for (let j = i + step; j < N_PARTICLES; j += step) {
        if (lineIdx >= MAX_LINES) break outer;
        const dx = pos[i*3]   - pos[j*3];
        const dy = pos[i*3+1] - pos[j*3+1];
        const dz = pos[i*3+2] - pos[j*3+2];
        if (dx*dx + dy*dy + dz*dz < maxDistSq) {
          linePositions[lineIdx*6]   = pos[i*3];
          linePositions[lineIdx*6+1] = pos[i*3+1];
          linePositions[lineIdx*6+2] = pos[i*3+2];
          linePositions[lineIdx*6+3] = pos[j*3];
          linePositions[lineIdx*6+4] = pos[j*3+1];
          linePositions[lineIdx*6+5] = pos[j*3+2];
          lineIdx++;
        }
      }
    }
    lineGeo.setDrawRange(0, lineIdx * 2);
    (lineGeo.attributes["position"] as THREE.BufferAttribute).needsUpdate = true;
    lineMat.opacity = curLines * 0.12;

    // Electrons (thinking state)
    if (currentState === "thinking") {
      electronSpawnTimer++;
      if (electronSpawnTimer > 60 && activeElectrons.length < 3 && lineIdx > 0) {
        electronSpawnTimer = 0;
        const li = Math.floor(Math.random() * lineIdx);
        activeElectrons.push({
          sx: linePositions[li*6], sy: linePositions[li*6+1], sz: linePositions[li*6+2],
          ex: linePositions[li*6+3], ey: linePositions[li*6+4], ez: linePositions[li*6+5],
          t: 0, spd: 0.003 + Math.random() * 0.003,
        });
      }
    }

    // Update electron positions
    for (let i = activeElectrons.length - 1; i >= 0; i--) {
      const e = activeElectrons[i];
      e.t += e.spd;
      if (e.t >= 1) {
        activeElectrons.splice(i, 1);
        continue;
      }
      electronPos[i*3]   = e.sx + (e.ex - e.sx) * e.t;
      electronPos[i*3+1] = e.sy + (e.ey - e.sy) * e.t;
      electronPos[i*3+2] = e.sz + (e.ez - e.sz) * e.t;
    }
    electronGeo.setDrawRange(0, activeElectrons.length);
    (electronGeo.attributes["position"] as THREE.BufferAttribute).needsUpdate = true;
    electronMat.opacity = curElectrons;

    // Camera orbit
    camera.position.x = Math.sin(t * 0.02) * 5;
    camera.position.y = Math.cos(t * 0.03) * 3;
    camera.lookAt(0, 0, cloudZ * 0.2);

    renderer.render(scene, camera);
  }

  animate();

  return {
    setState(state: OrbState) {
      if (state !== currentState) {
        transitionEnergy = 1.0;
        currentState = state;
      }
    },
    setAnalyser(a: AnalyserNode) {
      analyserNode = a;
    },
    dispose() {
      cancelAnimationFrame(animId);
      resizeObserver.disconnect();
      renderer.dispose();
    },
  };
}
```

- [ ] **Step 2: Verify TypeScript compiles**

```bash
cd frontend && npx tsc --noEmit 2>&1; cd ..
```

Expected: no errors.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/orb.ts
git commit -m "feat: orb.ts — Three.js 2000-particle orb with 4 states and audio reactivity"
```

---

## Task 15: frontend — main.ts, index.html, style.css

**Files:**
- Create: `frontend/index.html`
- Create: `frontend/src/style.css`
- Create: `frontend/src/main.ts`

- [ ] **Step 1: Create `frontend/index.html`**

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
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
          <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/>
          <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
          <line x1="12" y1="19" x2="12" y2="23"/>
        </svg>
      </button>
      <button id="btn-menu" title="Menu">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
          <circle cx="12" cy="12" r="1"/>
          <circle cx="12" cy="5" r="1"/>
          <circle cx="12" cy="19" r="1"/>
        </svg>
      </button>
    </div>
    <div id="menu-dropdown" style="display:none">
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

- [ ] **Step 2: Create `frontend/src/style.css`**

```css
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

html, body {
  width: 100%; height: 100%;
  overflow: hidden;
  background: #050508;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  color: rgba(14, 165, 233, 0.7);
}

#orb-canvas {
  position: fixed;
  inset: 0;
  width: 100%;
  height: 100%;
}

#status-text {
  position: fixed;
  bottom: 40px;
  left: 50%;
  transform: translateX(-50%);
  font-size: 13px;
  font-weight: 300;
  letter-spacing: 2px;
  text-transform: uppercase;
  color: rgba(14, 165, 233, 0.5);
  pointer-events: none;
  text-align: center;
  transition: opacity 0.3s;
}

#jarvis-label {
  position: fixed;
  bottom: 16px;
  left: 50%;
  transform: translateX(-50%);
  font-size: 10px;
  font-weight: 300;
  letter-spacing: 4px;
  text-transform: uppercase;
  color: rgba(14, 165, 233, 0.2);
  pointer-events: none;
}

#controls {
  position: fixed;
  top: 16px;
  right: 16px;
  display: flex;
  gap: 8px;
  z-index: 20;
}

#controls button {
  width: 36px;
  height: 36px;
  border: 1px solid rgba(14, 165, 233, 0.15);
  border-radius: 8px;
  background: rgba(14, 165, 233, 0.05);
  color: rgba(14, 165, 233, 0.4);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.2s, color 0.2s, border-color 0.2s;
}

#controls button:hover {
  background: rgba(14, 165, 233, 0.12);
  color: rgba(14, 165, 233, 0.8);
  border-color: rgba(14, 165, 233, 0.3);
}

#controls button.muted {
  color: rgba(239, 68, 68, 0.6);
  border-color: rgba(239, 68, 68, 0.3);
}

#menu-dropdown {
  position: fixed;
  top: 58px;
  right: 16px;
  background: rgba(10, 10, 15, 0.95);
  backdrop-filter: blur(12px);
  border: 1px solid rgba(14, 165, 233, 0.1);
  border-radius: 8px;
  overflow: hidden;
  z-index: 30;
  min-width: 160px;
}

#menu-dropdown button {
  display: block;
  width: 100%;
  padding: 10px 16px;
  background: transparent;
  border: none;
  color: rgba(14, 165, 233, 0.6);
  cursor: pointer;
  font-size: 13px;
  text-align: left;
  letter-spacing: 0.5px;
  transition: background 0.15s, color 0.15s;
}

#menu-dropdown button:hover {
  background: rgba(14, 165, 233, 0.08);
  color: rgba(14, 165, 233, 0.9);
}

#error-text {
  position: fixed;
  top: 40px;
  left: 50%;
  transform: translateX(-50%);
  color: rgba(239, 68, 68, 0.7);
  font-size: 13px;
  letter-spacing: 1px;
  opacity: 0;
  transition: opacity 0.3s;
  pointer-events: none;
  text-align: center;
}

#error-text.visible { opacity: 1; }

/* Toast notifications */
.jarvis-toast {
  position: fixed;
  bottom: 70px;
  left: 50%;
  transform: translateX(-50%);
  background: rgba(14, 165, 233, 0.1);
  border: 1px solid rgba(14, 165, 233, 0.2);
  border-radius: 6px;
  padding: 6px 14px;
  font-size: 12px;
  color: rgba(14, 165, 233, 0.7);
  letter-spacing: 1px;
  opacity: 0;
  transition: opacity 0.3s;
  pointer-events: none;
}

.jarvis-toast.visible { opacity: 1; }
```

- [ ] **Step 3: Create `frontend/src/main.ts`**

```typescript
import { createOrb, type OrbState } from "./orb";
import { createSocket } from "./ws";
import { createVoiceInput, createAudioPlayer } from "./voice";

type AppState = "idle" | "listening" | "thinking" | "speaking";

const canvas      = document.getElementById("orb-canvas")  as HTMLCanvasElement;
const statusEl    = document.getElementById("status-text") as HTMLDivElement;
const errorEl     = document.getElementById("error-text")  as HTMLDivElement;
const btnMute     = document.getElementById("btn-mute")    as HTMLButtonElement;
const btnMenu     = document.getElementById("btn-menu")    as HTMLButtonElement;
const menuDrop    = document.getElementById("menu-dropdown") as HTMLDivElement;
const btnRestart  = document.getElementById("btn-restart") as HTMLButtonElement;
const btnFixSelf  = document.getElementById("btn-fix-self") as HTMLButtonElement;

const orb         = createOrb(canvas);
const socket      = createSocket("ws://localhost:8340/ws/voice");
const audioPlayer = createAudioPlayer();
const voiceInput  = createVoiceInput();

let appState: AppState = "idle";
let isMuted = false;
let hasEverConnected = false;
let idleTimer: ReturnType<typeof setTimeout> | null = null;

// ── State machine ─────────────────────────────────────────────────────────────

function transition(next: AppState) {
  if (appState === next) return;
  appState = next;

  if (idleTimer) { clearTimeout(idleTimer); idleTimer = null; }

  const orbMap: Record<AppState, OrbState> = {
    idle: "idle", listening: "listening", thinking: "thinking", speaking: "speaking",
  };
  orb.setState(orbMap[next]);

  const labels: Record<AppState, string> = {
    idle: "", listening: "listening", thinking: "thinking...", speaking: "",
  };
  statusEl.textContent = labels[next];

  switch (next) {
    case "idle":
      // 800ms delay before resuming mic — lets audio dissipate so we don't echo
      idleTimer = setTimeout(() => {
        if (!isMuted) voiceInput.resume();
      }, 800);
      break;
    case "listening":
      if (!isMuted) voiceInput.resume();
      break;
    case "thinking":
    case "speaking":
      voiceInput.pause();
      break;
  }
}

// ── Audio player callbacks ────────────────────────────────────────────────────

audioPlayer.onFinished(() => transition("idle"));

// ── Voice input ───────────────────────────────────────────────────────────────

voiceInput.onTranscript((text) => {
  audioPlayer.stop();
  socket.send({ type: "transcript", text, isFinal: true });
  transition("thinking");
});

voiceInput.onError((msg) => showError(msg));

// ── WebSocket messages ────────────────────────────────────────────────────────

socket.onMessage((msg) => {
  if (msg.type === "audio") {
    if (msg.data) {
      transition("speaking");
      audioPlayer.enqueue(msg.data as string);
      if (msg.text) statusEl.textContent = msg.text as string;
    } else {
      transition("idle");
    }
  } else if (msg.type === "status") {
    const state = msg.state as string;
    if (state === "thinking" || state === "working") {
      transition("thinking");
      if (state === "working") statusEl.textContent = "working...";
    } else if (state === "idle") {
      if (appState !== "speaking") transition("idle");
    }
  } else if (msg.type === "tts_fallback") {
    showToast(msg.message as string, 4000);
  } else if (msg.type === "task_complete") {
    showToast(`✓ ${msg.name} done`, 3000);
  } else if (msg.type === "action_queued") {
    showToast(`→ ${msg.action}`, 2000);
  }
});

// ── Connection ────────────────────────────────────────────────────────────────

socket.onConnectionChange((connected) => {
  if (connected) {
    if (hasEverConnected) showToast("✓ reconnected", 2000);
    hasEverConnected = true;
    if (!isMuted) voiceInput.start();
    transition("listening");
  } else if (hasEverConnected) {
    statusEl.textContent = "reconnecting to JARVIS...";
    voiceInput.pause();
    transition("idle");
  }
});

// ── Controls ──────────────────────────────────────────────────────────────────

btnMute.addEventListener("click", () => {
  isMuted = !isMuted;
  btnMute.classList.toggle("muted", isMuted);
  if (isMuted) {
    voiceInput.pause();
  } else {
    voiceInput.resume();
  }
});

btnMenu.addEventListener("click", (e) => {
  e.stopPropagation();
  menuDrop.style.display = menuDrop.style.display === "none" ? "block" : "none";
});

document.addEventListener("click", () => {
  menuDrop.style.display = "none";
});

btnRestart.addEventListener("click", async () => {
  menuDrop.style.display = "none";
  await fetch("/api/restart", { method: "POST" });
  showToast("restarting...", 4000);
  setTimeout(() => window.location.reload(), 4000);
});

btnFixSelf.addEventListener("click", () => {
  menuDrop.style.display = "none";
  socket.send({ type: "fix_self" });
});

// ── Utilities ─────────────────────────────────────────────────────────────────

function showError(msg: string) {
  errorEl.textContent = msg;
  errorEl.classList.add("visible");
  setTimeout(() => errorEl.classList.remove("visible"), 5000);
}

let activeToast: HTMLDivElement | null = null;

function showToast(msg: string, durationMs: number) {
  activeToast?.remove();
  const el = document.createElement("div");
  el.className = "jarvis-toast";
  el.textContent = msg;
  document.body.appendChild(el);
  requestAnimationFrame(() => el.classList.add("visible"));
  activeToast = el;
  setTimeout(() => {
    el.classList.remove("visible");
    setTimeout(() => el.remove(), 300);
    if (activeToast === el) activeToast = null;
  }, durationMs);
}

// ── Startup ───────────────────────────────────────────────────────────────────

// Connect analyser to orb
orb.setAnalyser(audioPlayer.getAnalyser());

// Ensure audio context is unlocked
audioPlayer.ensureUnlocked();

// Auto-unlock on any interaction
["click", "keydown", "touchstart"].forEach((ev) =>
  document.addEventListener(ev, () => audioPlayer.ensureUnlocked(), { once: true })
);
```

- [ ] **Step 4: Verify TypeScript compiles**

```bash
cd frontend && npx tsc --noEmit 2>&1; cd ..
```

Expected: no errors.

- [ ] **Step 5: Commit**

```bash
git add frontend/index.html frontend/src/style.css frontend/src/main.ts
git commit -m "feat: frontend — state machine, particle orb, dark theme UI"
```

---

## Task 16: SSL cert + full smoke test

**Files:**
- None (cert files are git-ignored)

- [ ] **Step 1: Set up environment**

```bash
cp .env.example .env
# Edit .env — at minimum set ANTHROPIC_API_KEY and GROQ_API_KEY
# ELEVENLABS_API_KEY is optional (falls back to macOS say)
```

- [ ] **Step 2: Generate SSL cert**

```bash
openssl req -x509 -newkey rsa:2048 -keyout key.pem -out cert.pem -days 365 \
  -nodes -subj '/CN=localhost'
```

Expected: `key.pem` and `cert.pem` created.

- [ ] **Step 3: Run all Python tests**

```bash
source .venv/bin/activate
python -m pytest tests/ -v
```

Expected: all pass.

- [ ] **Step 4: Start backend**

```bash
source .venv/bin/activate
python server.py
```

Expected output:
```
[JARVIS] Starting with SSL on https://127.0.0.1:8340
INFO:     Application startup complete.
```

- [ ] **Step 5: Verify health endpoint**

```bash
curl -k https://localhost:8340/api/health
```

Expected: `{"status":"online","name":"JARVIS","version":"0.2.0"}`

- [ ] **Step 6: Start frontend (new terminal)**

```bash
cd frontend && npm run dev
```

Expected: `Local: http://localhost:5173/`

- [ ] **Step 7: Open in Chrome and test**

```bash
open http://localhost:5173
```

In Chrome:
1. Click anywhere (audio unlock)
2. Allow microphone when prompted
3. Say: "Hello JARVIS"
4. Orb should contract to "thinking" state
5. JARVIS should respond in British voice
6. Orb should pulse to "speaking" state
7. Orb returns to "listening" after response

- [ ] **Step 8: Final commit**

```bash
git add .
git commit -m "feat: Phase 1 complete — JARVIS core voice loop operational"
```

---

## Post-Build: Phase 2 Preview

Phase 2 will add:
- `calendar_access.py` — Apple Calendar via AppleScript
- `mail_access.py` — Apple Mail read-only
- `notes_access.py` — Apple Notes read/write
- `actions.py` — open browser, terminal, apps
- `telegram_notify.py` — task notifications
- Action tag dispatch in `server.py`
- `settings.ts` frontend panel
- `detect_action_fast()` for zero-latency common commands
