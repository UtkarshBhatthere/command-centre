# Repository Tab Issue Cards Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Render Repository-tab issues as bordered 3-line cards in the same visual language as the existing PR cards (dimmer border), extend the `⬆` new-activity signal to issues, and fold issue activity into the collapsed-repo `⬆N new` rollup.

**Architecture:** Pure card-text helpers go in `cards.py` (no Textual, caller stamps `now`), mirroring the existing PR helpers. A new `IssueCard(Static)` widget in `repo_tab.py` replaces `IssueRow`, reusing `PrCard`'s store-lines / truncate-on-render pattern and keeping the `{"kind": "issue", ...}` data contract so the detail pane is untouched. The `gh` issue fetch grows three fields, `mark_new_activity` is generalized to run over issues too, and `repo_rollup`'s `new` count widens to both lists.

**Tech Stack:** Python 3.12, Textual, Rich, pytest + pytest-asyncio, `uv`.

---

## Spec

`docs/superpowers/specs/2026-06-09-repo-issue-cards-design.md`

## File Structure

| File | Responsibility | Change |
|---|---|---|
| `src/command_centre/cards.py` | Pure card-text helpers | Add `issue_card_title`, `issue_card_lines` |
| `src/command_centre/sources/github.py` | `gh` fetch → dicts | Issue `--json` fields; `_to_issue` fields; generalize `mark_new_activity` |
| `src/command_centre/widgets/repo_tab.py` | Repo-tab widgets + render | `IssueCard` (replaces `IssueRow`); coloring helpers; `compose`; `_refresh_rows`; CSS; `repo_rollup` new-count |
| `tests/test_cards.py` | Helper tests | Add issue-card helper tests |
| `tests/test_sources_github.py` | Source tests | Add `_to_issue` field + issue `new_activity` tests |
| `tests/test_repo_signals.py` | Rollup tests | Update `repo_rollup` new-count test |
| `tests/test_widgets_snapshot.py` | Widget tests | Add `IssueCard` render/selection tests |

## Conventions (follow exactly)

- TDD: test → red → implement → green → commit. Run `uv run pytest <path> -v`.
- Commit with `git commit -s` (signoff). GPG signing is on globally — never pass `--no-gpg-sign` / `--no-verify`. Conventional Commits.
- Pure helpers in `cards.py` take a stamped `now` (tz-aware `datetime`); never call `datetime.now()` there.
- Widgets re-derive colored tokens from the dict, not by parsing plain strings.
- `IssueCard` must render gracefully when the new fields (`created_at`, `updated_at`, `comment_count`, `last_comment`, `new_activity`) are **absent** — older cache payloads and the minimal widget-test fixtures lack them. Use `.get(...)` with safe defaults everywhere.

---

## Task 1: Issue card pure helpers (`cards.py`)

**Files:**
- Modify: `src/command_centre/cards.py` (add after `pr_card_lines`, end of file)
- Test: `tests/test_cards.py`

The issue card has a title row plus two body lines. `issue_card_title` returns
`"◉ #N  title"` (the widget appends the `[role]` tag and colors the glyph,
matching how `card_title` works for PRs). `issue_card_lines` returns
`[identity, activity]`. Reuse `humanize_age` and `last_comment` (already
generic). `◉` is the neutral open-issue glyph — chosen to avoid colliding with
the PR `○` draft/open glyph.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_cards.py`:

```python
# ---------------------------------------------------------------------------
# issue_card_title / issue_card_lines
# ---------------------------------------------------------------------------

from command_centre.cards import issue_card_title, issue_card_lines


def test_issue_card_title():
    issue = {"number": 88, "title": "Crash on upgrade"}
    assert issue_card_title(issue) == "◉ #88  Crash on upgrade"


def test_issue_card_lines_identity():
    issue = {
        "number": 88,
        "title": "Crash on upgrade",
        "author": "bob",
        "created_at": iso_before(weeks=1),
        "updated_at": iso_before(days=2),
        "comment_count": 0,
        "last_comment": None,
    }
    identity, _activity = issue_card_lines(issue, NOW)
    assert identity == "bob · opened 1w ago · updated 2d ago"


