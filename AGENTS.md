# AGENTS.md — command-centre

Guidance for any AI agent resuming work on this project. Read this first.

## What this is

A Python **Textual TUI** dashboard for Canonical Ceph work. Three tabs:

1. **Sprint** — Jira tickets in the active sprint, `assignee = currentUser()`.
2. **Epics** — Jira epics owned by the user, with child-ticket progress.
3. **Repository** — open GitHub PRs + Issues per tracked repo, grouped by repo.

Read-only. On-demand refresh (no polling, no daemon, no web UI).

## Design + plan docs (NOT in this repo)

The spec and the implementation plan live in the user's Obsidian vault, not in git:

- Spec: `~/vaults/claude/command-centre/2026-05-28-dashboard-tui-design.md`
- Plan: `~/vaults/claude/command-centre/2026-05-28-dashboard-implementation-plan.md`

Both have YAML frontmatter (`project: command-centre`, `cwd`, `status`). Read them structured — frontmatter + headings — not wholesale.

## Stack

| Concern | Choice |
|---|---|
| TUI | Textual ≥0.80 |
| Jira | `httpx` async → REST v3. Creds from `~/.config/jira-env.sh` (`JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`). |
| GitHub | `gh` CLI via `asyncio.create_subprocess_exec` (reuses existing `gh auth`). |
| Cache | JSON files under `~/.cache/command-centre/`. |
| Config | YAML at `~/.config/command-centre/config.yaml` (ruamel.yaml, comments preserved). |
| Pkg mgmt | `uv` |
| Python | 3.12+ |

## Layout

```
src/command_centre/
  __main__.py          # `python -m command_centre` → DashboardApp().run()
  app.py               # Textual App: tabs, bindings, refresh, cmdbar, selection→detail
  config.py            # YAML load/save + validation (Config/JiraConfig/GithubConfig/UiConfig)
  cache.py             # Cache: JSON per key, atomic write, age_seconds
  models.py            # dataclasses SprintTicket/Epic/PR/Issue/Repo + to_dict/from_dict
  keys.py              # BINDINGS list
  sources/
    __init__.py        # Source protocol
    jira.py            # JiraCreds, resolve_field_ids, JiraSource.fetch_sprint/fetch_epics
    github.py          # GithubSource.fetch (per-repo gh subprocess), repo_cache_key
  detail/
    jira_fetcher.py    # fetch_ticket_detail (description + 5 comments, ADF flatten)
    github_fetcher.py  # fetch_pr_detail / fetch_issue_detail
  widgets/
    sprint_tab.py      # SprintTab (DataTable)
    epics_tab.py       # EpicsTab (Tree)
    repo_tab.py        # RepoTab (Tree grouped by repo)
    cmdbar.py          # CommandBar + parse_command
    detail.py          # DetailPane (show_jira / show_github / show_loading / show_error)
tests/                 # pytest + pytest-asyncio + respx + pytest-textual-snapshot
```

## Run

```bash
uv run command-centre
```

Needs: `gh auth status` green; `~/.config/command-centre/config.yaml` (copy `config.example.yaml`) with a `jira.auth` block (`base_url` / `email` / `token`, or `token_command`). Env vars `JIRA_BASE_URL` / `JIRA_EMAIL` / `JIRA_API_TOKEN` still override config per-field if set, so the old `source ~/.config/jira-env.sh &&` flow keeps working — but it's no longer required. The TUI is interactive — to smoke-test from an agent, launch it backgrounded and read the rendered ANSI from the task output file, then stop the task. Do not expect to drive keystrokes headlessly outside `pilot` tests.

## Test

```bash
uv run pytest -v
```

42 tests, all mocked (no live API). respx mocks Jira REST; `unittest.mock.patch` on `asyncio.create_subprocess_exec` mocks `gh`. Textual widgets tested via `app.run_test()` + `pilot`.

**TDD is the workflow.** Test first → red → implement → green → commit. Each commit is one logical step.

## Conventions

- Commit with `git commit -s` (signoff). **GPG signing is enabled globally** — do not pass `--no-gpg-sign` / `--no-verify`. If signing fails, surface it; don't bypass.
- Conventional Commits: `feat(scope):`, `fix(scope):`, `docs:`, `test:`.
- Sources write to cache and return the parsed payload. Widgets render from cache payloads (plain dicts, not dataclasses on the read path).
- Errors from refresh are surfaced via `self.notify(...)`, never crash the UI. `gh` per-repo errors captured into the repo payload's `error` key.
- `repo_cache_key("owner/name")` → `"repos/owner__name"`. Used consistently across app/cache/footer.

## Runtime config (current user setup)

`~/.config/command-centre/config.yaml` is set to: project `CEPH`, board `510` (Ceph Sprint board; Scrum=834, Epics=235), repos microceph / charm-microceph / ceph-containers / ceph-charms. `:add <owner/repo>` / `:rm` mutate this file in-app.

## Known follow-ups (not done)

1. **Story Points show `—`.** `resolve_field_ids` matches `name == "story points"` exactly. CEPH tenant likely names it differently (e.g. "Story point estimate"). Relax to `name.startswith("story point")` or make the field name configurable.
2. **GitHub `involves:@me` is broad** (pulls everything you're tagged on — 30+ issues on microceph). Consider splitting `author:@me` + `assignee:@me`, or filtering.
3. **Jira sprint uses Agile API** (`/rest/agile/1.0/...`) — still live. Epics migrated to `/rest/api/3/search/jql` (old `/search` returns 410 Gone). If Agile endpoints get deprecated, sprint fetch needs the same treatment.
4. **Detail pane on Repository tab repo-group rows** is a no-op by design (only PR/Issue leaves carry `kind`).
```
