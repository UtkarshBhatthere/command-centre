from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from rich.text import Text
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.message import Message
from textual.widgets import Label, Static

from command_centre import cards as _cards

# pr_signal_glyph + the glyph map live in cards.py (single source of truth,
# shared with the card renderers) to avoid a circular import. Re-exported here
# so existing callers/tests importing from this module keep working.
from command_centre.cards import _GLYPH, pr_signal_glyph  # noqa: F401


def pr_label(pr: dict) -> str:
    decision = pr.get("review_decision")
    marker = {
        "APPROVED": "✓",
        "CHANGES_REQUESTED": "✗",
        "REVIEW_REQUIRED": "·",
    }.get(decision, "·")  # None or unknown → pending dot
    draft = " (draft)" if pr.get("is_draft") else ""
    return f"{marker} PR #{pr['number']}{draft}  {pr['title']}  [{pr['role']}]"


# ---------------------------------------------------------------------------
# Pure signal helpers (no Textual) — see spec §1 legend + §4 rollup.
# These return PLAIN strings; color is applied separately (see _color_label).
# `pr_signal_glyph` + `_GLYPH` are imported from command_centre.cards above.
# ---------------------------------------------------------------------------


def pr_tags(pr: dict) -> list[str]:
    """Ordered secondary-fact tags, only when applicable (spec §1 legend)."""
    tags: list[str] = []
    ci = {"passing": "[ci✓]", "failing": "[ci✗]", "running": "[ci…]"}.get(
        pr.get("checks_state")
    )
    if ci:
        tags.append(ci)
    if pr.get("new_activity"):
        tags.append(f"[⬆{pr['comment_count']}]")
    if pr.get("review_decision") == "CHANGES_REQUESTED":
        tags.append("[changes]")
    if pr.get("review_requested_of_me"):
        tags.append("[▸you]")
    if pr.get("is_draft"):
        tags.append("[draft]")
    if pr.get("mergeable") == "CONFLICTING":
        tags.append("[conflict]")
    return tags


def repo_rollup(repo: dict) -> dict:
    """Collapsed-line counts over repo['prs'] / repo['issues'] (spec §4).

    `new` counts new_activity across BOTH prs and issues; ready/action stay
    PR-only (issues have no CI/review state).
    """
    prs = repo.get("prs", [])
    issues = repo.get("issues", [])
    return {
        "ready": sum(1 for p in prs if p.get("primary_state") == "ready"),
        "new": sum(1 for it in (*prs, *issues) if it.get("new_activity")),
        "action": sum(1 for p in prs if p.get("primary_state") == "action"),
        "prs": len(prs),
        "issues": len(issues),
    }


def repo_rollup_label(repo: dict) -> str:
    """The collapsed repo line: name + non-zero badges + always-on totals."""
    if repo.get("error"):
        return f"{repo['name']}  [ERROR: {repo['error']}]"
    r = repo_rollup(repo)
    badges = []
    if r["ready"]:
        badges.append(f"●{r['ready']} ready")
    if r["new"]:
        badges.append(f"⬆{r['new']} new")
    if r["action"]:
        badges.append(f"⚠{r['action']} action")
    badge_str = ("  ".join(badges) + "   ") if badges else ""
    totals = f"·{r['prs']} PR ·{r['issues']} iss"
    return f"{repo['name']}   {badge_str}{totals}"


def pr_line_label(pr: dict) -> str:
    """The expanded per-PR leaf line: glyph, number, title, tags, role."""
    glyph = pr_signal_glyph(pr)
    tags = pr_tags(pr)
    tag_str = ("  " + " ".join(tags)) if tags else ""
    return f"{glyph} #{pr['number']}  {pr['title']}{tag_str}  {pr['role']}"