def test_issue_card_lines_activity_new():
    issue = {
        "number": 88,
        "title": "Crash on upgrade",
        "author": "bob",
        "created_at": iso_before(weeks=1),
        "updated_at": iso_before(hours=5),
        "comment_count": 3,
        "new_activity": True,
        "last_comment": {"login": "you", "created_at": iso_before(hours=5)},
    }
    _identity, activity = issue_card_lines(issue, NOW)
    assert activity == "⬆ 3 comments · last: you, 5h ago"


def test_issue_card_lines_activity_not_new():
    issue = {
        "number": 88,
        "title": "x",
        "author": "bob",
        "created_at": iso_before(weeks=1),
        "updated_at": iso_before(hours=5),
        "comment_count": 3,
        "new_activity": False,
        "last_comment": {"login": "you", "created_at": iso_before(hours=5)},
    }
    _identity, activity = issue_card_lines(issue, NOW)
    assert activity == "3 comments · last: you, 5h ago"


def test_issue_card_lines_activity_singular():
    issue = {
        "number": 88,
        "title": "x",
        "author": "bob",
        "created_at": iso_before(weeks=1),
        "updated_at": iso_before(hours=5),
        "comment_count": 1,
        "new_activity": False,
        "last_comment": {"login": "you", "created_at": iso_before(hours=5)},
    }
    _identity, activity = issue_card_lines(issue, NOW)
    assert activity == "1 comment · last: you, 5h ago"


def test_issue_card_lines_no_comments():
    issue = {
        "number": 88,
        "title": "x",
        "author": "bob",
        "created_at": iso_before(weeks=1),
        "updated_at": iso_before(hours=5),
        "comment_count": 0,
        "last_comment": None,
    }
    _identity, activity = issue_card_lines(issue, NOW)
    assert activity == "no comments"


def test_issue_card_lines_missing_fields_safe():
    # Older cache payloads / minimal fixtures lack the new fields.
    issue = {"number": 88, "title": "x"}
    identity, activity = issue_card_lines(issue, NOW)
    assert identity == " · opened  · updated "
    assert activity == "no comments"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_cards.py -k issue_card -v`
Expected: FAIL — `ImportError: cannot import name 'issue_card_title'`.

- [ ] **Step 3: Implement the helpers**

Append to `src/command_centre/cards.py`:

```python
# ---------------------------------------------------------------------------
# Issue card (Repository tab — lighter sibling of the PR card)
# ---------------------------------------------------------------------------


def issue_card_title(issue: dict) -> str:
    """Title row: "◉ #<num>  <title>" (widget colors glyph, appends [role]).

    Issues have no CI/review state, so the glyph is a single neutral
    open-issue marker — chosen to avoid colliding with the PR ○ glyph.
    """
    return f"◉ #{issue['number']}  {issue['title']}"


def issue_card_lines(issue: dict, now: datetime) -> list[str]:
    """The 2 card BODY lines (identity, activity) for an issue.

    Mirrors the PR card minus CI/reviews, diff-size, and labels/branch.
    Safe when the new fields are absent (older cache payloads): missing
    timestamps humanize to "", missing counts → "no comments".
    """
    # identity
    identity = (
        f"{issue.get('author', '')} · "
        f"opened {humanize_age(issue.get('created_at', ''), now)} · "
        f"updated {humanize_age(issue.get('updated_at', ''), now)}"
    )

    # activity
    lc = last_comment(issue)
    count = issue.get("comment_count") or 0
    noun = "comment" if count == 1 else "comments"
    if issue.get("new_activity") and lc:
        activity = (
            f"⬆ {count} {noun} · "
            f"last: {lc['login']}, {humanize_age(lc['created_at'], now)}"
        )
    elif lc:
        activity = (
            f"{count} {noun} · "
            f"last: {lc['login']}, {humanize_age(lc['created_at'], now)}"
        )
    else:
        activity = "no comments"

    return [identity, activity]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_cards.py -k issue_card -v`
Expected: PASS (7 tests).

- [ ] **Step 5: Commit**

```bash
git add src/command_centre/cards.py tests/test_cards.py
git commit -s -m "feat(cards): issue card title + body helpers"
```

---

## Task 2: Fetch issue fields + extend new-activity (`sources/github.py`)

**Files:**
- Modify: `src/command_centre/sources/github.py:37-47` (`mark_new_activity`), `:75-79` (issue `--json`), `:89-90` (call site), `:159-174` (`_to_issue`)
- Test: `tests/test_sources_github.py`

`mark_new_activity` is currently PR-named but its body is generic over "items
with `number` + `comment_count`". Rename its params to read generically and
call it for issues too. `_to_issue` gains `created_at`, `updated_at`,
`comment_count`, `last_comment` (same shape as `_to_pr`), and initializes
`new_activity = False`. The issue `--json` field set grows by
`createdAt,updatedAt,comments`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_sources_github.py` (the `_fetch_prs` / `_exec_with_prs`
helpers already accept an `issues=` kwarg — reuse them):

