import pytest


# ── has_bypass_phrase ─────────────────────────────────────────────────────────

def test_bypass_just_do_it():
    from planner import has_bypass_phrase
    assert has_bypass_phrase("just do it") is True


def test_bypass_wing_it():
    from planner import has_bypass_phrase
    assert has_bypass_phrase("just wing it") is True


def test_bypass_skip_planning():
    from planner import has_bypass_phrase
    assert has_bypass_phrase("skip planning please") is True


def test_bypass_not_triggered():
    from planner import has_bypass_phrase
    assert has_bypass_phrase("build a React todo app") is False
    assert has_bypass_phrase("fix the login bug") is False


# ── classify_task_keyword ─────────────────────────────────────────────────────

def test_classify_build():
    from planner import classify_task_keyword
    assert classify_task_keyword("build me a landing page") == "build"
    assert classify_task_keyword("create a new React app") == "build"
    assert classify_task_keyword("scaffold a FastAPI backend") == "build"


def test_classify_fix():
    from planner import classify_task_keyword
    assert classify_task_keyword("fix the login bug") == "fix"
    assert classify_task_keyword("debug the payment error") == "fix"
    assert classify_task_keyword("there's an issue with auth") == "fix"


def test_classify_research():
    from planner import classify_task_keyword
    assert classify_task_keyword("research best practices for caching") == "research"
    assert classify_task_keyword("look up how React hooks work") == "research"


def test_classify_refactor():
    from planner import classify_task_keyword
    assert classify_task_keyword("refactor the database module") == "refactor"
    assert classify_task_keyword("clean up the auth service") == "refactor"


def test_classify_defaults_to_build():
    from planner import classify_task_keyword
    # Unrecognised request defaults to build
    assert classify_task_keyword("do something interesting") == "build"


# ── TaskPlanner state machine ─────────────────────────────────────────────────

def test_planner_start_returns_first_question():
    from planner import TaskPlanner
    p = TaskPlanner()
    q = p.start_planning("build a todo app")
    assert isinstance(q, str)
    assert len(q) > 5  # something meaningful
    assert not p.is_done()


def test_planner_bypass_at_start_skips_questions():
    from planner import TaskPlanner
    p = TaskPlanner()
    q = p.start_planning("just do it, build a todo app")
    assert q == ""
    assert p.is_done()


def test_planner_process_answer_advances():
    from planner import TaskPlanner
    p = TaskPlanner()
    p.start_planning("build a todo app")
    q2 = p.process_answer("my-todo-app")
    assert isinstance(q2, str)
    # Second question should be different content from first


def test_planner_bypass_mid_conversation():
    from planner import TaskPlanner
    p = TaskPlanner()
    p.start_planning("build a landing page")
    p.process_answer("my-site")
    # Bypass in mid-conversation
    result = p.process_answer("just go")
    assert result == ""
    assert p.is_done()


def test_planner_completes_after_all_questions():
    from planner import TaskPlanner
    p = TaskPlanner()
    p.start_planning("build a landing page")
    # Answer all build questions (project, tech_stack, details)
    q2 = p.process_answer("my-project")
    q3 = p.process_answer("React + Tailwind")
    done_q = p.process_answer("dark mode, mobile responsive")
    assert done_q == ""
    assert p.is_done()


def test_planner_build_prompt_contains_request():
    from planner import TaskPlanner
    p = TaskPlanner()
    p.start_planning("build a landing page")
    p.process_answer("my-site")
    p.process_answer("React + Tailwind")
    p.process_answer("just go")
    prompt = p.build_prompt()
    assert "build" in prompt.lower() or "landing" in prompt.lower()
    assert isinstance(prompt, str)
    assert len(prompt) > 20


def test_planner_build_prompt_includes_answers():
    from planner import TaskPlanner
    p = TaskPlanner()
    p.start_planning("build a todo app")
    p.process_answer("super-todo")
    p.process_answer("Vue + Vite")
    p.process_answer("offline support")
    prompt = p.build_prompt()
    assert "super-todo" in prompt
    assert "Vue" in prompt