# Rich-markup color per token (spec §3 color semantics). Applied at render
# time so the pure helpers above stay plain-string testable.
_TOKEN_STYLE = {
    "●": "green",
    "⚠": "yellow",
    "✗": "red",
    "○": "dim",
    "…": "dim",
    "[ci✓]": "green",
    "[ci✗]": "red",
    "[ci…]": "dim",
    "[changes]": "yellow",
    "[▸you]": "yellow",
    "[draft]": "dim",
    "[conflict]": "red",
}


def _color_pr_line(pr: dict) -> Text:
    """Build a Rich Text for a PR leaf, coloring glyph + known tags.

    Mirrors pr_line_label's plain text exactly (same substring content) so
    tests that assert on str(label) still match; only adds color spans.
    """
    text = Text()
    glyph = pr_signal_glyph(pr)
    text.append(glyph, style=_TOKEN_STYLE.get(glyph, ""))
    text.append(f" #{pr['number']}  {pr['title']}")
    for tag in pr_tags(pr):
        text.append("  ")
        if tag.startswith("[⬆"):
            text.append(tag, style="cyan")
        else:
            text.append(tag, style=_TOKEN_STYLE.get(tag, ""))
    text.append(f"  {pr['role']}")
    return text


def _color_repo_line(repo: dict) -> Text:
    """Build a Rich Text for a collapsed repo line, coloring badges + totals.

    Mirrors repo_rollup_label's plain text exactly (same substring content).
    """
    if repo.get("error"):
        text = Text(f"{repo['name']}  ")
        text.append(f"[ERROR: {repo['error']}]", style="red")
        return text
    r = repo_rollup(repo)
    text = Text(f"{repo['name']}   ")
    badges = []
    if r["ready"]:
        badges.append((f"●{r['ready']} ready", "green"))
    if r["new"]:
        badges.append((f"⬆{r['new']} new", "cyan"))
    if r["action"]:
        badges.append((f"⚠{r['action']} action", "yellow"))
    for i, (token, style) in enumerate(badges):
        if i:
            text.append("  ")
        text.append(token, style=style)
    if badges:
        text.append("   ")
    text.append(f"·{r['prs']} PR ·{r['issues']} iss", style="dim")
    return text


# ---------------------------------------------------------------------------
# Card body coloring (spec §1 anatomy + §3 color semantics).
#
# The pure card helpers in cards.py return PLAIN strings. The widget colors
# them here at render time via Rich Text spans. We re-derive the colored
# tokens from the pr dict (not by parsing the plain string) so the color is
# anchored to the data, not to fragile substring matching.
# ---------------------------------------------------------------------------


def _color_card_title(pr: dict) -> Text:
    """Title row "<glyph> #<num>  <title>" with the glyph colored by state."""
    glyph = pr_signal_glyph(pr)
    text = Text()
    text.append(glyph, style=_TOKEN_STYLE.get(glyph, ""))
    text.append(f" #{pr['number']}  {pr['title']}")
    return text


_CI_STYLE = {"passing": "green", "failing": "red", "running": "dim", "none": "dim"}


def _color_card_body(pr: dict, now: datetime, viewer_login: str) -> list[Text]:
    """Color the 4 body lines from cards.pr_card_lines, by re-deriving tokens.

    Returns one Rich Text per body line. The plain content matches
    cards.pr_card_lines(pr, now, viewer_login) exactly (asserted indirectly by
    the widget tests that read the plain text back out).
    """
    identity, status, activity, footer = _cards.pr_card_lines(
        pr, now, viewer_login
    )
    draft = bool(pr.get("is_draft"))
    base = "dim" if draft else ""

    # identity — plain (dim whole line for drafts).
    t_identity = Text(identity, style=base)

    # status — color the CI token and conflict tag.
    t_status = Text(style=base)
    ci_state = pr.get("checks_state") or "none"
    ci_style = _CI_STYLE.get(ci_state, "dim")
    # status looks like: "CI <g> <word>   ·   reviews: <summary>[   ⚠ conflict]"
    conflict = "   ⚠ conflict"
    has_conflict = status.endswith(conflict)
    core = status[: -len(conflict)] if has_conflict else status
    # Split off the CI prefix ("CI <g> <word>") up to the "   ·   " separator.
    sep = "   ·   "
    if sep in core:
        ci_part, rest = core.split(sep, 1)
        t_status.append(ci_part, style=ci_style or base)
        t_status.append(sep, style=base)
        t_status.append(rest, style=base)
    else:
        t_status.append(core, style=base)
    if has_conflict:
        t_status.append(conflict, style="red")

    # activity — cyan when there's new activity (line starts with "⬆").
    if activity.startswith("⬆"):
        t_activity = Text(activity, style="dim" if draft else "cyan")
    else:
        t_activity = Text(activity, style="dim")

    # footer — dim labels/branch metadata.
    t_footer = Text(footer, style="dim")

    return [t_identity, t_status, t_activity, t_footer]