```python
# --- Issue field mapping + new_activity over issues ---

@pytest.mark.asyncio
async def test_to_issue_rich_fields(tmp_path):
    issues = [
        {
            "number": 88,
            "title": "osd flap",
            "author": {"login": "viewer"},
            "assignees": [],
            "url": "https://github.com/org/repo/issues/88",
            "createdAt": "2026-05-20T10:00:00Z",
            "updatedAt": "2026-05-29T09:30:00Z",
            "comments": [
                {"author": {"login": "bob"}, "createdAt": "2026-05-29T09:30:00Z"},
            ],
        }
    ]
    repo = await _fetch_prs([], tmp_path, issues=issues)
    iss = repo["issues"][0]
    assert iss["created_at"] == "2026-05-20T10:00:00Z"
    assert iss["updated_at"] == "2026-05-29T09:30:00Z"
    assert iss["comment_count"] == 1
    assert iss["last_comment"] == {"login": "bob", "created_at": "2026-05-29T09:30:00Z"}
    assert iss["new_activity"] is False


@pytest.mark.asyncio
async def test_to_issue_no_comments(tmp_path):
    issues = [
        {
            "number": 88,
            "title": "osd flap",
            "author": {"login": "viewer"},
            "assignees": [],
            "url": "https://github.com/org/repo/issues/88",
            "createdAt": "2026-05-20T10:00:00Z",
            "updatedAt": "2026-05-20T10:00:00Z",
        }
    ]
    repo = await _fetch_prs([], tmp_path, issues=issues)
    iss = repo["issues"][0]
    assert iss["comment_count"] == 0
    assert iss["last_comment"] is None


@pytest.mark.asyncio
async def test_issue_new_activity_set_from_prev_cache(tmp_path):
    """A known issue whose comment_count grew between refreshes flips new_activity."""
    from command_centre.cache import Cache

    cache = Cache(tmp_path)

    def _issue(comment_count):
        return [{
            "number": 88,
            "title": "osd flap",
            "author": {"login": "viewer"},
            "assignees": [],
            "url": "https://github.com/org/repo/issues/88",
            "createdAt": "2026-05-20T10:00:00Z",
            "updatedAt": "2026-05-20T10:00:00Z",
            "comments": [
                {"author": {"login": "x"}, "createdAt": "2026-05-20T10:00:00Z"}
                for _ in range(comment_count)
            ],
        }]

    first = (await _fetch_prs([], tmp_path, cache=cache, issues=_issue(2)))["issues"][0]
    assert first["comment_count"] == 2
    assert first["new_activity"] is False

    second = (await _fetch_prs([], tmp_path, cache=cache, issues=_issue(4)))["issues"][0]
    assert second["comment_count"] == 4
    assert second["new_activity"] is True

    third = (await _fetch_prs([], tmp_path, cache=cache, issues=_issue(4)))["issues"][0]
    assert third["new_activity"] is False
```

Note: `_fetch_prs` uses `viewer_login="viewer"` (confirm the helper near
line 229 — the issue `author.login` must equal that viewer so `_to_issue`
keeps the issue with `role == "author"`). If the helper hardcodes a different
viewer login, set the issue `author.login` / `assignees` to match it.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_sources_github.py -k "to_issue or issue_new_activity" -v`
Expected: FAIL — `KeyError: 'created_at'` / `new_activity` missing on the issue dict.

- [ ] **Step 3: Generalize `mark_new_activity`**

Replace `src/command_centre/sources/github.py:37-47` with:

```python
def mark_new_activity(prev_items: list[dict], fresh_items: list[dict]) -> None:
    """Set new_activity on each fresh item by diffing comment_count vs prev cache.

    Works for both PRs and issues (any dict with number + comment_count).
    Mutates fresh_items in place. An item's new_activity flips True only when
    it was seen in the previous refresh AND its comment_count grew. First-ever
    sightings (number absent from prev) stay False. Items dropped from fresh
    are simply ignored.
    """
    prev_counts = {it["number"]: it.get("comment_count", 0) for it in prev_items}
    for item in fresh_items:
        prev_c = prev_counts.get(item["number"])
        item["new_activity"] = prev_c is not None and item["comment_count"] > prev_c
