# HarnessTax: what your Claude Code agent loads before the first message

`harnesstax.py` reads Claude Code session files (`~/.claude/projects/<project>/*.jsonl`), pulls out the text that was
injected at start-up (instructions files, memory index, SessionStart hooks, skill list, MCP server instructions, deferred
tool names) and counts it with Anthropic's `count_tokens` endpoint (falls back to chars/3.6).

    envq run -- python3 harnesstax.py measure            # tokens per start-up component, newest session
    python3 harnesstax.py usage --days 30                # which MCP servers, skills and tools were actually called
    envq run -- python3 harnesstax.py turn --days 30     # per-message hook injections: how often, how big
    envq run -- python3 harnesstax.py project            # re-price a real session under the current config
    python3 harnesstax.py first --days 30                # first-turn prompt size per session, from the usage fields

`weekly.py` sends a snapshot to a Workato API recipe (no AI steps). The recipe stores one row per run, compares it with
last week and with a budget held in a data table (`recipe_verdict.py` is its Python step) and returns ok / trim /
grew_back / over_budget.

Cuts we applied to our own agent (Claude Code 2.1.x, all per project and reversible):

- `disabledMcpServers` in the project entry of `~/.claude.json` for servers with zero calls in 30 days.
- `skillOverrides` in the project `.claude/settings.json`: `"name-only"` keeps a skill callable but drops its description
  from the listing; `"user-invocable-only"` hides it from the model but keeps `/name`.
- A UserPromptSubmit hook that re-sent the same background-job block on every message now sends it in full only when the
  job state changes.

Paths are set for our box (`PROJ` at the top of `harnesstax.py`); change them for yours.
