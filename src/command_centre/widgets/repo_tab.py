from __future__ import annotations

from typing import Any

from textual.containers import Vertical
from textual.widgets import Label, Tree


class RepoTab(Vertical):
    DEFAULT_CSS = "RepoTab { padding: 0 1; }"

    def __init__(self, payload: dict[str, Any] | None) -> None:
        super().__init__()
        self.payload = payload or {"repos": []}

    def compose(self):
        repos = self.payload.get("repos", [])
        tree: Tree = Tree("Repositories", id="repo-tree")
        tree.root.expand()
        for repo in repos:
            if repo.get("error"):
                label = f"{repo['name']}  [ERROR: {repo['error']}]"
                tree.root.add(label, data=repo, expand=False)
                continue
            n_prs = len(repo.get("prs", []))
            n_issues = len(repo.get("issues", []))
            label = f"{repo['name']}  ({n_prs} PRs, {n_issues} issues)"
            node = tree.root.add(label, data=repo, expand=False)
            for pr in repo.get("prs", []):
                node.add_leaf(
                    f"PR  #{pr['number']}  {pr['title']}  [{pr['role']}]",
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

    def selected_item(self) -> dict | None:
        tree = self.query_one(Tree)
        node = tree.cursor_node
        if node is None or node.data is None:
            return None
        return node.data

    def selected_url(self) -> str | None:
        item = self.selected_item()
        return item.get("url") if item else None