```

- [ ] **Step 4: Grow the issue `--json` fields and call `mark_new_activity` for issues**

In `_fetch_one`, replace the issue task's `--json` arg (line ~78):

```python
        issue_task = asyncio.create_task(self._gh_json(
            "issue", "list", "--repo", repo,
            "--search", "involves:@me state:open",
            "--json", "number,title,author,assignees,url,createdAt,updatedAt,comments",
        ))
```

Then replace the post-fetch block (lines ~87-91) so issues are mapped before
the activity diff and `mark_new_activity` runs over both lists:

```python
        prev = self.cache.load(repo_cache_key(repo))
        prs = [pr for p in pr_raw if (pr := self._to_pr(p)) is not None]
        mark_new_activity((prev or {}).get("prs", []), prs)
        issues = [issue for i in issue_raw if (issue := self._to_issue(i)) is not None]
        mark_new_activity((prev or {}).get("issues", []), issues)
        payload = {"name": repo, "prs": prs, "issues": issues, "error": None}
```

- [ ] **Step 5: Add the new fields to `_to_issue`**

Replace `src/command_centre/sources/github.py:159-174` (`_to_issue`) with:

```python
    def _to_issue(self, i: dict) -> dict | None:
        author = (i.get("author") or {}).get("login", "")
        assignees = [a.get("login") for a in i.get("assignees", [])]
        if author == self.viewer_login:
            role = "author"
        elif self.viewer_login in assignees:
            role = "assignee"
        else:
            return None
        comments = i.get("comments") or []
        return {
            "number": i["number"],
            "title": i["title"],
            "state": "open",
            "role": role,
            "url": i["url"],
            "author": author,
            "created_at": i.get("createdAt", ""),
            "updated_at": i.get("updatedAt", ""),
            "comment_count": len(comments),
            "last_comment": (
                {
                    "login": (comments[-1].get("author") or {}).get("login", ""),
                    "created_at": comments[-1].get("createdAt", ""),
                }
                if comments else None
            ),
            "new_activity": False,
        }
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `uv run pytest tests/test_sources_github.py -v`
Expected: PASS (all existing source tests plus the 3 new ones — the rename of
`mark_new_activity`'s params is internal, so the existing
`test_mark_new_activity_*` pure tests still pass unchanged).

- [ ] **Step 7: Commit**

```bash
git add src/command_centre/sources/github.py tests/test_sources_github.py
git commit -s -m "feat(github): fetch issue activity fields, extend new_activity to issues"
```

---

## Task 3: `IssueCard` widget replaces `IssueRow` (`widgets/repo_tab.py`)

**Files:**
- Modify: `src/command_centre/widgets/repo_tab.py` — add issue coloring helpers; replace `IssueRow` (lines ~290-299) with `IssueCard`; `compose` (line ~382-383); `_refresh_rows` (line ~393); CSS (lines ~314-329)
- Test: `tests/test_widgets_snapshot.py`

`IssueCard` mirrors `PrCard`: stores colored Rich Text lines, `render()` clips
a copy of each to content width (never wraps, stays 3 lines), `self.text` holds
the full plain text, `data = {"kind": "issue", "repo": ..., **issue}`. Add
`_color_issue_card_title` (glyph dim, then `#num  title`, then `  [role]`) and
`_color_issue_card_body` (identity dim; activity cyan-`⬆` when new, else plain).

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_widgets_snapshot.py`:

```python
# ---------------------------------------------------------------------------
# IssueCard
# ---------------------------------------------------------------------------

from command_centre.widgets.repo_tab import IssueCard


