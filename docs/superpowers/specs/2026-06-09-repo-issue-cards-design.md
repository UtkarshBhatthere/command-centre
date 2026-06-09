---
project: command-centre
cwd: /home/utkarsh.bhatt@canonical.com/projects/command-centre
status: design
---

# Repository tab — issue cards

## Problem

The Repository tab's expanded view stacks two different visual languages. PRs
render as bordered five-line cards (glyph, title, author/age/diff-size,
CI/reviews, comment activity, labels/branch — see `cards.py` +
`widgets/repo_tab.py` `PrCard`). Issues render as a single muted one-line
`IssueRow` (`repo_tab.py`): `Iss #N  title  [role]` — no border, no glyph, no
activity. After the PR cards were polished, the issue one-liners read as an
orphaned afterthought sitting beneath the cards.

## Goal

Issues render as bordered cards in the **same visual language** as PR cards,
but visibly **lighter** (three lines vs five, dimmer border), and issue
activity flows into the same `⬆` new-activity signal and the collapsed-repo
rollup that PRs already use.

## Non-goals

- No change to the detail pane — it already branches on `kind == "pr"` vs
  issue (`widgets/detail.py`) and `fetch_issue_detail` exists. The new
  `IssueCard` keeps the same `data` contract (`kind == "issue"`), so the
  detail path is untouched.
- No change to PR cards, the collapsed `ready` / `action` badges, or the
  Sprint / Epics tabs.
- No issue CI / review / diff signals — issues genuinely have none.

## 1. Issue card anatomy

Three lines, mirroring the PR card minus the CI-and-reviews line, the
diff-size, and the labels/branch footer:

```
╭───────────────────────────────────╮
│ ◉ #88  Crash on upgrade   [author] │   title:    glyph + #num + title + [role]
│ bob · opened 1w · updated 2d       │   identity: author · opened <age> · updated <age>
│ ⬆ 3 comments · last: you, 5h ago   │   activity: ⬆N comments · last: <login>, <age>
╰───────────────────────────────────╯
```

- **Glyph:** `◉` — a single neutral "open issue" state. Issues have no
  CI/review state, so there is no state-derived glyph the way PRs have
  `● ⚠ … ✗ ○`. `◉` is chosen specifically to avoid collision with the PR
  `○` (draft/open) glyph. Rendered dim/default — never green/red.
- **Role tag:** `[author]` or `[assignee]` on the title row, reusing the
  existing `role` field.
- **Activity line:** same shape as the PR card's activity line.
  - new activity: `⬆ N comments · last: <login>, <age>` — the `⬆` colored
    cyan (matching the PR card).
  - has comments, not new: `N comments · last: <login>, <age>` — plain.
  - no comments: `no comments`.
- **Singular:** `1 comment` vs `N comments` (matches the PR card helper).

## 2. New pure helpers (`cards.py`)

Mirror the existing PR helpers; pure, no Textual, no `datetime.now()` (caller
stamps `now`):

- `issue_card_title(issue) -> str` → `"◉ #N  title"`. The widget appends the
  `[role]` tag and colors the glyph, same split as `card_title` for PRs.
- `issue_card_lines(issue, now) -> list[str]` → the two body lines
  `[identity, activity]`.
- Reuses existing `humanize_age` and `last_comment` unchanged — `last_comment`
  already reads either a pre-shaped `last_comment` dict or a raw `comments`
  list, so it works for issues as soon as the source supplies those fields.

There is no `issue_card` equivalent of `card_size` / `reviewers_summary` /
the labels footer — those lines don't exist on an issue card.

## 3. Widget: `IssueCard` replaces `IssueRow` (`widgets/repo_tab.py`)

- New `IssueCard(Static)`, built on the same pattern as `PrCard`:
  - Stores its (colored) Rich Text lines; `render()` clips a copy of each
    line to the current content width with an ellipsis so the card never
    wraps and stays exactly three lines, including when the detail pane
    narrows it.
  - `self.text` holds the full untruncated plain text (the read path /
    introspection wants the complete card).
  - `data = {"kind": "issue", "repo": repo_name, **issue}` — identical
    contract to today's `IssueRow`, so `selected_item` / `selected_url` and
    the detail pane keep working with no change.
- Colored title + body built by widget-side helpers mirroring
  `_color_card_title` / `_color_card_body` (glyph dim, `⬆` cyan when new).
  Re-derive colored tokens from the issue dict, not by parsing the plain
  string (same discipline as the PR card coloring).
- `compose()` yields `IssueCard` instead of `IssueRow`.
- `_refresh_rows()` query becomes `"RepoHeader, PrCard, IssueCard"`.

### CSS

`.issue-card` shares the PR card's border treatment (`border: round`,
`padding: 0 1`, `margin: 0 0 0 2`, `width: 1fr`) but with a **dimmer border
tint** than `.pr-card`, so issues read as lower-weight siblings in the same
family. The `.selected` rule mirrors `.pr-card.selected`
(`border: round $accent; background: $accent 25%`).

The old `.issue-row` rule is removed.

## 4. Source: fetch issue fields + extend `new_activity` (`sources/github.py`)

- Issue list `--json` field set grows from
  `number,title,author,assignees,url` to add
  `createdAt,updatedAt,comments`.
- `_to_issue` adds: `created_at`, `updated_at`, `comment_count`
  (`len(comments)`), and `last_comment` (`{login, created_at}` shaped exactly
  like the PR path). Keeps `number/title/state/role/url`. Initializes
  `new_activity = False` (the diff step sets it).
- `mark_new_activity` (today PR-only): generalize the comment-count-vs-prev
  diff to run over the repo's `issues` as well as its `prs`. Same rule — a
  number seen in the previous refresh whose `comment_count` grew is new;
  first sightings stay `False`.

## 5. Rollup: `⬆N new` counts PRs + issues combined (`widgets/repo_tab.py`)

- `repo_rollup`'s `"new"` count becomes `new_activity` summed over **both**
  `prs` and `issues`. `ready` and `action` stay PR-only (no issue
  equivalent). The `·N PR ·N iss` totals are unchanged.
- The collapsed line renders a single combined `⬆N new` badge (no separate
  issue badge), as before — only the count's source set widens.

## 6. Files to change

- `src/command_centre/cards.py` — add `issue_card_title`, `issue_card_lines`.
- `src/command_centre/sources/github.py` — issue `--json` fields, `_to_issue`
  fields, generalize `mark_new_activity` over issues.
- `src/command_centre/widgets/repo_tab.py` — `IssueCard` (replaces
  `IssueRow`), `compose`, `_refresh_rows`, CSS, rollup `new` count, issue
  card coloring helpers.
- `tests/` — new + updated gates (below).

## 7. Test gates (TDD — test first, red, implement, green)

- `cards.py`: `issue_card_title` content + glyph; `issue_card_lines` identity
  + activity lines, age formatting, `1 comment` singular, `no comments`
  fallback, new-activity `⬆` prefix.
- `github.py`: `_to_issue` maps the new fields; `mark_new_activity` flips
  `new_activity` on an issue whose comment count grew and leaves first
  sightings `False`.
- `repo_rollup`: `new` counts both a PR and an issue with `new_activity`.
- `repo_tab.py` widget: `IssueCard` renders three lines; carries
  `data["kind"] == "issue"`; is selectable / navigable; truncates without
  wrapping; introspection returns issue-card text.

## 8. Open questions

None outstanding — glyph (`◉`), card shape (3 lines), activity third line,
combined rollup, and dimmer-but-same border all confirmed during
brainstorming.
