from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from command_centre.cache import Cache
from command_centre.sources.github import (
    GithubSource,
    derive_primary_state,
    mark_new_activity,
)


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

    # Computed signal fields on the cached payload.
    pr421, pr438 = repo["prs"]
    # #421: all-SUCCESS checks, not draft, no action needed → ready.
    assert pr421["checks_state"] == "passing"
    assert pr421["primary_state"] == "ready"
    assert pr421["comment_count"] == 2
    assert pr421["mergeable"] == "MERGEABLE"
    assert pr421["review_requested_of_me"] is False
    assert pr421["new_activity"] is False
    # #438: a FAILURE check → failing (priority beats action), reviewer requested.
    assert pr438["checks_state"] == "failing"
    assert pr438["primary_state"] == "failing"
    assert pr438["comment_count"] == 0  # fixture has no comments on #438
    assert pr438["mergeable"] == "CONFLICTING"
    assert pr438["review_requested_of_me"] is True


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


def _exec_with_prs(prs, issues=None):
    """Build a fake_exec returning the given PR/issue payloads."""
    issues = issues or []

    async def fake_exec(*cmd, **_kwargs):
        proc = AsyncMock()
        if "pr" in cmd:
            proc.communicate.return_value = (json.dumps(prs).encode(), b"")
        else:
            proc.communicate.return_value = (json.dumps(issues).encode(), b"")
        proc.returncode = 0
        return proc

    return fake_exec


async def _fetch_prs(prs, tmp_path, cache=None, issues=None):
    cache = cache or Cache(tmp_path)
    source = GithubSource(
        repos=["org/repo"], cache=cache, viewer_login="utkarshbhatt"
    )
    with patch(
        "command_centre.sources.github.asyncio.create_subprocess_exec",
        side_effect=_exec_with_prs(prs, issues),
    ):
        payload = await source.fetch()
    return payload["repos"][0]["prs"]


@pytest.mark.asyncio
async def test_to_pr_all_success_author_is_ready(tmp_path):
    prs = [{
        "number": 1,
        "title": "passing author pr",
        "isDraft": False,
        "author": {"login": "utkarshbhatt"},
        "reviewDecision": "REVIEW_REQUIRED",
        "reviewRequests": [],
        "statusCheckRollup": [
            {"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS"},
        ],
        "comments": [{"id": "x"}],
        "mergeable": "MERGEABLE",
        "url": "https://github.com/org/repo/pull/1",
    }]
    (pr,) = await _fetch_prs(prs, tmp_path)
    assert pr["checks_state"] == "passing"
    assert pr["primary_state"] == "ready"
    assert pr["comment_count"] == 1
    assert pr["review_requested_of_me"] is False


