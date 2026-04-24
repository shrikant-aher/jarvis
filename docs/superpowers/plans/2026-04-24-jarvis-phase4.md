# JARVIS Phase 4 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Azure DevOps integration, Tauri native `.app`, live agent dashboard panel, and WebView browser panel to JARVIS.

**Architecture:** New `ado.py` REST client + `server.py` extensions (ADO action tags, `agent_status` broadcast, `open_webview` message, codebase scan) + Tauri v2 shell wrapping the existing Vite frontend + two new TypeScript modules (`dashboard.ts`, `webview.ts`).

**Tech Stack:** Python `httpx` + Azure DevOps REST API v7.1, Rust + Tauri v2, TypeScript + `@tauri-apps/api` v2, existing Three.js / WebSocket / Vite stack (unchanged).

---

## File Map

| Action | Path | Responsibility |
|---|---|---|
| Create | `ado.py` | ADO REST client — all async, PAT auth |
| Create | `tests/test_ado.py` | Unit tests for ado.py |
| Create | `frontend/src-tauri/Cargo.toml` | Tauri Rust dependencies |
| Create | `frontend/src-tauri/build.rs` | Tauri build script |
| Create | `frontend/src-tauri/tauri.conf.json` | Window config, bundle ID, CSP |
| Create | `frontend/src-tauri/src/main.rs` | Tauri entry point |
| Create | `frontend/src-tauri/src/lib.rs` | Tauri app builder |
| Create | `frontend/src-tauri/capabilities/default.json` | Tauri v2 permission grants |
| Create | `frontend/src/dashboard.ts` | Agent dashboard panel — DOM + state |
| Create | `frontend/src/webview.ts` | WebView panel — opens second Tauri window |
| Modify | `server.py` | ADO tags, fast detection, agent_status broadcast, open_webview, scan_projects |
| Modify | `frontend/src/main.ts` | Wire dashboard + webview, handle new WS messages |
| Modify | `frontend/src/style.css` | Dashboard panel styles |
| Modify | `frontend/index.html` | Dashboard DOM + toggle button |
| Modify | `frontend/package.json` | Tauri devDep + scripts |
| Modify | `.env.example` | Document 4 new env vars |

---

## Task 1: `ado.py` — Azure DevOps REST client

**Files:**
- Create: `ado.py`
- Create: `tests/test_ado.py`

- [ ] **Step 1: Install test dependency**

```bash
source .venv/bin/activate
pip install pytest-asyncio
```

- [ ] **Step 2: Write failing tests**

Create `tests/test_ado.py`:

```python
import os
import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, MagicMock, patch

# Set env before importing ado so _is_configured() works
os.environ.setdefault("ADO_ORG", "test-org")
os.environ.setdefault("ADO_PROJECT", "test-project")
os.environ.setdefault("ADO_PAT", "test-pat")

import ado


def _mock_response(status: int, body: dict) -> MagicMock:
    r = MagicMock()
    r.status_code = status
    r.json.return_value = body
    return r


@pytest.mark.asyncio
async def test_get_my_prs_empty():
    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=_mock_response(200, {"value": []}))
    with patch("ado.httpx.AsyncClient") as MockCtx:
        MockCtx.return_value.__aenter__.return_value = mock_client
        result = await ado.get_my_prs()
    assert result == []


@pytest.mark.asyncio
async def test_get_my_prs_returns_pr():
    pr_data = {
        "value": [{
            "pullRequestId": 42,
            "title": "Fix login",
            "status": "active",
            "sourceRefName": "refs/heads/feature/login",
            "targetRefName": "refs/heads/main",
            "repository": {"name": "JioNews"},
            "url": "https://dev.azure.com/...",
        }]
    }
    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=_mock_response(200, pr_data))
    with patch("ado.httpx.AsyncClient") as MockCtx:
        MockCtx.return_value.__aenter__.return_value = mock_client
        result = await ado.get_my_prs()
    assert len(result) == 1
    assert result[0].id == 42
    assert result[0].title == "Fix login"
    assert result[0].repo == "JioNews"


@pytest.mark.asyncio
async def test_get_work_item():
    item_data = {
        "id": 1234,
        "fields": {
            "System.Title": "Fix crash",
            "System.WorkItemType": "Bug",
            "System.State": "Active",
            "System.AssignedTo": {"displayName": "Shrikant"},
            "System.Description": "App crashes on login",
        },
        "relations": [],
    }
    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=_mock_response(200, item_data))
    with patch("ado.httpx.AsyncClient") as MockCtx:
        MockCtx.return_value.__aenter__.return_value = mock_client
        result = await ado.get_work_item(1234)
    assert result is not None
    assert result.id == 1234
    assert result.title == "Fix crash"
    assert result.type == "Bug"


@pytest.mark.asyncio
async def test_get_work_item_not_found():
    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=_mock_response(404, {}))
    with patch("ado.httpx.AsyncClient") as MockCtx:
        MockCtx.return_value.__aenter__.return_value = mock_client
        result = await ado.get_work_item(9999)
    assert result is None


@pytest.mark.asyncio
async def test_unconfigured_returns_empty():
    original = os.environ.pop("ADO_PAT", None)
    try:
        result = await ado.get_my_prs()
        assert result == []
    finally:
        if original:
            os.environ["ADO_PAT"] = original


def test_fuzzy_match_folder(tmp_path):
    (tmp_path / "jio-news").mkdir()
    (tmp_path / "nodeServer").mkdir()
    result = ado._fuzzy_match_folder("JioNews", str(tmp_path))
    assert result is not None
    assert "jio-news" in result

    result2 = ado._fuzzy_match_folder("nodeServer", str(tmp_path))
    assert result2 is not None

    result3 = ado._fuzzy_match_folder("nonexistent", str(tmp_path))
    assert result3 is None


def test_format_prs_for_voice_empty():
    assert "No open" in ado.format_prs_for_voice([])


def test_format_work_items_for_voice_empty():
    assert "No open" in ado.format_work_items_for_voice([])
```

