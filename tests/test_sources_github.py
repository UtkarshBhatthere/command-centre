from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from command_centre.cache import Cache
from command_centre.sources.github import GithubSource


@pytest.mark.asyncio
async def test_fetch_repo_prs_and_issues(fixture_json, tmp_path):
    pr_json = json.dumps(fixture_json("gh_pr_list.json")).encode()
    issue_json = json.dumps(fixture_json("gh_issue_list.json")).encode()

    async def fake_exec(*cmd, **_kwargs):
        proc = AsyncMock()
        if "pr" in cmd:
            proc.communicate.return_value = (pr_json, b"")
        elif "issue" in cmd:
            proc.communicate.return_value = (issue_json, b"")
        proc.returncode = 0
        return proc

    cache = Cache(tmp_path)
    source = GithubSource(
        repos=["canonical/microceph"],
        cache=cache,
        viewer_login="utkarshbhatt",
    )
    with patch(
        "command_centre.sources.github.asyncio.create_subprocess_exec",
        side_effect=fake_exec,
    ):
        payload = await source.fetch()

    repo = payload["repos"][0]
    assert repo["name"] == "canonical/microceph"
    assert [pr["number"] for pr in repo["prs"]] == [421, 438]
    # Role derivation: PR #421 author is viewer.
    assert repo["prs"][0]["role"] == "author"
    assert repo["prs"][1]["role"] == "reviewer"
    # Issue #88: viewer is assignee.
    assert repo["issues"][0]["role"] == "assignee"
    assert cache.load("repos/canonical__microceph") is not None


@pytest.mark.asyncio
async def test_pure_mention_pr_is_excluded(tmp_path):
    """A PR where viewer is neither author nor in reviewRequests must be filtered out."""
    prs = [
        # viewer is author → keep
        {
            "number": 10,
            "title": "my pr",
            "isDraft": False,
            "author": {"login": "utkarshbhatt"},
            "reviewDecision": None,
            "reviewRequests": [],
            "url": "https://github.com/org/repo/pull/10",
        },
        # review requested of viewer → keep
        {
            "number": 20,
            "title": "review-requested pr",
            "isDraft": False,
            "author": {"login": "someone-else"},
            "reviewDecision": "REVIEW_REQUIRED",
            "reviewRequests": [{"login": "utkarshbhatt"}],
            "url": "https://github.com/org/repo/pull/20",
        },
        # pure mention: viewer is neither author nor in reviewRequests → MUST be excluded
        {
            "number": 30,
            "title": "pure mention pr",
            "isDraft": False,
            "author": {"login": "someone-else"},
            "reviewDecision": None,
            "reviewRequests": [],
            "url": "https://github.com/org/repo/pull/30",
        },
    ]
    issues: list = []

    async def fake_exec(*cmd, **_kwargs):
        proc = AsyncMock()
        if "pr" in cmd:
            proc.communicate.return_value = (json.dumps(prs).encode(), b"")
        else:
            proc.communicate.return_value = (json.dumps(issues).encode(), b"")
        proc.returncode = 0
        return proc

    cache = Cache(tmp_path)
    source = GithubSource(
        repos=["org/repo"], cache=cache, viewer_login="utkarshbhatt"
    )
    with patch(
        "command_centre.sources.github.asyncio.create_subprocess_exec",
        side_effect=fake_exec,
    ):
        payload = await source.fetch()

    repo = payload["repos"][0]
    pr_numbers = [pr["number"] for pr in repo["prs"]]
    assert 30 not in pr_numbers, "pure-mention PR must be excluded"
    assert 10 in pr_numbers, "author PR must be kept"
    assert 20 in pr_numbers, "review-requested PR must be kept"
    assert repo["prs"][1]["role"] == "reviewer"


@pytest.mark.asyncio
async def test_pure_mention_issue_is_excluded(tmp_path):
    """An issue where viewer is neither author nor assignee must be filtered out."""
    prs: list = []
    issues = [
        # viewer is assignee → keep
        {
            "number": 88,
            "title": "assigned issue",
            "author": {"login": "someone-else"},
            "assignees": [{"login": "utkarshbhatt"}],
            "url": "https://github.com/org/repo/issues/88",
        },
        # viewer is author → keep
        {
            "number": 99,
            "title": "my own issue",
            "author": {"login": "utkarshbhatt"},
            "assignees": [],
            "url": "https://github.com/org/repo/issues/99",
        },
        # pure mention: viewer is neither author nor assignee → MUST be excluded
        {
            "number": 55,
            "title": "pure mention issue",
            "author": {"login": "someone-else"},
            "assignees": [],
            "url": "https://github.com/org/repo/issues/55",
        },
    ]

    async def fake_exec(*cmd, **_kwargs):
        proc = AsyncMock()
        if "pr" in cmd:
            proc.communicate.return_value = (json.dumps(prs).encode(), b"")
        else:
            proc.communicate.return_value = (json.dumps(issues).encode(), b"")
        proc.returncode = 0
        return proc

    cache = Cache(tmp_path)
    source = GithubSource(
        repos=["org/repo"], cache=cache, viewer_login="utkarshbhatt"
    )
    with patch(
        "command_centre.sources.github.asyncio.create_subprocess_exec",
        side_effect=fake_exec,
    ):
        payload = await source.fetch()

    repo = payload["repos"][0]
    issue_numbers = [i["number"] for i in repo["issues"]]
    assert 55 not in issue_numbers, "pure-mention issue must be excluded"
    assert 88 in issue_numbers, "assignee issue must be kept"
    assert 99 in issue_numbers, "author issue must be kept"


@pytest.mark.asyncio
async def test_fetch_marks_repo_error_on_nonzero_exit(tmp_path):
    async def fake_exec(*cmd, **_kwargs):
        proc = AsyncMock()
        proc.communicate.return_value = (b"", b"gh: not authenticated\n")
        proc.returncode = 1
        return proc

    cache = Cache(tmp_path)
    source = GithubSource(
        repos=["canonical/microceph"], cache=cache, viewer_login="utkarshbhatt"
    )
    with patch(
        "command_centre.sources.github.asyncio.create_subprocess_exec",
        side_effect=fake_exec,
    ):
        payload = await source.fetch()
    repo = payload["repos"][0]
    assert repo["error"] is not None
    assert "not authenticated" in repo["error"]