_ISSUE_REPO = {
    "repos": [
        {
            "name": "canonical/microceph",
            "error": None,
            "prs": [],
            "issues": [
                {
                    "number": 88,
                    "title": "osd flap",
                    "state": "open",
                    "role": "assignee",
                    "url": "https://github.com/canonical/microceph/issues/88",
                    "author": "bob",
                    "created_at": "2026-05-24T10:00:00Z",
                    "updated_at": "2026-05-29T10:00:00Z",
                    "comment_count": 3,
                    "new_activity": True,
                    "last_comment": {"login": "you", "created_at": "2026-05-31T07:00:00Z"},
                },
            ],
        },
    ]
}


class _IssueApp(App):
    def compose(self) -> ComposeResult:
        yield RepoTab(_ISSUE_REPO)


@pytest.mark.asyncio
async def test_issue_card_renders_three_lines():
    app = _IssueApp()
    async with app.run_test() as pilot:
        tab = app.query_one(RepoTab)
        tab.toggle_repo(0)
        await pilot.pause()
        cards = list(tab.query(IssueCard).results(IssueCard))
        assert len(cards) == 1
        text = cards[0].text
        lines = text.split("\n")
        assert len(lines) == 3
        assert lines[0] == "◉ #88  osd flap  [assignee]"
        assert lines[1].startswith("bob · opened")
        assert lines[2].startswith("⬆ 3 comments · last: you")


@pytest.mark.asyncio
async def test_issue_card_data_kind_is_issue():
    app = _IssueApp()
    async with app.run_test() as pilot:
        tab = app.query_one(RepoTab)
        tab.toggle_repo(0)
        await pilot.pause()
        card = list(tab.query(IssueCard).results(IssueCard))[0]
        assert card.data["kind"] == "issue"
        assert card.data["number"] == 88
        assert card.data["url"].endswith("/issues/88")


@pytest.mark.asyncio
async def test_issue_card_selectable_after_pr_cards():
    app = _IssueApp()
    async with app.run_test() as pilot:
        tab = app.query_one(RepoTab)
        tab.toggle_repo(0)
        await pilot.pause()
        # header (cursor restored) → down lands on the issue card
        await pilot.press("down")
        await pilot.pause()
        item = tab.selected_item()
        assert item is not None
        assert item["kind"] == "issue"
        assert tab.selected_url().endswith("/issues/88")


@pytest.mark.asyncio
async def test_issue_card_minimal_fields_does_not_crash():
    minimal = {
        "repos": [{
            "name": "r/r",
            "error": None,
            "prs": [],
            "issues": [{
                "number": 1, "title": "t", "state": "open",
                "role": "author", "url": "https://x/issues/1",
            }],
        }]
    }

    class _App(App):
        def compose(self) -> ComposeResult:
            yield RepoTab(minimal)

    app = _App()
    async with app.run_test() as pilot:
        tab = app.query_one(RepoTab)
        tab.toggle_repo(0)
        await pilot.pause()
        card = list(tab.query(IssueCard).results(IssueCard))[0]
        lines = card.text.split("\n")
        assert lines[0] == "◉ #1  t  [author]"
        assert lines[2] == "no comments"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_widgets_snapshot.py -k issue_card -v`
Expected: FAIL — `ImportError: cannot import name 'IssueCard'`.

- [ ] **Step 3: Add issue coloring helpers**

In `src/command_centre/widgets/repo_tab.py`, after `_color_card_body` (line
~229), add:

```python
def _color_issue_card_title(issue: dict) -> Text:
    """Title row "◉ #<num>  <title>  [role]" — glyph dim, role tag appended."""
    text = Text()
    text.append("◉", style="dim")
    text.append(f" #{issue['number']}  {issue['title']}")
    text.append(f"  [{issue.get('role', '')}]", style="dim")
    return text


def _color_issue_card_body(issue: dict, now: datetime) -> list[Text]:
    """Color the 2 issue body lines (identity dim, activity cyan-⬆ when new)."""
    identity, activity = _cards.issue_card_lines(issue, now)
    t_identity = Text(identity, style="dim")
    if activity.startswith("⬆"):
        t_activity = Text(activity, style="cyan")
    else:
        t_activity = Text(activity, style="dim")
    return [t_identity, t_activity]