- [ ] **Step 3: Run tests to verify they fail**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate
pytest tests/test_ado.py -v 2>&1 | head -20
```

Expected: `ModuleNotFoundError: No module named 'ado'`

- [ ] **Step 4: Create `ado.py`**

```python
"""Azure DevOps REST client for JARVIS."""
from __future__ import annotations

import asyncio
import base64
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import httpx


def _auth_header() -> dict:
    pat = os.getenv("ADO_PAT", "")
    token = base64.b64encode(f":{pat}".encode()).decode()
    return {
        "Authorization": f"Basic {token}",
        "Content-Type": "application/json",
    }


def _base() -> str:
    org = os.getenv("ADO_ORG", "")
    proj = os.getenv("ADO_PROJECT", "")
    return f"https://dev.azure.com/{org}/{proj}/_apis"


def _is_configured() -> bool:
    return bool(
        os.getenv("ADO_ORG") and os.getenv("ADO_PROJECT") and os.getenv("ADO_PAT")
    )


@dataclass
class WorkItem:
    id: int
    title: str
    type: str
    state: str
    assigned_to: str
    description: str
    repo: str = ""


@dataclass
class PR:
    id: int
    title: str
    status: str
    source_branch: str
    target_branch: str
    repo: str
    url: str


@dataclass
class PipelineRun:
    id: int
    name: str
    status: str
    url: str


async def get_my_prs() -> list[PR]:
    if not _is_configured():
        return []
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{_base()}/git/pullrequests",
            params={"api-version": "7.1", "reviewerId": "me", "status": "active"},
            headers=_auth_header(),
            timeout=10,
        )
        if resp.status_code != 200:
            return []
        return [
            PR(
                id=pr["pullRequestId"],
                title=pr["title"],
                status=pr["status"],
                source_branch=pr["sourceRefName"].replace("refs/heads/", ""),
                target_branch=pr["targetRefName"].replace("refs/heads/", ""),
                repo=pr["repository"]["name"],
                url=pr.get("url", ""),
            )
            for pr in resp.json().get("value", [])
        ]


async def get_work_item(item_id: int) -> Optional[WorkItem]:
    if not _is_configured():
        return None
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{_base()}/wit/workitems/{item_id}",
            params={"api-version": "7.1", "$expand": "relations"},
            headers=_auth_header(),
            timeout=10,
        )
        if resp.status_code != 200:
            return None
        d = resp.json()
        fields = d.get("fields", {})
        repo = ""
        for rel in d.get("relations", []):
            if "/_git/" in rel.get("url", ""):
                repo = rel["url"].split("/_git/")[-1].split("/")[0]
                break
        assigned = fields.get("System.AssignedTo", "")
        return WorkItem(
            id=d["id"],
            title=fields.get("System.Title", ""),
            type=fields.get("System.WorkItemType", ""),
            state=fields.get("System.State", ""),
            assigned_to=assigned.get("displayName", "") if isinstance(assigned, dict) else str(assigned),
            description=fields.get("System.Description", "") or "",
            repo=repo,
        )


async def get_my_work_items() -> list[WorkItem]:
    if not _is_configured():
        return []
    wiql = {
        "query": (
            "SELECT [System.Id] FROM WorkItems "
            "WHERE [System.AssignedTo] = @Me "
            "AND [System.State] NOT IN ('Closed','Resolved','Removed') "
            "ORDER BY [System.ChangedDate] DESC"
        )
    }
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{_base()}/wit/wiql",
            params={"api-version": "7.1"},
            headers=_auth_header(),
            json=wiql,
            timeout=10,
        )
        if resp.status_code != 200:
            return []
        ids = [wi["id"] for wi in resp.json().get("workItems", [])[:10]]
        if not ids:
            return []
        resp2 = await client.get(
            f"{_base()}/wit/workitems",
            params={"ids": ",".join(str(i) for i in ids), "api-version": "7.1"},
            headers=_auth_header(),
            timeout=10,
        )
        if resp2.status_code != 200:
            return []
        items = []
        for d in resp2.json().get("value", []):
            f = d.get("fields", {})
            items.append(WorkItem(
                id=d["id"],
                title=f.get("System.Title", ""),
                type=f.get("System.WorkItemType", ""),
                state=f.get("System.State", ""),
                assigned_to="",
                description="",
            ))
        return items


async def create_work_item(item_type: str, title: str, description: str) -> Optional[WorkItem]:
    if not _is_configured():
        return None
    patch = [
        {"op": "add", "path": "/fields/System.Title", "value": title},
        {"op": "add", "path": "/fields/System.Description", "value": description},
    ]
    headers = {**_auth_header(), "Content-Type": "application/json-patch+json"}
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{_base()}/wit/workitems/${item_type}",
            params={"api-version": "7.1"},
            headers=headers,
            json=patch,
            timeout=10,
        )
        if resp.status_code not in (200, 201):
            return None
        d = resp.json()
        f = d.get("fields", {})
        return WorkItem(
            id=d["id"],
            title=f.get("System.Title", title),
            type=item_type,
            state=f.get("System.State", "New"),
            assigned_to="",
            description=description,
        )


async def update_work_item(item_id: int, fields: dict) -> bool:
    if not _is_configured():
        return False
    patch = [{"op": "add", "path": f"/fields/{k}", "value": v} for k, v in fields.items()]
    headers = {**_auth_header(), "Content-Type": "application/json-patch+json"}
    async with httpx.AsyncClient() as client:
        resp = await client.patch(
            f"{_base()}/wit/workitems/{item_id}",
            params={"api-version": "7.1"},
            headers=headers,
            json=patch,
            timeout=10,
        )
        return resp.status_code in (200, 201)


async def comment_on_pr(pr_id: int, repo: str, comment: str) -> bool:
    if not _is_configured():
        return False
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{_base()}/git/repositories/{repo}/pullRequests/{pr_id}/threads",
            params={"api-version": "7.1"},
            headers=_auth_header(),
            json={
                "comments": [{"parentCommentId": 0, "content": comment, "commentType": 1}],
                "status": 1,
            },
            timeout=10,
        )
        return resp.status_code in (200, 201)


