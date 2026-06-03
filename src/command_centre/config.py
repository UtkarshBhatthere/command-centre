from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from ruamel.yaml import YAML

_REPO_RE = re.compile(r"^[^/\s]+/[^/\s]+$")
_VALID_TABS = {"sprint", "epics", "repository"}
_VALID_PANES = {"right", "bottom", "overlay"}


class ConfigError(Exception):
    pass


@dataclass
class JiraAuthConfig:
    """Jira credentials sourced from config.yaml (env vars still override).

    `token` is the literal API token; `token_command` is a shell command whose
    stdout is the token (for secret stores like `pass`/`secret-tool`). At most
    one is needed — env > token_command > token is resolved in JiraCreds.
    """

    base_url: str | None = None
    email: str | None = None
    token: str | None = None
    token_command: str | None = None


@dataclass
class JiraConfig:
    project_key: str
    board_id: int
    epics_jql: str
    auth: JiraAuthConfig | None = None


@dataclass
class GithubConfig:
    repos: list[str] = field(default_factory=list)


@dataclass
class UiConfig:
    default_tab: str = "sprint"
    detail_pane: str = "right"
    refresh_key: str = "r"
    quit_key: str = "q"


@dataclass
class Config:
    jira: JiraConfig
    github: GithubConfig
    ui: UiConfig


def _yaml() -> YAML:
    y = YAML()
    y.preserve_quotes = True
    return y


def load_config(path: Path) -> Config:
    if not path.exists():
        raise ConfigError(f"config not found at {path}")
    raw = _yaml().load(path.read_text())
    return _validate(raw)


def save_config(path: Path, cfg: Config) -> None:
    y = _yaml()
    raw = y.load(path.read_text()) if path.exists() else {}
    raw.setdefault("github", {})
    raw["github"]["repos"] = list(cfg.github.repos)
    with path.open("w") as f:
        y.dump(raw, f)


def _validate(raw: dict) -> Config:
    if not isinstance(raw, dict):
        raise ConfigError("config root must be a mapping")

    jira_raw = raw.get("jira", {})
    if not isinstance(jira_raw.get("board_id"), int):
        raise ConfigError("jira.board_id must be int")
    if not isinstance(jira_raw.get("project_key"), str):
        raise ConfigError("jira.project_key must be string")
    if not isinstance(jira_raw.get("epics_jql"), str):
        raise ConfigError("jira.epics_jql must be string")
    auth_raw = jira_raw.get("auth")
    auth = None
    if auth_raw is not None:
        if not isinstance(auth_raw, dict):
            raise ConfigError("jira.auth must be a mapping")
        auth = JiraAuthConfig(
            base_url=auth_raw.get("base_url"),
            email=auth_raw.get("email"),
            token=auth_raw.get("token"),
            token_command=auth_raw.get("token_command"),
        )
    jira = JiraConfig(
        project_key=jira_raw["project_key"],
        board_id=jira_raw["board_id"],
        epics_jql=jira_raw["epics_jql"],
        auth=auth,
    )

    gh_raw = raw.get("github", {})
    repos = list(gh_raw.get("repos", []))
    for r in repos:
        if not isinstance(r, str) or not _REPO_RE.match(r):
            raise ConfigError(f"invalid repo format: {r!r} (expected owner/name)")
    github = GithubConfig(repos=repos)

    ui_raw = raw.get("ui", {})
    default_tab = ui_raw.get("default_tab", "sprint")
    detail_pane = ui_raw.get("detail_pane", "right")
    if default_tab not in _VALID_TABS:
        raise ConfigError(f"ui.default_tab must be one of {sorted(_VALID_TABS)}")
    if detail_pane not in _VALID_PANES:
        raise ConfigError(f"ui.detail_pane must be one of {sorted(_VALID_PANES)}")
    ui = UiConfig(
        default_tab=default_tab,
        detail_pane=detail_pane,
        refresh_key=ui_raw.get("refresh_key", "r"),
        quit_key=ui_raw.get("quit_key", "q"),
    )

    return Config(jira=jira, github=github, ui=ui)
