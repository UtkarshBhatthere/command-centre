from __future__ import annotations

import pytest

from command_centre.widgets.repo_tab import (
    pr_line_label,
    pr_signal_glyph,
    pr_tags,
    repo_rollup,
    repo_rollup_label,
)


# ---------------------------------------------------------------------------
# pr_signal_glyph
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "state,glyph",
    [
        ("ready", "●"),
        ("action", "⚠"),
        ("running", "…"),
        ("failing", "✗"),
        ("draft", "○"),
        ("open", "○"),
    ],
)
def test_pr_signal_glyph(state, glyph):
    assert pr_signal_glyph({"primary_state": state}) == glyph


# ---------------------------------------------------------------------------
# pr_tags
# ---------------------------------------------------------------------------


def test_pr_tags_ready_with_new_activity():
    pr = {
        "checks_state": "passing",
        "new_activity": True,
        "comment_count": 2,
        "review_decision": "APPROVED",
        "review_requested_of_me": False,
        "is_draft": False,
        "mergeable": "MERGEABLE",
    }
    assert pr_tags(pr) == ["[ci✓]", "[⬆2]"]


def test_pr_tags_action_changes_requested():
    pr = {
        "checks_state": "passing",
        "new_activity": False,
        "comment_count": 0,
        "review_decision": "CHANGES_REQUESTED",
        "review_requested_of_me": False,
        "is_draft": False,
        "mergeable": "MERGEABLE",
    }
    tags = pr_tags(pr)
    assert "[changes]" in tags
    assert "[ci✓]" in tags


def test_pr_tags_review_requested_of_me():
    pr = {
        "checks_state": "none",
        "new_activity": False,
        "comment_count": 0,
        "review_decision": "REVIEW_REQUIRED",
        "review_requested_of_me": True,
        "is_draft": False,
        "mergeable": "MERGEABLE",
    }
    assert "[▸you]" in pr_tags(pr)


def test_pr_tags_draft_omits_ci_when_none():
    pr = {
        "checks_state": "none",
        "new_activity": False,
        "comment_count": 0,
        "review_decision": None,
        "review_requested_of_me": False,
        "is_draft": True,
        "mergeable": "MERGEABLE",
    }
    assert pr_tags(pr) == ["[draft]"]


def test_pr_tags_conflict():
    pr = {
        "checks_state": "failing",
        "new_activity": False,
        "comment_count": 0,
        "review_decision": None,
        "review_requested_of_me": False,
        "is_draft": False,
        "mergeable": "CONFLICTING",
    }
    tags = pr_tags(pr)
    assert "[conflict]" in tags
    assert "[ci✗]" in tags


def test_pr_tags_ci_running():
    pr = {
        "checks_state": "running",
        "new_activity": False,
        "comment_count": 0,
        "review_decision": None,
        "review_requested_of_me": False,
        "is_draft": False,
        "mergeable": "MERGEABLE",
    }
    assert pr_tags(pr) == ["[ci…]"]


def test_pr_tags_order():
    """Tag order: ci, new, changes, you, draft, conflict."""
    pr = {
        "checks_state": "failing",
        "new_activity": True,
        "comment_count": 3,
        "review_decision": "CHANGES_REQUESTED",
        "review_requested_of_me": True,
        "is_draft": True,
        "mergeable": "CONFLICTING",
    }
    assert pr_tags(pr) == [
        "[ci✗]",
        "[⬆3]",
        "[changes]",
        "[▸you]",
        "[draft]",
        "[conflict]",
    ]


# ---------------------------------------------------------------------------
# repo_rollup
# ---------------------------------------------------------------------------


def _repo():
    return {
        "name": "canonical/microceph",
        "error": None,
        "prs": [
            {"number": 1, "primary_state": "ready", "new_activity": True},
            {"number": 2, "primary_state": "ready", "new_activity": False},
            {"number": 3, "primary_state": "ready", "new_activity": True},
            {"number": 4, "primary_state": "action", "new_activity": False},
            {"number": 5, "primary_state": "draft", "new_activity": False},
        ],
        "issues": [
            {"number": 9, "new_activity": True},
            {"number": 10, "new_activity": False},
        ],
    }


def test_repo_rollup_counts():
    r = repo_rollup(_repo())
    # new = 2 PRs (#1, #3) + 1 issue (#9) with new_activity
    assert r == {"ready": 3, "new": 3, "action": 1, "prs": 5, "issues": 2}


def test_repo_rollup_issue_without_new_activity_key():
    repo = {
        "name": "r/r",
        "error": None,
        "prs": [{"number": 1, "primary_state": "ready", "new_activity": False}],
        "issues": [{"number": 9}],  # no new_activity key
    }
    r = repo_rollup(repo)
    assert r["new"] == 0


# ---------------------------------------------------------------------------
# repo_rollup_label
# ---------------------------------------------------------------------------


def test_repo_rollup_label_full():
    label = repo_rollup_label(_repo())
    assert label.startswith("canonical/microceph")
    assert "●3 ready" in label
    assert "⬆3 new" in label
    assert "⚠1 action" in label
    assert "·5 PR" in label
    assert "·2 iss" in label


def test_repo_rollup_label_omits_zero_badges():
    repo = {
        "name": "canonical/ceph-containers",
        "error": None,
        "prs": [
            {"number": 1, "primary_state": "open", "new_activity": False},
            {"number": 2, "primary_state": "open", "new_activity": False},
        ],
        "issues": [{"number": 1}, {"number": 2}],
    }
    label = repo_rollup_label(repo)
    assert "ready" not in label
    assert "new" not in label
    assert "action" not in label
    assert "·2 PR" in label
    assert "·2 iss" in label


def test_repo_rollup_label_error_branch():
    repo = {"name": "canonical/ceph-charms", "error": "gh: not authenticated"}
    label = repo_rollup_label(repo)
    assert label == "canonical/ceph-charms  [ERROR: gh: not authenticated]"


# ---------------------------------------------------------------------------
# pr_line_label
# ---------------------------------------------------------------------------


def test_pr_line_label_contains_glyph_number_title_role():
    pr = {
        "number": 421,
        "title": "fix mirroring state machine",
        "role": "author",
        "primary_state": "ready",
        "checks_state": "passing",
        "new_activity": True,
        "comment_count": 2,
        "review_decision": "APPROVED",
        "review_requested_of_me": False,
        "is_draft": False,
        "mergeable": "MERGEABLE",
    }
    label = pr_line_label(pr)
    assert "●" in label
    assert "#421" in label
    assert "fix mirroring state machine" in label
    assert "author" in label
    assert "[ci✓]" in label
    assert "[⬆2]" in label
