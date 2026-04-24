import os
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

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
