# Command Centre

Terminal dashboard for Canonical Ceph work. Three tabs: active Jira sprint, owned epics, GitHub PRs/Issues per repo.

## Setup

1. Install [`uv`](https://github.com/astral-sh/uv) and [`gh`](https://cli.github.com/). Make sure `gh auth status` is green.
2. Create `~/.config/jira-env.sh` with `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` (chmod 600).
3. `cp config.example.yaml ~/.config/command-centre/config.yaml` and edit `board_id`, `project_key`, `github.repos`.
4. `uv sync`
5. `uv run command-centre`

Keys: `1/2/3` to switch tabs, `r` to refresh, `Enter` to expand, `:` for command bar, `q` to quit.