@pytest.mark.asyncio
async def test_to_pr_failure_check_is_failing(tmp_path):
    prs = [{
        "number": 2,
        "title": "failing author pr",
        "isDraft": False,
        "author": {"login": "utkarshbhatt"},
        "reviewDecision": "REVIEW_REQUIRED",
        "reviewRequests": [],
        "statusCheckRollup": [
            {"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "FAILURE"},
        ],
        "comments": [],
        "mergeable": "UNKNOWN",
        "url": "https://github.com/org/repo/pull/2",
    }]
    (pr,) = await _fetch_prs(prs, tmp_path)
    assert pr["checks_state"] == "failing"
    assert pr["primary_state"] == "failing"


@pytest.mark.asyncio
async def test_to_pr_draft_is_draft(tmp_path):
    prs = [{
        "number": 3,
        "title": "draft author pr",
        "isDraft": True,
        "author": {"login": "utkarshbhatt"},
        "reviewDecision": None,
        "reviewRequests": [],
        # Failing checks present, but draft wins by priority.
        "statusCheckRollup": [
            {"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "FAILURE"},
        ],
        "comments": [],
        "mergeable": "UNKNOWN",
        "url": "https://github.com/org/repo/pull/3",
    }]
    (pr,) = await _fetch_prs(prs, tmp_path)
    assert pr["primary_state"] == "draft"


@pytest.mark.asyncio
async def test_to_pr_review_requested_of_me_is_action(tmp_path):
    prs = [{
        "number": 4,
        "title": "needs my review",
        "isDraft": False,
        "author": {"login": "someone-else"},
        "reviewDecision": "REVIEW_REQUIRED",
        # viewer in reviewRequests as a user; a team entry has no login.
        "reviewRequests": [{"slug": "ceph-team", "name": "Ceph Team"}, {"login": "utkarshbhatt"}],
        "statusCheckRollup": [
            {"__typename": "CheckRun", "name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS"},
        ],
        "comments": [],
        "mergeable": "MERGEABLE",
        "url": "https://github.com/org/repo/pull/4",
    }]
    (pr,) = await _fetch_prs(prs, tmp_path)
    assert pr["review_requested_of_me"] is True
    # passing checks but review requested of me → action (priority 3 beats ready).
    assert pr["primary_state"] == "action"


@pytest.mark.asyncio
async def test_new_activity_set_from_prev_cache(tmp_path):
    """A known PR whose comment_count grew between refreshes flips new_activity True."""
    cache = Cache(tmp_path)

    def _pr(comment_count):
        return [{
            "number": 7,
            "title": "growing pr",
            "isDraft": False,
            "author": {"login": "utkarshbhatt"},
            "reviewDecision": None,
            "reviewRequests": [],
            "statusCheckRollup": [],
            "comments": [{"id": str(i)} for i in range(comment_count)],
            "mergeable": "MERGEABLE",
            "url": "https://github.com/org/repo/pull/7",
        }]

    # First refresh: no prior cache → new_activity False.
    (first,) = await _fetch_prs(_pr(2), tmp_path, cache=cache)
    assert first["comment_count"] == 2
    assert first["new_activity"] is False

    # Second refresh: comment_count grew 2 → 4 → new_activity True.
    (second,) = await _fetch_prs(_pr(4), tmp_path, cache=cache)
    assert second["comment_count"] == 4
    assert second["new_activity"] is True

    # Third refresh: count unchanged at 4 → new_activity False.
    (third,) = await _fetch_prs(_pr(4), tmp_path, cache=cache)
    assert third["new_activity"] is False


# --- Pure-function tests: derive_primary_state ---

def test_derive_primary_state_draft():
    assert derive_primary_state({"is_draft": True, "checks_state": "failing"}) == "draft"


def test_derive_primary_state_failing():
    assert derive_primary_state({"is_draft": False, "checks_state": "failing"}) == "failing"


def test_derive_primary_state_action_changes_requested():
    assert derive_primary_state(
        {"is_draft": False, "checks_state": "passing", "review_decision": "CHANGES_REQUESTED"}
    ) == "action"


def test_derive_primary_state_action_review_requested():
    assert derive_primary_state(
        {"is_draft": False, "checks_state": "running", "review_requested_of_me": True}
    ) == "action"


def test_derive_primary_state_running():
    assert derive_primary_state({"is_draft": False, "checks_state": "running"}) == "running"


def test_derive_primary_state_ready():
    assert derive_primary_state({"is_draft": False, "checks_state": "passing"}) == "ready"


def test_derive_primary_state_open():
    assert derive_primary_state({"is_draft": False, "checks_state": "none"}) == "open"


def test_derive_primary_state_priority_draft_beats_failing():
    assert derive_primary_state({"is_draft": True, "checks_state": "failing"}) == "draft"


def test_derive_primary_state_priority_failing_beats_action():
    assert derive_primary_state(
        {"is_draft": False, "checks_state": "failing", "review_decision": "CHANGES_REQUESTED"}
    ) == "failing"


def test_derive_primary_state_priority_action_beats_running():
    assert derive_primary_state(
        {"is_draft": False, "checks_state": "running", "review_requested_of_me": True}
    ) == "action"


def test_derive_primary_state_priority_running_beats_ready():
    # checks_state can only be one value; running takes its own branch before passing.
    assert derive_primary_state({"is_draft": False, "checks_state": "running"}) == "running"
    assert derive_primary_state({"is_draft": False, "checks_state": "passing"}) == "ready"


# --- Pure-function tests: mark_new_activity ---

def test_mark_new_activity_count_grew():
    prev = [{"number": 1, "comment_count": 2}]
    fresh = [{"number": 1, "comment_count": 4}]
    mark_new_activity(prev, fresh)
    assert fresh[0]["new_activity"] is True


def test_mark_new_activity_count_unchanged():
    prev = [{"number": 1, "comment_count": 2}]
    fresh = [{"number": 1, "comment_count": 2}]
    mark_new_activity(prev, fresh)
    assert fresh[0]["new_activity"] is False


def test_mark_new_activity_first_sighting():
    prev = [{"number": 1, "comment_count": 2}]
    fresh = [{"number": 2, "comment_count": 5}]
    mark_new_activity(prev, fresh)
    assert fresh[0]["new_activity"] is False


def test_mark_new_activity_pr_removed_from_fresh_no_error():
    prev = [{"number": 1, "comment_count": 2}, {"number": 9, "comment_count": 3}]
    fresh = [{"number": 1, "comment_count": 2}]
    mark_new_activity(prev, fresh)  # #9 gone from fresh — must not raise.
    assert fresh[0]["new_activity"] is False


def test_mark_new_activity_count_dropped():
    # Defensive: a count that shrank is not "new activity".
    prev = [{"number": 1, "comment_count": 5}]
    fresh = [{"number": 1, "comment_count": 3}]
    mark_new_activity(prev, fresh)
    assert fresh[0]["new_activity"] is False


# --- Rich card metadata tests: _to_pr new mapped keys ---

def _make_rich_pr(**overrides):
    """Minimal raw gh PR dict with all new rich fields present."""
    base = {
        "number": 100,
        "title": "rich pr",
        "isDraft": False,
        "author": {"login": "utkarshbhatt"},
        "reviewDecision": None,
        "reviewRequests": [],
        "statusCheckRollup": [],
        "comments": [
            {"id": "c1", "author": {"login": "alice"}, "createdAt": "2026-05-28T08:00:00Z"},
            {"id": "c2", "author": {"login": "bob"}, "createdAt": "2026-05-29T09:30:00Z"},
        ],
        "mergeable": "MERGEABLE",
        "additions": 46,
        "deletions": 11,
        "changedFiles": 3,
        "createdAt": "2026-05-20T12:00:00Z",
        "updatedAt": "2026-05-29T10:00:00Z",
        "headRefName": "fix/my-branch",
        "labels": [{"name": "bug"}, {"name": "priority/high"}],
        "latestReviews": [
            {"author": {"login": "alice"}, "state": "APPROVED"},
            {"author": {"login": "carol"}, "state": "CHANGES_REQUESTED"},
        ],
        "url": "https://github.com/org/repo/pull/100",
    }
    base.update(overrides)
    return base


@pytest.mark.asyncio
async def test_to_pr_diff_size_fields(tmp_path):
    """additions, deletions, changed_files are mapped from camelCase gh fields."""
    (pr,) = await _fetch_prs([_make_rich_pr()], tmp_path)
    assert pr["additions"] == 46
    assert pr["deletions"] == 11
    assert pr["changed_files"] == 3


@pytest.mark.asyncio
async def test_to_pr_timestamps(tmp_path):
    """created_at and updated_at are mapped as ISO strings."""
    (pr,) = await _fetch_prs([_make_rich_pr()], tmp_path)
    assert pr["created_at"] == "2026-05-20T12:00:00Z"
    assert pr["updated_at"] == "2026-05-29T10:00:00Z"


@pytest.mark.asyncio
async def test_to_pr_head_ref(tmp_path):
    """head_ref is mapped from headRefName."""
    (pr,) = await _fetch_prs([_make_rich_pr()], tmp_path)
    assert pr["head_ref"] == "fix/my-branch"


@pytest.mark.asyncio
async def test_to_pr_labels_names_only(tmp_path):
    """labels maps each label object to just its name string."""
    (pr,) = await _fetch_prs([_make_rich_pr()], tmp_path)
    assert pr["labels"] == ["bug", "priority/high"]


@pytest.mark.asyncio
async def test_to_pr_labels_empty(tmp_path):
    """Empty labels list maps to []."""
    (pr,) = await _fetch_prs([_make_rich_pr(labels=[])], tmp_path)
    assert pr["labels"] == []


@pytest.mark.asyncio
async def test_to_pr_last_comment_with_comments(tmp_path):
    """last_comment is the last comment's {login, created_at} when comments are present."""
    (pr,) = await _fetch_prs([_make_rich_pr()], tmp_path)
    assert pr["last_comment"] == {
        "login": "bob",
        "created_at": "2026-05-29T09:30:00Z",
    }


@pytest.mark.asyncio
async def test_to_pr_last_comment_empty_comments(tmp_path):
    """last_comment is None when the comments list is empty."""
    (pr,) = await _fetch_prs([_make_rich_pr(comments=[])], tmp_path)
    assert pr["last_comment"] is None


@pytest.mark.asyncio
async def test_to_pr_last_comment_null_comments(tmp_path):
    """last_comment is None when comments key is absent."""
    raw = _make_rich_pr()
    raw.pop("comments")
    (pr,) = await _fetch_prs([raw], tmp_path)
    assert pr["last_comment"] is None


@pytest.mark.asyncio
async def test_to_pr_reviewers_populated(tmp_path):
    """reviewers maps latestReviews to [{login, state}] list."""
    (pr,) = await _fetch_prs([_make_rich_pr()], tmp_path)
    assert pr["reviewers"] == [
        {"login": "alice", "state": "APPROVED"},
        {"login": "carol", "state": "CHANGES_REQUESTED"},
    ]


@pytest.mark.asyncio
async def test_to_pr_reviewers_empty(tmp_path):
    """reviewers is [] when latestReviews is empty."""
    (pr,) = await _fetch_prs([_make_rich_pr(latestReviews=[])], tmp_path)
    assert pr["reviewers"] == []


@pytest.mark.asyncio
async def test_to_pr_reviewers_null_latest_reviews(tmp_path):
    """reviewers is [] when latestReviews key is absent."""
    raw = _make_rich_pr()
    raw.pop("latestReviews")
    (pr,) = await _fetch_prs([raw], tmp_path)
    assert pr["reviewers"] == []


@pytest.mark.asyncio
async def test_to_pr_missing_rich_fields_default_to_zero_empty(tmp_path):
    """When new fields are absent from the raw dict, mapped values use safe defaults."""
    raw = {
        "number": 200,
        "title": "legacy pr",
        "isDraft": False,
        "author": {"login": "utkarshbhatt"},
        "reviewDecision": None,
        "reviewRequests": [],
        "statusCheckRollup": [],
        "comments": [],
        "mergeable": "UNKNOWN",
        "url": "https://github.com/org/repo/pull/200",
        # No additions/deletions/changedFiles/createdAt/headRefName/labels/latestReviews
    }
    (pr,) = await _fetch_prs([raw], tmp_path)
    assert pr["additions"] == 0
    assert pr["deletions"] == 0
    assert pr["changed_files"] == 0
    assert pr["created_at"] == ""
    assert pr["head_ref"] == ""
    assert pr["labels"] == []
    assert pr["last_comment"] is None
    assert pr["reviewers"] == []


@pytest.mark.asyncio
async def test_fixture_pr421_rich_fields(fixture_json, tmp_path):
    """Fixture PR #421 has the extended rich fields correctly mapped."""
    pr_json = json.dumps(fixture_json("gh_pr_list.json")).encode()
    issue_json = b"[]"

    async def fake_exec(*cmd, **_kwargs):
        proc = AsyncMock()
        if "pr" in cmd:
            proc.communicate.return_value = (pr_json, b"")
        else:
            proc.communicate.return_value = (issue_json, b"")
        proc.returncode = 0
        return proc

    from command_centre.cache import Cache
    from command_centre.sources.github import GithubSource
    from unittest.mock import patch

    cache = Cache(tmp_path)
    source = GithubSource(
        repos=["canonical/microceph"], cache=cache, viewer_login="utkarshbhatt"
    )
    with patch(
        "command_centre.sources.github.asyncio.create_subprocess_exec",
        side_effect=fake_exec,
    ):
        payload = await source.fetch()

    pr421 = payload["repos"][0]["prs"][0]
    assert pr421["additions"] == 46
    assert pr421["deletions"] == 11
    assert pr421["changed_files"] == 3
    assert pr421["created_at"] == "2026-05-20T12:00:00Z"
    assert pr421["updated_at"] == "2026-05-29T10:00:00Z"
    assert pr421["head_ref"] == "fix/crashloop-upgrade"
    assert pr421["labels"] == ["bug", "priority/high"]
    assert pr421["last_comment"] == {"login": "bob", "created_at": "2026-05-29T09:30:00Z"}
    assert pr421["reviewers"] == [{"login": "alice", "state": "APPROVED"}]


@pytest.mark.asyncio
async def test_fixture_pr438_no_comments_no_labels(fixture_json, tmp_path):
    """Fixture PR #438 has no comments → last_comment None, no labels → []."""
    pr_json = json.dumps(fixture_json("gh_pr_list.json")).encode()
    issue_json = b"[]"

    async def fake_exec(*cmd, **_kwargs):
        proc = AsyncMock()
        if "pr" in cmd:
            proc.communicate.return_value = (pr_json, b"")
        else:
            proc.communicate.return_value = (issue_json, b"")
        proc.returncode = 0
        return proc

    from command_centre.cache import Cache
    from command_centre.sources.github import GithubSource
    from unittest.mock import patch

    cache = Cache(tmp_path)
    source = GithubSource(
        repos=["canonical/microceph"], cache=cache, viewer_login="utkarshbhatt"
    )
    with patch(
        "command_centre.sources.github.asyncio.create_subprocess_exec",
        side_effect=fake_exec,
    ):
        payload = await source.fetch()

    pr438 = payload["repos"][0]["prs"][1]
    assert pr438["last_comment"] is None
    assert pr438["labels"] == []
    assert pr438["reviewers"] == []
    assert pr438["additions"] == 120
    assert pr438["deletions"] == 5
    assert pr438["changed_files"] == 1
    assert pr438["head_ref"] == "csi/snapshot-fix"


# ---------------------------------------------------------------------------
# Issue field mapping + new_activity over issues
# ---------------------------------------------------------------------------

# Viewer login used by the _fetch_prs / _exec_with_prs helpers above.
_VIEWER = "utkarshbhatt"


async def _fetch_repo(prs, tmp_path, cache=None, issues=None):
    """Like _fetch_prs but returns the whole repo dict (prs + issues)."""
    cache = cache or Cache(tmp_path)
    source = GithubSource(repos=["org/repo"], cache=cache, viewer_login=_VIEWER)
    with patch(
        "command_centre.sources.github.asyncio.create_subprocess_exec",
        side_effect=_exec_with_prs(prs, issues),
    ):
        payload = await source.fetch()
    return payload["repos"][0]


@pytest.mark.asyncio
async def test_to_issue_rich_fields(tmp_path):
    issues = [
        {
            "number": 88,
            "title": "osd flap",
            "author": {"login": _VIEWER},
            "assignees": [],
            "url": "https://github.com/org/repo/issues/88",
            "createdAt": "2026-05-20T10:00:00Z",
            "updatedAt": "2026-05-29T09:30:00Z",
            "comments": [
                {"author": {"login": "bob"}, "createdAt": "2026-05-29T09:30:00Z"},
            ],
        }
    ]
    repo = await _fetch_repo([], tmp_path, issues=issues)
    iss = repo["issues"][0]
    assert iss["created_at"] == "2026-05-20T10:00:00Z"
    assert iss["updated_at"] == "2026-05-29T09:30:00Z"
    assert iss["comment_count"] == 1
    assert iss["last_comment"] == {"login": "bob", "created_at": "2026-05-29T09:30:00Z"}
    assert iss["new_activity"] is False


@pytest.mark.asyncio
async def test_to_issue_no_comments(tmp_path):
    issues = [
        {
            "number": 88,
            "title": "osd flap",
            "author": {"login": _VIEWER},
            "assignees": [],
            "url": "https://github.com/org/repo/issues/88",
            "createdAt": "2026-05-20T10:00:00Z",
            "updatedAt": "2026-05-20T10:00:00Z",
        }
    ]
    repo = await _fetch_repo([], tmp_path, issues=issues)
    iss = repo["issues"][0]
    assert iss["comment_count"] == 0
    assert iss["last_comment"] is None


@pytest.mark.asyncio
async def test_issue_new_activity_set_from_prev_cache(tmp_path):
    """A known issue whose comment_count grew between refreshes flips new_activity."""
    cache = Cache(tmp_path)

    def _issue(comment_count):
        return [{
            "number": 88,
            "title": "osd flap",
            "author": {"login": _VIEWER},
            "assignees": [],
            "url": "https://github.com/org/repo/issues/88",
            "createdAt": "2026-05-20T10:00:00Z",
            "updatedAt": "2026-05-20T10:00:00Z",
            "comments": [
                {"author": {"login": "x"}, "createdAt": "2026-05-20T10:00:00Z"}
                for _ in range(comment_count)
            ],
        }]

    first = (await _fetch_repo([], tmp_path, cache=cache, issues=_issue(2)))["issues"][0]
    assert first["comment_count"] == 2
    assert first["new_activity"] is False

    second = (await _fetch_repo([], tmp_path, cache=cache, issues=_issue(4)))["issues"][0]
    assert second["comment_count"] == 4
    assert second["new_activity"] is True

    third = (await _fetch_repo([], tmp_path, cache=cache, issues=_issue(4)))["issues"][0]
    assert third["new_activity"] is False