def _color_issue_card_title(issue: dict) -> Text:
    """Title row "◉ #<num>  <title>  [role]" — glyph dim, role tag appended."""
    text = Text()
    text.append("◉", style="dim")
    text.append(f" #{issue['number']}  {issue['title']}")
    text.append(f"  [{issue.get('role', '')}]", style="dim")
    return text


def _color_issue_card_body(issue: dict, now: datetime) -> list[Text]:
    """Color the 2 issue body lines (identity dim, activity cyan-⬆ when new)."""
    identity, activity = _cards.issue_card_lines(issue, now)
    t_identity = Text(identity, style="dim")
    if activity.startswith("⬆"):
        t_activity = Text(activity, style="cyan")
    else:
        t_activity = Text(activity, style="dim")
    return [t_identity, t_activity]


# ---------------------------------------------------------------------------
# Row widgets
# ---------------------------------------------------------------------------


class RepoHeader(Static):
    """A repo section header: name + rollup badges. Selectable, toggles."""

    def __init__(self, repo: dict, expanded: bool, repo_index: int) -> None:
        prefix = "▾ " if expanded else "▸ "
        text = Text(prefix)
        text.append_text(_color_repo_line(repo))
        super().__init__(text)
        self.text = text.plain
        self.repo = repo
        self.repo_index = repo_index
        self.add_class("repo-header")


class PrCard(Static):
    """A full-width multi-line PR detail card (spec §1 anatomy).

    Each of the 5 anatomy lines (title + 4 body) is stored as its own Rich
    Text. render() truncates a COPY of each to the card's current content
    width with an ellipsis, so a card never wraps — it always stays exactly
    5 lines. This matters when the detail pane opens and narrows the cards
    (the originals are untouched, so closing the pane restores full text).
    """

    def __init__(
        self, pr: dict, repo_name: str, now: datetime, viewer_login: str
    ) -> None:
        title = _color_card_title(pr)
        body = _color_card_body(pr, now, viewer_login)
        self._lines: list[Text] = [title, *body]
        content = Text("\n").join(self._lines)
        super().__init__(content)
        # Full, untruncated plain text — the app.py/tests read path (.text,
        # pr_leaf_labels) wants the complete card, not the width-clipped view.
        self.text = content.plain
        self.data = {"kind": "pr", "repo": repo_name, **pr}
        self.add_class("pr-card")
        if pr.get("is_draft"):
            self.add_class("draft")

    def render(self) -> Text:
        """Truncate each line to the current content width (… overflow)."""
        width = self.content_size.width
        if width <= 0:
            return Text("\n").join(self._lines)
        out: list[Text] = []
        for line in self._lines:
            clipped = line.copy()
            clipped.truncate(width, overflow="ellipsis")
            out.append(clipped)
        return Text("\n").join(out)