```

- [ ] **Step 4: Replace `IssueRow` with `IssueCard`**

Replace the `IssueRow` class (`src/command_centre/widgets/repo_tab.py:290-299`)
with:

```python
class IssueCard(Static):
    """A bordered 3-line issue card — lighter sibling of PrCard (spec §1).

    Same store-lines / truncate-on-render pattern as PrCard so the card never
    wraps and stays exactly 3 lines, including when the detail pane narrows it.
    Keeps the {"kind": "issue", ...} data contract, so the detail pane and the
    app selection contract are unchanged.
    """

    def __init__(self, issue: dict, repo_name: str, now: datetime) -> None:
        title = _color_issue_card_title(issue)
        body = _color_issue_card_body(issue, now)
        self._lines: list[Text] = [title, *body]
        content = Text("\n").join(self._lines)
        super().__init__(content)
        self.text = content.plain
        self.data = {"kind": "issue", "repo": repo_name, **issue}
        self.add_class("issue-card")

    def render(self) -> Text:
        width = self.content_size.width
        if width <= 0:
            return Text("\n").join(self._lines)
        out: list[Text] = []
        for line in self._lines:
            clipped = line.copy()
            clipped.truncate(width, overflow="ellipsis")
            out.append(clipped)
        return Text("\n").join(out)
```

- [ ] **Step 5: Update `compose` and `_refresh_rows`**

In `compose` (line ~382-383), change the issue loop to yield `IssueCard` with
the stamped `now`:

```python
            for issue in repo.get("issues", []):
                yield IssueCard(issue, repo["name"], self._now)
```

In `_refresh_rows` (line ~393), update the query selector:

```python
        self._rows = list(
            self.query("RepoHeader, PrCard, IssueCard").results(Static)
        )
```

In `selected_item` (line ~469), update the isinstance check:

```python
        if isinstance(row, (PrCard, IssueCard)):
            return row.data
```

- [ ] **Step 6: Update CSS**

In `DEFAULT_CSS` (lines ~314-329), remove the `.issue-row` rule and add an
`.issue-card` rule sharing the PR border but dimmer, plus its selected variant:

```css
    RepoTab .issue-card {
        width: 1fr;
        border: round $panel-darken-1;
        padding: 0 1;
        margin: 0 0 0 2;
        color: $text-muted;
    }
    RepoTab .issue-card.selected { border: round $accent; background: $accent 25%; }
```

(Remove the old `RepoTab .issue-row { margin: 0 0 0 2; color: $text-muted; }`
line. `$panel-darken-1` is dimmer than the PR card's `$panel-lighten-2`.)

- [ ] **Step 7: Run tests to verify they pass**

Run: `uv run pytest tests/test_widgets_snapshot.py -v`
Expected: PASS — the 4 new issue-card tests plus all existing widget tests
(`test_repo_tab_groups_by_repo` still passes: it only asserts the rollup label
and that the repos compose, not the issue line format).

- [ ] **Step 8: Commit**

```bash
git add src/command_centre/widgets/repo_tab.py tests/test_widgets_snapshot.py
git commit -s -m "feat(repo): render issues as bordered cards (IssueCard)"
```

---

## Task 4: Rollup `⬆N new` counts PRs + issues (`widgets/repo_tab.py`)

**Files:**
- Modify: `src/command_centre/widgets/repo_tab.py:59-68` (`repo_rollup`)
- Test: `tests/test_repo_signals.py:155-166` (`_repo` fixture + `test_repo_rollup_counts`)

`repo_rollup`'s `new` count widens to sum `new_activity` over both `prs` and
`issues`. `ready` / `action` stay PR-only. Totals unchanged.

- [ ] **Step 1: Update the failing test**

In `tests/test_repo_signals.py`, replace the `_repo()` issues list and the
`test_repo_rollup_counts` assertion (lines ~158-166) so an issue carries
`new_activity`:

```python
        "issues": [
            {"number": 9, "new_activity": True},
            {"number": 10, "new_activity": False},
        ],
    }


def test_repo_rollup_counts():
    r = repo_rollup(_repo())
    # new = 2 PRs (#1, #3) + 1 issue (#9) with new_activity
    assert r == {"ready": 3, "new": 3, "action": 1, "prs": 5, "issues": 2}
