"""Pure card-rendering helpers for the Repository tab PR cards.

All functions here are pure: no Textual, no I/O, no datetime.now(). The
caller stamps `now` (a tz-aware datetime). The widget layer renders the
returned plain strings and applies color.

The PR signal glyph map + `pr_signal_glyph` live here (rather than in
widgets/repo_tab.py) so the card helpers can reuse them without a circular
import (repo_tab imports cards, never the reverse). See spec §1 + §5.
"""

from __future__ import annotations

from datetime import datetime

# ---------------------------------------------------------------------------
# PR signal glyph (spec §1 legend). Moved here from repo_tab to be the single
# source of truth shared by the leaf-line and card renderers.
# ---------------------------------------------------------------------------

_GLYPH = {
    "ready": "●",
    "action": "⚠",
    "running": "…",
    "failing": "✗",
    "draft": "○",
    "open": "○",
}


def pr_signal_glyph(pr: dict) -> str:
    """Leading glyph for the PR's primary_state (spec §1 legend)."""
    return _GLYPH.get(pr.get("primary_state"), "○")


# ---------------------------------------------------------------------------
# Age
# ---------------------------------------------------------------------------


def humanize_age(iso: str, now: datetime) -> str:
    """Human-relative age of an ISO8601 timestamp vs. a stamped `now`.

    `now` is a tz-aware datetime passed by the caller — never datetime.now()
    here. Bad/empty input → "" (never raise). Future timestamps clamp to
    "just now".
    """
    if not iso:
        return ""
    try:
        parsed = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return ""
    delta = now - parsed
    secs = delta.total_seconds()
    if secs < 60:
        return "just now"
    mins = int(secs // 60)
    if mins < 60:
        return f"{mins}m ago"
    hours = int(secs // 3600)
    if hours < 24:
        return f"{hours}h ago"
    days = int(secs // 86400)
    if days < 7:
        return f"{days}d ago"
    weeks = days // 7
    if weeks < 5:
        return f"{weeks}w ago"
    if days < 60:  # up to ~8 weeks still reads as weeks
        return f"{weeks}w ago"
    months = days // 30
    return f"{months}mo ago"


# ---------------------------------------------------------------------------
# Size
# ---------------------------------------------------------------------------


def card_size(pr: dict) -> str:
    """Diff-size line: "+46/−11 ·2 files" (real U+2212 minus, singular "1 file")."""
    add = pr.get("additions") or 0
    dele = pr.get("deletions") or 0
    files = pr.get("changed_files") or 0
    files_part = "1 file" if files == 1 else f"{files} files"
    return f"+{add}/−{dele} ·{files_part}"


# ---------------------------------------------------------------------------
# Comments
# ---------------------------------------------------------------------------


def last_comment(pr: dict) -> dict | None:
    """The most recent comment as {login, created_at}, or None.

    Prefers the pre-shaped `last_comment` field. Falls back to deriving from
    a raw `comments` list (comments[-1]) when the source passed that instead.
    """
    lc = pr.get("last_comment")
    if lc:
        return lc
    comments = pr.get("comments")
    if comments:
        last = comments[-1]
        return {
            "login": last.get("author", {}).get("login", ""),
            "created_at": last.get("createdAt", ""),
        }
    return None


# ---------------------------------------------------------------------------
# Reviewers
# ---------------------------------------------------------------------------

_REVIEW_LABEL = {
    "APPROVED": "✓ approved",
    "CHANGES_REQUESTED": "✗ changes",
    "COMMENTED": "· commented",
    "DISMISSED": "· dismissed",
    "PENDING": "… pending",
}


def reviewers_summary(pr: dict, viewer_login: str = "") -> str:
    """One-line reviewer summary, e.g. "bob ✗ changes, you ▸ requested".

    Maps each reviewer's state to a label. If `viewer_login` matches a
    reviewer login, that reviewer renders as "you <label>". When the viewer
    has a review requested of them and isn't already in the reviewer list,
    appends "you ▸ requested". Empty + not-requested → "no reviews yet".
    """
    reviewers = pr.get("reviewers", []) or []
    requested = bool(pr.get("review_requested_of_me"))

    tokens: list[str] = []
    viewer_in_reviewers = False
    for r in reviewers:
        login = r.get("login", "")
        label = _REVIEW_LABEL.get(r.get("state", ""), "· reviewed")
        if viewer_login and login == viewer_login:
            tokens.append(f"you {label}")
            viewer_in_reviewers = True
        else:
            tokens.append(f"{login} {label}")

    if requested and not viewer_in_reviewers:
        tokens.append("you ▸ requested")

    if not tokens:
        return "no reviews yet"
    return ", ".join(tokens)


# ---------------------------------------------------------------------------
# Card body
# ---------------------------------------------------------------------------

_CI = {
    "passing": ("✓", "passing"),
    "failing": ("✗", "failing"),
    "running": ("…", "running"),
    "none": ("·", "—"),
}


def card_title(pr: dict) -> str:
    """Title row: "<glyph> #<num>  <title>" (widget colors the glyph)."""
    return f"{pr_signal_glyph(pr)} #{pr['number']}  {pr['title']}"


def pr_card_lines(pr: dict, now: datetime, viewer_login: str = "") -> list[str]:
    """The 4 card BODY lines (identity, status, activity, footer).

    The widget draws the border and the title row (via card_title); these are
    lines 2-5 of the spec §1 anatomy. All plain strings; color at render time.
    """
    # identity
    identity = (
        f"{pr.get('author', '')} · "
        f"opened {humanize_age(pr.get('created_at', ''), now)} · "
        f"updated {humanize_age(pr.get('updated_at', ''), now)} · "
        f"{card_size(pr)}"
    )

    # status
    ci_glyph, ci_word = _CI.get(pr.get("checks_state"), _CI["none"])
    status = (
        f"CI {ci_glyph} {ci_word}   ·   "
        f"reviews: {reviewers_summary(pr, viewer_login)}"
    )
    if pr.get("mergeable") == "CONFLICTING":
        status += "   ⚠ conflict"

    # activity
    lc = last_comment(pr)
    count = pr.get("comment_count") or 0
    noun = "comment" if count == 1 else "comments"
    if pr.get("new_activity") and lc:
        activity = (
            f"⬆ {count} {noun} · "
            f"last: {lc['login']}, {humanize_age(lc['created_at'], now)}"
        )
    elif lc:
        activity = (
            f"{count} {noun} · "
            f"last: {lc['login']}, {humanize_age(lc['created_at'], now)}"
        )
    else:
        activity = "no comments"

    # footer
    labels = pr.get("labels") or []
    labels_part = ", ".join(labels) if labels else "—"
    footer = f"labels: {labels_part}    branch: {pr.get('head_ref', '')}"

    return [identity, status, activity, footer]


# ---------------------------------------------------------------------------
# Issue card (Repository tab — lighter sibling of the PR card)
# ---------------------------------------------------------------------------


def issue_card_title(issue: dict) -> str:
    """Title row: "◉ #<num>  <title>" (widget colors glyph, appends [role]).

    Issues have no CI/review state, so the glyph is a single neutral
    open-issue marker — chosen to avoid colliding with the PR ○ glyph.
    """
    return f"◉ #{issue['number']}  {issue['title']}"


def issue_card_lines(issue: dict, now: datetime) -> list[str]:
    """The 2 card BODY lines (identity, activity) for an issue.

    Mirrors the PR card minus CI/reviews, diff-size, and labels/branch.
    Safe when the new fields are absent (older cache payloads): missing
    timestamps humanize to "", missing counts → "no comments".
    """
    # identity
    identity = (
        f"{issue.get('author', '')} · "
        f"opened {humanize_age(issue.get('created_at', ''), now)} · "
        f"updated {humanize_age(issue.get('updated_at', ''), now)}"
    )

    # activity
    lc = last_comment(issue)
    count = issue.get("comment_count") or 0
    noun = "comment" if count == 1 else "comments"
    if issue.get("new_activity") and lc:
        activity = (
            f"⬆ {count} {noun} · "
            f"last: {lc['login']}, {humanize_age(lc['created_at'], now)}"
        )
    elif lc:
        activity = (
            f"{count} {noun} · "
            f"last: {lc['login']}, {humanize_age(lc['created_at'], now)}"
        )
    else:
        activity = "no comments"

    return [identity, activity]
