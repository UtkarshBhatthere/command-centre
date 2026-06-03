# Command Centre

A terminal dashboard for your Canonical Ceph work. One screen, three tabs:
your active **Jira sprint** tickets, the **epics** you own with roadmap
progress, and the open **GitHub PRs & issues** across the repos you track —
with at-a-glance review signals so you can see what needs attention without
opening a browser.

It is **read-only** and refreshes **on demand** (no background polling, no
daemon, no web server). Data is cached locally so it opens instantly and works
offline against the last refresh.

---

## Install & first run

You need [`uv`](https://github.com/astral-sh/uv) and the GitHub CLI
[`gh`](https://cli.github.com/), already authenticated (`gh auth status` green).

**1. Config** — copy the example and edit it:

```sh
mkdir -p ~/.config/command-centre
cp config.example.yaml ~/.config/command-centre/config.yaml
```

| Key | What to set it to |
|---|---|
| `jira.project_key` | Your project, e.g. `CEPH`. |
| `jira.board_id` | The number in your Jira board URL (`/boards/NNNN`). Must be the **Scrum / Sprint** board, not the Epics board. |
| `jira.epics_jql` | JQL for the Epics tab. Default: your own non-done epics. |
| `jira.auth` | Your Jira credentials — see below. |
| `github.repos` | List of `owner/repo` you want to track. You can also add/remove these live with `:add` / `:rm`. |
| `ui.default_tab` | Which tab opens on launch: `sprint`, `epics`, or `repository`. |

> The `ui.detail_pane`, `ui.refresh_key`, and `ui.quit_key` keys are reserved
> but not yet wired up — the detail pane is always the right-side panel and the
> keys are fixed (see the Keys table). Leave them at their defaults.

**2. Jira credentials** — put them in the `jira.auth` block of the config:

```yaml
jira:
  # ...
  auth:
    base_url: https://warthogs.atlassian.net
    email: your.email@canonical.com
    token: <your API token>   # https://id.atlassian.com/manage-profile/security/api-tokens
    # token_command: pass show jira/api-token   # …or fetch it from a secret store
```

If you put the token inline, **`chmod 600 ~/.config/command-centre/config.yaml`** —
it holds a secret. To keep the token out of the file, use `token_command`
instead (any command whose stdout is the token).

> **Environment variables override the config.** If `JIRA_BASE_URL` /
> `JIRA_EMAIL` / `JIRA_API_TOKEN` are set in your shell (e.g. you
> `source ~/.config/jira-env.sh`), those win — so an existing sourced-env
> setup keeps working unchanged, and you can leave `jira.auth` out entirely.

**3. Run:**

```sh
uv run command-centre
```

On first launch the tabs are empty until you refresh — press **`r`**.

---

## The three tabs

Switch tabs with **`1`** (Sprint), **`2`** (Epics), **`3`** (Repository).
Move the selection with **`↑` / `↓`**. Press **`Enter`** to open the detail
panel for the selected item, **`Esc`** to close it.

### 1 · Sprint

The tickets assigned to you in the active sprint of your configured board.

```
 Active Sprint: Pulse 2026.11
 Key        Status       Pri     SP  Summary
 CEPH-1785  In Progress  Medium  —   FDE Ext. Key Mgmt: create spec
 CEPH-1798  In Review    Medium  —   Patch Go stdlib + go-jose CVEs reachable from microceph…
```

`Enter` opens the ticket's description + latest comments in the detail panel.
(`SP` shows `—` when the project's Story-Points field isn't resolved.)

### 2 · Epics

The epics you own (per `jira.epics_jql`), each with a child-completion bar.

```
 ▼ Epics (8)
 ├── ▶ CEPH-1240  MicroCeph - Enable SMB Gateway  [Triaged]      ░░░░░░░░░░ 0% (0/4)
 └── ▶ CEPH-710   RGW-Multi-Site Management       [Untriaged]    ██████████ 100% (1/1)
```

A bar of `█`/`░` shows progress; `—` means the epic has no children. `Enter`
opens the epic's detail.

### 3 · Repository

Open PRs and issues grouped by repo. Each repo is a **collapsible section**.
When **collapsed**, the header carries rollup badges so you can scan all repos
at once:

```
 ▸ canonical/microceph        ●1 ready  ⚠2 action   ·12 PR ·14 iss
 ▸ canonical/charm-microceph  ●1 ready  ⚠1 action   ·9 PR ·5 iss
 ▸ canonical/ceph-containers                        ·1 PR ·1 iss
```

Press **`Enter`** on a repo header to expand it into a stack of full **PR
cards** (and compact issue rows beneath). Press `Enter` again to collapse.

---

## Reading the Repository cards

Each PR is a five-line card packed with everything the dashboard already
fetched — no extra round-trips:

```
 ┌──────────────────────────────────────────────────────────────────────┐
 │ ● #748  fix: purgeOSD retries on any transient failure, not just …    │  ← state glyph · number · title
 │ UtkarshBhatthere · opened 3d ago · updated 2d ago · +37/−17 ·2 files  │  ← author · age · diff size
 │ CI ✓ passing   ·   reviews: copilot-pull-request-reviewer · commented │  ← CI state · reviewer states
 │ ⬆ 3 comments · last: alice, 5h ago                                    │  ← activity (or "no comments")
 │ labels: area/rbd    branch: fix/osd-purge-retry                       │  ← labels · branch
 └──────────────────────────────────────────────────────────────────────┘
```

Lines that don't fit the card width are **truncated with `…`**, never wrapped,
so every card stays exactly five lines. Open the detail panel (`Enter`) for the
full title, description, comments, and checks.

**State glyph** (leads the title, colour-coded):

| Glyph | Colour | Meaning |
|---|---|---|
| `●` | green | **ready** — CI green, not a draft |
| `⚠` | yellow | **action** — changes requested, or a review is requested of you |
| `…` | dim | **running** — CI in progress |
| `✗` | red | **failing** — CI failing |
| `○` | dim | **draft / open** — draft PR (whole card dimmed), or open with no signal |

A failing PR outranks an action PR for the glyph; a draft always shows `○`
regardless of CI (the CI state still appears on the status line). A
`⚠ conflict` token is added to the status line when the branch can't merge.

**Rollup badges** on a collapsed repo header (zero counts are omitted):

| Badge | Meaning |
|---|---|
| `●N ready` (green) | N PRs ready |
| `⬆N new` (cyan) | N PRs with new comments since your last refresh |
| `⚠N action` (yellow) | N PRs needing action |
| `·N PR ·N iss` (dim) | totals, always shown |

Issues appear as compact one-line rows under the PR cards (`Iss #97  title  [role]`).

---

## Keys

| Key | Action |
|---|---|
| `1` / `2` / `3` | Switch to Sprint / Epics / Repository |
| `↑` / `↓` | Move the selection |
| `Enter` | Open detail for the selected item — or expand/collapse a repo header |
| `Esc` | Close the detail panel |
| `r` | Refresh **all** sources |
| `R` | Refresh the **current tab's** source only |
| `h` | Hide the selected item (see Hiding items) |
| `o` | Open the selected item's URL in your browser |
| `y` | Copy the selected item's URL to the clipboard |
| `:` | Open the command bar |
| `q` / `Ctrl-C` | Quit |

When the detail panel is focused (it takes focus when you press `Enter`), the
usual scroll keys work inside it: `↑`/`↓`, `PageUp`/`PageDown`, `Home`/`End`.

---

## Command bar (`:`)

Press `:` to open a vim-style command line:

| Command | Effect |
|---|---|
| `:add owner/repo` | Track a new repo (a full `https://github.com/owner/repo` URL is also accepted). Refreshes it and saves to config. |
| `:rm owner/repo` | Stop tracking a repo and drop its cache. |
| `:refresh` | Same as `r`. |
| `:tab sprint\|epics\|repository` | Switch tab. |
| `:hidden` | Open the hidden-items list (Enter to unhide, Esc to close). |
| `:q` / `:quit` | Quit. |

`:add` / `:rm` rewrite `~/.config/command-centre/config.yaml` in place,
preserving your comments and formatting. An unrecognised command is reported
and ignored.

---

## Hiding items

Press **`h`** to hide the selected ticket, epic, PR, or issue — it disappears
from its tab and the repo rollups recompute without it. Hidden items persist to
`~/.config/command-centre/hidden.yaml`, keyed stably across types:

- Jira: the issue key (`CEPH-1798`)
- GitHub: `owner/repo#pr#NNN` or `owner/repo#issue#NNN`

Run `:hidden` to see the list and **`Enter`** on an entry to unhide it.

---

## Refresh & freshness

Refreshing is always on demand:

- **`r`** refetches everything (Jira sprint + epics, and every tracked repo
  concurrently).
- **`R`** refetches only the active tab's source (Jira if you're on
  Sprint/Epics, GitHub if you're on Repository).

The status line shows how stale each source is, e.g. `Jira: 3m ago | GH: 8m ago`.
Refresh errors are surfaced as notifications and never crash the UI; a per-repo
`gh` failure is shown inline on that repo's header (`[ERROR: …]`).

---

## Data sources

- **Jira** — REST v3 over `httpx`. Sprint = your assigned tickets on the active
  sprint of `board_id` (via the Agile API). Epics = your `epics_jql`. Detail
  (description + latest comments) is fetched live when you press `Enter`.
- **GitHub** — the `gh` CLI (reusing your `gh auth`). One `gh pr list` and one
  `gh issue list` per repo, searched with `involves:@me state:open`, run
  concurrently across repos. PRs are kept where **you are the author or a review
  is requested of you**; issues where **you are the author or an assignee**. All
  the card metadata (CI rollup, reviews, diff size, labels, branch, last
  comment) comes from that single `gh pr list` call — no per-PR fan-out.

---

## Cache

JSON under `~/.cache/command-centre/`:

- `sprint.json`, `epics.json` — Jira
- `repos/<owner>__<name>.json` — one file per tracked repo

Safe to delete; the next launch shows empty tabs until you press `r`. The
detail panel is fetched live each time you press `Enter` and is not cached.

---

## Development

```sh
uv sync          # install deps
uv run pytest    # run the test suite
```

The suite is **204 tests**, fully mocked (no live API): `respx` mocks the Jira
REST calls, `gh` is mocked by patching `asyncio.create_subprocess_exec`, and
Textual widgets are driven through `app.run_test()` + `pilot`. Coverage spans
models, cache, config, both sources, the PR-card helpers, every widget, the
command-bar parser, and an app-level boot/tab/refresh/detail smoke test.

TDD is the workflow: test first → red → implement → green → commit (one logical
step per commit, `git commit -s`).