class IssueCard(Static):
    """A bordered 3-line issue card — lighter sibling of PrCard (spec §1).

    Same store-lines / truncate-on-render pattern as PrCard so the card never
    wraps and stays exactly 3 lines, including when the detail pane narrows it.
    Keeps the {"kind": "issue", ...} data contract, so the detail pane and the
    app selection contract are unchanged.
    """

    def __init__(self, issue: dict, repo_name: str, now: datetime) -> None:
        title = _color_issue_card_title(issue)
        body = _color_issue_card_body(issue, now)
        self._lines: list[Text] = [title, *body]
        content = Text("\n").join(self._lines)
        super().__init__(content)
        self.text = content.plain
        self.data = {"kind": "issue", "repo": repo_name, **issue}
        self.add_class("issue-card")

    def render(self) -> Text:
        """Truncate each line to the current content width (… overflow)."""
        width = self.content_size.width
        if width <= 0:
            return Text("\n").join(self._lines)
        out: list[Text] = []
        for line in self._lines:
            clipped = line.copy()
            clipped.truncate(width, overflow="ellipsis")
            out.append(clipped)
        return Text("\n").join(out)


# ---------------------------------------------------------------------------
# RepoTab — VerticalScroll of repo sections (Option B).
#
# Multi-line Tree node labels render only their first line (Textual allocates
# one visual row per node), so the per-PR detail card cannot be a Tree leaf.
# This is a custom scroll container that owns: cursor selection, ↑↓ nav,
# Enter (toggle repo / activate card), and the app.py selection contract
# (selected_item / selected_url).
# ---------------------------------------------------------------------------


