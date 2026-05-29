# Backlog

Ordered queue for the autonomous dev loop. Top unchecked item is next. Loop checks items off as cycles complete. After the explicit items drain, the loop self-generates UX improvements from screenshot review.

## Queue

- [x] **Story Points show em-dash** — `resolve_field_ids` in `src/command_centre/sources/jira.py` matches `name == "story points"` exactly. CEPH tenant likely names the field "Story point estimate". Relax the match to a case-insensitive `startswith("story point")`, and add a test covering the "Story point estimate" field name. Keep epic-link matching unchanged.
- [x] **GitHub search too broad** — `involves:@me` in `src/command_centre/sources/github.py` pulls everything the user is tagged on (30+ issues). Change to surface author + assignee + review-requested separately, OR add a config-driven filter, reducing noise while keeping PRs you must act on. Add/adjust tests in `tests/test_sources_github.py`.
- [x] **Empty vs loading state** — each tab (sprint/epics/repository) shows nothing distinguishable when the cache is empty vs when a real fetch returned zero items. Add a clear empty-state message per tab (e.g. "No active sprint — press r to refresh"). Cover with a widget test.
- [x] **Keybinding discoverability** — verify the Textual footer shows the active key bindings; if not visible or unclear, make the available keys (1/2/3, r, R, o, y, :, q) discoverable. Adjust the smoke test if needed.
- [x] **Summary ellipsis** (UX-generated) — long sprint summaries now truncate with … instead of hard-clipping mid-word.
- [x] **Priority sub-sort** (UX-generated) — sprint tickets sort by priority severity, not alphabetically.
- [x] **Epic progress bar** (UX-generated) — epics show a block progress bar + percent.
- [x] **PR review-status marker** (UX-generated) — PR tree leaves show approved/changes/pending + draft.

## Notes

- Each item must be implemented TDD-style: failing test first, then code, then green.
- All existing tests must stay green.
- One commit per completed item.
