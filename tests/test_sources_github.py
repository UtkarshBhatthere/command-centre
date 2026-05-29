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
