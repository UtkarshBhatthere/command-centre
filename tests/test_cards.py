from __future__ import annotations

from datetime import datetime, timezone

import pytest

from command_centre.cards import (
    card_size,
    card_title,
    humanize_age,
    issue_card_lines,
    issue_card_title,
    last_comment,
    pr_card_lines,
    reviewers_summary,
)

NOW = datetime(2026, 5, 31, 12, 0, 0, tzinfo=timezone.utc)


def iso_before(**kw) -> str:
    from datetime import timedelta

    return (NOW - timedelta(**kw)).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# humanize_age
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "delta,expected",
    [
        ({"seconds": 30}, "just now"),
        ({"minutes": 5}, "5m ago"),
        ({"hours": 3}, "3h ago"),
        ({"days": 2}, "2d ago"),
        ({"weeks": 1}, "1w ago"),
        ({"weeks": 6}, "6w ago"),
    ],
)
def test_humanize_age_buckets(delta, expected):
    assert humanize_age(iso_before(**delta), NOW) == expected


def test_humanize_age_months():
    assert humanize_age(iso_before(days=90), NOW) == "3mo ago"


def test_humanize_age_future_clamps_to_just_now():
    future = "2026-06-05T12:00:00Z"
    assert humanize_age(future, NOW) == "just now"


def test_humanize_age_bad_input_returns_empty():
    assert humanize_age("", NOW) == ""
    assert humanize_age("not-a-date", NOW) == ""
    assert humanize_age(None, NOW) == ""


def test_humanize_age_handles_z_suffix():
    assert humanize_age("2026-05-31T09:00:00Z", NOW) == "3h ago"


# ---------------------------------------------------------------------------
# card_size
# ---------------------------------------------------------------------------


def test_card_size_basic():
    pr = {"additions": 46, "deletions": 11, "changed_files": 2}
    assert card_size(pr) == "+46/−11 ·2 files"


def test_card_size_singular_file():
    pr = {"additions": 5, "deletions": 0, "changed_files": 1}
    assert card_size(pr) == "+5/−0 ·1 file"


def test_card_size_missing_fields():
    assert card_size({}) == "+0/−0 ·0 files"


def test_card_size_uses_real_minus():
    # U+2212, not ASCII hyphen-minus.
    assert "−" in card_size({"additions": 1, "deletions": 1, "changed_files": 1})
    assert "-" not in card_size({"additions": 1, "deletions": 1, "changed_files": 1})


# ---------------------------------------------------------------------------
# last_comment
# ---------------------------------------------------------------------------


def test_last_comment_present_dict_returned_as_is():
    lc = {"login": "bob", "created_at": "2026-05-30T00:00:00Z"}
    assert last_comment({"last_comment": lc}) is lc


def test_last_comment_derived_from_raw_comments():
    pr = {
        "comments": [
            {"author": {"login": "x"}, "createdAt": "2026-05-29T00:00:00Z"},
            {"author": {"login": "carol"}, "createdAt": "2026-05-30T00:00:00Z"},
        ]
    }
    assert last_comment(pr) == {
        "login": "carol",
        "created_at": "2026-05-30T00:00:00Z",
    }


def test_last_comment_empty_returns_none():
    assert last_comment({}) is None
    assert last_comment({"last_comment": None, "comments": []}) is None


# ---------------------------------------------------------------------------
# reviewers_summary
# ---------------------------------------------------------------------------


def test_reviewers_summary_none():
    assert reviewers_summary({}) == "no reviews yet"


def test_reviewers_summary_changes_plus_requested():
    pr = {
        "reviewers": [{"login": "bob", "state": "CHANGES_REQUESTED"}],
        "review_requested_of_me": True,
    }
    assert reviewers_summary(pr) == "bob ✗ changes, you ▸ requested"


def test_reviewers_summary_requested_only():
    assert (
        reviewers_summary({"review_requested_of_me": True}) == "you ▸ requested"
    )


def test_reviewers_summary_viewer_login_renders_you():
    pr = {"reviewers": [{"login": "utk", "state": "APPROVED"}]}
    assert reviewers_summary(pr, viewer_login="utk") == "you ✓ approved"


def test_reviewers_summary_viewer_in_list_no_double_requested():
    pr = {
        "reviewers": [{"login": "utk", "state": "PENDING"}],
        "review_requested_of_me": True,
    }
    # viewer already present → no extra "you ▸ requested" token.
    assert reviewers_summary(pr, viewer_login="utk") == "you … pending"


# ---------------------------------------------------------------------------
# card_title
# ---------------------------------------------------------------------------


def test_card_title_contains_glyph_num_title():
    pr = {"number": 751, "title": "tentacle dashboard snapfix", "primary_state": "ready"}
    title = card_title(pr)
    assert "●" in title
    assert "#751" in title
    assert "tentacle dashboard snapfix" in title


# ---------------------------------------------------------------------------
# pr_card_lines
# ---------------------------------------------------------------------------


def _ready_pr() -> dict:
    return {
        "number": 751,
        "title": "tentacle dashboard snapfix",
        "primary_state": "ready",
        "author": "jamesbeedy",
        "created_at": iso_before(days=2),
        "updated_at": iso_before(hours=5),
        "additions": 46,
        "deletions": 11,
        "changed_files": 2,
        "checks_state": "passing",
        "mergeable": "MERGEABLE",
        "new_activity": True,
        "comment_count": 1,
        "last_comment": {
            "login": "UtkarshBhatthere",
            "created_at": iso_before(hours=5),
        },
        "reviewers": [],
        "review_requested_of_me": False,
        "labels": ["area/dash"],
        "head_ref": "bdx/tentacle",
    }