async def trigger_pipeline(name: str, branch: str = "main") -> Optional[PipelineRun]:
    if not _is_configured():
        return None
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{_base()}/pipelines",
            params={"api-version": "7.1"},
            headers=_auth_header(),
            timeout=10,
        )
        if resp.status_code != 200:
            return None
        pipeline = next(
            (p for p in resp.json().get("value", []) if name.lower() in p["name"].lower()),
            None,
        )
        if not pipeline:
            return None
        resp2 = await client.post(
            f"{_base()}/pipelines/{pipeline['id']}/runs",
            params={"api-version": "7.1"},
            headers=_auth_header(),
            json={"resources": {"repositories": {"self": {"refName": f"refs/heads/{branch}"}}}},
            timeout=10,
        )
        if resp2.status_code not in (200, 201):
            return None
        d = resp2.json()
        return PipelineRun(
            id=d["id"],
            name=pipeline["name"],
            status=d.get("state", "inProgress"),
            url=d.get("_links", {}).get("web", {}).get("href", ""),
        )


def _fuzzy_match_folder(repo_name: str, codebase_dir: str) -> Optional[str]:
    if not codebase_dir or not Path(codebase_dir).is_dir():
        return None
    repo_clean = re.sub(r"[^a-z0-9]", "", repo_name.lower())
    for folder in Path(codebase_dir).iterdir():
        if not folder.is_dir():
            continue
        folder_clean = re.sub(r"[^a-z0-9]", "", folder.name.lower())
        if repo_clean in folder_clean or folder_clean in repo_clean:
            return str(folder)
    return None


