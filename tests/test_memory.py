import os
import time
import pytest

# Use in-memory DB for tests — must be set before importing memory
os.environ.setdefault("JARVIS_DB_PATH", ":memory:")

import memory


@pytest.fixture(autouse=True)
def fresh_db():
    """Reset in-memory DB between tests for isolation."""
    if hasattr(memory, '_memory_conn') and memory._memory_conn is not None:
        try:
            memory._memory_conn.close()
        except Exception:
            pass
        memory._memory_conn = None
    memory.init_db()
    yield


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
