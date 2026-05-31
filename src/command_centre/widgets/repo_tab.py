from __future__ import annotations

from typing import Any

from rich.text import Text
from textual.containers import Vertical
from textual.widgets import Label, Tree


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
    """Collapsed-line counts over repo['prs'] / repo['issues'] (spec §4)."""
    prs = repo.get("prs", [])
    return {
        "ready": sum(1 for p in prs if p.get("primary_state") == "ready"),
        "new": sum(1 for p in prs if p.get("new_activity")),
        "action": sum(1 for p in prs if p.get("primary_state") == "action"),
        "prs": len(prs),
        "issues": len(repo.get("issues", [])),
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


class RepoTab(Vertical):
    DEFAULT_CSS = "RepoTab { padding: 0 1; }"

    def __init__(self, payload: dict[str, Any] | None) -> None:
        super().__init__()
        self.payload = payload or {"repos": []}

    def compose(self):
        repos = self.payload.get("repos", [])
        tree: Tree = Tree("Repositories", id="repo-tree")
        # Disable Textual's auto-expand-on-select so our on_tree_node_selected
        # handler's node.toggle() is the sole toggle authority. With the default
        # auto_expand=True, Enter on a non-leaf repo node both auto-expands AND
        # fires NodeSelected → our toggle → double-toggle → stays collapsed.
        tree.auto_expand = False
        tree.root.expand()
        for repo in repos:
            if repo.get("error"):
                tree.root.add(_color_repo_line(repo), data=repo, expand=False)
                continue
            # Collapsed-by-default repo node carrying the rollup line.
            node = tree.root.add(_color_repo_line(repo), data=repo, expand=False)
            for pr in repo.get("prs", []):
                node.add_leaf(
                    _color_pr_line(pr),
                    data={"kind": "pr", "repo": repo["name"], **pr},
                )
            for issue in repo.get("issues", []):
                node.add_leaf(
                    f"Iss #{issue['number']}  {issue['title']}  [{issue['role']}]",
                    data={"kind": "issue", "repo": repo["name"], **issue},
                )
        yield tree
        if not repos:
            yield Label(
                "No repositories tracked — add one with :add owner/repo.",
                id="repo-empty",
            )

    def empty_message(self) -> str | None:
        """Return the empty-state message when there are no repos, else None."""
        if not self.payload.get("repos"):
            return "No repositories tracked — add one with :add owner/repo."
        return None

    def repo_labels(self) -> list[str]:
        tree = self.query_one(Tree)
        return [str(n.label) for n in tree.root.children]

    def pr_leaf_labels(self) -> list[str]:
        tree = self.query_one(Tree)
        out = []
        for repo_node in tree.root.children:
            for leaf in repo_node.children:
                data = leaf.data or {}
                if data.get("kind") == "pr":
                    out.append(str(leaf.label))
        return out

    def selected_item(self) -> dict | None:
        tree = self.query_one(Tree)
        node = tree.cursor_node
        if node is None or node.data is None:
            return None
        return node.data

    def selected_url(self) -> str | None:
        item = self.selected_item()
        return item.get("url") if item else None
