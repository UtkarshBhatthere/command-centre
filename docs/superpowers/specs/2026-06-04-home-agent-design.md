# Home tab — command-centre-aware agent

**Date:** 2026-06-04
**Branch:** `feat/home-agent` (based at `c9b954e`, off `feat/repo-card-grid`)
**Status:** design approved, pending implementation plan

## Goal

Add a **Home** tab to command-centre hosting an in-process, conversational agent
([deepagents](https://docs.langchain.com/oss/python/deepagents/overview)) that is
aware of the user's dashboard data. The user asks questions in natural language
("what's on my plate this sprint?", "summarize the open PRs on microceph") and the
agent answers by reading the same cached Jira/GitHub data the existing tabs render.

The agent is **strictly additive and fully degradable**: if its dependencies or API
key are absent, the Home tab shows a notice and the rest of the dashboard runs exactly
as it does today. The LangChain experiment must never be able to break command-centre.

## Non-goals (deferred, not in this work)

- **Action capability.** The agent only *reads* in v1. Tools that mutate state
  (comment on a ticket, request a PR review, transition a Jira status) are a future
  enhancement. The tool layer is designed as the seam where they slot in.
- **Live fetch.** The agent reads the local cache, never hits Jira/GitHub directly.
  It is exactly as fresh as the user's last `r` refresh. Live fetch is part of the
  deferred "can act" work.
- **Persistence across sessions.** The conversation lives in memory for the life of
  the TUI process and is discarded on exit. No checkpoint file, no reload-on-launch.
- **Background daemon.** No separate process. "Always up" means "available the whole
  time the program runs," consistent with the project's no-daemon design.

## Lifecycle: ephemeral in-process session

The agent is created once when the app mounts and lives in memory for the session.
Conversation memory is provided by a LangGraph `InMemorySaver` checkpointer keyed on a
fixed `thread_id`; every turn appends to the same thread. Quitting the TUI discards all
of it. This is the user's explicit requirement: persistent *within* a session, gone
once the program exits.

## Architecture & data flow

```
DashboardApp.__init__
  └─ AgentSession (wraps deepagents create_deep_agent)
        ├─ model: config.agent.model (default claude-haiku-4-5-20251001)
        ├─ api key: ANTHROPIC_API_KEY from env (fail soft if missing)
        ├─ checkpointer: InMemorySaver(), fixed thread_id="home"
        └─ tools: [read_sprint, read_epics, read_repositories]  ← read cache

HomeTab (new widget, first tab, default on launch)
  ├─ transcript (VerticalScroll of message bubbles)
  └─ input box  ──submit──▶ AgentSession.ask(text) ──stream──▶ append to transcript
```

The agent's tools read **the same JSON cache files the existing tabs render from**
(`cache.load("sprint")`, `"epics"`, `repo_cache_key(...)`). The agent sees exactly what
the user sees, including freshness. No new fetch path. Refreshing (`r`) updates the
cache; the agent picks it up on its next tool call.

### Module boundaries

Mirrors the existing `sources/` / `widgets/` / `detail/` separation.

- **`agent/session.py` — `AgentSession`** — owns the deepagents agent, exposes
  `async ask(text) -> AsyncIterator[str]`. No Textual imports. Knows nothing about UI.
- **`agent/tools.py`** — the read tools as plain functions over `Cache`. This is the
  seam for future "act" tools.
- **`widgets/home_tab.py` — `HomeTab`** — pure UI: transcript + input, calls
  `AgentSession`, renders the stream. Knows nothing about deepagents internals.

## Context injection

The library offers four context channels. Each is used for what it is best at; the
mistake to avoid is stuffing everything into one.

**Channel A — System prompt (static identity + map).** A fixed prompt telling the agent
what command-centre is, what data exists, and how to get it: assists with Canonical Ceph
work; three data sources (sprint tickets, epics, repo PRs/issues) fetched from Jira/GitHub
and cached locally; use tools to read them; each tool returns the cache and its age in
seconds; if data is stale, say so. The only place structure is hard-coded. Never changes
per turn, so it is part of the thread's stable prefix rather than rebuilt each turn.

**Channel B — Tools (live data, pulled on demand).** Three read tools over `Cache`,
returning the same payloads the tabs render, plus the cache age:

```python
def read_sprint() -> dict:
    """Active-sprint tickets assigned to the user: key, status, priority,
    story points, summary. Returns {sprint_name, tickets, _age_seconds}."""
def read_epics() -> dict:
    """User's epics with child-ticket progress. Returns {epics, _age_seconds}."""
def read_repositories() -> dict:
    """Open PRs and issues per tracked repo. Returns {repos, _age_seconds}."""
```

Tools, not preloading the whole dashboard into the prompt, because the data changes
(every `r`) and is large (30+ issues on microceph alone). Preloading every turn burns
tokens on data the question may not need and goes stale mid-conversation. Tools fetch
fresh from cache only when the question requires it, and the agent naturally skips them
for questions that do not need dashboard data ("explain this Python error"). This is also
the exact seam where deferred "act" tools land — same module, same pattern.

**Channel C — Per-turn freshness hint (small, dynamic).** Each turn, prepend a one-line
system note: `"Cache freshness — sprint: 4m ago, GH: 12m ago."` Tiny, always current; lets
the agent volunteer "your sprint data is 4 minutes old" without a tool call. The only
dynamic context, deliberately minimal — a hint, not the data.

**Channel D — NOT used.** StateBackend `files` seeding and `context_schema` are for static
knowledge bases and immutable run config. The dashboard data is neither static nor
immutable, so using them would be a worse Channel B. Skipped (YAGNI).

**Decision rule the agent follows:** static *structure* → system prompt; live *data* →
tools, pulled only when needed; *freshness* → the one-line per-turn note. The agent decides
per question whether it even needs the data.

**Consequence stated plainly:** because tools read the cache, the agent is exactly as fresh
as the last `r`. It never fetches live. The freshness hint makes that limitation visible
rather than silent.

## Components & streaming

**`agent/session.py` — `AgentSession`**

```
AgentSession(cache, model_id, api_key)
  ._agent = create_deep_agent(
        model=model_id,
        tools=[read_sprint, read_epics, read_repositories],
        system_prompt=SYSTEM_PROMPT,
        checkpointer=InMemorySaver())
  ._thread_id = "home"          # fixed; one conversation per session
  .available: bool              # False if api_key missing — UI shows a notice
  async def ask(text) -> AsyncIterator[str]:
      # prepend freshness hint as a system note, then stream tokens
      async for chunk in self._agent.astream(
              {"messages": [{"role": "system", "content": freshness_hint()},
                            {"role": "user", "content": text}]},
              config={"configurable": {"thread_id": self._thread_id}},
              stream_mode="messages"):
          yield text_delta(chunk)
```

The `InMemorySaver` + fixed `thread_id` *is* the persistent conversation: every `ask`
appends to the same thread, history lives in memory, exit discards it. No manual history
list.

**`agent/tools.py`** — the three functions above, closing over the app's `Cache`. Each
loads its cache key, attaches `_age_seconds` from `cache.age_seconds(...)`, returns the
dict. Future "act" tools land here.

**`widgets/home_tab.py` — `HomeTab`**

```
HomeTab(session)
  compose: VerticalScroll(id="transcript")  +  Input(id="agent-input")
  on Input.Submitted:
    - if not session.available: render notice, return
    - append user bubble; create an empty assistant bubble
    - run session.ask(text) as a Textual worker; on each token, append to the
      assistant bubble (Static.update) and scroll to bottom
    - disable input while streaming; re-enable + refocus on completion
```

Streaming uses a Textual `@work` worker so the UI stays responsive; tokens append to one
growing `Static`. Two bubble styles (user / assistant) via CSS, matching the app's dark
theme.

**Wiring in `app.py`:** construct `AgentSession` in `__init__`; add `Home` as the first
`TabPane` with `id="home"`; default the `TabbedContent` to it. The home input owns Enter
while focused, so it will not collide with the global key bindings (which target
tables/trees). `_focus_active_tab_widget` learns to focus the `HomeTab` input.

## Error handling

The app's rule is *surface, never crash the UI*.

- **Missing `ANTHROPIC_API_KEY`** — detected at `AgentSession` construction.
  `available = False`; Home tab renders a one-line notice ("Set ANTHROPIC_API_KEY to
  enable the agent") instead of the input. The other three tabs are completely unaffected.
  This is the core of "don't let the experiment ruin command-centre": the agent is strictly
  additive and fully degradable.
- **Agent/model error mid-stream** (network, rate limit, bad key) — caught in the worker;
  the assistant bubble shows the error text and input re-enables. No crash, consistent with
  the existing refresh error pattern.
- **Tool errors** (cache file missing/corrupt) — each tool catches and returns
  `{"error": "...", "_age_seconds": None}` rather than raising, so the agent can report the
  data is missing instead of the turn dying.
- **deepagents import failure** (deps not installed) — guarded import; if absent, Home tab
  shows "agent dependencies not installed," rest of app fine.

## Testing

Matches the existing mocked-everything, no-live-API approach (currently 42 tests;
respx/mock). No live model call and no API key required in CI.

- `tests/test_agent_tools.py` — the three read tools over a temp `Cache` seeded with
  fixture payloads; assert they return the cached data + correct `_age_seconds`; assert the
  missing-cache path returns `{"error": ...}` not a raise.
- `tests/test_agent_session.py` — `AgentSession` with the deepagents agent **mocked**
  (patch `create_deep_agent` / the astream call). Assert: `available=False` when key absent;
  `ask()` yields streamed chunks; freshness hint is prepended; thread_id is stable across
  calls.
- `tests/test_home_tab.py` — Textual `app.run_test()` + `pilot`: type into the input,
  submit, assert a user bubble + assistant bubble appear and the bubble fills from the
  (mocked) stream; assert the no-key notice renders when `available=False`.
- `tests/test_app_home.py` — Home is the first tab and active on launch; the other tabs
  still mount and render unchanged (guards against the experiment breaking the dashboard).

## Dependencies & config

- Add `deepagents` + `langchain-anthropic` (via `uv add`).
- New optional config: `agent.model` (default `claude-haiku-4-5-20251001`).
- `ANTHROPIC_API_KEY` read from environment (like sourcing `jira-env.sh`); never stored in
  config.
- New module dir `src/command_centre/agent/`.

## Layout delta

```
src/command_centre/
  agent/                  # NEW
    __init__.py
    session.py            # AgentSession (deepagents wrapper, no Textual)
    tools.py              # read_sprint / read_epics / read_repositories over Cache
    prompt.py             # SYSTEM_PROMPT, freshness_hint()
  widgets/
    home_tab.py           # NEW — HomeTab (transcript + input, streaming worker)
  app.py                  # MODIFIED — construct AgentSession, Home as first/default tab
  config.py               # MODIFIED — optional agent.model
```