```

Also add a guard test that issues without the key don't break the count:

```python
def test_repo_rollup_issue_without_new_activity_key():
    repo = {
        "name": "r/r",
        "error": None,
        "prs": [{"number": 1, "primary_state": "ready", "new_activity": False}],
        "issues": [{"number": 9}],  # no new_activity key
    }
    r = repo_rollup(repo)
    assert r["new"] == 0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_repo_signals.py -k repo_rollup_counts -v`
Expected: FAIL — `new` is `2` (PR-only), assertion wants `3`.

- [ ] **Step 3: Update `repo_rollup`**

Replace `src/command_centre/widgets/repo_tab.py:59-68` with:

```python
def repo_rollup(repo: dict) -> dict:
    """Collapsed-line counts over repo['prs'] / repo['issues'] (spec §4).

    `new` counts new_activity across BOTH prs and issues; ready/action stay
    PR-only (issues have no CI/review state).
    """
    prs = repo.get("prs", [])
    issues = repo.get("issues", [])
    return {
        "ready": sum(1 for p in prs if p.get("primary_state") == "ready"),
        "new": sum(1 for it in (*prs, *issues) if it.get("new_activity")),
        "action": sum(1 for p in prs if p.get("primary_state") == "action"),
        "prs": len(prs),
        "issues": len(issues),
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_repo_signals.py -v`
Expected: PASS — updated `test_repo_rollup_counts`, new guard test, and the
existing `test_repo_rollup_label_*` tests (the `_repo()` fixture's `⬆2 new`
label assertion still holds: 2 PRs are new; wait — re-check below).

> **Type/consistency check for the implementer:** after editing `_repo()`,
> `test_repo_rollup_label_full` asserts `"⬆2 new" in label`. With the new
> issue `#9` carrying `new_activity=True`, the rollup `new` becomes 3, so that
> label assertion must change to `"⬆3 new"`. Update
> `test_repo_rollup_label_full` (line ~177) to `assert "⬆3 new" in label`.

- [ ] **Step 5: Commit**

```bash
git add src/command_centre/widgets/repo_tab.py tests/test_repo_signals.py
git commit -s -m "feat(repo): rollup new-count includes issue activity"
```

---

## Task 5: Full suite + live smoke

**Files:** none (verification only)

- [ ] **Step 1: Run the full test suite**

Run: `uv run pytest -v`
Expected: PASS — all tests green (the prior 42 plus the new ones). If any
snapshot test in `test_widgets_snapshot.py` fails on layout, inspect the diff;
issue cards adding height is expected — update any committed snapshot baselines
intentionally, not blindly.

- [ ] **Step 2: Live smoke (real cache + config)**

Run:
```bash
uv run python -m tools.live_render repo_expand --size 120x40
```
Expected: the expanded repo shows PR cards followed by bordered issue cards
(3 lines each, dimmer border, `◉` glyph, `[role]` tag). Confirm issues are no
longer bare one-liners. If the live cache has no issues, run a refresh in the
app first (`uv run command-centre`, press `r`), or trust the widget tests.

- [ ] **Step 3: No commit** — verification task.

---

## Self-Review Notes (author)

- **Spec coverage:** §1 anatomy → Task 1 + Task 3; §2 helpers → Task 1; §3
  widget/CSS → Task 3; §4 source/new_activity → Task 2; §5 rollup → Task 4;
  §6 out-of-scope (detail pane) → untouched by design (kind contract
  preserved); §7 test gates → covered across Tasks 1-4 + Task 5 suite run.
- **Glyph consistency:** `◉` used in Task 1 helper, Task 3 widget coloring, and
  Task 3 tests — consistent.
- **`mark_new_activity` rename:** params renamed `prev_prs`→`prev_items`,
  `fresh_prs`→`fresh_prs`... corrected to `fresh_items`; existing pure tests
  call positionally so they still pass.
- **Field-name consistency:** `created_at` / `updated_at` / `comment_count` /
  `last_comment` / `new_activity` match the PR `_to_pr` shape and the
  `issue_card_lines` reads.
- **Graceful-missing-fields:** Task 1 `test_issue_card_lines_missing_fields_safe`
  + Task 3 `test_issue_card_minimal_fields_does_not_crash` guard older payloads.
