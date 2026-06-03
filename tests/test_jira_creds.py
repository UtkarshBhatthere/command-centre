"""Credential resolution for Jira: config `jira.auth` block + env override.

Precedence per field: env var > jira.auth block. The token also resolves via
`token_command` (run a shell cmd, take stdout) when no env/inline token. The
goal: `uv run command-centre` works with creds in config.yaml — no manual
`source jira-env.sh` — while the env-var flow keeps working unchanged.
"""

from __future__ import annotations

import pytest

from command_centre.config import JiraAuthConfig
from command_centre.sources.jira import JiraCreds, JiraError


@pytest.fixture(autouse=True)
def _clear_jira_env(monkeypatch):
    for k in ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN"):
        monkeypatch.delenv(k, raising=False)


def _auth(**kw) -> JiraAuthConfig:
    base = dict(base_url="https://w.atlassian.net", email="me@x.com", token="t", token_command=None)
    base.update(kw)
    return JiraAuthConfig(**base)


def test_resolve_from_config_inline_token():
    creds = JiraCreds.resolve(_auth())
    assert creds.base_url == "https://w.atlassian.net"
    assert creds.email == "me@x.com"
    assert creds.token == "t"


def test_env_overrides_each_field(monkeypatch):
    monkeypatch.setenv("JIRA_BASE_URL", "https://env.atlassian.net")
    monkeypatch.setenv("JIRA_EMAIL", "env@x.com")
    monkeypatch.setenv("JIRA_API_TOKEN", "env-tok")
    creds = JiraCreds.resolve(_auth())
    assert creds.base_url == "https://env.atlassian.net"
    assert creds.email == "env@x.com"
    assert creds.token == "env-tok"


def test_env_partial_fills_rest_from_config(monkeypatch):
    # Only the token comes from env; base_url/email from config.
    monkeypatch.setenv("JIRA_API_TOKEN", "env-tok")
    creds = JiraCreds.resolve(_auth())
    assert creds.base_url == "https://w.atlassian.net"
    assert creds.email == "me@x.com"
    assert creds.token == "env-tok"


def test_base_url_trailing_slash_stripped():
    creds = JiraCreds.resolve(_auth(base_url="https://w.atlassian.net/"))
    assert creds.base_url == "https://w.atlassian.net"


def test_token_command_runs_and_strips(monkeypatch):
    creds = JiraCreds.resolve(
        _auth(token=None, token_command="printf '  cmd-token\\n'")
    )
    assert creds.token == "cmd-token"


def test_env_token_beats_token_command(monkeypatch):
    monkeypatch.setenv("JIRA_API_TOKEN", "env-tok")
    creds = JiraCreds.resolve(_auth(token=None, token_command="echo cmd-token"))
    assert creds.token == "env-tok"


def test_inline_token_beats_token_command():
    # Both present → inline token wins (no subprocess run).
    creds = JiraCreds.resolve(_auth(token="inline", token_command="echo cmd"))
    assert creds.token == "inline"


def test_missing_everything_errors_naming_config():
    with pytest.raises(JiraError, match="jira.auth"):
        JiraCreds.resolve(None)


def test_missing_token_with_no_command_errors():
    with pytest.raises(JiraError, match="token"):
        JiraCreds.resolve(_auth(token=None, token_command=None))


def test_token_command_failure_errors(monkeypatch):
    with pytest.raises(JiraError, match="token_command"):
        JiraCreds.resolve(_auth(token=None, token_command="false"))


def test_from_env_still_works(monkeypatch):
    # Back-compat: the old env-only path with no config still resolves.
    monkeypatch.setenv("JIRA_BASE_URL", "https://env.atlassian.net")
    monkeypatch.setenv("JIRA_EMAIL", "env@x.com")
    monkeypatch.setenv("JIRA_API_TOKEN", "env-tok")
    creds = JiraCreds.resolve(None)
    assert creds.base_url == "https://env.atlassian.net"
    assert creds.token == "env-tok"
