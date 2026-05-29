# Command Centre

Terminal dashboard for Canonical Ceph work. Three tabs: active Jira sprint, owned epics, GitHub PRs/Issues per repo.

## Setup

1. Install [`uv`](https://github.com/astral-sh/uv) and [`gh`](https://cli.github.com/). Make sure `gh auth status` is green.
2. Create `~/.config/jira-env.sh` with the following (chmod 600):
   ```sh
   export JIRA_BASE_URL=https://warthogs.atlassian.net
   export JIRA_EMAIL=your.email@canonical.com
   export JIRA_API_TOKEN=...
   ```
3. `cp config.example.yaml ~/.config/command-centre/config.yaml` and edit:
   - `jira.project_key` — e.g. `CEPH`
   - `jira.board_id` — find in your Jira board URL (`/boards/NNNN`). Must be the Scrum/Sprint board (not the Epics board).
   - `jira.epics_jql` — defaults to "your active epics" (adjust if you want a different view).
   - `github.repos` — list of `owner/repo` pairs.
4. `uv sync`
5. `source ~/.config/jira-env.sh && uv run command-centre`

## Keys

| Key | Action |
|---|---|
| `1` / `2` / `3` | Switch to Sprint / Epics / Repository tab |
| `↑` / `↓` | Move selection |
| `Enter` | Show detail (description + comments for Jira; body + checks/reviews for GitHub) |
| `r` | Refresh all sources |
| `R` | Refresh current tab's source only |
| `o` | Open selected URL in browser (`xdg-open`) |
| `y` | Copy selected URL to clipboard (`wl-copy` → `xclip` fallback) |
| `:` | Open command bar (vim-style) |
| `q` / `Ctrl-C` | Quit |

## Command bar (`:`)

- `:add canonical/microceph` — track a new repo (URL also accepted: `:add https://github.com/canonical/microceph`)
- `:rm canonical/microceph` — stop tracking a repo (drops its cache)
- `:refresh` — same as `r`
- `:tab sprint|epics|repository` — switch tab
- `:q` / `:quit` — quit

`:add` / `:rm` persist to `~/.config/command-centre/config.yaml` (comments preserved via ruamel.yaml).

## Sample layout

```
┌ DashboardApp ─────────────────────────────────────────────────────┐
│ [Sprint]  Epics  Repository                                        │
├────────────────────────────────────────────────────────────────────┤
│ Active Sprint: Pulse 2026.11                                       │
│  Key       Status     Pri    SP   Summary                          │
│  CEPH-1798 In Review  Medium  —   Patch Go stdlib + go-jose CVEs…  │
│  CEPH-1785 Untriaged  Medium  —   FDE Ext. Key Mgmt: create spec   │
├────────────────────────────────────────────────────────────────────┤
│ Select a row and press Enter for detail.                           │
└─ Jira: 3m ago | GH: 8m ago ────────────────────────────────────────┘
```

## Data sources

- **Jira**: REST v3. Sprint = `assignee = currentUser()` on the active sprint of `board_id`. Epics = `epics_jql` (configurable). Both calls cached as JSON under `~/.cache/command-centre/`.
- **GitHub**: `gh pr list --search "involves:@me state:open"` + `gh issue list ...` per tracked repo. Runs concurrently across repos. Roles: PR author/reviewer; Issue author/assignee/mentioned.

## Refreshing

On-demand only. `r` refetches all sources; `R` refetches the active tab's source. No background polling. Footer shows freshness per source (`Jira: 3m ago | GH: 8m ago`).

## Cache

JSON files under `~/.cache/command-centre/`:
- `sprint.json`, `epics.json` — Jira
- `repos/<owner>__<name>.json` — GitHub per repo
- `detail/...` — lazy per-row detail (populated on Enter)

Safe to delete; next launch will show an empty UI until you hit `r`.

## Tests

```bash
uv run pytest -v
```

40 unit tests cover models, cache, config, sources (Jira + GitHub mocked), widgets (Textual snapshot), command bar parser, and app smoke (boot + tab switching).
