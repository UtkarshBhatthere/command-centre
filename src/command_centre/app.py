from __future__ import annotations

import asyncio
import shutil
import subprocess
import webbrowser
from pathlib import Path
from typing import Any

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Header, Static, TabbedContent, TabPane

from command_centre.cache import Cache
from command_centre.config import Config, ConfigError, load_config, save_config
from command_centre.hidden_store import HiddenStore
from command_centre.detail.github_fetcher import fetch_issue_detail, fetch_pr_detail
from command_centre.detail.jira_fetcher import fetch_ticket_detail
from command_centre.keys import BINDINGS
from command_centre.sources.github import GithubSource, repo_cache_key
from command_centre.sources.jira import JiraCreds, JiraSource
from command_centre.widgets.cmdbar import CommandBar, parse_command
from command_centre.widgets.detail import DetailPane
from command_centre.widgets.epics_tab import EpicsTab
from command_centre.widgets.hidden_modal import HiddenModal
from command_centre.widgets.repo_tab import RepoTab
from command_centre.widgets.sprint_tab import SprintTab


CONFIG_PATH = Path.home() / ".config" / "command-centre" / "config.yaml"
CACHE_ROOT = Path.home() / ".cache" / "command-centre"


class DashboardApp(App):
    BINDINGS = BINDINGS
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    Screen { layout: vertical; }
    #main-row { height: 1fr; }
    #main-row > TabbedContent { width: 1fr; height: 1fr; }
    """

    def __init__(
        self,
        config_path: Path = CONFIG_PATH,
        cache_root: Path = CACHE_ROOT,
        hidden_store: HiddenStore | None = None,
    ) -> None:
        super().__init__()
        self.config_path = config_path
        self.cache = Cache(cache_root)
        self.hidden_store = hidden_store or HiddenStore()
        self.config: Config = load_config(config_path)
        self.viewer_login = _viewer_login()
        self.jira = JiraSource(
            board_id=self.config.jira.board_id,
            project_key=self.config.jira.project_key,
            epics_jql=self.config.jira.epics_jql,
            cache=self.cache,
            creds=JiraCreds.resolve(self.config.jira.auth),
        )
        self.github = GithubSource(
            repos=list(self.config.github.repos),
            cache=self.cache,
            viewer_login=self.viewer_login,
        )
        self.detail = DetailPane()
        self.cmdbar = CommandBar()
        self.cmdbar.display = False
        self._refreshing = False
        self._status_line = Static(self._status_text(), id="status-line")

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Horizontal(id="main-row"):
            with TabbedContent(initial=self.config.ui.default_tab):
                with TabPane("Sprint", id="sprint"):
                    yield SprintTab(self._filtered_sprint())
                with TabPane("Epics", id="epics"):
                    yield EpicsTab(self._filtered_epics())
                with TabPane("Repository", id="repository"):
                    yield RepoTab(self._build_repo_payload(), self.viewer_login)
            yield self.detail
        yield self.cmdbar
        yield self._status_line
        yield Footer()

    # ── hidden-item filtering ─────────────────────────────────

    def _filtered_sprint(self) -> dict[str, Any]:
        raw = self.cache.load("sprint") or {"sprint_name": None, "tickets": []}
        h = self.hidden_store.all()
        raw = dict(raw)
        raw["tickets"] = [t for t in raw.get("tickets", []) if t["key"] not in h]
        return raw

    def _filtered_epics(self) -> dict[str, Any]:
        raw = self.cache.load("epics") or {"epics": []}
        h = self.hidden_store.all()
        raw = dict(raw)
        raw["epics"] = [e for e in raw.get("epics", []) if e["key"] not in h]
        return raw

    def _build_repo_payload(self) -> dict[str, Any]:
        h = self.hidden_store.all()
        repos = []
        for r in self.config.github.repos:
            cached = self.cache.load(repo_cache_key(r))
            repo = cached or {"name": r, "prs": [], "issues": [], "error": None}
            repo = dict(repo)
            name = repo.get("name", r)
            repo["prs"] = [
                p
                for p in repo.get("prs", [])
                if f"{name}#pr#{p['number']}" not in h
            ]
            repo["issues"] = [
                i
                for i in repo.get("issues", [])
                if f"{name}#issue#{i['number']}" not in h
            ]
            repos.append(repo)
        return {"repos": repos}

    # ── actions ───────────────────────────────────────────────

    async def action_switch_tab(self, tab_id: str) -> None:
        self.query_one(TabbedContent).active = tab_id
        self._focus_active_tab_widget()

    def on_mount(self) -> None:
        self._focus_active_tab_widget()

    def on_tabbed_content_tab_activated(self, event) -> None:
        self._focus_active_tab_widget()

    def _focus_active_tab_widget(self) -> None:
        from textual.widgets import DataTable, Tree
        widget = self._active_tab_widget()
        if widget is None:
            return
        # RepoTab is itself the focusable scroll container (no inner Tree).
        if isinstance(widget, RepoTab):
            widget.focus()
            return
        for cls in (DataTable, Tree):
            try:
                inner = widget.query_one(cls)
                inner.focus()
                return
            except Exception:
                continue

    async def action_refresh_all(self) -> None:
        if self._refreshing:
            self.notify("refresh in progress", severity="warning")
            return
        self._refreshing = True
        self._status_line.update("Refreshing all sources…")
        try:
            await asyncio.gather(self._refresh_jira(), self._refresh_github())
            self._reload_tabs()
            self.notify("Refreshed")
        finally:
            self._refreshing = False
            self._status_line.update(self._status_text())

    async def action_refresh_current(self) -> None:
        if self._refreshing:
            self.notify("refresh in progress", severity="warning")
            return
        active = self.query_one(TabbedContent).active
        self._refreshing = True
        label = "Jira" if active in {"sprint", "epics"} else "GitHub"
        self._status_line.update(f"Refreshing {label}…")
        try:
            if active in {"sprint", "epics"}:
                await self._refresh_jira()
            else:
                await self._refresh_github()
            self._reload_tabs()
            self.notify(f"Refreshed {label}")
        finally:
            self._refreshing = False
            self._status_line.update(self._status_text())

    async def action_open_url(self) -> None:
        url = self._selected_url()
        if url:
            webbrowser.open(url)

    async def action_yank(self) -> None:
        url = self._selected_url()
        if url:
            _copy_to_clipboard(url)
            self.notify("Copied URL")

    async def action_open_cmdbar(self) -> None:
        self.cmdbar.display = True
        self.cmdbar.query_one("#cmd-input").focus()

    async def action_hide_selected(self) -> None:
        item_id = self._selected_identity()
        if item_id is None:
            self.notify("nothing selected", severity="warning")
            return
        self.hidden_store.add(item_id)
        self._reload_tabs()
        self.notify(f"Hidden {item_id}")

    def _selected_identity(self) -> str | None:
        """Identity string for the item selected in the active tab, or None."""
        active = self.query_one(TabbedContent).active
        widget = self._active_tab_widget()
        if widget is None:
            return None
        if active == "sprint":
            return widget.selected_key()
        if active == "epics":
            epic = widget.selected_epic()
            return epic["key"] if epic else None
        if active == "repository":
            item = widget.selected_item()
            if not item or "kind" not in item:
                return None
            return f"{item['repo']}#{item['kind']}#{item['number']}"
        return None

    def _unhide(self, item_id: str) -> None:
        self.hidden_store.remove(item_id)
        self._reload_tabs()

    # ── refresh helpers ───────────────────────────────────────

    async def _refresh_jira(self) -> None:
        try:
            await asyncio.gather(self.jira.fetch_sprint(), self.jira.fetch_epics())
        except Exception as e:  # surface, don't crash UI
            self.notify(f"Jira: {e}", severity="error")

    async def _refresh_github(self) -> None:
        try:
            await self.github.fetch()
        except Exception as e:
            self.notify(f"GitHub: {e}", severity="error")

    def _reload_tabs(self) -> None:
        tabs = self.query_one(TabbedContent)
        # Replace each pane's content.
        for tab_id, factory in (
            ("sprint", lambda: SprintTab(self._filtered_sprint())),
            ("epics", lambda: EpicsTab(self._filtered_epics())),
            (
                "repository",
                lambda: RepoTab(self._build_repo_payload(), self.viewer_login),
            ),
        ):
            pane = tabs.get_pane(tab_id)
            pane.remove_children()
            pane.mount(factory())
        self._status_line.update(self._status_text())
        self._focus_active_tab_widget()

    def _status_text(self) -> str:
        def fmt(seconds: float | None) -> str:
            if seconds is None:
                return "n/a"
            if seconds < 60:
                return f"{int(seconds)}s ago"
            if seconds < 3600:
                return f"{int(seconds / 60)}m ago"
            return f"{int(seconds / 3600)}h ago"

        jira_age = self.cache.age_seconds("sprint")
        # Use newest repo cache as github age.
        gh_ages = [
            self.cache.age_seconds(repo_cache_key(r))
            for r in self.config.github.repos
        ]
        gh_ages = [a for a in gh_ages if a is not None]
        gh = min(gh_ages) if gh_ages else None
        return f"Jira: {fmt(jira_age)} | GH: {fmt(gh)}"

    # ── command bar handling ──────────────────────────────────

    async def on_input_submitted(self, event):
        if event.input.id != "cmd-input":
            return
        line = event.value
        event.input.value = ""
        self.cmdbar.display = False
        cmd = parse_command(line if line.startswith(":") else f":{line}")
        if cmd is None:
            self.notify(f"unknown command: {line}", severity="warning")
            return
        if cmd.verb == "quit":
            self.exit()
        elif cmd.verb == "refresh":
            await self.action_refresh_all()
        elif cmd.verb == "tab":
            await self.action_switch_tab(cmd.arg)  # type: ignore[arg-type]
        elif cmd.verb == "add":
            await self._add_repo(cmd.arg)  # type: ignore[arg-type]
        elif cmd.verb == "rm":
            self._rm_repo(cmd.arg)  # type: ignore[arg-type]
        elif cmd.verb == "hidden":
            await self.push_screen(HiddenModal(self.hidden_store.all(), self._unhide))

    async def _add_repo(self, repo: str) -> None:
        if repo in self.config.github.repos:
            self.notify(f"already tracking {repo}")
            return
        self.config.github.repos.append(repo)
        save_config(self.config_path, self.config)
        self.github.repos = list(self.config.github.repos)
        await self._refresh_github()
        self._reload_tabs()
        self.notify(f"added {repo}")

    def _rm_repo(self, repo: str) -> None:
        if repo not in self.config.github.repos:
            self.notify(f"{repo} not tracked", severity="warning")
            return
        self.config.github.repos.remove(repo)
        save_config(self.config_path, self.config)
        self.github.repos = list(self.config.github.repos)
        self.cache.delete(repo_cache_key(repo))
        self._reload_tabs()
        self.notify(f"removed {repo}")

    # ── selection / detail ────────────────────────────────────

    def _active_tab_widget(self):
        tabs = self.query_one(TabbedContent)
        active = tabs.active
        pane = tabs.get_pane(active)
        for cls in (SprintTab, EpicsTab, RepoTab):
            try:
                return pane.query_one(cls)
            except Exception:
                continue
        return None

    def _selected_url(self) -> str | None:
        widget = self._active_tab_widget()
        return getattr(widget, "selected_url", lambda: None)()

    async def on_data_table_row_selected(self, event) -> None:
        await self._open_detail_for_current()

    async def on_tree_node_selected(self, event) -> None:
        # Repository tab no longer uses a Tree (RepoTab is a VerticalScroll of
        # cards; see RepoTab.CardActivated). This handler now only serves the
        # Epics tab Tree.
        await self._open_detail_for_current()

    async def on_repo_tab_card_activated(self, event) -> None:
        """RepoTab posts this when Enter activates a PR/issue card."""
        await self._open_detail_for_current()

    async def action_close_detail(self) -> None:
        self.detail.display = False
        self._focus_active_tab_widget()

    async def _open_detail_for_current(self) -> None:
        tabs = self.query_one(TabbedContent)
        active = tabs.active
        widget = self._active_tab_widget()
        if widget is None:
            return
        self.detail.display = True
        # Give the detail pane keyboard focus so its VerticalScroll handles
        # up/down/pageup/pagedown/home/end natively. escape→action_close_detail
        # hides it and refocuses the list.
        self.detail.focus()
        if active == "sprint":
            key = widget.selected_key()
            if not key:
                return
            self.detail.show_loading(key)
            try:
                d = await fetch_ticket_detail(key)
                self.detail.show_jira(d)
            except Exception as e:
                self.detail.show_error(str(e))
        elif active == "epics":
            epic = widget.selected_epic()
            if not epic:
                return
            self.detail.show_loading(epic["key"])
            try:
                d = await fetch_ticket_detail(epic["key"])
                self.detail.show_jira(d)
            except Exception as e:
                self.detail.show_error(str(e))
        elif active == "repository":
            item = widget.selected_item()
            if not item or "kind" not in item:
                return
            kind = item["kind"]
            repo = item["repo"]
            number = item["number"]
            self.detail.show_loading(f"{kind} #{number}")
            try:
                d = (
                    await fetch_pr_detail(repo, number)
                    if kind == "pr"
                    else await fetch_issue_detail(repo, number)
                )
                self.detail.show_github(kind, repo, number, d)
            except Exception as e:
                self.detail.show_error(str(e))


def _viewer_login() -> str:
    """Resolve current `gh` user. Falls back to env GH_USER if `gh` missing or fails."""
    if shutil.which("gh") is None:
        import os
        return os.environ.get("GH_USER", "")
    try:
        out = subprocess.run(
            ["gh", "api", "user", "--jq", ".login"],
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
        return out.stdout.strip()
    except Exception:
        return ""


def _copy_to_clipboard(text: str) -> None:
    for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"]):
        if shutil.which(cmd[0]) is None:
            continue
        try:
            subprocess.run(cmd, input=text.encode(), check=True, timeout=2)
            return
        except Exception:
            continue
