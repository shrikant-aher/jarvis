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


def _safe_json(resp) -> dict:
    """Safely parse JSON response, returning empty dict on error."""
    try:
        return resp.json()
    except Exception:
        return {}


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
            params={"api-version": "7.1", "searchCriteria.status": "active"},
            headers=_auth_header(),
            timeout=10,
        )
        if resp.status_code != 200:
            print(f"[ADO] {resp.status_code} on {resp.url}")
            return []
        prs_out = []
        for pr in _safe_json(resp).get("value", []):
            try:
                prs_out.append(
                    PR(
                        id=pr.get("pullRequestId", 0),
                        title=pr.get("title", ""),
                        status=pr.get("status", ""),
                        source_branch=pr.get("sourceRefName", "").replace("refs/heads/", ""),
                        target_branch=pr.get("targetRefName", "").replace("refs/heads/", ""),
                        repo=pr.get("repository", {}).get("name", ""),
                        url=pr.get("url", ""),
                    )
                )
            except (KeyError, TypeError):
                continue
        return prs_out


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
            print(f"[ADO] {resp.status_code} on {resp.url}")
            return None
        d = _safe_json(resp)
        if not d:
            return None
        fields = d.get("fields", {})
        repo = ""
        for rel in d.get("relations", []):
            if "/_git/" in rel.get("url", ""):
                repo = rel["url"].split("/_git/")[-1].split("/")[0]
                break
        assigned = fields.get("System.AssignedTo", "")
        return WorkItem(
            id=d.get("id", 0),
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
            print(f"[ADO] {resp.status_code} on {resp.url}")
            return []
        ids = [wi.get("id") for wi in _safe_json(resp).get("workItems", [])[:10]]
        ids = [i for i in ids if i]  # filter out None
        if not ids:
            return []
        resp2 = await client.get(
            f"{_base()}/wit/workitems",
            params={"ids": ",".join(str(i) for i in ids), "api-version": "7.1"},
            headers=_auth_header(),
            timeout=10,
        )
        if resp2.status_code != 200:
            print(f"[ADO] {resp2.status_code} on {resp2.url}")
            return []
        items = []
        for d in _safe_json(resp2).get("value", []):
            f = d.get("fields", {})
            items.append(WorkItem(
                id=d.get("id", 0),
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
            print(f"[ADO] {resp.status_code} on {resp.url}")
            return None
        d = _safe_json(resp)
        if not d:
            return None
        f = d.get("fields", {})
        return WorkItem(
            id=d.get("id", 0),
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
        if resp.status_code not in (200, 201):
            print(f"[ADO] {resp.status_code} on {resp.url}")
            return False
        return True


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
        if resp.status_code not in (200, 201):
            print(f"[ADO] {resp.status_code} on {resp.url}")
            return False
        return True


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
            print(f"[ADO] {resp.status_code} on {resp.url}")
            return None
        resp_data = _safe_json(resp)
        pipeline = next(
            (p for p in resp_data.get("value", []) if name.lower() in p.get("name", "").lower()),
            None,
        )
        if not pipeline:
            print(f"[ADO] Pipeline '{name}' not found")
            return None
        resp2 = await client.post(
            f"{_base()}/pipelines/{pipeline.get('id')}/runs",
            params={"api-version": "7.1"},
            headers=_auth_header(),
            json={"resources": {"repositories": {"self": {"refName": f"refs/heads/{branch}"}}}},
            timeout=10,
        )
        if resp2.status_code not in (200, 201):
            print(f"[ADO] {resp2.status_code} on {resp2.url}")
            return None
        d = _safe_json(resp2)
        if not d:
            return None
        return PipelineRun(
            id=d.get("id", 0),
            name=pipeline.get("name", ""),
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
    if not slug:
        slug = "task"
    branch = f"feature/{item_id}-{slug}"

    if folder:
        fetch = await asyncio.create_subprocess_exec(
            "git", "-C", folder, "fetch", "origin",
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await asyncio.wait_for(fetch.communicate(), timeout=30)
        except asyncio.TimeoutError:
            fetch.kill()
            print("[ADO] git fetch timed out")

        checkout = await asyncio.create_subprocess_exec(
            "git", "-C", folder, "checkout", "-B", branch,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await asyncio.wait_for(checkout.communicate(), timeout=30)
        except asyncio.TimeoutError:
            checkout.kill()
            print("[ADO] git checkout timed out")

        push = await asyncio.create_subprocess_exec(
            "git", "-C", folder, "push", "-u", "origin", branch,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await asyncio.wait_for(push.communicate(), timeout=30)
        except asyncio.TimeoutError:
            push.kill()
            print("[ADO] git push timed out")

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