def test_pr_card_lines_full_ready_pr():
    lines = pr_card_lines(_ready_pr(), NOW)
    assert len(lines) == 4
    identity, status, activity, footer = lines

    assert "jamesbeedy" in identity
    assert "opened 2d ago" in identity
    assert "updated 5h ago" in identity
    assert "+46/−11 ·2 files" in identity

    assert "CI ✓ passing" in status
    assert "reviews:" in status
    assert "no reviews yet" in status

    assert activity.startswith("⬆ 1 comment ·")
    assert "last: UtkarshBhatthere, 5h ago" in activity

    assert "labels: area/dash" in footer
    assert "branch: bdx/tentacle" in footer


def test_pr_card_lines_action_conflict_variant():
    pr = {
        "number": 438,
        "title": "csi snapshot edge case",
        "primary_state": "action",
        "author": "alice",
        "created_at": iso_before(days=6),
        "updated_at": iso_before(days=1),
        "additions": 210,
        "deletions": 30,
        "changed_files": 8,
        "checks_state": "passing",
        "mergeable": "CONFLICTING",
        "new_activity": True,
        "comment_count": 3,
        "last_comment": {"login": "bob", "created_at": iso_before(days=1)},
        "reviewers": [{"login": "bob", "state": "CHANGES_REQUESTED"}],
        "review_requested_of_me": True,
        "labels": ["needs-rebase", "area/csi"],
        "head_ref": "csi-snap",
    }
    identity, status, activity, footer = pr_card_lines(pr, NOW)
    assert "⚠ conflict" in status
    assert "bob ✗ changes, you ▸ requested" in status
    assert activity.startswith("⬆ 3 comments ·")
    assert "labels: needs-rebase, area/csi" in footer


def test_pr_card_lines_draft_running_no_comments():
    pr = {
        "number": 444,
        "title": "charm upgrade path",
        "primary_state": "draft",
        "author": "carol",
        "created_at": iso_before(days=1),
        "updated_at": iso_before(hours=3),
        "additions": 88,
        "deletions": 12,
        "changed_files": 4,
        "checks_state": "running",
        "is_draft": True,
        "new_activity": False,
        "comment_count": 0,
        "reviewers": [],
        "labels": [],
        "head_ref": "charm-up",
    }
    identity, status, activity, footer = pr_card_lines(pr, NOW)
    assert "CI … running" in status
    assert activity == "no comments"
    assert "labels: —" in footer
    assert "branch: charm-up" in footer


def test_pr_card_lines_no_new_activity_but_has_comments():
    pr = _ready_pr()
    pr["new_activity"] = False
    pr["comment_count"] = 2
    _, _, activity, _ = pr_card_lines(pr, NOW)
    assert not activity.startswith("⬆")
    assert activity.startswith("2 comments ·")
    assert "last: UtkarshBhatthere" in activity


# ---------------------------------------------------------------------------
# issue_card_title / issue_card_lines
# ---------------------------------------------------------------------------


def test_issue_card_title():
    issue = {"number": 88, "title": "Crash on upgrade"}
    assert issue_card_title(issue) == "◉ #88  Crash on upgrade"


def test_issue_card_lines_identity():
    issue = {
        "number": 88,
        "title": "Crash on upgrade",
        "author": "bob",
        "created_at": iso_before(weeks=1),
        "updated_at": iso_before(days=2),
        "comment_count": 0,
        "last_comment": None,
    }
    identity, _activity = issue_card_lines(issue, NOW)
    assert identity == "bob · opened 1w ago · updated 2d ago"


def test_issue_card_lines_activity_new():
    issue = {
        "number": 88,
        "title": "Crash on upgrade",
        "author": "bob",
        "created_at": iso_before(weeks=1),
        "updated_at": iso_before(hours=5),
        "comment_count": 3,
        "new_activity": True,
        "last_comment": {"login": "you", "created_at": iso_before(hours=5)},
    }
    _identity, activity = issue_card_lines(issue, NOW)
    assert activity == "⬆ 3 comments · last: you, 5h ago"


def test_issue_card_lines_activity_not_new():
    issue = {
        "number": 88,
        "title": "x",
        "author": "bob",
        "created_at": iso_before(weeks=1),
        "updated_at": iso_before(hours=5),
        "comment_count": 3,
        "new_activity": False,
        "last_comment": {"login": "you", "created_at": iso_before(hours=5)},
    }
    _identity, activity = issue_card_lines(issue, NOW)
    assert activity == "3 comments · last: you, 5h ago"


def test_issue_card_lines_activity_singular():
    issue = {
        "number": 88,
        "title": "x",
        "author": "bob",
        "created_at": iso_before(weeks=1),
        "updated_at": iso_before(hours=5),
        "comment_count": 1,
        "new_activity": False,
        "last_comment": {"login": "you", "created_at": iso_before(hours=5)},
    }
    _identity, activity = issue_card_lines(issue, NOW)
    assert activity == "1 comment · last: you, 5h ago"


def test_issue_card_lines_no_comments():
    issue = {
        "number": 88,
        "title": "x",
        "author": "bob",
        "created_at": iso_before(weeks=1),
        "updated_at": iso_before(hours=5),
        "comment_count": 0,
        "last_comment": None,
    }
    _identity, activity = issue_card_lines(issue, NOW)
    assert activity == "no comments"


def test_issue_card_lines_missing_fields_safe():
    # Older cache payloads / minimal fixtures lack the new fields.
    issue = {"number": 88, "title": "x"}
    identity, activity = issue_card_lines(issue, NOW)
    assert identity == " · opened  · updated "
    assert activity == "no comments"
