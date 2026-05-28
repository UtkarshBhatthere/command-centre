# Command Centre — Dashboard TUI

**Status:** Design approved (brainstorm)
**Date:** 2026-05-28
**Project root:** `~/projects/command-centre` (freshly emptied; prior Rust codebase removed)

## Goal

Single Terminal UI that, on launch, shows the user's current Canonical Ceph work across three tabs:

1. **Sprint** — Jira tickets in the active sprint assigned to the user.
2. **Epics** — Jira epics owned by the user, one line per epic with child-ticket progress.
3. **Repository** — Open GitHub PRs + Issues, grouped by repo, for a user-managed list of repos.

Refresh is **on-demand** via keypress. No background polling. No web UI. No multi-user concerns.

## Non-goals (v1)

- Writing back to Jira / GitHub from the dashboard. Read-only.
- Cross-project Claude worknote aggregation (deferred — Obsidian already covers this).
- Local-repo git-state view.
- Auth flows beyond the existing token files.
- Notifications, scheduling, daemons, sync.

## Stack

| Concern | Choice | Reason |
|---|---|---|
| TUI framework | [Textual](https://textual.textualize.io/) | Async-native, built-in Tabs / DataTable / Tree, expandable rows fit "Enter to expand". |
| Async HTTP | `httpx` (Jira only) | Async, retries, timeouts. Only needed for Jira REST. |
| GitHub | `gh` CLI via `asyncio.create_subprocess_exec` | Reuses existing auth, no PAT to manage, `gh ... --json` returns parseable data. |
| Jira | Direct REST v3 with creds from `~/.config/jira-env.sh` | The `jira` skill is a doc, not a programmatic API. We reuse its credential file and call REST directly. |
| Cache | JSON files under `~/.cache/command-centre/` | One file per source. Human-readable, no schema, instant launch. |
| Config | YAML at `~/.config/command-centre/config.yaml` | Hand-editable; in-app `:add` / `:rm` round-trips through `ruamel.yaml` to preserve comments. |
| Package mgmt | `uv` | Lockfile + fast installs; already used elsewhere. |
| Python | 3.12+ | Match system. |

## Project layout

```
~/projects/command-centre/
  pyproject.toml
  uv.lock
  README.md
  config.example.yaml
  docs/
    specs/
      2026-05-28-dashboard-tui-design.md   # this file
  src/
    command_centre/
      __init__.py
      __main__.py            # `python -m command_centre`
      app.py                 # Textual App, tabs, key bindings, command bar wiring
      config.py              # YAML load/save (ruamel.yaml), schema validation
      cache.py               # JSON read/write, per-source files, stale detection
      keys.py                # Key bindings table
      sources/
        __init__.py          # `Source` protocol: async fetch() -> dict
        jira.py              # Sprint + Epics fetch via REST v3
        github.py            # Per-repo PRs + Issues via `gh` subprocess
      models.py              # Dataclasses: SprintTicket, Epic, Repo, PR, Issue
      widgets/
        sprint_tab.py        # DataTable + detail pane
        epics_tab.py         # Tree, expand on Enter
        repo_tab.py          # Tree grouped by repo, expand on Enter
        cmdbar.py            # `:` command bar (vim-style)
        detail.py            # Right-pane / inline detail renderer
      detail/
        jira_fetcher.py      # Fetch description + comments + status for a ticket
        github_fetcher.py    # Fetch PR body + reviews + Issue body via `gh`
  tests/
    test_config.py
    test_cache.py
    test_sources_jira.py     # mocked REST responses
    test_sources_github.py   # mocked `gh` subprocess
```

## Config schema

`~/.config/command-centre/config.yaml`

```yaml
jira:
  # Credentials sourced from ~/.config/jira-env.sh (JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN).
  # No secrets in this file.
  project_key: CEPH
  board_id: 1234        # Scrum board id; used to resolve active sprint via /agile/1.0/board/{id}/sprint?state=active
  epics_jql: 'project = CEPH AND issuetype = Epic AND assignee = currentUser() AND statusCategory != Done'
  # Sprint tickets are derived strictly from the active sprint + assignee = currentUser().

github:
  repos:
    - canonical/microceph
    - canonical/ceph-csi-operator
    - canonical/charm-microceph
  # Mutable from in-app `:add <owner/repo|url>` and `:rm <owner/repo>`.
  # `gh` must be installed and authed (`gh auth status`).

ui:
  default_tab: sprint     # sprint | epics | repository
  detail_pane: right      # right | bottom | overlay
  refresh_key: r
  quit_key: q
```

Validation on load: required keys present, `board_id` is int, `repos` entries match `^[^/]+/[^/]+$`. On failure, print error and exit non-zero.

## Cache schema

`~/.cache/command-centre/`

```
sprint.json            # {"fetched_at": iso8601, "active_sprint_id": int, "tickets": [SprintTicket, ...]}
epics.json             # {"fetched_at": iso8601, "epics": [Epic, ...]}
repos/
  canonical__microceph.json          # {"fetched_at": iso8601, "prs": [...], "issues": [...]}
  canonical__ceph-csi-operator.json
  ...
detail/
  jira/CEPH-1234.json   # cached on first inline-expand; invalidated on refresh
  gh/canonical__microceph/pr-421.json
```

Cache is the source of truth for rendering. Refresh = refetch → overwrite → re-render. Stale-cache age is shown in the footer ("Jira: 3m ago | GH: 8m ago").

## Data models (dataclasses)

```python
@dataclass
class SprintTicket:
    key: str               # CEPH-1234
    summary: str
    status: str            # "In Progress"
    status_category: str   # "indeterminate" | "done" | "new"
    priority: str
    story_points: float | None
    epic_key: str | None
    url: str

@dataclass
class Epic:
    key: str
    summary: str
    status: str
    children_total: int
    children_done: int
    url: str

@dataclass
class PR:
    number: int
    title: str
    state: str             # "OPEN"
    is_draft: bool
    author: str
    role: str              # "author" | "reviewer"
    review_decision: str | None
    url: str

@dataclass
class Issue:
    number: int
    title: str
    state: str
    role: str              # "author" | "assignee" | "mentioned"
    url: str

@dataclass
class Repo:
    name: str              # "canonical/microceph"
    prs: list[PR]
    issues: list[Issue]
```

## Source contracts

```python
class Source(Protocol):
    name: str
    async def fetch(self, config: Config) -> dict: ...      # writes to cache, returns parsed payload
    def load_cached(self) -> dict | None: ...               # reads JSON from disk, returns None if missing
```

### Jira source

- **Active sprint resolution:** `GET /rest/agile/1.0/board/{board_id}/sprint?state=active` → take first.
- **Sprint tickets:** `GET /rest/agile/1.0/sprint/{sprint_id}/issue?jql=assignee = currentUser()&fields=summary,status,priority,customfield_10016,customfield_10014` (story points + epic-link field IDs are tenant-specific; resolve once per session via `/rest/api/3/field` and cache mapping under `~/.cache/command-centre/jira_fields.json`).
- **Epics:** `GET /rest/api/3/search` with `epics_jql` and `fields=summary,status`. For each epic, second call: `GET /rest/api/3/search?jql=parent={key}&fields=status` → compute `children_total` / `children_done` (status category `done`).
- All calls use `httpx.AsyncClient` with timeout=15s, basic auth from env.

### GitHub source

For each `owner/repo` in config:

```bash
gh pr list --repo {repo} \
  --search "involves:@me state:open" \
  --json number,title,isDraft,author,reviewDecision,url

gh issue list --repo {repo} \
  --search "involves:@me state:open" \
  --json number,title,author,assignees,url
```

Run all repos concurrently via `asyncio.gather`. Each subprocess captures stdout, parses JSON, builds `PR` / `Issue` lists. `role` derived: `author == @me` → "author", in `assignees` → "assignee", else "reviewer" / "mentioned".

## UI layout

```
┌ Command Centre ─────────────────────────────────────────────┐
│ [Sprint] [Epics] [Repository]                  r=refresh q=quit │
├─────────────────────────────────────────────────────────────┤
│ ▾ Active Sprint: "CEPH Sprint 47" (ends 2026-06-05)         │
│   CEPH-1234  In Progress  H  3pt  microceph crashloop on... │
│   CEPH-1240  In Review    M  2pt  csi snapshot edge case... │
│   CEPH-1255  To Do        H  5pt  charm upgrade path...     │
│   ...                                                       │
├─────────────────────────────────────────────────────────────┤
│ Detail: CEPH-1234                                           │
│   Status: In Progress       Assignee: utkarsh.bhatt         │
│   Epic: CEPH-1100 26.10 CSI scaling                         │
│   ──────                                                    │
│   Description: ...                                          │
│   Comments (3): ...                                         │
└─ Jira: 3m ago | GH: 8m ago ─────────────────────────────────┘
```

- Top: Tabs widget.
- Middle: scrollable DataTable / Tree for the active tab.
- Bottom (default): detail pane that activates on `Enter`. Toggleable via `ui.detail_pane`.
- Footer: cache age per source, status messages, command-bar input on `:`.

### Per-tab specifics

**Sprint tab.** `DataTable`: key, status, priority, points, summary. Sort: status (In Progress first), then priority. `Enter` fetches description + last 5 comments → detail pane.

**Epics tab.** `Tree` root: "Epics (N)". Children: one row per epic showing `key  summary  status  done/total`. `Enter` expands to show child tickets inline (status + summary) — second call to Jira `parent = KEY`.

**Repository tab.** `Tree` root, children = repos. Each repo node shows `name  (P PRs, I issues)`. Expanded: PR sub-list (status icon, number, title, role) then Issue sub-list. `Enter` on PR/Issue fetches body + status checks (for PR) into detail pane.

## Key bindings

| Key | Action |
|---|---|
| `Tab` / `Shift-Tab` | Cycle tabs |
| `1` / `2` / `3` | Jump to Sprint / Epics / Repository |
| `j` / `k` or `↓` / `↑` | Move selection |
| `Enter` | Expand / show detail |
| `o` | `xdg-open` selected URL |
| `y` | Copy selected key/URL to clipboard (`wl-copy` then `xclip` fallback) |
| `r` | Refresh all sources |
| `R` | Refresh current tab's source only |
| `:` | Open command bar |
| `q` / `Ctrl-C` | Quit |

## Command bar

Vim-style `:` prompt. Commands:

- `:add <owner/repo>` or `:add <github-url>` — parse to `owner/repo`, append to `github.repos`, write YAML, fetch that repo.
- `:rm <owner/repo>` — remove from config, drop cache file, re-render.
- `:refresh` — same as `r`.
- `:tab sprint|epics|repository` — switch tab.
- `:q` — quit.

Unknown command: footer error, no-op.

## Error handling

- **Missing `~/.config/jira-env.sh`** → on launch, print path + instructions, exit 1.
- **`gh` not installed or not authed** → repo tab shows error banner per repo; other tabs work.
- **Jira 401 / 403** → footer error, keep cached data visible.
- **Network timeout** → mark source as "stale (fetch failed N ago)" in footer, retain cache.
- **Empty active sprint** → Sprint tab shows "No active sprint for board {id}".
- **Field mapping miss (story points / epic link)** → render `—`, log to `~/.cache/command-centre/log.txt`.

No retries inside a single refresh — failure is surfaced, user hits `r` to try again.

## Testing

- `pytest` + `pytest-asyncio`.
- `test_config.py` — load/save YAML, validation.
- `test_cache.py` — write/read JSON, missing file returns `None`, atomic write via tempfile + rename.
- `test_sources_jira.py` — mock `httpx.AsyncClient` with `respx`; assert request URLs + parsing of fixture responses.
- `test_sources_github.py` — mock `asyncio.create_subprocess_exec` returning canned JSON; assert role derivation.
- Textual widget tests via `pytest-textual-snapshot` for rendered output of each tab against a seeded cache.

No live API calls in tests.

## Open follow-ups (post-v1)

- Local-repo git-state pane (`~/projects/*` branch + dirty/unpushed).
- Cross-project Claude worknote aggregation.
- Notifications when PR review requested.
- Sprint history / velocity view.
- MCP server exposing dashboard state to Claude Code.
