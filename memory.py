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

# Singleton connection used only for :memory: databases (in-memory DBs are per-connection).
# For file-based DBs, each call gets its own connection (WAL mode supports concurrency).
_memory_conn: sqlite3.Connection | None = None


def _is_conn_alive(conn: sqlite3.Connection) -> bool:
    """Return True if the connection is still usable."""
    try:
        conn.execute("SELECT 1")
        return True
    except Exception:
        return False


def _get_conn() -> sqlite3.Connection:
    global _memory_conn
    if _DB_PATH == ":memory:":
        if _memory_conn is None or not _is_conn_alive(_memory_conn):
            _memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
            _memory_conn.row_factory = sqlite3.Row
            _memory_conn.execute("PRAGMA foreign_keys=ON")
            # Re-initialize tables whenever we create a new in-memory connection
            _create_tables(_memory_conn)
        return _memory_conn
    conn = sqlite3.connect(_DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _close_conn(conn: sqlite3.Connection) -> None:
    """Close connection only for file-based DBs; in-memory connections are kept alive."""
    if _DB_PATH != ":memory:":
        conn.close()


def _create_tables(conn: sqlite3.Connection) -> None:
    """Execute the DDL to create all tables and FTS indices."""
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


def init_db():
    """Create all tables and FTS virtual tables if they don't exist."""
    if _DB_PATH != ":memory:":
        Path(_DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = _get_conn()
    _create_tables(conn)
    conn.commit()
    _close_conn(conn)


def _sanitize_fts_query(query: str) -> str:
    """Remove FTS operators and apostrophes, keep words >2 chars, max 5 words joined with OR."""
    query = query.replace("'", "").replace('"', "")
    for op in ["AND", "OR", "NOT", "NEAR"]:
        query = re.sub(rf'\b{op}\b', '', query, flags=re.IGNORECASE)
    words = [w for w in query.split() if len(w) > 2][:5]
    return " OR ".join(words) if words else ""


def remember(content: str, mem_type: str = "fact", source: str = "", importance: int = 5) -> int:
    """Insert a memory and update FTS index. Returns the new row ID."""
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
    _close_conn(conn)
    return rowid


def recall(query: str, limit: int = 5) -> list[dict]:
    """FTS search over memories. Updates last_accessed and access_count on matches."""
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
        _close_conn(conn)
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
    _close_conn(conn)
    return results


def get_recent_memories(limit: int = 10) -> list[dict]:
    """Return the most recently created memories."""
    conn = _get_conn()
    rows = conn.execute(
        "SELECT * FROM memories ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    _close_conn(conn)
    return [dict(r) for r in rows]


def get_important_memories(limit: int = 10) -> list[dict]:
    """Return highest-importance memories."""
    conn = _get_conn()
    rows = conn.execute(
        "SELECT * FROM memories ORDER BY importance DESC, created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    _close_conn(conn)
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
    """Insert a task and update FTS index. Returns the new row ID."""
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
    _close_conn(conn)
    return rowid


def get_open_tasks(project: Optional[str] = None) -> list[dict]:
    """Return open tasks ordered by priority (critical→medium→low) then due_date."""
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
    _close_conn(conn)
    tasks = [dict(r) for r in rows]
    tasks.sort(key=lambda t: (_PRIORITY_ORDER.get(t["priority"], 99), t["due_date"] or "9999"))
    return tasks


def get_tasks_for_date(date_str: str) -> list[dict]:
    """Return open tasks due on a specific date (YYYY-MM-DD)."""
    conn = _get_conn()
    rows = conn.execute(
        "SELECT * FROM tasks WHERE status='open' AND due_date=?", (date_str,)
    ).fetchall()
    _close_conn(conn)
    return [dict(r) for r in rows]


def complete_task(task_id: int):
    """Mark a task as done."""
    conn = _get_conn()
    conn.execute(
        "UPDATE tasks SET status='done', completed_at=? WHERE id=?",
        (time.time(), task_id),
    )
    conn.commit()
    _close_conn(conn)


def search_tasks(query: str, limit: int = 5) -> list[dict]:
    """FTS search over open tasks."""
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
        _close_conn(conn)
        return []
    _close_conn(conn)
    return [dict(r) for r in rows]


def create_note(
    content: str,
    title: str = "",
    topic: str = "",
    tags: list | None = None,
) -> int:
    """Insert a note and update FTS index. Returns the new row ID."""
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
    _close_conn(conn)
    return rowid


def search_notes(query: str, limit: int = 5) -> list[dict]:
    """FTS search over notes."""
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
        _close_conn(conn)
        return []
    _close_conn(conn)
    return [dict(r) for r in rows]


def build_memory_context(user_message: str) -> str:
    """Build memory context string for LLM system prompt injection."""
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
    seen_ids: set[int] = set()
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
    return f"You have {summary} {'item' if len(tasks) == 1 else 'items'}, sir."


def format_plan_for_voice(tasks: list[dict], events: list[dict]) -> str:
    """Combine calendar events + tasks for day planning voice summary."""
    parts = []
    if events:
        parts.append(f"{len(events)} calendar event{'s' if len(events) > 1 else ''} today.")
    if tasks:
        parts.append(format_tasks_for_voice(tasks))
    else:
        parts.append("No open tasks.")
    return " ".join(parts)


async def extract_memories(user_text: str, jarvis_response: str, anthropic_client) -> list[str]:
    """Extract concrete facts from conversation using Haiku. Fire-and-forget safe."""
    if len(user_text) <= 15:
        return []
    context = f"User: {user_text}\nJARVIS: {jarvis_response}"
    try:
        msg = await asyncio.to_thread(
            anthropic_client.messages.create,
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
        # Strip markdown fences if present
        if "```" in raw:
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()
        # Find JSON array bounds in case Haiku wraps it in prose
        start = raw.find("[")
        end = raw.rfind("]")
        if start == -1 or end == -1:
            return []
        raw = raw[start:end + 1]
        facts = json.loads(raw)
        stored = []
        for f in facts:
            if not isinstance(f, dict) or "content" not in f:
                continue
            try:
                remember(
                    f["content"],
                    mem_type=f.get("type", "fact"),
                    importance=int(f.get("importance", 5)),
                )
                stored.append(f["content"])
            except Exception as item_err:
                print(f"[memory] Skipping fact {f!r}: {item_err}")
        return stored
    except Exception as e:
        print(f"[memory] extract_memories error: {e}")
        return []


# Auto-initialize on import (skipped for :memory: tests — they call init_db() explicitly)
if _DB_PATH != ":memory:":
    init_db()
