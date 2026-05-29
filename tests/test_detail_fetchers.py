from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest
import respx

from command_centre.detail.github_fetcher import fetch_pr_detail
from command_centre.detail.jira_fetcher import fetch_ticket_detail
from command_centre.widgets.detail import summarize_checks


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
        "statusCheckRollup": [
            {"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS"}
        ],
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
    # CheckRun shape carries status through normalization.
    assert detail["checks"][0]["status"] == "COMPLETED"


async def _run_fetch_pr_detail(pr_payload: dict):
    async def fake_exec(*cmd, **_kwargs):
        proc = AsyncMock()
        proc.communicate.return_value = (json.dumps(pr_payload).encode(), b"")
        proc.returncode = 0
        return proc

    with patch(
        "command_centre.detail.github_fetcher.asyncio.create_subprocess_exec",
        side_effect=fake_exec,
    ):
        return await fetch_pr_detail("canonical/microceph", 421)


@pytest.mark.asyncio
async def test_fetch_pr_detail_checkrun_in_progress():
    detail = await _run_fetch_pr_detail(
        {
            "body": "",
            "state": "OPEN",
            "reviews": [],
            "statusCheckRollup": [
                {
                    "__typename": "CheckRun",
                    "name": "build",
                    "status": "IN_PROGRESS",
                    "conclusion": None,
                }
            ],
        }
    )
    c = detail["checks"][0]
    assert c == {"name": "build", "status": "IN_PROGRESS", "conclusion": ""}


@pytest.mark.asyncio
async def test_fetch_pr_detail_status_context_failure():
    detail = await _run_fetch_pr_detail(
        {
            "body": "",
            "state": "OPEN",
            "reviews": [],
            "statusCheckRollup": [
                {"__typename": "StatusContext", "context": "legacy-ci", "state": "FAILURE"}
            ],
        }
    )
    c = detail["checks"][0]
    assert c == {"name": "legacy-ci", "status": "COMPLETED", "conclusion": "FAILURE"}


@pytest.mark.asyncio
async def test_fetch_pr_detail_status_context_pending():
    detail = await _run_fetch_pr_detail(
        {
            "body": "",
            "state": "OPEN",
            "reviews": [],
            "statusCheckRollup": [
                {"__typename": "StatusContext", "context": "legacy-ci", "state": "PENDING"}
            ],
        }
    )
    c = detail["checks"][0]
    assert c == {"name": "legacy-ci", "status": "IN_PROGRESS", "conclusion": ""}


@pytest.mark.asyncio
async def test_fetch_pr_detail_mixed_shapes():
    detail = await _run_fetch_pr_detail(
        {
            "body": "",
            "state": "OPEN",
            "reviews": [],
            "statusCheckRollup": [
                {"__typename": "CheckRun", "name": "unit", "status": "COMPLETED", "conclusion": "SUCCESS"},
                {"__typename": "CheckRun", "name": "lint", "status": "QUEUED", "conclusion": None},
                {"__typename": "StatusContext", "context": "legacy-ci", "state": "ERROR"},
            ],
        }
    )
    assert detail["checks"] == [
        {"name": "unit", "status": "COMPLETED", "conclusion": "SUCCESS"},
        {"name": "lint", "status": "QUEUED", "conclusion": ""},
        {"name": "legacy-ci", "status": "COMPLETED", "conclusion": "ERROR"},
    ]


# ── summarize_checks (pure helper) ─────────────────────────────


def test_summarize_checks_all_passed():
    checks = [
        {"name": "unit", "status": "COMPLETED", "conclusion": "SUCCESS"},
        {"name": "lint", "status": "COMPLETED", "conclusion": "SUCCESS"},
    ]
    assert summarize_checks(checks) == ["checks: all passed ✓"]


def test_summarize_checks_empty():
    assert summarize_checks([]) == ["checks: all passed ✓"]


def test_summarize_checks_running_only():
    checks = [
        {"name": "unit", "status": "COMPLETED", "conclusion": "SUCCESS"},
        {"name": "build", "status": "IN_PROGRESS", "conclusion": ""},
        {"name": "deploy", "status": "QUEUED", "conclusion": ""},
    ]
    # Running line shown; passing checks not listed; no failures.
    assert summarize_checks(checks) == ["checks: 2 running…"]


def test_summarize_checks_failures_only():
    checks = [
        {"name": "unit", "status": "COMPLETED", "conclusion": "SUCCESS"},
        {"name": "lint", "status": "COMPLETED", "conclusion": "FAILURE"},
        {"name": "e2e", "status": "COMPLETED", "conclusion": "TIMED_OUT"},
    ]
    assert summarize_checks(checks) == [
        "checks failed:",
        "  ✗ lint",
        "  ✗ e2e",
    ]


def test_summarize_checks_running_and_failures():
    checks = [
        {"name": "build", "status": "IN_PROGRESS", "conclusion": ""},
        {"name": "lint", "status": "COMPLETED", "conclusion": "FAILURE"},
    ]
    # Running line first, then failures list; no "all passed".
    assert summarize_checks(checks) == [
        "checks: 1 running…",
        "checks failed:",
        "  ✗ lint",
    ]