async def work_on_item(item_id: int, codebase_dir: str) -> dict:
    item = await get_work_item(item_id)
    if not item:
        return {"error": f"Work item {item_id} not found in ADO"}

    folder = None
    if item.repo:
        folder = _fuzzy_match_folder(item.repo, codebase_dir)
    if not folder:
        folder = _fuzzy_match_folder(os.getenv("ADO_PROJECT", ""), codebase_dir)

    slug = re.sub(r"[^a-z0-9]+", "-", item.title.lower())[:40].strip("-")
    branch = f"feature/{item_id}-{slug}"

    if folder:
        fetch = await asyncio.create_subprocess_exec(
            "git", "-C", folder, "fetch", "origin",
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await asyncio.wait_for(fetch.communicate(), timeout=30)
        except asyncio.TimeoutError:
            pass

        checkout = await asyncio.create_subprocess_exec(
            "git", "-C", folder, "checkout", "-B", branch,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await asyncio.wait_for(checkout.communicate(), timeout=30)
        except asyncio.TimeoutError:
            pass

        await update_work_item(item_id, {"System.State": "Active"})

    return {
        "item": item,
        "branch": branch,
        "folder": folder,
        "prompt": f"ADO {item.type} #{item_id}: {item.title}\n\n{item.description}\n\nBranch: {branch}",
    }


def format_prs_for_voice(prs: list) -> str:
    if not prs:
        return "No open pull requests, sir."
    if len(prs) == 1:
        pr = prs[0]
        return f"One open PR: {pr.title} in {pr.repo}, targeting {pr.target_branch}."
    summary = " ".join(f"{pr.title} in {pr.repo}." for pr in prs[:3])
    return f"You have {len(prs)} open pull requests. {summary}"


def format_work_items_for_voice(items: list) -> str:
    if not items:
        return "No open work items assigned to you, sir."
    counts: dict[str, int] = {}
    for item in items:
        counts[item.type] = counts.get(item.type, 0) + 1
    summary = ", ".join(
        f"{n} {t.lower()}{'s' if n > 1 else ''}" for t, n in counts.items()
    )
    return f"You have {len(items)} open items: {summary}."
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate
pytest tests/test_ado.py -v
```

Expected: all 8 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add ado.py tests/test_ado.py
git commit -m "feat: ado.py — Azure DevOps REST client with full read/write/pipeline/work_on"
```

---

## Task 2: `server.py` — ADO action tags + codebase scan

**Files:**
- Modify: `server.py` lines 205–210 (ACTION_TAGS), ~233 (fast detection), ~599 (dispatch), ~1259 (scan_projects)

- [ ] **Step 1: Add ADO tags to ACTION_TAGS (line 205)**

Replace:
```python
ACTION_TAGS = (
    "BUILD", "BROWSE", "RESEARCH", "OPEN_TERMINAL", "PROMPT_PROJECT",
    "RUN_SKILL", "ADD_TASK", "ADD_NOTE", "COMPLETE_TASK", "REMEMBER",
    "CREATE_NOTE", "READ_NOTE", "SCREEN", "OPEN_APP", "TELEGRAM",
    "CREATE_VIDEO", "OPEN_CALENDAR", "SCHEDULE_EVENT", "COMPUTER_USE",
)
```

With:
```python
ACTION_TAGS = (
    "BUILD", "BROWSE", "RESEARCH", "OPEN_TERMINAL", "PROMPT_PROJECT",
    "RUN_SKILL", "ADD_TASK", "ADD_NOTE", "COMPLETE_TASK", "REMEMBER",
    "CREATE_NOTE", "READ_NOTE", "SCREEN", "OPEN_APP", "TELEGRAM",
    "CREATE_VIDEO", "OPEN_CALENDAR", "SCHEDULE_EVENT", "COMPUTER_USE",
    "ADO_GET_PRS", "ADO_GET_ITEM", "ADO_MY_ITEMS",
    "ADO_CREATE", "ADO_UPDATE", "ADO_COMMENT",
    "ADO_PIPELINE", "ADO_WORK_ON",
)
```

- [ ] **Step 2: Add ADO fast-action detection**

In `detect_action_fast()`, before the final `return None`, add:

```python
    # ADO — work items and PRs
    import re as _re
    _num = _re.search(r'\b(\d+)\b', t)
    if any(k in t for k in ("my prs", "open prs", "pull requests", "my pull requests")):
        return {"action": "ADO_GET_PRS"}
    if any(k in t for k in ("my work items", "my ado tasks", "my items in ado", "ado items")):
        return {"action": "ADO_MY_ITEMS"}
    if _num and any(k in t for k in ("work on task", "work on item", "work on bug", "start task")):
        return {"action": "ADO_WORK_ON", "payload": _num.group(1)}
    if any(k in t for k in ("run the build", "trigger pipeline", "trigger the build", "run pipeline", "deploy staging", "deploy to staging")):
        return {"action": "ADO_PIPELINE", "payload": "main|||main"}
```

- [ ] **Step 3: Add ADO dispatch handlers**

In `_dispatch_action()`, just before the final `else: print(...)` block (after the last `elif tag == ...`), add:

```python
        elif tag == "ADO_GET_PRS":
            import ado as _ado
            prs = await _ado.get_my_prs()
            speech = _ado.format_prs_for_voice(prs)
            await speak_chunked(ws, speech)

        elif tag == "ADO_MY_ITEMS":
            import ado as _ado
            items = await _ado.get_my_work_items()
            speech = _ado.format_work_items_for_voice(items)
            await speak_chunked(ws, speech)

        elif tag == "ADO_GET_ITEM":
            import ado as _ado
            try:
                item_id = int(payload.strip())
                item = await _ado.get_work_item(item_id)
                if item:
                    speech = f"{item.type} {item.id}: {item.title}. Status: {item.state}."
                else:
                    speech = f"Couldn't find work item {item_id}, sir."
            except ValueError:
                speech = "I need a numeric work item ID, sir."
            await speak_chunked(ws, speech)

        elif tag == "ADO_CREATE":
            import ado as _ado
            parts = [p.strip() for p in payload.split("|||", 2)]
            item_type = parts[0] if parts else "Task"
            title = parts[1] if len(parts) > 1 else payload
            desc = parts[2] if len(parts) > 2 else ""
            item = await _ado.create_work_item(item_type, title, desc)
            if item:
                speech = f"Created {item.type} {item.id}: {item.title}, sir."
            else:
                speech = "Couldn't create the work item — check your ADO config, sir."
            await speak_chunked(ws, speech)

        elif tag == "ADO_UPDATE":
            import ado as _ado
            parts = [p.strip() for p in payload.split("|||", 2)]
            try:
                item_id = int(parts[0])
                field = parts[1] if len(parts) > 1 else ""
                value = parts[2] if len(parts) > 2 else ""
                ok = await _ado.update_work_item(item_id, {field: value})
                speech = f"Updated item {item_id}, sir." if ok else f"Couldn't update item {item_id}, sir."
            except (ValueError, IndexError):
                speech = "Couldn't parse the update instruction, sir."
            await speak_chunked(ws, speech)

        elif tag == "ADO_COMMENT":
            import ado as _ado
            parts = [p.strip() for p in payload.split("|||", 2)]
            try:
                pr_id = int(parts[0])
                repo = parts[1] if len(parts) > 2 else os.getenv("ADO_PROJECT", "")
                comment = parts[2] if len(parts) > 2 else (parts[1] if len(parts) > 1 else "")
                ok = await _ado.comment_on_pr(pr_id, repo, comment)
                speech = f"Comment posted on PR {pr_id}, sir." if ok else "Couldn't post the comment, sir."
            except (ValueError, IndexError):
                speech = "Couldn't parse the comment instruction, sir."
            await speak_chunked(ws, speech)

        elif tag == "ADO_PIPELINE":
            import ado as _ado
            parts = [p.strip() for p in payload.split("|||", 1)]
            name = parts[0] if parts else "main"
            branch = parts[1] if len(parts) > 1 else "main"
            run = await _ado.trigger_pipeline(name, branch)
            if run:
                speech = f"Pipeline {run.name} triggered, sir. Run ID {run.id}."
            else:
                speech = "Couldn't find or trigger that pipeline, sir."
            await speak_chunked(ws, speech)

        elif tag == "ADO_WORK_ON":
            import ado as _ado
            codebase = os.getenv("CODEBASE_DIR", "")
            try:
                item_id = int(payload.strip())
            except ValueError:
                await speak_chunked(ws, "I need a numeric work item ID, sir.")
                return
            result = await _ado.work_on_item(item_id, codebase)
            if "error" in result:
                await speak_chunked(ws, f"Couldn't find work item {item_id}, sir.")
                return
            item = result["item"]
            folder = result["folder"]
            branch = result["branch"]
            if folder:
                folder_name = Path(folder).name
                # Spawn Claude Code session with ADO context
                _fire_and_forget(_run_work_session_ado(ws, result["prompt"], folder, item))
                speech = f"Checked out {branch} in {folder_name} and opening Claude Code with task context, sir."
            else:
                speech = f"Work item {item_id} fetched — {item.title} — but I couldn't find a local folder for it, sir."
            await speak_chunked(ws, speech)
```

- [ ] **Step 4: Add `_run_work_session_ado` helper**

After the existing `_run_work_session` function (around line 1035), add:

```python
async def _run_work_session_ado(ws: WebSocket, prompt: str, working_dir: str, item) -> None:
    """Spawn a Claude Code session in an existing project folder with ADO work item context."""
    import ado as _ado
    from work_mode import WorkSession
    name = f"ado-{item.id}-{item.type.lower()}"

    _agent_registry.append({
        "id": name,
        "name": f"Claude Code — {Path(working_dir).name}",
        "status": "running",
        "started": time.time(),
        "output": "",
    })

    session = WorkSession()
    session.start(working_dir, name)

    await ws.send_json({"type": "status", "state": "working"})
    await ws.send_json({"type": "task_spawned", "task_id": name, "prompt": prompt[:80]})
    print(f"[ADO] Starting Claude Code for {item.type} #{item.id} in {working_dir}")

    try:
        result = await asyncio.to_thread(session.send, prompt)
        summary = result[:150] + "..." if len(result) > 150 else result
        _agent_set_status(name, "done", summary)
        await ws.send_json({"type": "task_complete", "name": name, "summary": summary})
        await speak_chunked(ws, f"Done with {item.type} {item.id}, sir. {summary[:80]}")
    except Exception as e:
        print(f"[ADO] Session error: {e}")
        _agent_set_status(name, "failed")
        await speak_chunked(ws, f"The Claude Code session ran into a problem, sir.")
```

- [ ] **Step 5: Extend `scan_projects()` to include CODEBASE_DIR**

Replace the existing `scan_projects()` function (lines 1259–1305) with:

```python
def scan_projects() -> list[dict]:
    """Scan ~/Desktop and CODEBASE_DIR for git repositories."""
    scan_dirs = [Path.home() / "Desktop"]
    codebase = os.getenv("CODEBASE_DIR", "")
    if codebase and Path(codebase).is_dir():
        scan_dirs.append(Path(codebase))

    projects: list[dict] = []
    seen: set[str] = set()

    for base in scan_dirs:
        try:
            entries = list(base.iterdir())
        except Exception:
            continue
        source = "codebase" if base == Path(codebase) else "desktop"
        for entry in entries:
            if not entry.is_dir() or not (entry / ".git").is_dir():
                continue
            key = str(entry.resolve())
            if key in seen:
                continue
            seen.add(key)
            proj: dict = {
                "name": entry.name,
                "path": str(entry),
                "branch": "",
                "last_commit": "",
                "dirty": False,
                "source": source,
            }
            try:
                head = (entry / ".git" / "HEAD").read_text().strip()
                proj["branch"] = head.removeprefix("ref: refs/heads/") if head.startswith("ref: refs/heads/") else head[:7]
            except Exception:
                pass
            try:
                r = subprocess.run(
                    ["git", "log", "-1", "--format=%h %s"],
                    capture_output=True, text=True, timeout=5, cwd=str(entry),
                )
                proj["last_commit"] = r.stdout.strip()[:80]
            except Exception:
                pass
            try:
                r = subprocess.run(
                    ["git", "status", "--porcelain"],
                    capture_output=True, text=True, timeout=5, cwd=str(entry),
                )
                proj["dirty"] = bool(r.stdout.strip())
            except Exception:
                pass
            projects.append(proj)
    return sorted(projects, key=lambda p: p["name"])
```

- [ ] **Step 6: Commit**

```bash
git add server.py
git commit -m "feat: server — ADO action tags, fast detection, dispatch handlers, codebase scan"
```

---

## Task 3: `server.py` — agent registry + `agent_status` broadcast + `open_webview` message

**Files:**
- Modify: `server.py`

- [ ] **Step 1: Add agent registry globals**

After line 983 (`_active_websockets: set[WebSocket] = set()`), add:

```python
# Agent registry — tracks named background agents for dashboard
_agent_registry: list[dict] = []  # [{id, name, status, started, output}]
_AGENT_MAX = 20  # keep last 20


def _agent_set_status(agent_id: str, status: str, output: str = "") -> None:
    for a in _agent_registry:
        if a["id"] == agent_id:
            a["status"] = status
            if output:
                a["output"] = output[-2000:]  # keep last 2000 chars
            return


def _agents_for_broadcast() -> list[dict]:
    now = time.time()
    return [
        {
            "id": a["id"],
            "name": a["name"],
            "status": a["status"],
            "elapsed": int(now - a["started"]),
            "output": (a.get("output", "") or "")[-500:],
        }
        for a in _agent_registry[-10:]  # send last 10
    ]
```

- [ ] **Step 2: Instrument existing `_run_work_session` to register agents**

In the existing `_run_work_session` function, add registry calls:

After `session = WorkSession()` and `session.start(project_dir, name)`, add:
```python
    _agent_registry.append({
        "id": name,
        "name": f"Claude Code — {name}",
        "status": "running",
        "started": time.time(),
        "output": "",
    })
    if len(_agent_registry) > _AGENT_MAX:
        _agent_registry.pop(0)
```

After the `result = await asyncio.to_thread(session.send, prompt)` success block, add:
```python
        _agent_set_status(name, "done", summary)
```

In the `except Exception` block, add:
```python
        _agent_set_status(name, "failed")
```

- [ ] **Step 3: Add `agent_status` broadcast background task**

After the `_fire_and_forget` function definition, add:

```python
async def _broadcast_agent_status() -> None:
    """Broadcast agent status to all connected clients every 2 seconds."""
    while True:
        await asyncio.sleep(2)
        if not _active_websockets or not _agent_registry:
            continue
        active = any(a["status"] == "running" for a in _agent_registry)
        if not active:
            continue
        msg = json.dumps({"type": "agent_status", "agents": _agents_for_broadcast()})
        dead: set = set()
        for ws in list(_active_websockets):
            try:
                await ws.send_text(msg)
            except Exception:
                dead.add(ws)
        _active_websockets -= dead
```

- [ ] **Step 4: Start broadcast task on app startup**

Add a startup event handler after the `app.add_middleware(...)` block:

```python
@app.on_event("startup")
async def _on_startup():
    asyncio.create_task(_broadcast_agent_status())
```

- [ ] **Step 5: Send `open_webview` when dispatching BROWSE or RESEARCH**

In `_dispatch_action`, update the BROWSE handler from:
```python
        elif tag == "BROWSE":
            from actions import open_browser
            await asyncio.to_thread(open_browser, payload)
            await ws.send_json({"type": "action_queued", "action": "BROWSE", "target": payload})
```

To:
```python
        elif tag == "BROWSE":
            url = payload.strip()
            await ws.send_json({"type": "open_webview", "url": url})
            await ws.send_json({"type": "action_queued", "action": "BROWSE", "target": url})
```

And update the RESEARCH handler — after the `await asyncio.to_thread(create_note, ...)` line, add:
```python
                first_url = result.sources[0].url if result.sources else ""
                if first_url:
                    await ws.send_json({"type": "open_webview", "url": first_url})
```

`ResearchResult.sources` is `list[PageContent]` and `PageContent.url` is a string — no changes to `browser.py` needed.

- [ ] **Step 6: Commit**

```bash
git add server.py
git commit -m "feat: server — agent registry, agent_status broadcast, open_webview on BROWSE/RESEARCH"
```

---

## Task 4: Tauri scaffold

**Files:**
- Create: `frontend/src-tauri/Cargo.toml`
- Create: `frontend/src-tauri/build.rs`
- Create: `frontend/src-tauri/tauri.conf.json`
- Create: `frontend/src-tauri/src/main.rs`
- Create: `frontend/src-tauri/src/lib.rs`
- Create: `frontend/src-tauri/capabilities/default.json`
- Modify: `frontend/package.json`

- [ ] **Step 1: Install Rust (one-time, skip if already installed)**

```bash
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
source "$HOME/.cargo/env"
rustc --version
```

Expected: `rustc 1.7x.x ...`

- [ ] **Step 2: Install Tauri CLI**

```bash
cargo install tauri-cli --version "^2.0"
cargo tauri --version
```

Expected: `tauri-cli x.x.x`

- [ ] **Step 3: Create `frontend/src-tauri/` directory structure**

```bash
mkdir -p /Users/shrikant.aher/jarvis/frontend/src-tauri/src
mkdir -p /Users/shrikant.aher/jarvis/frontend/src-tauri/capabilities
mkdir -p /Users/shrikant.aher/jarvis/frontend/src-tauri/icons
```

- [ ] **Step 4: Create `frontend/src-tauri/Cargo.toml`**

```toml
[package]
name = "jarvis"
version = "0.4.0"
edition = "2021"

[lib]
name = "jarvis_lib"
crate-type = ["lib", "cdylib", "staticlib"]

[build-dependencies]
tauri-build = { version = "2", features = [] }

[dependencies]
tauri = { version = "2", features = [] }
tauri-plugin-shell = "2"
serde = { version = "1", features = ["derive"] }
serde_json = "1"

[profile.release]
panic = "abort"
codegen-units = 1
lto = true
opt-level = "s"
strip = true
```

- [ ] **Step 5: Create `frontend/src-tauri/build.rs`**

```rust
fn main() {
    tauri_build::build()
}
```

- [ ] **Step 6: Create `frontend/src-tauri/tauri.conf.json`**

```json
{
  "$schema": "https://schema.tauri.app/config/2",
  "productName": "JARVIS",
  "version": "0.4.0",
  "identifier": "com.jarvis.app",
  "build": {
    "beforeDevCommand": "npm run dev",
    "devUrl": "http://localhost:5173",
    "beforeBuildCommand": "npm run build",
    "frontendDist": "../dist"
  },
  "app": {
    "windows": [
      {
        "label": "main",
        "title": "JARVIS",
        "width": 900,
        "height": 700,
        "resizable": true,
        "decorations": false,
        "transparent": false,
        "center": true
      }
    ],
    "security": {
      "csp": null
    }
  },
  "bundle": {
    "active": true,
    "targets": "all",
    "icon": [],
    "macOS": {
      "minimumSystemVersion": "12.0"
    }
  }
}
```

- [ ] **Step 7: Create `frontend/src-tauri/src/main.rs`**

```rust
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    jarvis_lib::run();
}
```

- [ ] **Step 8: Create `frontend/src-tauri/src/lib.rs`**

```rust
#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .run(tauri::generate_context!())
        .expect("error while running JARVIS");
}
```

- [ ] **Step 9: Create `frontend/src-tauri/capabilities/default.json`**

```json
{
  "$schema": "../gen/schemas/desktop-schema.json",
  "identifier": "default",
  "description": "JARVIS default capability",
  "windows": ["main", "browser"],
  "permissions": [
    "core:default",
    "core:window:allow-create",
    "core:window:allow-set-focus",
    "core:window:allow-outer-position",
    "core:window:allow-outer-size",
    "core:webview:allow-create-webview-window",
    "shell:allow-open"
  ]
}
```

- [ ] **Step 10: Add Tauri deps + scripts to `frontend/package.json`**

Add to `"devDependencies"`:
```json
"@tauri-apps/cli": "^2.0.0"
```

Add to `"dependencies"`:
```json
"@tauri-apps/api": "^2.0.0"
```

Add to `"scripts"`:
```json
"tauri": "tauri",
"tauri:dev": "tauri dev",
"tauri:build": "tauri build"
```

- [ ] **Step 11: Install and verify Tauri dev builds**

```bash
cd /Users/shrikant.aher/jarvis/frontend
npm install
```

Then in a separate terminal start the backend:
```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python server.py
```

Then run Tauri dev (this will compile Rust ~2-3 min first time):
```bash
cd /Users/shrikant.aher/jarvis/frontend
npm run tauri:dev
```

Expected: A native frameless JARVIS window opens, showing the existing orb UI.

- [ ] **Step 12: Commit**

```bash
cd /Users/shrikant.aher/jarvis
git add frontend/src-tauri frontend/package.json frontend/package-lock.json
git commit -m "feat: Tauri v2 scaffold — JARVIS.app wrapping existing Vite frontend"
```

---

## Task 5: Dashboard panel — HTML, CSS, and `dashboard.ts`

**Files:**
- Modify: `frontend/index.html`
- Modify: `frontend/src/style.css`
- Create: `frontend/src/dashboard.ts`

- [ ] **Step 1: Add dashboard DOM to `frontend/index.html`**

Add the `[≡]` toggle button inside `<div id="controls">`, after the existing `btn-menu` button:

```html
      <button id="btn-dashboard" title="Agent Dashboard">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
          <line x1="3" y1="6" x2="21" y2="6"/>
          <line x1="3" y1="12" x2="21" y2="12"/>
          <line x1="3" y1="18" x2="21" y2="18"/>
        </svg>
      </button>
```

Add the dashboard panel just before `<script type="module" src="/src/main.ts"></script>`:

```html
    <div id="dashboard">
      <div class="dashboard-header">
        <span>AGENTS</span>
        <button id="btn-dashboard-hide">hide</button>
      </div>
      <div id="dashboard-list"></div>
    </div>
```

- [ ] **Step 2: Add dashboard styles to `frontend/src/style.css`**

Append to the end of the file:

```css
/* ── Dashboard panel ─────────────────────────────── */
#dashboard {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  background: rgba(5, 5, 8, 0.97);
  border-top: 1px solid rgba(14, 165, 233, 0.12);
  transform: translateY(100%);
  transition: transform 300ms ease;
  z-index: 30;
  max-height: 280px;
  overflow-y: auto;
}
#dashboard.visible { transform: translateY(0); }

.dashboard-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 16px;
  color: rgba(14, 165, 233, 0.4);
  font-size: 10px;
  letter-spacing: 3px;
  text-transform: uppercase;
}
.dashboard-header button {
  background: none;
  border: none;
  color: rgba(14, 165, 233, 0.3);
  font-size: 10px;
  cursor: pointer;
  letter-spacing: 1px;
  text-transform: uppercase;
}
.dashboard-header button:hover { color: rgba(14, 165, 233, 0.6); }

.agent-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 7px 16px;
  cursor: pointer;
  border-bottom: 1px solid rgba(14, 165, 233, 0.05);
  font-size: 12px;
  color: rgba(14, 165, 233, 0.55);
  flex-wrap: wrap;
}
.agent-row:hover { background: rgba(14, 165, 233, 0.04); }

.agent-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
}
.agent-dot.running {
  background: rgba(14, 165, 233, 0.85);
  box-shadow: 0 0 6px rgba(14, 165, 233, 0.5);
  animation: agentPulse 1.4s ease-in-out infinite;
}
.agent-dot.done    { background: rgba(34, 197, 94, 0.55); }
.agent-dot.failed  { background: rgba(239, 68, 68, 0.55); }
.agent-dot.pending { background: rgba(100, 100, 120, 0.35); }

.agent-name    { flex: 1; }
.agent-status  { color: rgba(14, 165, 233, 0.3); font-size: 10px; }
.agent-elapsed { color: rgba(14, 165, 233, 0.3); font-size: 10px; min-width: 28px; text-align: right; }

.agent-output {
  width: 100%;
  margin: 4px 0 2px;
  padding: 6px 8px;
  background: rgba(0, 0, 0, 0.35);
  border-radius: 4px;
  font-family: monospace;
  font-size: 10px;
  color: rgba(14, 165, 233, 0.4);
  white-space: pre-wrap;
  word-break: break-all;
  line-height: 1.5;
}

.agent-active-label {
  display: block;
  font-size: 9px;
  color: rgba(14, 165, 233, 0.45);
  letter-spacing: 1.5px;
  margin-top: 2px;
  animation: agentPulse 2s ease-in-out infinite;
}

@keyframes agentPulse {
  0%, 100% { opacity: 1; }
  50%       { opacity: 0.35; }
}
```

- [ ] **Step 3: Create `frontend/src/dashboard.ts`**

```typescript
interface Agent {
  id: string;
  name: string;
  status: 'pending' | 'running' | 'done' | 'failed';
  elapsed: number;
  output?: string;
}

let _agents: Agent[] = [];
const _expanded = new Set<string>();

export function initDashboard(): void {
  document.getElementById('btn-dashboard')?.addEventListener('click', () => {
    document.getElementById('dashboard')?.classList.toggle('visible');
  });
  document.getElementById('btn-dashboard-hide')?.addEventListener('click', () => {
    document.getElementById('dashboard')?.classList.remove('visible');
  });
}

export function updateAgents(agents: Agent[]): void {
  _agents = agents;
  _render();
  _updateLabel();
  // Auto-show panel when a new running agent appears
  const hasRunning = agents.some(a => a.status === 'running');
  if (hasRunning) {
    document.getElementById('dashboard')?.classList.add('visible');
  }
}

export function addAgentFromTask(taskId: string, prompt: string): void {
  const existing = _agents.find(a => a.id === taskId);
  if (!existing) {
    _agents.push({ id: taskId, name: prompt.slice(0, 40), status: 'running', elapsed: 0 });
    _render();
    _updateLabel();
    document.getElementById('dashboard')?.classList.add('visible');
  }
}

export function completeAgent(taskId: string): void {
  const a = _agents.find(ag => ag.id === taskId);
  if (a) { a.status = 'done'; _render(); _updateLabel(); }
}

function _render(): void {
  const list = document.getElementById('dashboard-list');
  if (!list) return;
  if (_agents.length === 0) {
    list.innerHTML = '<div style="padding:12px 16px;color:rgba(14,165,233,0.25);font-size:11px;">No recent agents</div>';
    return;
  }
  list.innerHTML = _agents.slice().reverse().map(a => `
    <div class="agent-row" data-id="${a.id}" onclick="_dashToggle('${a.id}')">
      <span class="agent-dot ${a.status}"></span>
      <span class="agent-name">${_esc(a.name)}</span>
      <span class="agent-status">${a.status}</span>
      <span class="agent-elapsed">${_fmt(a.elapsed)}</span>
      ${_expanded.has(a.id) && a.output ? `<pre class="agent-output">${_esc(a.output)}</pre>` : ''}
    </div>
  `).join('');
}

function _updateLabel(): void {
  const label = document.getElementById('jarvis-label');
  if (!label) return;
  const running = _agents.find(a => a.status === 'running');
  if (running) {
    label.innerHTML = `JARVIS<span class="agent-active-label">${_esc(running.name)} ●</span>`;
  } else {
    label.textContent = 'JARVIS';
  }
}

function _fmt(s: number): string {
  if (s < 60) return `${s}s`;
  return `${Math.floor(s / 60)}m`;
}

function _esc(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function _dashToggle(id: string): void {
  if (_expanded.has(id)) _expanded.delete(id);
  else _expanded.add(id);
  _render();
}

(window as unknown as Record<string, unknown>)['_dashToggle'] = _dashToggle;
```

- [ ] **Step 4: Commit**

```bash
git add frontend/index.html frontend/src/style.css frontend/src/dashboard.ts
git commit -m "feat: dashboard panel — agent status rows, toggle, active label"
```

---

## Task 6: `webview.ts` — WebView browser panel

**Files:**
- Create: `frontend/src/webview.ts`

- [ ] **Step 1: Create `frontend/src/webview.ts`**

```typescript
/**
 * Opens a second native Tauri window to the right of JARVIS as a browser panel.
 * Falls back to window.open when not running inside Tauri.
 */

const BROWSER_LABEL = 'browser';

export async function openWebView(url: string): Promise<void> {
  if (!isTauri()) {
    window.open(url, '_blank');
    return;
  }
  try {
    const { WebviewWindow } = await import('@tauri-apps/api/webviewWindow');
    const { getCurrentWindow } = await import('@tauri-apps/api/window');

    const existing = await WebviewWindow.getByLabel(BROWSER_LABEL);
    if (existing) {
      await existing.navigate(url);
      await existing.show();
      await existing.setFocus();
      return;
    }

    const mainWin = getCurrentWindow();
    const pos = await mainWin.outerPosition();
    const size = await mainWin.outerSize();
    const scale = window.devicePixelRatio || 1;

    new WebviewWindow(BROWSER_LABEL, {
      url,
      title: 'JARVIS Browser',
      width: 860,
      height: Math.round(size.height / scale),
      x: Math.round((pos.x + size.width) / scale),
      y: Math.round(pos.y / scale),
      decorations: false,
      resizable: true,
      focus: true,
    });
  } catch (err) {
    console.error('[WebView] Failed to open:', err);
    window.open(url, '_blank');
  }
}

export async function closeWebView(): Promise<void> {
  if (!isTauri()) return;
  try {
    const { WebviewWindow } = await import('@tauri-apps/api/webviewWindow');
    const existing = await WebviewWindow.getByLabel(BROWSER_LABEL);
    if (existing) await existing.close();
  } catch (_) {}
}

function isTauri(): boolean {
  return '__TAURI__' in window;
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/webview.ts
git commit -m "feat: webview.ts — second Tauri window as browser panel, falls back to window.open"
```

---

## Task 7: Wire everything into `main.ts` + update `.env.example`

**Files:**
- Modify: `frontend/src/main.ts`
- Modify: `.env.example`

- [ ] **Step 1: Add imports at the top of `frontend/src/main.ts`**

After the existing imports, add:

```typescript
import { initDashboard, updateAgents, addAgentFromTask, completeAgent } from './dashboard.ts';
import { openWebView, closeWebView } from './webview.ts';
```

- [ ] **Step 2: Call `initDashboard()` during setup**

In the startup block (where `createOrb`, `voiceInput`, etc. are initialized), add:

```typescript
initDashboard();
```

- [ ] **Step 3: Handle new WebSocket message types in the message handler**

In the `socket.onMessage` handler block, add cases for the new message types alongside the existing ones:

```typescript
    } else if (msg.type === 'agent_status') {
      const agents = (msg as any).agents ?? [];
      updateAgents(agents);

    } else if (msg.type === 'open_webview') {
      const url = (msg as any).url as string;
      if (url) openWebView(url);

    } else if (msg.type === 'task_spawned') {
      const taskId = (msg as any).task_id as string;
      const prompt = (msg as any).prompt as string;
      addAgentFromTask(taskId, prompt);
      showToast(`→ ${prompt?.slice(0, 40) ?? 'agent started'}`);

    } else if (msg.type === 'task_complete') {
      const name = (msg as any).name as string;
      completeAgent(name);
      showToast(`✓ ${name} done`);
```

Note: replace any existing handling of `task_spawned` and `task_complete` with the above (they now route through `dashboard.ts`).

- [ ] **Step 4: Close WebView when a new voice command starts**

In the `voiceInput.onTranscript` handler, before sending the transcript to the server, add:

```typescript
      closeWebView();
```

- [ ] **Step 5: Update `.env.example`**

Add after the existing `JARVIS_CLAP_THRESHOLD` line:

```env
# ── Azure DevOps ─────────────────────────────────
# ADO_ORG=your-org-name
# ADO_PROJECT=your-project-name
# ADO_PAT=your-personal-access-token

# ── Codebase folder ───────────────────────────────
# CODEBASE_DIR=/Users/you/codebase
```

- [ ] **Step 6: Smoke test the full stack**

Start the backend and Tauri app:
```bash
# Terminal 1
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && python server.py

# Terminal 2
cd /Users/shrikant.aher/jarvis/frontend && npm run tauri:dev
```

Test checklist:
- [ ] JARVIS window opens as a native `.app` (no browser chrome)
- [ ] Orb, voice input, TTS all work as before
- [ ] Say "search for fastapi docs" → WebView window slides in to the right
- [ ] `[≡]` button opens/closes dashboard panel
- [ ] Say "open JioNews in Claude" → agent row appears in dashboard with pulsing cyan dot
- [ ] Agent row click expands to show output lines

- [ ] **Step 7: Commit**

```bash
git add frontend/src/main.ts .env.example
git commit -m "feat: wire dashboard + webview into main.ts, update .env.example"
```

---

## Build JARVIS.app for production

After all tasks pass smoke test:

```bash
cd /Users/shrikant.aher/jarvis/frontend
npm run tauri:build
```

Expected output:
```
    Finished release [optimized] target(s)
    Bundling JARVIS.app (/Users/shrikant.aher/jarvis/frontend/src-tauri/target/release/bundle/macos/JARVIS.app)
```

Copy to Applications:
```bash
cp -r frontend/src-tauri/target/release/bundle/macos/JARVIS.app /Applications/
```

Then launch from Spotlight: `JARVIS`.
