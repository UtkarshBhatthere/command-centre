from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest
import respx

from command_centre.detail.github_fetcher import fetch_pr_detail
from command_centre.detail.jira_fetcher import fetch_ticket_detail


BASE = "https://example.atlassian.net"


@pytest.fixture(autouse=True)
def jira_env(monkeypatch):
    monkeypatch.setenv("JIRA_BASE_URL", BASE)
    monkeypatch.setenv("JIRA_EMAIL", "u@example.com")
    monkeypatch.setenv("JIRA_API_TOKEN", "tok")


@pytest.mark.asyncio
@respx.mock
async def test_fetch_ticket_detail():
    respx.get(f"{BASE}/rest/api/3/issue/CEPH-1234").mock(
        return_value=httpx.Response(
            200,
            json={
                "fields": {
                    "summary": "crashloop",
                    "status": {"name": "In Progress"},
                    "description": {
                        "content": [
                            {
                                "type": "paragraph",
                                "content": [{"type": "text", "text": "Hello world"}],
                            }
                        ]
                    },
                }
            },
        )
    )
    respx.get(f"{BASE}/rest/api/3/issue/CEPH-1234/comment").mock(
        return_value=httpx.Response(
            200,
            json={
                "comments": [
                    {
                        "author": {"displayName": "Alice"},
                        "body": {"content": [{"content": [{"type": "text", "text": "fix it"}]}]},
                        "created": "2026-05-01T10:00:00.000+0000",
                    }
                ]
            },
        )
    )

    detail = await fetch_ticket_detail("CEPH-1234")
    assert detail["summary"] == "crashloop"
    assert detail["status"] == "In Progress"
    assert "Hello world" in detail["description"]
    assert detail["comments"][0]["author"] == "Alice"
    assert "fix it" in detail["comments"][0]["body"]


@pytest.mark.asyncio
async def test_fetch_pr_detail():
    pr_payload = {
        "body": "Fixes #88",
        "state": "OPEN",
        "statusCheckRollup": [{"name": "ci", "conclusion": "SUCCESS"}],
        "reviews": [{"author": {"login": "bob"}, "state": "APPROVED"}],
    }

    async def fake_exec(*cmd, **_kwargs):
        proc = AsyncMock()
        proc.communicate.return_value = (json.dumps(pr_payload).encode(), b"")
        proc.returncode = 0
        return proc

    with patch(
        "command_centre.detail.github_fetcher.asyncio.create_subprocess_exec",
        side_effect=fake_exec,
    ):
        detail = await fetch_pr_detail("canonical/microceph", 421)

    assert detail["body"] == "Fixes #88"
    assert detail["reviews"][0]["author"] == "bob"
    assert detail["checks"][0]["conclusion"] == "SUCCESS"