class RepoTab(VerticalScroll):
    DEFAULT_CSS = """
    RepoTab { padding: 0 1; }
    RepoTab:focus { }
    RepoTab .repo-header { padding: 1 0 0 0; text-style: bold; }
    RepoTab .pr-card {
        width: 1fr;
        border: round $panel-lighten-2;
        padding: 0 1;
        margin: 0 0 0 2;
    }
    RepoTab .pr-card.draft { text-style: dim; }
    RepoTab .issue-card {
        width: 1fr;
        border: round $panel-darken-1;
        padding: 0 1;
        margin: 0 0 0 2;
        color: $text-muted;
    }
    RepoTab .selected { background: $accent 25%; }
    RepoTab .pr-card.selected { border: round $accent; background: $accent 25%; }
    RepoTab .issue-card.selected { border: round $accent; background: $accent 25%; }
    RepoTab .repo-header.selected { background: $accent 30%; }
    """

    can_focus = True

    BINDINGS = [
        Binding("up", "cursor_up", "Up", show=False),
        Binding("down", "cursor_down", "Down", show=False),
        Binding("enter", "activate", "Open/Toggle", show=False),
    ]

    class CardActivated(Message):
        """Posted when Enter activates a PR/issue card (app.py opens detail)."""

        def __init__(self, repo_tab: "RepoTab") -> None:
            super().__init__()
            self.repo_tab = repo_tab

    def __init__(
        self, payload: dict[str, Any] | None, viewer_login: str = ""
    ) -> None:
        super().__init__()
        self.payload = payload or {"repos": []}
        self.viewer_login = viewer_login
        # repo_index -> expanded? (default collapsed, matching prior behavior)
        self._expanded: set[int] = set()
        # Flat list of selectable row widgets, in visual order. Rebuilt on
        # every (re)compose / expand toggle.
        self._rows: list[Static] = []
        self._cursor: int = 0

    # ── compose ───────────────────────────────────────────────

    def compose(self):
        # Stamp `now` ONCE here at the render boundary (spec §5: pure helpers
        # never call datetime.now(); the widget may, in compose()).
        self._now = datetime.now(timezone.utc)
        repos = self.payload.get("repos", [])
        if not repos:
            yield Label(
                "No repositories tracked — add one with :add owner/repo.",
                id="repo-empty",
            )
            return
        for idx, repo in enumerate(repos):
            if repo.get("error"):
                yield RepoHeader(repo, expanded=False, repo_index=idx)
                continue
            expanded = idx in self._expanded
            yield RepoHeader(repo, expanded=expanded, repo_index=idx)
            if not expanded:
                continue
            for pr in repo.get("prs", []):
                yield PrCard(pr, repo["name"], self._now, self.viewer_login)
            for issue in repo.get("issues", []):
                yield IssueCard(issue, repo["name"], self._now)

    def on_mount(self) -> None:
        self._refresh_rows()

    # ── selectable-row tracking ───────────────────────────────

    def _refresh_rows(self) -> None:
        """Recollect the flat selectable-row list and re-apply the highlight."""
        self._rows = list(
            self.query("RepoHeader, PrCard, IssueCard").results(Static)
        )
        if self._cursor >= len(self._rows):
            self._cursor = max(0, len(self._rows) - 1)
        self._apply_highlight()

    def _apply_highlight(self) -> None:
        for i, row in enumerate(self._rows):
            row.set_class(i == self._cursor, "selected")

    # ── navigation ────────────────────────────────────────────

    def action_cursor_up(self) -> None:
        if not self._rows:
            return
        self._cursor = max(0, self._cursor - 1)
        self._apply_highlight()
        self._scroll_to_cursor()

    def action_cursor_down(self) -> None:
        if not self._rows:
            return
        self._cursor = min(len(self._rows) - 1, self._cursor + 1)
        self._apply_highlight()
        self._scroll_to_cursor()

    def _scroll_to_cursor(self) -> None:
        if 0 <= self._cursor < len(self._rows):
            self.scroll_to_widget(self._rows[self._cursor], animate=False)

    def action_activate(self) -> None:
        """Enter: repo header → toggle expand; PR/issue card → open detail."""
        row = self._current_row()
        if row is None:
            return
        if isinstance(row, RepoHeader):
            self.toggle_repo(row.repo_index)
            return
        # PR or issue card → ask app.py to open the detail pane.
        self.post_message(self.CardActivated(self))

    # ── expand / collapse ─────────────────────────────────────

    def toggle_repo(self, repo_index: int) -> None:
        """Toggle a repo section's expand state and recompose its rows."""
        if repo_index in self._expanded:
            self._expanded.discard(repo_index)
        else:
            self._expanded.add(repo_index)
        # Remember which repo header was selected so the cursor stays put.
        self.remove_children()
        for widget in self.compose():
            self.mount(widget)
        # After mount, restore the cursor to this repo's header.
        self.call_after_refresh(self._restore_cursor_to_repo, repo_index)

    def _restore_cursor_to_repo(self, repo_index: int) -> None:
        self._refresh_rows()
        for i, row in enumerate(self._rows):
            if isinstance(row, RepoHeader) and row.repo_index == repo_index:
                self._cursor = i
                break
        self._apply_highlight()

    def is_repo_expanded(self, repo_index: int) -> bool:
        return repo_index in self._expanded

    # ── selection / contract used by app.py ───────────────────

    def _current_row(self) -> Static | None:
        if 0 <= self._cursor < len(self._rows):
            return self._rows[self._cursor]
        return None

    def selected_item(self) -> dict | None:
        row = self._current_row()
        if isinstance(row, (PrCard, IssueCard)):
            return row.data
        if isinstance(row, RepoHeader):
            return row.repo
        return None

    def selected_url(self) -> str | None:
        item = self.selected_item()
        return item.get("url") if item else None

    def empty_message(self) -> str | None:
        """Return the empty-state message when there are no repos, else None."""
        if not self.payload.get("repos"):
            return "No repositories tracked — add one with :add owner/repo."
        return None

    # ── introspection helpers (tests + app focus) ─────────────

    def repo_labels(self) -> list[str]:
        return [h.text for h in self.query(RepoHeader).results(RepoHeader)]

    def pr_leaf_labels(self) -> list[str]:
        """Card text per PR (multi-line now: title + 4 body lines, '\\n'-joined).

        Replaces the old one-line-per-PR leaf labels. Returns the FULL card
        plain text so tests can assert on author, CI, reviews, activity, branch.
        """
        return [card.text for card in self.query(PrCard).results(PrCard)]

    def pr_card_texts(self) -> list[str]:
        """Alias for pr_leaf_labels — explicit name for card-text assertions."""
        return self.pr_leaf_labels()
